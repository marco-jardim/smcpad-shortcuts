# SMC-PAD Shortcuts

Turn an [M-VAVE SMC-PAD](https://www.m-vave.com/) MIDI controller into a shortcut deck for Windows.

- **Pads and buttons** press keys, open apps, files and sites, run commands, lock the PC or mute the microphone.
- **Knobs** control the volume of the system, the microphone, the app in the foreground or any app you choose, and monitor brightness.
- **A small level bar** appears at the bottom of the screen while you turn a knob. Clicks go through it and it does not take focus.
- **USB and Bluetooth** both work. The cable is preferred when connected, and the program switches by itself.
- **A mapping window** lets you press a pad and choose what it does.
- **It keeps running:** it starts when you sign in and comes back after a crash.

This is an independent project, not affiliated with M-VAVE.

![Mapping window](docs/mapper.png)

## Requirements

- Windows 10 or 11
- An SMC-PAD connected by USB or paired over Bluetooth
- [Git](https://git-scm.com/) and [uv](https://docs.astral.sh/uv/) (uv also provides Python)

## Install

```powershell
git clone https://github.com/marco-jardim/smcpad-shortcuts.git
cd smcpad-shortcuts
uv sync
uv run smcpad install
```

`install` starts the program now and at every sign-in. It does not need administrator rights. Keep the folder where it is: the program runs from there. If you move it, run `uv sync` and `uv run smcpad install` again.

To use Bluetooth, pair the pad once in **Settings > Bluetooth & devices**.

## Map the pads

```powershell
uv run smcpad map
```

1. Press a pad or button, or turn a knob. It is selected in the window. You can also click it.
2. Choose the action and select **Save**.

Shortcuts are paused while the window is open, so pressing a pad does not trigger its action. Clear the checkbox at the bottom to try your changes. A button the program does not know yet is added to the list when you press it.

## Default mapping

| Control | Bank 1 | Bank 2 |
|---|---|---|
| Pad 1 | Screenshot of an area | Copy |
| Pad 2 | Full screenshot | Paste |
| Pad 3 | Mute sound | Cut |
| Pad 4 | Record part of the screen | Undo |
| Pad 5 | Clipboard history | Redo |
| Pad 6 | Show desktop | Save |
| Pad 7 | Voice typing | Select all |
| Pad 8 | Task view | Find |
| Pad 9 | GitHub | New tab |
| Pad 10 | – | Close tab |
| Pad 11 | – | Reopen tab |
| Pad 12 | File Explorer | Previous tab |
| Pad 13 | Calculator | Next tab |
| Pad 14 | Notepad | Refresh |
| Pad 15 | Task Manager | Maximize window |
| Pad 16 | Lock the PC | Restore or minimize window |
| Knob 1 | System volume | Brightness, monitor 2 |
| Knob 2 | Microphone volume | – |
| Knob 3 | Volume of the app in the foreground | – |
| Knob 8 | Brightness, main monitor | – |

Play toggles playback, Pause stops it, Rec toggles the microphone, and Back and Forward change tracks.

## Settings file

Your settings are in `smcpad.cfg`, created from `smcpad.example.cfg` on first run. Git ignores it, so your paths and apps stay on your PC. It uses [TOML](https://toml.io/) syntax, and changes apply on the next press.

```toml
[pads]
1 = { keys = "ctrl+shift+m" }
2 = { open = 'C:\Program Files\App\app.exe' }
3 = { open = 'https://example.com' }
4 = { run = ["shutdown.exe", "/s", "/t", "60"] }
5 = { lock = true }
6 = { mic_mute = true }

[knobs]
1 = "master"
4 = "Spotify.exe"

[buttons]
"B0 1B 7F" = { keys = "play_pause" }
```

Pads 17 to 32 and knobs 9 to 16 are the second bank.

**Keys:** letters, digits, `f1` to `f24`, `ctrl`, `shift`, `alt`, `win`, `enter`, `tab`, `esc`, `space`, `backspace`, `delete`, `insert`, `home`, `end`, `pageup`, `pagedown`, `left`, `right`, `up`, `down`, `printscreen`, `volume_mute`, `volume_down`, `volume_up`, `play_pause`, `stop`, `next_track` and `prev_track`.

**Knob targets:**

| Target | Controls |
|---|---|
| `master` | System volume |
| `mic` | Default microphone |
| `active` | App in the foreground |
| `brightness:1`, `brightness:2` | Main monitor, second monitor |
| `Spotify.exe` | An app, by process name |

**General settings:**

| Setting | Meaning |
|---|---|
| `device_name` | Text to look for in the device name; run `stop` and `start` after changing it |
| `language` | `auto`, `en` or `pt`, for the level bar and the mapping window |
| `pad_banks` | First MIDI note of each pad bank |
| `knob_banks` | First MIDI CC of each knob bank |

If your pad uses another preset, run `uv run smcpad monitor` to see what each control sends. Pads that send other notes appear under `[buttons]`; set `pad_banks` to the first note of each bank.

## Commands

Run each one as `uv run smcpad <command>`.

| Command | What it does |
|---|---|
| `map` | Opens the mapping window |
| `monitor` | Prints what each control sends |
| `install` | Starts now and at every sign-in |
| `status` | Shows whether it is installed and running |
| `stop` / `start` | Turns it off, including at sign-in, or back on |
| `uninstall` | Removes the scheduled task and keeps your settings |
| `run` | Runs in the terminal, to see messages live |

## How it stays running

A scheduled task starts a supervisor at sign-in. The supervisor starts the program and restarts it, usually within seconds, if it crashes. The program also ends itself when it hangs, so the supervisor can replace it. If the supervisor itself dies, the task starts it again within a minute.

While idle it waits for Windows to report MIDI messages and device changes instead of polling for them. A few slow checks, seconds apart, remain as a safety net.

It is not a Windows service because services run in a separate session, where they cannot press keys or show anything on your screen. For the same reason it starts when you sign in, not at the sign-in screen.

## Troubleshooting

Start with `uv run smcpad status` and `smcpad.log`, in the project folder.

| Problem | What to do |
|---|---|
| Nothing happens over USB | Use a cable that carries data. Close music software, which may hold the MIDI port. |
| Nothing happens over Bluetooth | Check that the pad is on and paired. |
| A music program cannot open the pad | Run `uv run smcpad stop` first. |
| Shortcuts do nothing in one app | Windows blocks simulated keys sent to apps running as administrator. |
| The first turn only shows the level | This is intentional: the program learns the knob position so the volume does not jump. |
| Turning down does nothing | The pad stops sending at the end of its range. Turn up slightly, then down. |
| The bar says "no audio" | The app is closed or has not played anything yet. |
| Brightness does not change | The monitor must support DDC/CI, and it may be turned off in its menu. Most laptop screens do not support it. |
| The bar does not appear in a game | Exclusive full screen can cover it. Use borderless window mode. |

Shift and Note Repeat sent no messages of their own on the pad used for development, so they cannot be mapped.

## Privacy

The program makes no network connections. Its log records the actions it runs, including paths and commands from your settings, so review it before sharing.

## Development

```powershell
uv sync
uv run pytest
```

The tests do not need the pad.

| File | Role |
|---|---|
| `service.py` | MIDI connection, action handling and watchdog |
| `supervisor.py`, `task.py` | Restart on failure and start at sign-in |
| `mapper.py` | Mapping window |
| `overlay.py` | Level bar |
| `audio.py`, `display.py`, `keys.py` | Volume, brightness and keyboard |
| `config.py` | Settings file |
| `i18n.py` | Portuguese translation |

## License

[GPL-3.0](LICENSE)
