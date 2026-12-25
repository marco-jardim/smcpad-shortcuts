"""Monitor brightness over DDC/CI."""
import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)



class PhysicalMonitor(ctypes.Structure):
    _fields_ = [("handle", wintypes.HANDLE), ("description", wintypes.WCHAR * 128)]


MonitorEnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
                                     ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
dxva2 = ctypes.WinDLL("dxva2", use_last_error=True)


def with_monitor(index, action):
    """Call action(handle) for monitor 1 (primary), 2, ..."""
    found = []

    def collect(handle, _dc, rect, _param):
        found.append(((rect.contents.left, rect.contents.top), handle))
        return True

    user32.EnumDisplayMonitors(None, None, MonitorEnumProc(collect), 0)
    found.sort(key=lambda item: (item[0] != (0, 0), item[0]))
    if index > len(found):
        raise ValueError(f"monitor {index} not found")
    physical = (PhysicalMonitor * 1)()
    hmonitor = wintypes.HMONITOR(found[index - 1][1])
    if not dxva2.GetPhysicalMonitorsFromHMONITOR(hmonitor, 1, physical):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return action(wintypes.HANDLE(physical[0].handle))
    finally:
        dxva2.DestroyPhysicalMonitors(1, physical)


def brightness_range(handle):
    low, now, high = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
    if not dxva2.GetMonitorBrightness(handle, ctypes.byref(low), ctypes.byref(now),
                                      ctypes.byref(high)):
        raise ctypes.WinError(ctypes.get_last_error())
    return low.value, now.value, high.value


def get_brightness(index):
    low, now, high = with_monitor(index, brightness_range)
    return (now - low) / (high - low)


def set_brightness(index, level):
    def apply(handle):
        low, _now, high = brightness_range(handle)
        if not dxva2.SetMonitorBrightness(handle, round(low + level * (high - low))):
            raise ctypes.WinError(ctypes.get_last_error())
    with_monitor(index, apply)
