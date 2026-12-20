"""Settings for the desktop app, saved beside it and applied to the live bot."""

from __future__ import annotations

import json
from json import JSONDecodeError
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request

from server.room import clean_name

DEFAULTS = {
    "name": "Player",
    "think": 5.0,
    "imagined_games_limit": 100_000,
    "imagined_games_per_card_limit": 10_000,
    "bar_samples": 1000,
}

_LIMITS = {
    "think": ("Think time", 0.2, 120.0, False),
    "imagined_games_limit": ("Imagined games limit", 1, 1_000_000, True),
    "imagined_games_per_card_limit": ("Imagined games per card limit (Post game analysis)", 1, 100_000, True),
    "bar_samples": ("Win-chance samples", 1, 20_000, True),
}

NETWORK = "gen_007"


class SettingsError(ValueError):
    """A settings value the table should refuse."""


def check_settings(raw: object) -> dict:
    """Return a complete settings dict, or raise SettingsError."""
    if not isinstance(raw, dict):
        raise SettingsError("Settings must be a set of values.")
    checked = {
        "name": clean_name(raw.get("name", DEFAULTS["name"]), "Player"),
    }
    for key, (label, low, high, whole) in _LIMITS.items():
        checked[key] = _number(raw.get(key, DEFAULTS[key]), label, low, high, whole)
    return checked


def load_settings(path: Path) -> dict:
    """Read the saved file. A broken file falls back."""
    raw = _read(path)
    merged = dict(DEFAULTS)
    if isinstance(raw, dict):
        for key in DEFAULTS:
            if key in raw:
                merged[key] = raw[key]
    try:
        return check_settings(merged)
    except SettingsError:
        return check_settings(dict(DEFAULTS))


def save_settings(path: Path, checked: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(checked, indent=2) + "\n", encoding="utf-8")


def describe_bot(checked: dict, root: Path) -> tuple[dict, str]:
    """The bot spec for these settings, and the sentence shown on the table."""
    from server.bot import choose_bot

    seconds = float(checked["think"])
    folder = Path(root) / "runs" / "league" / NETWORK
    try:
        spec, note = choose_bot(folder, seconds)
    except SystemExit as exc:
        raise SettingsError(str(exc)) from exc
    spec["imagined_games_per_card_limit"] = int(checked["imagined_games_per_card_limit"])
    spec["bar_samples"] = int(checked["bar_samples"])
    return spec, note


def warm_bot(spec: dict):
    from server.bot import warm_up

    return warm_up(spec)


def apply_settings(room, holder: dict, checked: dict, root: Path) -> None:
    """Point the running bots at these settings. The next move uses them."""
    fresh, note = describe_bot(checked, root)
    current = holder.get("spec")
    if not isinstance(current, dict):
        current = {}
        holder["spec"] = current
    current.clear()
    current.update(fresh)
    if isinstance(room.bot_spec, dict) and room.bot_spec is not current:
        room.bot_spec.clear()
        room.bot_spec.update(fresh)
        current = room.bot_spec
        holder["spec"] = current
    else:
        room.bot_spec = current
    holder["imagined_games_limit"] = int(checked["imagined_games_limit"])
    holder["settings"] = checked
    room.bot_note = note
    for bot in room.bots.values():
        bot.spec = current
        bot.imagined_games_limit = holder["imagined_games_limit"]
        bot.label = current.get("label") or current["kind"]
    host = room.host()
    if host is not None:
        host.name = checked["name"]
    warm_bot(current)


def install(app: FastAPI, room, holder: dict, path: Path, root: Path) -> None:
    """GET and PUT /api/settings. Register this before the static files."""

    @app.get("/api/settings")
    async def get_settings():
        return holder["settings"]

    @app.put("/api/settings")
    async def put_settings(request: Request):
        try:
            body = await request.json()
        except JSONDecodeError:
            raise HTTPException(status_code=400, detail="Settings must be a set of values.") from None
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="Settings must be a set of values.")
        merged = dict(holder["settings"])
        merged.update(body)
        try:
            checked = check_settings(merged)
            apply_settings(room, holder, checked, root)
        except SettingsError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        save_settings(path, checked)
        await room.publish()
        return checked


def _read(path: Path):
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _number(value: object, label: str, low: float, high: float, whole: bool) -> float | int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        kind = "a whole number" if whole else "a number"
        raise SettingsError(f"{label} must be {kind}.")
    number = float(value)
    if number != number or number in (float("inf"), float("-inf")):
        kind = "a whole number" if whole else "a number"
        raise SettingsError(f"{label} must be {kind}.")
    if whole and not number.is_integer():
        raise SettingsError(f"{label} must be a whole number.")
    if number < low or number > high:
        raise SettingsError(f"{label} must be between {_plain(low)} and {_plain(high)}.")
    if whole:
        return int(number)
    return number


def _plain(number: float) -> str:
    if float(number).is_integer():
        return str(int(number))
    return str(number)
