# Opens the installed Seed Map, switches to 3D and checks it is still running.
# Run under Xvfb (see build.yml). Exits 1 if the 3D view could not draw.
import os
import runpy
import sys

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

os.environ.setdefault("XDG_CONFIG_HOME", "/tmp/seed-map-smoke")
script = sys.argv[1] if len(sys.argv) > 1 else "/usr/bin/mcos-seed-map"
sys.path.insert(0, os.path.dirname(os.path.abspath(script)))
app_globals = runpy.run_path(script, run_name="smoke")
app = QApplication(sys.argv[:1])
win = app_globals["Window"]()
win.show()
result = {}


def check():
    v = win.view3d
    result["ok"] = v is not None and v.mesh is not None and not v.failed
    app.quit()


QTimer.singleShot(300, lambda: win.tabs.setCurrentIndex(2))
QTimer.singleShot(5000, check)
app.exec()
print("3D ok" if result.get("ok") else "3D failed")
sys.exit(0 if result.get("ok") else 1)
