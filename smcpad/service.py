"""Listens to the pad and runs the mapped actions."""
import asyncio
import ctypes
import faulthandler
import json
import logging
import os
import queue
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from logging.handlers import RotatingFileHandler
from multiprocessing.connection import Listener

import psutil

from . import audio, config, display, keys  # audio first: it sets the COM mode
from .i18n import set_language, tr
from .overlay import Overlay

from winrt.windows.devices.bluetooth import BluetoothConnectionStatus, BluetoothLEDevice
from winrt.windows.devices.bluetooth.genericattributeprofile import GattSession
from winrt.windows.devices.enumeration import DeviceInformation
from winrt.windows.devices.midi import MidiInPort
from winrt.windows.storage.streams import DataReader

MUTEX = "Local\\smcpad-shortcuts"
ALREADY_RUNNING = 10
STUCK = 3
CONNECT_TIMEOUT = 20
SAFETY_CHECK = 30
log = logging.getLogger("smcpad")
overlay = Overlay()
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.OpenMutexW.restype = wintypes.HANDLE


def run_action(action):
    (kind, value), = action.items()
    if kind == "keys":
        keys.send(value)
    elif kind == "open":
        os.startfile(os.path.expandvars(value))
    elif kind == "run":
        subprocess.Popen([os.path.expandvars(part) for part in value],
                         creationflags=subprocess.CREATE_NO_WINDOW)
    elif kind == "lock":
        user32.LockWorkStation()
    elif kind == "mic_mute":
        muted = audio.toggle_microphone()
        overlay.show(tr("Microphone"), note=tr("muted") if muted else tr("on"))


def foreground_process():
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(wintypes.HWND(user32.GetForegroundWindow()),
                                    ctypes.byref(pid))
    return psutil.Process(pid.value).name()


def controls(target):
    """Return (getter, setter) pairs for a knob target."""
    if target in ("master", "mic"):
        return [audio.endpoint_control(int(target == "mic"))]
    kind, _, index = target.partition(":")
    if kind == "brightness":
        index = int(index or 1)
        return [(lambda: display.get_brightness(index),
                 lambda level: display.set_brightness(index, level))]
    return audio.app_controls(target)


def describe(target):
    if target == "master":
        return tr("Volume")
    if target == "mic":
        return tr("Microphone")
    kind, _, index = target.partition(":")
    if kind == "brightness":
        return f"{tr('Brightness')} {index}".strip()
    return target.removesuffix(".exe").capitalize()


def is_muted(target):
    return target in ("master", "mic") and bool(audio.endpoint(int(target == "mic")).GetMute())


def takeover(level, prev, new):
    """Move level in the knob's direction without jumping, meeting it at 0 and 127."""
    if new > prev:
        level = 1 - (1 - level) * (127 - new) / (127 - prev)
    elif new < prev:
        level = level * new / prev
    return min(1.0, max(0.0, level))


def bank_number(starts, size, code):
    """Number controls across banks: bank 2 continues where bank 1 ends."""
    for bank, start in enumerate(starts):
        if start <= code < start + size:
            return bank * size + code - start + 1
    return None


class Mapper:
    """Pipe used by the mapping window and "smcpad monitor" to follow the pad."""

    def __init__(self):
        self.client = None
        self.paused = False

    def start(self):
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                with Listener(config.PIPE, "AF_PIPE") as listener:
                    while True:
                        self.follow(listener.accept())
            except Exception:
                log.exception("mapping pipe failed; retrying")
                time.sleep(5)

    def follow(self, client):
        with client:
            self.client = client
            try:
                while True:
                    self.paused = bool(json.loads(client.recv_bytes(1024)).get("pause"))
            except (EOFError, OSError, ValueError, AttributeError):
                pass  # the window closed or sent something unusable
            finally:
                self.client = None
                self.paused = False

    def send(self, section, name, value=None):
        client = self.client
        if client:
            try:
                client.send_bytes(json.dumps([section, name, value]).encode())
            except OSError:
                self.client = None


