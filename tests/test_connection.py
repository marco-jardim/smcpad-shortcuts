"""Connection switching, with the Windows device list replaced by a fake one."""
import asyncio
import queue

import pytest

from smcpad import service

USB = {"usb-master": "SMC-PAD-Master", "usb-private": "SMC-PAD-Private"}


class Port:
    def __init__(self, opened, device_id):
        self.opened = opened
        opened.append(device_id)
        self.device_id = device_id

    def add_message_received(self, handler):
        pass

    def close(self):
        self.opened.remove(self.device_id)


@pytest.fixture
def fake(monkeypatch):
    class Fake:
        inputs = {}
        opened = []
        bluetooth_calls = 0
    fake = Fake()
    fake.opened = []

    async def find_inputs(name, bluetooth):
        return {} if bluetooth else dict(fake.inputs)

    class MidiInPort:
        get_device_selector = staticmethod(service.MidiInPort.get_device_selector)

        @staticmethod
        async def from_id_async(device_id):
            return Port(fake.opened, device_id)

    async def bluetooth_loop(name, events, changes):
        fake.bluetooth_calls += 1
        await changes.wait()

    monkeypatch.setattr(service, "find_inputs", find_inputs)
    monkeypatch.setattr(service, "MidiInPort", MidiInPort)
    monkeypatch.setattr(service, "bluetooth_loop", bluetooth_loop)
    return fake


def test_cable_connected_and_removed(fake, monkeypatch):
    created = []

    class Changes(service.Changes):
        def __init__(self, beat):
            super().__init__(beat)
            created.append(self)

    class Worker:
        config = {"device_name": "SMC-PAD"}
        events = queue.SimpleQueue()

    async def scenario():
        monkeypatch.setattr(service, "Changes", Changes)
        loop = asyncio.create_task(service.connect_forever(Worker(), lambda: None))
        await asyncio.sleep(3)  # Windows lists the existing devices first
        assert fake.opened == []
        fake.inputs = USB
        created[0].notify()
        await asyncio.sleep(1.5)
        assert fake.opened == ["usb-master"]
        calls = fake.bluetooth_calls
        fake.inputs = {}
        created[0].notify()
        await asyncio.sleep(1.5)
        assert fake.opened == []
        assert fake.bluetooth_calls == calls + 1  # falls back at once
        loop.cancel()

    asyncio.run(scenario())
