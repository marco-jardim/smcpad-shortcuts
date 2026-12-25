"""Reads, validates and edits smcpad.cfg."""
import os
import shutil
import tomllib
from pathlib import Path

import tomlkit

from . import keys

HOME = Path(__file__).resolve().parents[1]
EXAMPLE = HOME / "smcpad.example.cfg"
PATH = Path(os.environ.get("SMCPAD_CONFIG") or HOME / "smcpad.cfg")
PIPE = r"\\.\pipe\smcpad-shortcuts"  # between the service and the mapping window
DEFAULTS = {
    "device_name": "SMC-PAD", "language": "auto", "pad_banks": [4, 52], "knob_banks": [30, 38],
    "pads": {}, "knobs": {}, "buttons": {},
}


def check_action(action):
    if not isinstance(action, dict) or len(action) != 1:
        raise ValueError(f"expected one action, got {action!r}")
    (kind, value), = action.items()
    if kind == "keys" and isinstance(value, str):
        keys.parse(value)
    elif kind == "open" and isinstance(value, str) and value:
        pass
    elif kind == "run" and isinstance(value, list) and value and all(
            isinstance(part, str) for part in value):
        pass
    elif kind in ("lock", "mic_mute") and value is True:
        pass
    else:
        raise ValueError(f"unknown action: {action!r}")


def check_target(target):
    if not isinstance(target, str) or not target:
        raise ValueError(f"unknown knob target: {target!r}")
    kind, _, index = target.partition(":")
    if kind == "brightness" and index and (not index.isdigit() or int(index) < 1):
        raise ValueError(f"unknown monitor: {target!r}")


def validate(data):
    for name in ("pad_banks", "knob_banks"):
        if not isinstance(data[name], list) or not all(
                isinstance(n, int) and 0 <= n <= 127 for n in data[name]):
            raise ValueError(f"{name}: expected a list of numbers from 0 to 127")
    for name in ("device_name", "language"):
        if not isinstance(data[name], str) or not data[name]:
            raise ValueError(f"{name}: expected text")
    for section, check in (("pads", check_action), ("buttons", check_action),
                           ("knobs", check_target)):
        if not isinstance(data[section], dict):
            raise ValueError(f"[{section}]: expected a section")
        for name, value in data[section].items():
            try:
                check(value)
            except ValueError as error:
                raise ValueError(f"[{section}] {name}: {error}") from error


def ensure():
    if not PATH.exists():
        shutil.copyfile(EXAMPLE, PATH)


def load():
    ensure()
    data = {**DEFAULTS, **tomllib.loads(PATH.read_text(encoding="utf-8"))}
    validate(data)
    return data


def assign(section, name, value):
    """Set or, with None, remove one mapping; comments elsewhere in the file are kept."""
    ensure()
    document = tomlkit.parse(PATH.read_text(encoding="utf-8"))
    if section not in document:
        document[section] = tomlkit.table()
    if value is None:
        document[section].pop(name, None)
    elif isinstance(value, dict):
        table = tomlkit.inline_table()
        table.update(value)
        document[section][name] = table
    else:
        document[section][name] = value
    text = tomlkit.dumps(document)
    validate({**DEFAULTS, **tomllib.loads(text)})
    temporary = PATH.with_name(PATH.name + ".tmp")
    temporary.write_text(text, encoding="utf-8", newline="\n")
    os.replace(temporary, PATH)
