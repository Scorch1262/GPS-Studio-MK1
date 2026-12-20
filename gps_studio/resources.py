"""Pfade zu mitgelieferten Dateien (auch im PyInstaller-Einzeldatei-Build)."""
import os
import sys


def resource_path(rel: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(base, "gps_studio", rel)
    return os.path.join(base, rel)


def settings_dir() -> str:
    if sys.platform == "win32":
        root = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        root = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    d = os.path.join(root, "GPS-Studio-MK1")
    os.makedirs(d, exist_ok=True)
    return d
