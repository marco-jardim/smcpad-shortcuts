import shutil
import tomllib

import pytest

from smcpad import config, keys, mapper, service, supervisor


@pytest.fixture
def settings(tmp_path, monkeypatch):
    path = tmp_path / "smcpad.cfg"
    shutil.copyfile(config.EXAMPLE, path)
    monkeypatch.setattr(config, "PATH", path)
    return path


@pytest.fixture
def worker(settings, monkeypatch):
    worker = service.Worker(service.Mapper())
    worker.load_config()
    worker.calls = []
    monkeypatch.setattr(service, "run_action", worker.calls.append)
    monkeypatch.setattr(service, "is_muted", lambda target: False)
    monkeypatch.setattr(service, "controls", lambda target: [
        (lambda: 0.5, lambda level: worker.calls.append((target, round(level, 3))))])
    return worker


def send(worker, *messages, port=""):
    worker.handle([(port, bytes.fromhex(message)) for message in messages])


def test_example_is_valid(settings):
    assert config.load()["knobs"]["1"] == "master"


def test_first_run_creates_settings(settings):
    settings.unlink()
    config.load()
    assert settings.read_bytes() == config.EXAMPLE.read_bytes()


def test_pads_and_buttons_act_once_per_press(worker):
    send(worker, "990928", "890940", "993428", "893440", "B01B7F", "B01B00")
    assert worker.calls == [{"keys": "win+d"}, {"keys": "ctrl+c"}, {"keys": "play_pause"}]


def test_auxiliary_port_does_not_trigger_pads(worker):
    send(worker, "990928", port="AUX")
    assert worker.calls == []


def test_first_turn_only_records_the_position(worker):
    send(worker, "B01E10")
    send(worker, "B01E20")
    assert worker.calls == [("master", 0.572)]


def test_paused_while_mapping(worker):
    worker.mapper.paused = True
    send(worker, "990928", "B01E10")
    send(worker, "B01E20")
    assert worker.calls == []


def test_invalid_edit_keeps_previous_settings(worker, settings):
    settings.write_text('[pads]\n1 = { keys = "ctrl+nope" }', encoding="utf-8")
    worker.load_config()
    assert worker.config["pads"]["6"] == {"keys": "win+d"}


@pytest.mark.parametrize("start", [0.0, 0.14, 1.0])
def test_takeover_reaches_both_ends_without_jumping(start):
    level = start
    for path in (range(60, 128), range(127, -1, -1)):
        for prev, new in zip(path, path[1:]):
            level = service.takeover(level, prev, new)
        assert level == pytest.approx(1.0 if path[-1] == 127 else 0.0)
    assert abs(service.takeover(start, 60, 61) - start) < 0.02


def test_assign_keeps_comments_and_removes(settings):
    config.assign("pads", "40", {"run": ["a b.exe", "/x"]})
    config.assign("knobs", "4", "Spotify.exe")
    config.assign("buttons", "B0 50 7F", {"open": "C:\\Tools\\app.exe"})
    config.assign("pads", "16", None)
    text = settings.read_text(encoding="utf-8")
    data = tomllib.loads(text)
    assert "# screenshot of an area" in text
    assert data["pads"]["40"] == {"run": ["a b.exe", "/x"]}
    assert data["knobs"]["4"] == "Spotify.exe"
    assert data["buttons"]["B0 50 7F"] == {"open": "C:\\Tools\\app.exe"}
    assert "16" not in data["pads"]


@pytest.mark.parametrize("action", [
    {"keys": "ctrl+nope"}, {"keys": ""}, {"open": ""}, {"run": []}, {"format": "c:"}, {}])
def test_assign_rejects_bad_actions(settings, action):
    before = settings.read_bytes()
    with pytest.raises(ValueError):
        config.assign("pads", "1", action)
    assert settings.read_bytes() == before


def test_shortcuts_offered_by_the_window_are_valid():
    for combo in mapper.SHORTCUTS.values():
        keys.parse(combo)


def test_split_command():
    assert mapper.split_command('"C:\\My App\\a.exe" /x "b c"') == [
        "C:\\My App\\a.exe", "/x", "b c"]
    assert mapper.split_command(" ") == []


def test_restart_delay():
    assert [supervisor.next_delay(delay, 0) for delay in (0.5, 1, 16, 30)] == [1, 2, 30, 30]
    assert supervisor.next_delay(30, 61) == 1
