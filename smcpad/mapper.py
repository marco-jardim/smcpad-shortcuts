"""Mapping window: press a control on the pad, choose what it does, save."""
import ctypes
import json
import queue
import subprocess
import threading
import time
import tkinter as tk
from ctypes import wintypes
from multiprocessing.connection import Client
from tkinter import filedialog, messagebox, ttk

from . import config
from .i18n import set_language, tr

BUTTON_NAMES = {"B0 19 7F": "Back", "B0 1A 7F": "Forward", "B0 1B 7F": "Play",
                "B0 1C 7F": "Pause", "B0 1D 7F": "Rec"}
KINDS = {None: "Nothing", "keys": "Key combination", "open": "Open app, file or site",
         "run": "Run command", "lock": "Lock the PC", "mic_mute": "Toggle microphone"}
HINTS = {"keys": "Example: ctrl+shift+m",
         "open": "Example: C:\\Apps\\app.exe or https://example.com",
         "run": "Example: shutdown.exe /s /t 60"}
SHORTCUTS = {
    "Screenshot of an area": "win+shift+s", "Full screenshot": "win+printscreen",
    "Record the screen": "win+shift+r", "Clipboard history": "win+v",
    "Show desktop": "win+d", "Task view": "win+tab", "Task Manager": "ctrl+shift+esc",
    "Voice typing": "win+h", "Play/pause": "play_pause", "Next track": "next_track",
    "Previous track": "prev_track", "Mute sound": "volume_mute",
    "Copy": "ctrl+c", "Paste": "ctrl+v", "Undo": "ctrl+z",
}
NORMAL, SELECTED = "#f0f0f0", "#4cc2ff"


def split_command(text):
    """Split a command line the way Windows does."""
    if not text.strip():
        return []
    parse = ctypes.windll.shell32.CommandLineToArgvW
    parse.restype = ctypes.POINTER(wintypes.LPWSTR)
    parse.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
    free = ctypes.windll.kernel32.LocalFree
    free.argtypes = [ctypes.c_void_p]
    count = ctypes.c_int()
    parts = parse(text.strip(), ctypes.byref(count))
    try:
        return parts[:count.value]
    finally:
        free(ctypes.cast(parts, ctypes.c_void_p))


def summarize(value):
    if not value:
        return ""
    if isinstance(value, str):
        return value.removesuffix(".exe")
    (kind, detail), = value.items()
    if kind == "keys":
        return next((tr(name) for name, combo in SHORTCUTS.items() if combo == detail), detail)
    if kind == "open":
        name = detail.rstrip("\\/").replace("\\", "/").split("/")[-1]
        return name.removesuffix(".exe") or detail
    if kind == "run":
        return subprocess.list2cmdline(detail)
    return tr(KINDS[kind])


class Link(threading.Thread):
    """Follows the running service; reconnects by itself."""

    def __init__(self):
        super().__init__(daemon=True)
        self.events = queue.SimpleQueue()
        self.pause = True
        self.client = None

    def set_pause(self, pause):
        self.pause = pause
        client = self.client
        if client:
            try:
                client.send_bytes(json.dumps({"pause": pause}).encode())
            except OSError:
                pass  # run() notices the lost connection and reconnects

    def run(self):
        while True:
            try:
                with Client(config.PIPE, "AF_PIPE") as client:
                    self.client = client
                    self.set_pause(self.pause)
                    self.events.put(["connected", True, None])
                    while True:
                        self.events.put(json.loads(client.recv_bytes()))
            except (EOFError, OSError):
                self.client = None
                self.events.put(["connected", False, None])
                time.sleep(2)