class Worker(threading.Thread):
    """Runs actions in order, away from the MIDI callbacks."""

    def __init__(self, mapper):
        super().__init__(daemon=True)
        self.mapper = mapper
        self.events = queue.SimpleQueue()
        self.positions = {}
        self.exact = {}
        self.config = config.DEFAULTS
        self.mtime = None
        self.busy_since = None

    def load_config(self):
        try:
            config.ensure()
            mtime = config.PATH.stat().st_mtime_ns
            if mtime == self.mtime:
                return
            self.mtime = mtime
            self.config = config.load()
            set_language(self.config["language"])
            log.info("settings loaded")
        except Exception as error:
            log.error("invalid settings, keeping the previous ones: %s", error)
            overlay.show(tr("Invalid settings"), note=tr("see log"))

    def run(self):
        audio.initialize_thread()
        while True:
            batch = [self.events.get()]
            self.busy_since = time.monotonic()
            while not self.events.empty():
                batch.append(self.events.get())
            self.load_config()
            try:
                self.handle(batch)
            except Exception:
                log.exception("could not handle %s", batch)
            self.busy_since = None

    def handle(self, batch):
        knobs = {}
        for port, message in batch:
            kind = message[0] & 0xF0
            pad = knob = None
            if not port and message[0] in (0x89, 0x99):
                pad = bank_number(self.config["pad_banks"], 16, message[1])
            elif not port and kind == 0xB0:
                knob = bank_number(self.config["knob_banks"], 8, message[1])
            if knob:
                knobs[str(knob)] = message[2]
            elif kind == 0x80 or (kind in (0x90, 0xB0) and not message[2]):
                continue  # release
            elif pad:
                self.trigger("pads", str(pad))
            else:
                self.trigger("buttons", f"{port} {message.hex(' ').upper()}".strip())
        for name, value in knobs.items():
            self.knob(name, value)

    def trigger(self, section, name):
        self.mapper.send(section, name)
        if self.mapper.paused:
            return
        action = self.config[section].get(name)
        log.info("%s %s: %s", section, name, action or "unassigned")
        if action:
            try:
                run_action(action)
            except Exception:
                log.exception("%s %s failed", section, name)

    def knob(self, name, value):
        prev = self.positions.get(name)
        self.positions[name] = value
        self.mapper.send("knobs", name, value)
        target = self.config["knobs"].get(name)
        if not target or self.mapper.paused:
            return
        try:
            if target == "active":
                target = foreground_process()
            level = None
            for index, (get, put) in enumerate(controls(target)):
                level = get()
                if prev is not None and prev != value:
                    # Devices round the level; keep the exact one so small steps add up.
                    exact = self.exact.get((target, index), level)
                    if abs(exact - level) > 0.011:
                        exact = level
                    level = self.exact[target, index] = takeover(exact, prev, value)
                    put(level)
            if level is None:
                overlay.show(describe(target), note=tr("no audio"))
            else:
                overlay.show(describe(target), level, tr("muted") if is_muted(target) else None)
        except Exception:
            log.exception("knob %s (%s) failed", name, target)


class Watchdog(threading.Thread):
    """Ends the process when it hangs, so the supervisor can start a new one."""

    def __init__(self, worker, parent):
        super().__init__(daemon=True)
        self.worker = worker
        self.parent = parent
        self.beat()

    def beat(self):
        self.last_beat = time.monotonic()

    def problem(self):
        now = time.monotonic()
        busy_since = self.worker.busy_since
        if not self.worker.is_alive():
            return "worker stopped"
        if busy_since and now - busy_since > 30:
            return "worker stuck"
        if now - self.last_beat > 120:
            return "connection loop stuck"
        return None

    def run(self):
        strikes = 0
        while True:
            time.sleep(5)
            if self.parent and not psutil.pid_exists(self.parent):
                log.info("supervisor ended; exiting")
                os._exit(0)
            problem = self.problem()
            strikes = strikes + 1 if problem else 0
            if strikes >= 3:
                log.critical("%s; exiting to be restarted", problem)
                os._exit(STUCK)


def make_handler(events, port=""):
    def on_message(_port, args):
        raw = args.message.raw_data
        reader = DataReader.from_buffer(raw)
        message = bytes(reader.read_byte() for _ in range(raw.length))
        if message and message[0] not in (0xF8, 0xFE):  # clock, active sensing
            events.put((port, message))
    return on_message


class Changes:
    """Lets the connection loop sleep until Windows reports a device change."""

    def __init__(self, beat):
        self.beat = beat
        self.loop = asyncio.get_running_loop()
        self.event = asyncio.Event()
        self.watcher = DeviceInformation.create_watcher_aqs_filter(
            MidiInPort.get_device_selector())
        self.watcher.add_added(self.notify)
        self.watcher.add_removed(self.notify)
        self.watcher.add_updated(self.notify)
        self.watcher.start()

    def notify(self, *_args):
        self.loop.call_soon_threadsafe(self.event.set)

    async def wait(self):
        """Return after a change, or after SAFETY_CHECK in case one was missed."""
        self.beat()
        try:
            await asyncio.wait_for(self.event.wait(), SAFETY_CHECK)
            await asyncio.sleep(1)  # the inputs come and go in a burst
        except TimeoutError:
            pass
        self.event.clear()
        self.beat()


