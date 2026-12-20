#!/usr/bin/env python3
"""Baut GPS-Studio-MK1 als einzelne exe (PyInstaller). Wird von GitHub Actions und vom Offline-Kit benutzt.

Aufruf:  python build_exe.py
Ergebnis: dist/GPS-Studio-MK1.exe  (unter Windows)
"""
import os
import shutil
import subprocess
import sys

from gps_studio import APP_NAME, __version__

ROOT = os.path.dirname(os.path.abspath(__file__))


def version_file() -> str:
    v = tuple(int(x) for x in (__version__.split(".") + ["0", "0", "0"])[:3]) + (0,)
    text = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={v}, prodvers={v}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040704B0', [
      StringStruct('FileDescription', '{APP_NAME}'),
      StringStruct('FileVersion', '{__version__}'),
      StringStruct('InternalName', '{APP_NAME}'),
      StringStruct('OriginalFilename', '{APP_NAME}.exe'),
      StringStruct('ProductName', '{APP_NAME}'),
      StringStruct('ProductVersion', '{__version__}')])]),
    VarFileInfo([VarStruct('Translation', [1031, 1200])])
  ]
)
"""
    path = os.path.join(ROOT, "build", "version_info.txt")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


def main() -> int:
    for d in ("build", "dist"):
        shutil.rmtree(os.path.join(ROOT, d), ignore_errors=True)
    sep = os.pathsep
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
           "--name", APP_NAME,
           "--icon", os.path.join(ROOT, "assets", "icon.ico"),
           "--add-data", f"{os.path.join(ROOT, 'gps_studio', 'data')}{sep}gps_studio/data",
           "--hidden-import", "serial.tools.list_ports_windows",
           "--hidden-import", "serial.tools.list_ports_posix",
           "--exclude-module", "tkinter",
           "--exclude-module", "PySide6.QtWebEngineCore",
           "--exclude-module", "PySide6.QtQuick",
           "--exclude-module", "PySide6.QtQml",
           "--exclude-module", "PySide6.Qt3DCore",
           "--exclude-module", "PySide6.QtMultimedia",
           "--exclude-module", "PySide6.QtPdf",
           "--exclude-module", "PySide6.QtCharts",
           "--exclude-module", "PySide6.QtDataVisualization",
           "--exclude-module", "matplotlib", "--exclude-module", "scipy", "--exclude-module", "PIL"]
    if sys.platform == "win32":
        cmd += ["--version-file", version_file()]
    cmd.append(os.path.join(ROOT, "run.py"))
    print(" ".join(cmd))
    rc = subprocess.call(cmd, cwd=ROOT)
    if rc == 0:
        ext = ".exe" if sys.platform == "win32" else ""
        out = os.path.join(ROOT, "dist", APP_NAME + ext)
        print(f"\nFertig: {out}  (Version {__version__}, {os.path.getsize(out) / 1e6:.1f} MB)")
    return rc


if __name__ == "__main__":
    sys.exit(main())
