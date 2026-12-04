"""Render the app icon (same drawing as the tray icon) to packaging/curzor.ico."""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtGui import QGuiApplication  # noqa: E402

from curzor.ui.icons import make_icon  # noqa: E402

app = QGuiApplication([])
out = ROOT / "packaging" / "curzor.ico"
pm = make_icon("active", 256).pixmap(256, 256)
if not pm.save(str(out), "ICO"):
    raise SystemExit("Qt could not write ICO")
print(out, out.stat().st_size, "bytes")
