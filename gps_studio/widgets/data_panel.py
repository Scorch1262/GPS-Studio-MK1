"""Datenkarten der Übersicht: Position, Bewegung, Qualität, Zeit/Sitzung."""
from __future__ import annotations


from PySide6.QtWidgets import QComboBox, QVBoxLayout, QWidget

from .. import theme
from ..nmea import format_dm, format_dms, maidenhead, utm
from .common import Card, ValueGrid, fmt

COORD_FORMATS = [("Grad Dezimalminuten (u-center)", "dm"), ("Grad Minuten Sekunden", "dms"),
                 ("Dezimalgrad", "dd"), ("UTM", "utm"), ("Maidenhead-Locator", "mh")]


class DataPanel(QWidget):
    def __init__(self, controller, mapdata, settings, parent=None):
        super().__init__(parent)
        self.ctl, self.mapdata, self.settings = controller, mapdata, settings
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        self.pos = Card("Position")
        self.fmt = QComboBox()
        for t, v in COORD_FORMATS:
            self.fmt.addItem(t, v)
        i = max(0, [v for _, v in COORD_FORMATS].index(settings.get("coord_format", "dm")))
        self.fmt.setCurrentIndex(i)
        self.fmt.currentIndexChanged.connect(self._fmt_changed)
        self.fmt.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.fmt.setMinimumContentsLength(12)
        self.pos.add(self.fmt)
        self.pos_grid = ValueGrid([("lat", "Breite"), ("lon", "Länge"), ("alt", "Höhe (MSL)"),
                                   ("geoid", "Geoidhöhe")])
        self.pos.add(self.pos_grid)
        lay.addWidget(self.pos)

        c = Card("Bewegung")
        self.mov = ValueGrid([("speed", "Geschwindigkeit"), ("course", "Kurs"), ("dist", "Strecke"),
                              ("vmax", "Höchstgeschw.")])
        c.add(self.mov)
        lay.addWidget(c)

        c = Card("Signalqualität")
        self.q = ValueGrid([("fix", "Fix"), ("sats", "Sat. genutzt / sichtbar"), ("hdop", "HDOP"),
                            ("vdop", "VDOP"), ("pdop", "PDOP"), ("acc", "Genauigkeit (σ)")], big_first=True)
        c.add(self.q)
        lay.addWidget(c)

        c = Card("Zeit & Sitzung")
        self.t = ValueGrid([("utc", "UTC"), ("date", "Datum"), ("ttff", "Zeit bis Fix (TTFF)"),
                            ("rx", "Empfangen")])
        c.add(self.t)
        lay.addWidget(c)
        lay.addStretch(1)

    def _fmt_changed(self):
        self.settings["coord_format"] = self.fmt.currentData()
        self.refresh()

    def _coord(self, st):
        if st.lat is None or st.lon is None:
            return "–", "–"
        f = self.fmt.currentData()
        if f == "dm":
            return format_dm(st.lat, True), format_dm(st.lon, False)
        if f == "dms":
            return format_dms(st.lat, True), format_dms(st.lon, False)
        if f == "dd":
            return f"{st.lat:.7f}°", f"{st.lon:.7f}°"
        if f == "utm":
            return utm(st.lat, st.lon), ""
        return maidenhead(st.lat, st.lon), ""

    def refresh(self):
        st = self.ctl.state
        lat, lon = self._coord(st)
        self.pos_grid.set("lat", lat)
        self.pos_grid.set("lon", lon if lon else "")
        self.pos_grid.set("alt", fmt(st.alt, 1, "m"))
        self.pos_grid.set("geoid", fmt(st.geoid_sep, 1, "m"))
        self.mov.set("speed", fmt(st.speed_kmh, 1, "km/h"))
        self.mov.set("course", fmt(st.course, 1, "°"))
        d = self.ctl.distance_m
        self.mov.set("dist", f"{d / 1000:.2f} km" if d >= 1000 else f"{d:.0f} m")
        self.mov.set("vmax", fmt(self.ctl.max_speed, 1, "km/h"))
        col = theme.GRUEN if st.has_fix and st.nav_mode == "3" else theme.AMBER if st.has_fix else theme.ROT
        self.q.set("fix", st.fix_text, col)
        self.q.set("sats", f"{st.sats_used if st.sats_used is not None else '–'} / {len(self._visible(st))}")
        self.q.set("hdop", fmt(st.hdop, 2), self._dop_color(st.hdop))
        self.q.set("vdop", fmt(st.vdop, 2), self._dop_color(st.vdop))
        self.q.set("pdop", fmt(st.pdop, 2), self._dop_color(st.pdop))
        if st.lat_err is not None and st.lon_err is not None:
            self.q.set("acc", f"{st.lat_err:.1f} / {st.lon_err:.1f} m")
        else:
            self.q.set("acc", "–")
        self.t.set("utc", st.utc_time.strftime("%H:%M:%S") if st.utc_time else "–")
        self.t.set("date", st.utc_date.strftime("%d.%m.%Y") if st.utc_date else "–")
        self.t.set("ttff", f"{self.ctl.ttff:.1f} s" if self.ctl.ttff is not None else "–")
        rx = self.ctl.rx_bytes
        self.t.set("rx", f"{rx / 1024:.1f} KB" if rx >= 1024 else f"{rx} B")

    @staticmethod
    def _visible(st):
        return {(s.system, s.prn) for s in st.sats.values()}

    @staticmethod
    def _dop_color(v):
        if v is None:
            return None
        return theme.GRUEN if v <= 1.5 else theme.TEAL if v <= 3 else theme.AMBER if v <= 6 else theme.ROT
