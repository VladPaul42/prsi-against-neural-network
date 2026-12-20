# -*- mode: python ; coding: utf-8 -*-
"""Windowed Prší. Build from the repo: pyinstaller prsi-desktop/Prsi.spec"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

spec_dir = Path(SPECPATH)
root = spec_dir.parent
block_cipher = None

PLAY_FILES = ("weights.npz", "meta.json")


def league_datas():
    """Ship only the generation the table plays. The rest of the league stays local."""
    folder = root / "runs" / "league" / "gen_007"
    items = []
    dest = str(Path("runs") / "league" / "gen_007")
    for name in PLAY_FILES:
        path = folder / name
        if path.is_file():
            items.append((str(path), dest))
    return items


datas = [
    (str(root / "static"), "static"),
    (str(root / "design elements" / "table-texture.png"), "design elements"),
    *league_datas(),
    *collect_data_files("webview"),
]
binaries = collect_dynamic_libs("webview")

hidden = (
    collect_submodules("webview")
    + collect_submodules("uvicorn")
    + collect_submodules("server")
    + collect_submodules("prsi")
    + [
        "settings",
        "multiprocessing",
        "bot.agents",
        "bot.encode",
        "bot.fastgame",
        "bot.guided",
        "bot.ismcts",
        "bot.league",
        "bot.match",
        "bot.net",
        "bot.tracker",
        "bot.ppo",
        "numpy",
        "websockets",
        "httptools",
        "h11",
    ]
)

a = Analysis(
    [str(spec_dir / "main.py")],
    pathex=[str(root), str(spec_dir)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["torch", "pandas", "matplotlib", "jupyter", "pytest", "IPython", "notebook"],
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Prší",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(root / "static" / "favicon.ico"),
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Prší",
)
