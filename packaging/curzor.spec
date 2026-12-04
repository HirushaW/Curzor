# PyInstaller spec for Curzor: one-folder, windowed build (docs/INSTALLER.md §3-4).
# Build from the repo root:  pyinstaller --noconfirm packaging/curzor.spec
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).parent  # noqa: F821 (SPECPATH is provided by PyInstaller)

# pyinstaller-hooks-contrib 2026.10 has no hook for mediapipe, so collect its native
# library (libmediapipe.dll), data files and submodules explicitly.
mp_datas, mp_binaries, mp_hidden = collect_all("mediapipe")

a = Analysis(  # noqa: F821
    [str(ROOT / "packaging" / "curzor_main.py")],
    pathex=[str(ROOT)],
    binaries=mp_binaries,
    datas=mp_datas + [(str(ROOT / "models" / "hand_landmarker.task"), "models")],
    hiddenimports=mp_hidden,
    excludes=["tkinter", "PyQt5", "PyQt6", "PySide2", "IPython", "pytest", "jax", "tensorflow", "torch"],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Curzor",
    console=False,  # --windowed
    icon=str(ROOT / "packaging" / "curzor.ico") if sys.platform == "win32" else None,
    version=str(ROOT / "packaging" / "version_info.txt") if sys.platform == "win32" else None,
    upx=False,  # UPX-packed binaries trigger more antivirus false positives
)
coll = COLLECT(exe, a.binaries, a.datas, name="Curzor", upx=False)  # noqa: F821
