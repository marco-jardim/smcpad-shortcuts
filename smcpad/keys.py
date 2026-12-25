"""Keyboard shortcuts written as text, such as "ctrl+shift+m"."""
import ctypes

VK = {
    "ctrl": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B,
    "enter": 0x0D, "tab": 0x09, "esc": 0x1B, "space": 0x20, "backspace": 0x08,
    "delete": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pagedown": 0x22,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "printscreen": 0x2C, "volume_mute": 0xAD, "volume_down": 0xAE, "volume_up": 0xAF,
    "next_track": 0xB0, "prev_track": 0xB1, "stop": 0xB2, "play_pause": 0xB3,
    **{f"f{n}": 0x6F + n for n in range(1, 25)},
}
EXTENDED = {0x5B, 0x2C, *range(0x21, 0x29), 0x2D, 0x2E, *range(0xAD, 0xB4)}
user32 = ctypes.WinDLL("user32")


def key_code(name):
    name = name.strip().lower()
    if name in VK:
        return VK[name]
    if len(name) == 1 and name.isascii() and name.isalnum():
        return ord(name.upper())
    raise ValueError(f"unknown key: {name!r}")


def parse(combo):
    return [key_code(part) for part in combo.split("+")]


def send(combo):
    codes = parse(combo)
    for vk in codes:
        user32.keybd_event(vk, 0, 1 if vk in EXTENDED else 0, 0)
    for vk in reversed(codes):
        user32.keybd_event(vk, 0, (1 if vk in EXTENDED else 0) | 2, 0)
