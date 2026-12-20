"""Einfache JSON-Einstellungen im Benutzerordner (keine Dateien neben der exe nötig)."""
from __future__ import annotations

import json
import os

from .resources import settings_dir

DEFAULTS = {
    "port": "", "baud": 9600, "geometry": "", "last_dir": "", "tab": 0,
    "map": {"urban": True, "borders": True, "regions": True, "rivers": True, "labels": True,
            "track": True, "accuracy": True, "follow": True, "grid": False, "north_up": True},
    "units": "metric", "coord_format": "dm", "track_max": 100000,
    "sat_min_cn0": 0,
}


class Settings(dict):
    def __init__(self):
        super().__init__()
        self.path = os.path.join(settings_dir(), "einstellungen.json")
        self.update(json.loads(json.dumps(DEFAULTS)))
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            for k, v in data.items():
                if isinstance(v, dict) and isinstance(self.get(k), dict):
                    self[k].update(v)
                else:
                    self[k] = v
        except (OSError, ValueError):
            pass

    def save(self):
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self, f, indent=2, ensure_ascii=False)
        except OSError:
            pass
