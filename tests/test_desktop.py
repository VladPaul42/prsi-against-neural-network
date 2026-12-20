"""The desktop table: two bot modes, and settings checked before they apply."""

import asyncio
import importlib.util
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server.app import create_app
from server.players import HumanPlayer
from server.room import Room

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "prsi_desktop_settings", ROOT / "prsi-desktop" / "settings.py"
)
settings = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(settings)


def test_website_room_still_starts_with_a_friend(tmp_path):
    room = Room("TEST01", tmp_path)
    assert room.mode == 1
    assert room.modes == (1, 2, 3)


def test_desktop_room_hides_the_friend_mode(tmp_path):
    room = Room("LOCAL", tmp_path, modes=(2, 3), mode=2)
    assert room.mode == 2
    assert [item["id"] for item in room._host_fields_locked()["modes"]] == [2, 3]
    host = HumanPlayer("Ada", 0)
    host.is_host = True
    assert asyncio.run(room.set_mode(host, 1)) == "Unknown game mode."
    assert room.mode == 2


def test_starting_mode_must_be_one_the_room_offers(tmp_path):
    with pytest.raises(ValueError):
        Room("LOCAL", tmp_path, modes=(2, 3), mode=1)


def test_settings_reject_values_outside_the_table():
    settings.check_settings(dict(settings.DEFAULTS))
    with pytest.raises(settings.SettingsError):
        settings.check_settings({**settings.DEFAULTS, "think": 0})
    with pytest.raises(settings.SettingsError):
        settings.check_settings({**settings.DEFAULTS, "think": True})
    with pytest.raises(settings.SettingsError):
        settings.check_settings({**settings.DEFAULTS, "imagined_games_limit": 0})
    with pytest.raises(settings.SettingsError):
        settings.check_settings({**settings.DEFAULTS, "imagined_games_limit": 1_000_001})
    with pytest.raises(settings.SettingsError):
        settings.check_settings({**settings.DEFAULTS, "imagined_games_per_card_limit": 0})
    with pytest.raises(settings.SettingsError):
        settings.check_settings({**settings.DEFAULTS, "bar_samples": 0})
    checked = settings.check_settings({**settings.DEFAULTS, "name": "  Ada  "})
    assert checked["name"] == "Ada"
    assert "network" not in checked
    assert checked["imagined_games_limit"] == 100_000


def test_an_old_saved_network_is_ignored(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"network": "gen_001", "think": 3}), encoding="utf-8")
    loaded = settings.load_settings(path)
    assert "network" not in loaded
    assert loaded["think"] == 3


def test_a_broken_settings_file_uses_the_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{", encoding="utf-8")
    loaded = settings.load_settings(path)
    assert loaded == settings.check_settings(dict(settings.DEFAULTS))


def test_bad_settings_do_not_reach_the_bot(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "warm_bot", lambda spec: None)
    weights = tmp_path / "runs" / "league" / "gen_007"
    weights.mkdir(parents=True)
    (weights / "weights.npz").write_bytes(b"")
    spec = {
        "kind": "guided",
        "path": str(weights),
        "seconds": 5.0,
        "label": "gen_007",
        "imagined_games_per_card_limit": 10_000,
        "bar_samples": 1000,
    }
    checked = settings.check_settings(dict(settings.DEFAULTS))
    holder = {"spec": spec, "imagined_games_limit": checked["imagined_games_limit"], "settings": checked}

    class Bot:
        def __init__(self):
            self.spec = spec
            self.imagined_games_limit = checked["imagined_games_limit"]
            self.label = "gen_007"

    room = Room("LOCAL", tmp_path, modes=(2, 3), mode=2, bot_spec=spec)
    room.bots[1] = Bot()
    host = HumanPlayer("Player", 0)
    host.is_host = True
    room.humans.append(host)
    app = create_app(
        room,
        quiet=True,
        prepare=lambda app: settings.install(
            app, room, holder, tmp_path / "settings.json", tmp_path
        ),
    )
    client = TestClient(app)
    current = client.get("/api/settings")
    assert current.status_code == 200
    body = current.json()
    assert "networks" not in body
    assert "network" not in body

    rejected = client.put("/api/settings", json={**checked, "think": 0, "imagined_games_limit": 10})
    assert rejected.status_code == 400
    assert spec["seconds"] == 5.0
    assert room.bots[1].imagined_games_limit == 100_000
    assert not (tmp_path / "settings.json").exists()

    saved = client.put(
        "/api/settings",
        json={**checked, "think": 2, "imagined_games_limit": 40, "name": "Ada"},
    )
    assert saved.status_code == 200
    assert spec["seconds"] == 2
    assert spec["kind"] == "guided"
    assert spec["label"] == "gen_007"
    assert spec["imagined_games_per_card_limit"] == 10_000
    assert room.bots[1].imagined_games_limit == 40
    assert room.bot_note.startswith("The bot is ISMCTS guided by network gen_007")
    assert host.name == "Ada"
    assert json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))["think"] == 2
