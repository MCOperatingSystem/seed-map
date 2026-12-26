# -*- mode: python -*-
# PyInstaller: Seed Map for Windows, one folder. Built by build.ps1.
import os
import sys
from PyInstaller.utils.hooks import collect_all, collect_submodules

root = os.path.abspath(os.path.join(SPECPATH, "..", ".."))
src = os.path.join(root, "src")
sys.path.insert(0, src)
hidden, datas, binaries = [], [(os.path.join(root, "VERSION"), ".")], []
binaries.append((os.path.join(root, "build", "libmcos-seedmap" + (".dll" if sys.platform == "win32" else ".so")), "."))

a = Analysis([os.path.join(root, "src/mcos-seed-map")], pathex=[src], hiddenimports=hidden,
             datas=datas, binaries=binaries, excludes=["tkinter"],
             runtime_hooks=[os.path.join(SPECPATH, "runtime.py")])
pyz = PYZ(a.pure)
utf8 = [("X utf8_mode=1", None, "OPTION")]  # files are UTF-8, like on Linux
icon = os.path.join(root, "data", "icon.png")
icon = icon if os.path.exists(icon) else "NONE"
gui = EXE(pyz, a.scripts, utf8, exclude_binaries=True, name="Seed Map", console=False, icon=icon)

coll = COLLECT(gui, a.binaries, a.datas, name="Seed Map")