async def limited(operation):
    return await asyncio.wait_for(operation, CONNECT_TIMEOUT)


async def find_devices(selector, name):
    return {info.id: info.name
            for info in await limited(DeviceInformation.find_all_async_aqs_filter(selector))
            if name in info.name}


async def find_inputs(name, bluetooth):
    inputs = await find_devices(MidiInPort.get_device_selector(), name)
    return {key: label for key, label in inputs.items() if ("BLE" in key) == bluetooth}


async def usb_loop(name, inputs, events, changes):
    """Listen to the USB inputs until the cable is removed."""
    # The SMC-PAD sends everything on Master and repeats it on Private.
    has_master = any("Master" in label for label in inputs.values())
    ports = []
    try:
        for device_id, label in inputs.items():
            if has_master and "Private" in label:
                continue
            port = await limited(MidiInPort.from_id_async(device_id))
            if not port:
                log.warning("USB input busy: %s", label)
                continue
            ports.append(port)
            prefix = "AUX" if has_master and "Master" not in label else ""
            port.add_message_received(make_handler(events, prefix))
            log.info("connected over USB: %s", label)
        if not ports:
            await changes.wait()
            return
        while await find_inputs(name, bluetooth=False) == inputs:
            await changes.wait()
        log.info("USB disconnected")
    finally:
        for port in ports:
            port.close()


async def bluetooth_loop(name, events, changes):
    """Listen over Bluetooth until the pad disconnects or a cable is connected."""
    inputs = await find_inputs(name, bluetooth=True)
    paired = await find_devices(
        BluetoothLEDevice.get_device_selector_from_pairing_state(True), name)
    device = None
    if inputs and paired:
        device = await limited(BluetoothLEDevice.from_id_async(next(iter(paired))))
    if not device:
        await changes.wait()
        return
    session = port = None
    try:
        device.add_connection_status_changed(changes.notify)
        session = await limited(GattSession.from_device_id_async(device.bluetooth_device_id))
        session.maintain_connection = True
        port = await limited(MidiInPort.from_id_async(next(iter(inputs))))
        if not port or device.connection_status != BluetoothConnectionStatus.CONNECTED:
            await changes.wait()  # the open session connects when the pad turns on
            return
        port.add_message_received(make_handler(events))
        log.info("connected over Bluetooth")
        while device.connection_status == BluetoothConnectionStatus.CONNECTED:
            if await find_inputs(name, bluetooth=False):
                break
            await changes.wait()
        log.info("Bluetooth disconnected")
    finally:
        for resource in (port, session, device):
            if resource:
                resource.close()


async def connect_forever(worker, beat):
    changes = Changes(beat)
    last_error = None
    while True:
        beat()
        name = worker.config["device_name"]
        try:
            inputs = await find_inputs(name, bluetooth=False)
            if inputs:
                await usb_loop(name, inputs, worker.events, changes)
            else:
                await bluetooth_loop(name, worker.events, changes)
            last_error = None
        except Exception as error:
            if repr(error) != last_error:
                log.exception("connection error; retrying")
            last_error = repr(error)
            await asyncio.sleep(10)


def set_up_logging():
    handlers = [RotatingFileHandler(config.HOME / "smcpad.log", maxBytes=500_000,
                                    backupCount=1, encoding="utf-8")]
    if sys.stderr:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, handlers=handlers,
                        format="%(asctime)s %(levelname)s %(message)s")
    faulthandler.enable(open(config.HOME / "crash.log", "a", encoding="utf-8"))


def is_running():
    handle = kernel32.OpenMutexW(0x00100000, False, MUTEX)
    if handle:
        kernel32.CloseHandle(wintypes.HANDLE(handle))
    return bool(handle)


def run(parent=None):
    kernel32.CreateMutexW(None, False, MUTEX)  # held until the process ends
    if ctypes.get_last_error() == 183:
        return ALREADY_RUNNING
    set_up_logging()
    overlay.start()
    mapper = Mapper()
    mapper.start()
    worker = Worker(mapper)
    worker.load_config()
    worker.start()
    watchdog = Watchdog(worker, parent)
    watchdog.start()
    try:
        asyncio.run(connect_forever(worker, watchdog.beat))
    except KeyboardInterrupt:
        return 0
    except Exception:
        log.exception("fatal error")
        return 1
