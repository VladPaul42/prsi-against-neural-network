"""Deleting a saved game from the host review page."""

import json

from fastapi.testclient import TestClient

from server.app import create_app
from server.room import Room

HOST = "secret-host"
NAME = "20260101T120000Z_7.json"
OTHER = "20260101T130000Z_8.json"


def _write_game(folder, name, names):
    record = {
        "version": 2,
        "seed": 7,
        "starting_player": 0,
        "opening_hand": 6,
        "actions": [],
        "result": {"winner": 0, "reason": None},
        "names": names,
        "seats": [{"kind": "human", "name": seat} for seat in names],
    }
    path = folder / name
    path.write_text(json.dumps(record) + "\n", encoding="utf-8")
    return path


def _write_cache(folder, name, version):
    analysis = folder / "analysis"
    analysis.mkdir(exist_ok=True)
    stem = name[:-5]
    result = analysis / f"{stem}__{version}.json"
    progress = analysis / f"{stem}__{version}.progress.json"
    result.write_text("{}\n", encoding="utf-8")
    progress.write_text("{}\n", encoding="utf-8")
    return result, progress


def test_delete_saved_game_needs_the_host_and_clears_the_cache(tmp_path):
    _write_game(tmp_path, NAME, ["Ada", "Bot"])
    _write_game(tmp_path, OTHER, ["Ada", "Cyril"])
    cache, progress = _write_cache(tmp_path, NAME, "gen_007-line-one")
    old_cache, old_progress = _write_cache(tmp_path, NAME, "gen_003-line-one")
    kept, kept_progress = _write_cache(tmp_path, OTHER, "gen_007-line-one")
    room = Room("TEST01", tmp_path, host_token=HOST)

    with TestClient(create_app(room)) as client:
        assert client.delete("/api/review/game", params={"file": NAME}).status_code == 403
        assert client.delete("/api/review/game", params={"host": "wrong", "file": NAME}).status_code == 403
        assert client.delete(
            "/api/review/game", params={"host": HOST, "file": "../x.json"}
        ).status_code == 404

        listing = client.get("/api/review/games", params={"host": HOST}).json()
        assert {game["file"] for game in listing["games"]} == {NAME, OTHER}

        deleted = client.delete("/api/review/game", params={"host": HOST, "file": NAME})
        assert deleted.status_code == 200
        assert deleted.json()["deleted"] == NAME

        listing = client.get("/api/review/games", params={"host": HOST}).json()
        assert [game["file"] for game in listing["games"]] == [OTHER]
        assert not (tmp_path / NAME).exists()
        assert not cache.exists()
        assert not progress.exists()
        assert not old_cache.exists()
        assert not old_progress.exists()
        assert kept.exists()
        assert kept_progress.exists()
        assert (tmp_path / OTHER).is_file()

        assert client.delete("/api/review/game", params={"host": HOST, "file": NAME}).status_code == 404
        assert client.get("/api/review/game", params={"host": HOST, "file": NAME}).status_code == 404


def test_delete_all_saved_games_needs_the_host_and_clears_every_cache(tmp_path):
    _write_game(tmp_path, NAME, ["Ada", "Bot"])
    _write_game(tmp_path, OTHER, ["Ada", "Cyril"])
    cache, progress = _write_cache(tmp_path, NAME, "gen_007-line-one")
    old_cache, old_progress = _write_cache(tmp_path, NAME, "gen_003-line-one")
    other_cache, other_progress = _write_cache(tmp_path, OTHER, "gen_007-line-one")
    room = Room("TEST01", tmp_path, host_token=HOST)

    with TestClient(create_app(room)) as client:
        assert client.delete("/api/review/games").status_code == 403
        assert client.delete("/api/review/games", params={"host": "wrong"}).status_code == 403

        listing = client.get("/api/review/games", params={"host": HOST}).json()
        assert {game["file"] for game in listing["games"]} == {NAME, OTHER}

        deleted = client.delete("/api/review/games", params={"host": HOST})
        assert deleted.status_code == 200
        assert set(deleted.json()["deleted"]) == {NAME, OTHER}

        listing = client.get("/api/review/games", params={"host": HOST}).json()
        assert listing["games"] == []
        assert not (tmp_path / NAME).exists()
        assert not (tmp_path / OTHER).exists()
        assert not cache.exists()
        assert not progress.exists()
        assert not old_cache.exists()
        assert not old_progress.exists()
        assert not other_cache.exists()
        assert not other_progress.exists()

        again = client.delete("/api/review/games", params={"host": HOST})
        assert again.status_code == 200
        assert again.json()["deleted"] == []
