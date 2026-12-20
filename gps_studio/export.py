"""Track-Export: GPX, KML, CSV und GeoJSON."""
from __future__ import annotations

import csv
import datetime as dt
import json
from xml.sax.saxutils import escape


def _iso(t: float) -> str:
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def to_gpx(track, name="GPS-Studio-MK1 Track") -> str:
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<gpx version="1.1" creator="GPS-Studio-MK1" xmlns="http://www.topografix.com/GPX/1/1">',
           f"<trk><name>{escape(name)}</name><trkseg>"]
    for p in track:
        ele = f"<ele>{p['alt']:.1f}</ele>" if p.get("alt") is not None else ""
        out.append(f'<trkpt lat="{p["lat"]:.7f}" lon="{p["lon"]:.7f}">{ele}<time>{_iso(p["t"])}</time></trkpt>')
    out.append("</trkseg></trk></gpx>")
    return "\n".join(out)


def to_kml(track, name="GPS-Studio-MK1 Track") -> str:
    coords = " ".join(f'{p["lon"]:.7f},{p["lat"]:.7f},{(p.get("alt") or 0):.1f}' for p in track)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
            f"<Placemark><name>{escape(name)}</name><Style><LineStyle><color>ffbab835</color><width>3</width>"
            f"</LineStyle></Style><LineString><tessellate>1</tessellate><altitudeMode>clampToGround</altitudeMode>"
            f"<coordinates>{coords}</coordinates></LineString></Placemark></Document></kml>")


def to_geojson(track) -> str:
    return json.dumps({"type": "FeatureCollection", "features": [{
        "type": "Feature", "properties": {"name": "GPS-Studio-MK1 Track"},
        "geometry": {"type": "LineString", "coordinates": [[p["lon"], p["lat"]] for p in track]}}]})


def write_csv(track, path: str):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Zeit_UTC", "Breite", "Laenge", "Hoehe_m", "Geschwindigkeit_kmh", "Kurs", "HDOP", "Satelliten"])
        for p in track:
            w.writerow([_iso(p["t"]), f'{p["lat"]:.7f}', f'{p["lon"]:.7f}',
                        "" if p.get("alt") is None else f'{p["alt"]:.1f}',
                        "" if p.get("speed") is None else f'{p["speed"]:.2f}',
                        "" if p.get("course") is None else f'{p["course"]:.1f}',
                        "" if p.get("hdop") is None else f'{p["hdop"]:.2f}',
                        "" if p.get("sats") is None else p["sats"]])


def save_track(track, path: str):
    ext = path.lower().rsplit(".", 1)[-1]
    if ext == "csv":
        write_csv(track, path)
        return
    text = {"gpx": to_gpx, "kml": to_kml, "geojson": to_geojson, "json": to_geojson}.get(ext, to_gpx)(track)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
