"""System, microphone and per-application volume."""
import sys

sys.coinit_flags = 0  # MTA, shared by comtypes and WinRT; must precede comtypes

import comtypes
from comtypes import CLSCTX_ALL
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume


def initialize_thread():
    comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)


def endpoint(flow):
    """Default audio endpoint volume: 0 = playback, 1 = capture."""
    device = AudioUtilities.GetDeviceEnumerator().GetDefaultAudioEndpoint(flow, 1)
    iface = device.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return iface.QueryInterface(IAudioEndpointVolume)


def endpoint_control(flow):
    volume = endpoint(flow)
    return (volume.GetMasterVolumeLevelScalar,
            lambda level: volume.SetMasterVolumeLevelScalar(level, None))


def toggle_microphone():
    """Toggle mute and return the new state."""
    microphone = endpoint(1)
    microphone.SetMute(not microphone.GetMute(), None)
    return bool(microphone.GetMute())


def sessions():
    """Yield (process name, session) for every application with audio."""
    for session in AudioUtilities.GetAllSessions():
        if session.Process:
            yield session.Process.name(), session


def app_controls(process):
    controls = []
    for name, session in sessions():
        if name.lower() == process.lower():
            volume = session.SimpleAudioVolume
            controls.append((volume.GetMasterVolume,
                             lambda level, volume=volume: volume.SetMasterVolume(level, None)))
    return controls
