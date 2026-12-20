"""Offline-Kartendaten (Natural Earth) laden und für Qt aufbereiten (Web-Mercator)."""
from __future__ import annotations

import json
import math

import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QPainterPath

from .resources import resource_path

MAX_LAT = 85.0511287798


def merc_x(lon):
    return (np.asarray(lon, dtype=np.float64) + 180.0) / 360.0


def merc_y(lat):
    lat = np.clip(np.asarray(lat, dtype=np.float64), -MAX_LAT, MAX_LAT)
    s = np.sin(np.radians(lat))
    return 0.5 - np.log((1 + s) / (1 - s)) / (4 * math.pi)


def unmerc(x: float, y: float):
    lon = x * 360.0 - 180.0
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y))))
    return lat, lon


class MapLayer:
    """Eine Ebene: viele Features aus Ringen/Linien in Welt-Koordinaten (0..1)."""

    def __init__(self, data, key: str, closed: bool):
        xy = data[f"{key}_xy"].astype(np.float64) / 10000.0
        self.wx = merc_x(xy[:, 0])
        self.wy = merc_y(xy[:, 1])
        self.ring = data[f"{key}_ring"]
        self.feat = data[f"{key}_feat"]
        bb = data[f"{key}_bbox"].astype(np.float64)
        self.n = len(bb)
        # (x0, y0, x1, y1) in Weltkoordinaten (y nach unten)
        self.bb = np.stack([merc_x(bb[:, 0]), merc_y(bb[:, 3]), merc_x(bb[:, 2]), merc_y(bb[:, 1])], axis=1) \
            if self.n else np.zeros((0, 4))
        self.props = json.loads(data[f"{key}_props"].tobytes()) if self.n else []
        self.closed = closed
        self._cache: dict[int, QPainterPath] = {}

    def visible(self, x0, y0, x1, y1, min_size: float = 0.0) -> np.ndarray:
        """Indizes der Features im Sichtfenster, deren Größe >= min_size (Weltkoord.)."""
        b = self.bb
        m = (b[:, 2] >= x0) & (b[:, 0] <= x1) & (b[:, 3] >= y0) & (b[:, 1] <= y1)
        if min_size > 0:
            m &= ((b[:, 2] - b[:, 0]) >= min_size) | ((b[:, 3] - b[:, 1]) >= min_size)
        return np.nonzero(m)[0]

    def path(self, i: int) -> QPainterPath:
        p = self._cache.get(i)
        if p is not None:
            return p
        p = QPainterPath()
        p.setFillRule(Qt.FillRule.OddEvenFill)
        for r in range(self.feat[i], self.feat[i + 1]):
            a, b = self.ring[r], self.ring[r + 1]
            if b - a < 2:
                continue
            xs = self.wx[a:b].tolist()
            ys = self.wy[a:b].tolist()
            p.moveTo(xs[0], ys[0])
            for k in range(1, len(xs)):
                p.lineTo(xs[k], ys[k])
            if self.closed:
                p.closeSubpath()
        if len(self._cache) > 6000:
            self._cache.clear()
        self._cache[i] = p
        return p


class MapData:
    def __init__(self, path: str | None = None):
        path = path or resource_path("data/mapdata.npz")
        d = np.load(path)
        self.land = MapLayer(d, "land", True)
        self.lakes = MapLayer(d, "lakes", True)
        self.urban = MapLayer(d, "urban", True)
        self.border0 = MapLayer(d, "border0", False)
        self.border1 = MapLayer(d, "border1", False)
        self.rivers = MapLayer(d, "rivers", False)
        places = json.loads(d["places"].tobytes())
        self.places = [(n, float(merc_x(lo)), float(merc_y(la)), lo, la, pop, rank, cap)
                       for n, lo, la, pop, rank, cap in places]
        self.countries = [(n, float(merc_x(lo)), float(merc_y(la)), ml)
                          for n, lo, la, ml in json.loads(d["countries"].tobytes())]
        # Index für "nächster Ort" / "in Stadtfläche?"
        self._pl_lon = np.array([p[3] for p in self.places])
        self._pl_lat = np.array([p[4] for p in self.places])

    def nearest_place(self, lat: float, lon: float):
        """(Name, Entfernung in km) des nächstgelegenen Orts."""
        if not len(self._pl_lat):
            return None, 0.0
        dlat = np.radians(self._pl_lat - lat)
        dlon = np.radians(self._pl_lon - lon)
        a = np.sin(dlat / 2) ** 2 + np.cos(math.radians(lat)) * np.cos(np.radians(self._pl_lat)) * np.sin(dlon / 2) ** 2
        d = 2 * 6371.0 * np.arcsin(np.sqrt(a))
        i = int(np.argmin(d))
        return self.places[i][0], float(d[i])

    def urban_area_at(self, lat: float, lon: float) -> bool:
        """True, wenn die Position in einer Stadtfläche liegt."""
        x, y = float(merc_x(lon)), float(merc_y(lat))
        for i in self.urban.visible(x, y, x, y):
            p = self.urban.path(int(i))
            if p.contains(QPointF(x, y)):
                return True
        return False
