#!/usr/bin/env python3
"""Erzeugt die Offline-Kartendaten (gps_studio/data/mapdata.npz) aus Natural Earth.

Quelle: https://github.com/nvkelso/natural-earth-vector (Public Domain)
Aufruf:  python tools/build_mapdata.py <pfad-zu-natural-earth-vector/geojson>
Die erzeugte Datei liegt bereits im Repository - dieses Skript wird nur zum
Neuerzeugen/Anpassen der Karte gebraucht.
"""
import json
import sys
from pathlib import Path

import numpy as np
from shapely.geometry import shape, Polygon, MultiPolygon, LineString, MultiLineString
from shapely.geometry.base import BaseGeometry

Q = 10000.0  # Quantisierung: 1e-4 Grad (~11 m)

def load(src: Path, name: str):
    with open(src / f"{name}.geojson", encoding="utf-8") as f:
        return json.load(f)["features"]

def polys(geom: BaseGeometry):
    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, MultiPolygon):
        return list(geom.geoms)
    if hasattr(geom, "geoms"):
        out = []
        for g in geom.geoms:
            out += polys(g)
        return out
    return []

def lines(geom: BaseGeometry):
    if isinstance(geom, LineString):
        return [geom]
    if isinstance(geom, MultiLineString):
        return list(geom.geoms)
    if hasattr(geom, "geoms"):
        out = []
        for g in geom.geoms:
            out += lines(g)
        return out
    return []

class Layer:
    def __init__(self):
        self.xy = []        # Liste von (n,2) int32
        self.ring_start = []  # je Ring Startindex in xy
        self.feat_ring = [0]  # je Feature Startindex in Ringliste
        self.bbox = []
        self.props = []
        self._n = 0
        self._r = 0

    def add_ring(self, coords):
        a = np.round(np.asarray(coords, dtype=np.float64) * Q).astype(np.int32)
        # doppelte Folgepunkte entfernen
        if len(a) > 1:
            keep = np.ones(len(a), bool)
            keep[1:] = np.any(a[1:] != a[:-1], axis=1)
            a = a[keep]
        self.ring_start.append(self._n)
        self.xy.append(a)
        self._n += len(a)
        self._r += 1

    def end_feature(self, bounds, props):
        self.feat_ring.append(self._r)
        self.bbox.append(bounds)
        self.props.append(props)

    def pack(self, key, out):
        xy = np.concatenate(self.xy) if self.xy else np.zeros((0, 2), np.int32)
        out[f"{key}_xy"] = xy
        out[f"{key}_ring"] = np.array(self.ring_start + [self._n], dtype=np.int32)
        out[f"{key}_feat"] = np.array(self.feat_ring, dtype=np.int32)
        out[f"{key}_bbox"] = np.array(self.bbox, dtype=np.float32).reshape(-1, 4)
        out[f"{key}_props"] = np.frombuffer(
            json.dumps(self.props, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
            dtype=np.uint8)

def build_polygon_layer(feats, tol, min_area, keep_props=lambda p: {}, hole_min=None, skip=None):
    L = Layer()
    for ft in feats:
        p = ft["properties"]
        if skip and skip(p):
            continue
        g = shape(ft["geometry"])
        if not g.is_valid:
            g = g.buffer(0)
        g = g.simplify(tol, preserve_topology=True)
        n = 0
        for pg in polys(g):
            if pg.area < min_area:
                continue
            L.add_ring(pg.exterior.coords)
            n += 1
            for r in pg.interiors:
                if Polygon(r).area >= (hole_min if hole_min is not None else min_area * 3):
                    L.add_ring(r.coords)
        if n:
            L.end_feature(g.bounds, keep_props(p))
    return L

def build_line_layer(feats, tol, min_len=0.0, keep_props=lambda p: {}, from_poly=False):
    L = Layer()
    for ft in feats:
        p = ft["properties"]
        g = shape(ft["geometry"])
        if from_poly:
            segs = []
            for pg in polys(g):
                segs.append(pg.exterior)
        else:
            segs = lines(g)
        n = 0
        for s in segs:
            s = s.simplify(tol, preserve_topology=False)
            if s.length < min_len or len(s.coords) < 2:
                continue
            L.add_ring(s.coords)
            n += 1
        if n:
            L.end_feature(g.bounds, keep_props(p))
    return L

def main():
    src = Path(sys.argv[1])
    out_path = Path(__file__).resolve().parent.parent / "gps_studio" / "data" / "mapdata.npz"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out = {}

    print("Land ...")
    build_polygon_layer(load(src, "ne_10m_land"), 0.004, 2e-5).pack("land", out)
    print("Seen ...")
    build_polygon_layer(load(src, "ne_10m_lakes"), 0.004, 4e-4).pack("lakes", out)
    print("Staedte-Flaechen ...")
    def urban_props(p):
        return {}
    build_polygon_layer(load(src, "ne_10m_urban_areas"), 0.0025, 3e-5, urban_props,
                        hole_min=2e-4).pack("urban", out)
    print("Laendergrenzen ...")
    build_line_layer(load(src, "ne_10m_admin_0_boundary_lines_land"), 0.004).pack("border0", out)
    print("Bundeslaender/Regionen ...")
    build_line_layer(load(src, "ne_10m_admin_1_states_provinces"), 0.006, 0.02,
                     from_poly=True).pack("border1", out)
    print("Fluesse ...")
    build_line_layer(load(src, "ne_10m_rivers_lake_centerlines"), 0.006, 0.15,
                     lambda p: {"r": int(p.get("scalerank") or 6)}).pack("rivers", out)

    print("Orte ...")
    places = []
    for ft in load(src, "ne_10m_populated_places"):
        p = ft["properties"]
        name = p.get("NAME_DE") or p.get("NAME") or ""
        if not name:
            continue
        lon, lat = ft["geometry"]["coordinates"][:2]
        pop = int(p.get("POP_MAX") or 0)
        rank = int(p.get("SCALERANK") if p.get("SCALERANK") is not None else 10)
        cap = 1 if (p.get("FEATURECLA") or "").startswith("Admin-0 capital") else 0
        places.append([name, round(lon, 4), round(lat, 4), pop, rank, cap])
    places.sort(key=lambda r: (-r[5], -r[3]))
    out["places"] = np.frombuffer(
        json.dumps(places, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), dtype=np.uint8)

    print("Laendernamen ...")
    countries = []
    for ft in load(src, "ne_10m_admin_0_countries"):
        p = ft["properties"]
        name = p.get("NAME_DE") or p.get("NAME") or ""
        lx, ly = p.get("LABEL_X"), p.get("LABEL_Y")
        if not name or lx is None:
            continue
        countries.append([name, round(lx, 3), round(ly, 3), int(p.get("MIN_LABEL") or 4)])
    out["countries"] = np.frombuffer(
        json.dumps(countries, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), dtype=np.uint8)

    np.savez_compressed(out_path, **out)
    print(f"geschrieben: {out_path}  ({out_path.stat().st_size/1e6:.1f} MB)")

if __name__ == "__main__":
    main()
