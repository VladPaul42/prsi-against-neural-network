"""Prší in its own window.

Run from the repo root: python prsi-desktop/main.py
Needs pywebview (pip install pywebview). The window uses WebView2.
"""

from __future__ import annotations

import logging
import secrets
import socket
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if not getattr(sys, "frozen", False) and str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import settings  # noqa: E402
import uvicorn  # noqa: E402

from server.app import create_app  # noqa: E402
from server.bot import BotPlayer, shutdown  # noqa: E402
from server.room import Room  # noqa: E402

log = logging.getLogger("prsi.desktop")
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
DESKTOP_MODES = (2, 3)


def bundle_root() -> Path:
    """Files shipped with the app: the page, the cards, the networks."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS"))
    return ROOT


def user_dir() -> Path:
    """Where this install keeps settings, saved games, and the log."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def games_dir() -> Path:
    if getattr(sys, "frozen", False):
        return user_dir() / "games"
    return ROOT / "games"


def main() -> None:
    try:
        run()
    except Exception as exc:
        _report(exc)
        raise SystemExit(1) from exc


def run() -> None:
    folder = user_dir()
    folder.mkdir(parents=True, exist_ok=True)
    _attach_stdio(folder)
    root = bundle_root()
    checked = settings.load_settings(folder / "settings.json")
    spec, note = settings.describe_bot(checked, root)
    holder = {
        "spec": spec,
        "imagined_games_limit": checked["imagined_games_limit"],
        "settings": checked,
    }

    def bot_factory(seat, on_panel):
        bot = BotPlayer(seat, holder["spec"], on_panel)
        bot.imagined_games_limit = holder["imagined_games_limit"]
        return bot

    settings.warm_bot(spec)
    saved = games_dir()
    saved.mkdir(parents=True, exist_ok=True)
    code = "".join(secrets.choice(ALPHABET) for _ in range(6))
    room = Room(
        code,
        saved,
        bot_factory=bot_factory,
        bot_note=note,
        bot_spec=spec,
        modes=DESKTOP_MODES,
        mode=2,
    )
    port = _free_port()

    def prepare(app):
        settings.install(app, room, holder, folder / "settings.json", root)

    app = create_app(room, host="127.0.0.1", port=port, quiet=True, prepare=prepare)
    thread = threading.Thread(
        target=_serve,
        args=(app, port),
        daemon=True,
        name="prsi-table",
    )
    thread.start()
    _wait_until_listening(port, thread)
    url = _table_url(port, room.host_token, room.code, checked["name"])
    try:
        import webview
    except ImportError as exc:
        raise RuntimeError("Install pywebview, then start Prší again.") from exc
    webview.create_window(
        "Prší",
        url,
        width=1280,
        height=800,
        min_size=(1024, 640),
        background_color="#140e0b",
    )
    icon = bundle_root() / "static" / "favicon.ico"
    try:
        webview.start(icon=str(icon) if icon.is_file() else None)
    finally:
        shutdown()


def _table_url(port: int, host_token: str, code: str, name: str) -> str:
    from urllib.parse import quote

    return (
        f"http://127.0.0.1:{port}/?host={quote(host_token)}"
        f"&desktop=1&code={quote(code)}&name={quote(name)}"
    )


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _wait_until_listening(port: int, thread: threading.Thread, timeout: float = 20) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not thread.is_alive():
            break
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.05)
    raise RuntimeError("The table did not start.")


def _serve(app, port: int) -> None:
    try:
        uvicorn.run(
            app,
            host="127.0.0.1",
            port=port,
            log_level="warning",
            access_log=False,
        )
    except Exception:
        logging.exception("The table stopped")


def _attach_stdio(folder: Path) -> None:
    """A windowed app has nowhere to print. Keep a log, and give the server a stream."""
    if sys.stderr is not None and sys.stdout is not None and not getattr(sys, "frozen", False):
        return
    handle = open(folder / "prsi.log", "a", encoding="utf-8", buffering=1)
    if sys.stdout is None:
        sys.stdout = handle
    if sys.stderr is None:
        sys.stderr = handle
    logging.basicConfig(
        stream=sys.stderr,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def _report(exc: BaseException) -> None:
    text = str(exc) or exc.__class__.__name__
    try:
        path = user_dir() / "prsi.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(text + "\n")
    except OSError:
        pass
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, "Prší", 0x10)


if __name__ == "__main__":
    import multiprocessing as mp

    mp.freeze_support()
    main()