class Window:
    def __init__(self, root):
        self.root = root
        self.settings = config.load()
        set_language(self.settings["language"])
        self.controls = {}
        self.selected = None
        self.link = Link()
        root.title(tr("SMC-PAD mapping"))
        root.resizable(False, False)
        self.status = tk.StringVar()
        self.pause = tk.BooleanVar(value=True)
        self.build()
        self.link.start()
        self.poll()

    def build(self):
        left = ttk.Frame(self.root, padding=12)
        left.grid(row=0, column=0, sticky="n")
        self.knob_tabs = ttk.Notebook(left)
        self.knob_tabs.pack(fill="x")
        for bank in range(len(self.settings["knob_banks"])):
            frame = ttk.Frame(self.knob_tabs, padding=6)
            self.knob_tabs.add(frame, text=tr("Knobs, bank {}").format(bank + 1))
            for index in range(8):
                self.add_control(frame, "knobs", str(bank * 8 + index + 1),
                                 index // 4, index % 4, height=2)
        self.pad_tabs = ttk.Notebook(left)
        self.pad_tabs.pack(fill="x", pady=10)
        for bank in range(len(self.settings["pad_banks"])):
            frame = ttk.Frame(self.pad_tabs, padding=6)
            self.pad_tabs.add(frame, text=tr("Pads, bank {}").format(bank + 1))
            for index in range(16):  # pad 1 at the bottom left
                self.add_control(frame, "pads", str(bank * 16 + index + 1),
                                 3 - index // 4, index % 4, height=3)
        self.button_frame = ttk.LabelFrame(left, text=tr("Buttons"), padding=6)
        self.button_frame.pack(fill="x")
        for code in dict.fromkeys([*BUTTON_NAMES, *self.settings["buttons"]]):
            self.add_button(code)

        self.editor = ttk.Frame(self.root, padding=(4, 16, 16, 12), width=370)
        self.editor.grid(row=0, column=1, sticky="ns")
        self.editor.grid_propagate(False)
        self.editor.columnconfigure(0, weight=1)
        self.show_editor()

        bottom = ttk.Frame(self.root, padding=(12, 0, 12, 10))
        bottom.grid(row=1, column=0, columnspan=2, sticky="ew")
        ttk.Label(bottom, textvariable=self.status).pack(side="left")
        ttk.Checkbutton(bottom, text=tr("Pause shortcuts while this window is open"),
                        variable=self.pause,
                        command=lambda: self.link.set_pause(self.pause.get())).pack(side="right")

    def add_control(self, parent, section, name, row, column, height):
        control = tk.Button(parent, width=17, height=height, wraplength=125, relief="groove",
                            bg=NORMAL, command=lambda: self.select(section, name))
        control.grid(row=row, column=column, padx=2, pady=2)
        self.controls[section, name] = control
        self.refresh(section, name)

    def add_button(self, code):
        position = sum(section == "buttons" for section, _ in self.controls)
        self.add_control(self.button_frame, "buttons", code, position // 4, position % 4, height=2)

    def label(self, section, name):
        if section == "pads":
            return tr("Pad {}").format((int(name) - 1) % 16 + 1)
        if section == "knobs":
            return tr("Knob {}").format((int(name) - 1) % 8 + 1)
        return tr(BUTTON_NAMES[name]) if name in BUTTON_NAMES else name

    def refresh(self, section, name):
        summary = summarize(self.settings[section].get(name))
        if len(summary) > 34:
            summary = summary[:33] + "…"
        self.controls[section, name].config(text=f"{self.label(section, name)}\n{summary}")

    def select(self, section, name):
        if (section, name) == self.selected:
            return
        if (section, name) not in self.controls:
            if section != "buttons":
                return
            self.add_button(name)
        if self.selected:
            self.controls[self.selected].config(bg=NORMAL)
        self.selected = section, name
        self.controls[self.selected].config(bg=SELECTED)
        if section == "pads":
            self.pad_tabs.select((int(name) - 1) // 16)
        elif section == "knobs":
            self.knob_tabs.select((int(name) - 1) // 8)
        self.show_editor()

    def show_editor(self):
        for child in self.editor.winfo_children():
            child.destroy()
        if not self.selected:
            ttk.Label(self.editor, wraplength=330, font=("Segoe UI", 11),
                      text=tr("Press a pad, turn a knob, or click one here")).grid(sticky="w")
            return
        section, name = self.selected
        title = self.label(section, name)
        if section == "pads":
            title += " · " + tr("Pads, bank {}").format((int(name) - 1) // 16 + 1)
        elif section == "knobs":
            title += " · " + tr("Knobs, bank {}").format((int(name) - 1) // 8 + 1)
        ttk.Label(self.editor, text=title, font=("Segoe UI Semibold", 13)).grid(
            sticky="w", pady=(0, 12))
        self.value = tk.StringVar()
        current = self.settings[section].get(name)
        if section == "knobs":
            self.show_target(current)
        else:
            self.show_action(current)
        ttk.Button(self.editor, text=tr("Save"), command=self.save).grid(sticky="w", pady=16)

    def show_target(self, current):
        self.value.set(current or "")
        ttk.Label(self.editor, text=tr("Controls the volume of")).grid(sticky="w")
        targets = ttk.Combobox(self.editor, textvariable=self.value, width=44)
        targets.grid(sticky="ew", pady=4)
        fixed = ["master", "mic", "active", "brightness:1", "brightness:2"]
        targets["values"] = fixed
        ttk.Label(self.editor, wraplength=330, foreground="#666666", text=tr(
            "Target: master, mic, active, brightness:1 or a process name. Empty: nothing."
        )).grid(sticky="w")
        found = queue.SimpleQueue()

        def look_up():  # in a thread: file dialogs need this one free of COM setup
            from . import audio
            audio.initialize_thread()
            found.put(sorted({name for name, _ in audio.sessions()}, key=str.lower))

        def fill():
            if not targets.winfo_exists():
                return
            if found.empty():
                self.root.after(100, fill)
            else:
                targets["values"] = fixed + found.get()

        threading.Thread(target=look_up, daemon=True).start()
        fill()

    def show_action(self, current):
        kind, detail = next(iter(current.items())) if current else (None, "")
        self.kind = kind
        ttk.Label(self.editor, text=tr("Action")).grid(sticky="w")
        names = [tr(text) for text in KINDS.values()]
        kinds = ttk.Combobox(self.editor, values=names, state="readonly", width=44)
        kinds.current(list(KINDS).index(kind))
        kinds.grid(sticky="ew", pady=4)
        self.details = ttk.Frame(self.editor)
        self.details.columnconfigure(0, weight=1)
        self.details.grid(sticky="ew", pady=8)
        if kind == "run":
            self.value.set(subprocess.list2cmdline(detail))
        elif kind in ("keys", "open"):
            self.value.set(detail)

        def changed(_event):
            self.kind = list(KINDS)[kinds.current()]
            self.value.set("")
            self.show_details()

        kinds.bind("<<ComboboxSelected>>", changed)
        self.show_details()

    def show_details(self):
        for child in self.details.winfo_children():
            child.destroy()
        if self.kind not in HINTS:
            self.details.config(height=1)
            return
        entry = ttk.Entry(self.details, textvariable=self.value)
        entry.grid(row=0, column=0, sticky="ew")
        entry.bind("<Return>", lambda _event: self.save())
        ttk.Label(self.details, text=tr(HINTS[self.kind]), foreground="#666666",
                  wraplength=330).grid(row=1, column=0, columnspan=2, sticky="w", pady=4)
        if self.kind == "open":
            ttk.Button(self.details, text=tr("Browse..."), command=self.browse).grid(
                row=0, column=1, padx=(6, 0))
        elif self.kind == "keys":
            ttk.Label(self.details, text=tr("Common shortcuts")).grid(
                row=2, column=0, sticky="w", pady=(10, 0))
            common = ttk.Combobox(self.details, state="readonly",
                                  values=[tr(name) for name in SHORTCUTS])
            common.grid(row=3, column=0, sticky="ew", pady=4)
            common.bind("<<ComboboxSelected>>", lambda _event: self.value.set(
                list(SHORTCUTS.values())[common.current()]))

    def browse(self):
        path = filedialog.askopenfilename(parent=self.root)
        if path:
            self.value.set(path.replace("/", "\\"))

    def edited(self):
        text = self.value.get().strip()
        if self.selected[0] == "knobs":
            return text or None
        if self.kind is None:
            return None
        if self.kind in ("lock", "mic_mute"):
            return {self.kind: True}
        return {self.kind: split_command(text) if self.kind == "run" else text}

    def save(self):
        section, name = self.selected
        try:
            config.assign(section, name, self.edited())
            self.settings = config.load()
        except (OSError, ValueError) as error:
            messagebox.showerror(tr("Could not save"), str(error), parent=self.root)
            return
        self.refresh(section, name)
        self.status.set(f"{tr('Saved')}: {self.label(section, name)}")

    def poll(self):
        while not self.link.events.empty():
            section, name, _value = self.link.events.get()
            if section == "connected":
                self.status.set(tr("Connected: press a pad to select it") if name else
                                tr("Service not running: click a control to edit it"))
            else:
                self.select(section, name)
        self.root.after(50, self.poll)


def main():
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
    root = tk.Tk()
    Window(root)
    root.mainloop()
