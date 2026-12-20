"""Offline-Kartenansicht (Web-Mercator) mit Städte-Flächen, Track und Position."""
from __future__ import annotations

import json
import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QAction, QColor, QFont, QFontMetricsF, QPainter, QPainterPath,
                           QPen, QPolygonF)
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QMenu, QToolButton, QWidget

from .. import theme
from ..mapdata import MapData, merc_x, merc_y, unmerc

MIN_Z, MAX_Z = 1.0, 17.5
C_OCEAN = QColor("#0A1118")
C_LAND = QColor("#1A2029")
C_LAND_LINE = QColor("#2C3644")
C_LAKE = QColor("#0A1118")
C_URBAN = QColor(255, 184, 77, 92)
C_URBAN_LINE = QColor(255, 184, 77, 150)
C_RIVER = QColor("#1D4E5C")
C_BORDER0 = QColor("#586377")
C_BORDER1 = QColor("#323C4A")
C_GRID = QColor(255, 255, 255, 22)

LAYER_LABELS = [("urban", "Städte (Flächen)"), ("borders", "Ländergrenzen"),
                ("regions", "Bundesländer / Regionen"), ("rivers", "Flüsse"),
                ("labels", "Beschriftung"), ("track", "Track"),
                ("accuracy", "Genauigkeitskreis"), ("grid", "Koordinatennetz")]


def _nice_step(span_deg: float) -> float:
    for s in (90, 45, 30, 20, 10, 5, 2, 1, 0.5, 0.2, 0.1, 0.05, 0.02, 0.01, 0.005, 0.002, 0.001,
              0.0005, 0.0002, 0.0001):
        if s <= span_deg:
            return s
    return 0.0001


class MapView(QWidget):
    cursorMoved = Signal(float, float)

    def __init__(self, controller, mapdata: MapData, settings, parent=None):
        super().__init__(parent)
        self.ctl = controller
        self.data = mapdata
        self.settings = settings
        self.opt = settings["map"]
        self.setMinimumSize(320, 240)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.cx, self.cy = float(merc_x(10.0)), float(merc_y(51.0))
        self.z = 4.0
        self._drag = None
        self._follow = bool(self.opt.get("follow", True))
        self._track_path = QPainterPath()
        self._track_n = 0
        self._track_first = None
        self._overlay: list = []
        self._cursor_ll = None
        self._have_view = False
        pl = mapdata.places
        self._pl_x = np.array([p[1] for p in pl])
        self._pl_y = np.array([p[2] for p in pl])
        self._pl_rank = np.array([p[6] for p in pl])
        self._build_controls()

    # ---- Bedienelemente ------------------------------------------------
    def _btn(self, text, tip, slot, checkable=False):
        b = QToolButton(self)
        b.setText(text)
        b.setToolTip(tip)
        b.setCheckable(checkable)
        b.setFixedSize(34, 34)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(slot)
        return b

    def _build_controls(self):
        self.b_in = self._btn("+", "Vergrößern", lambda: self.zoom_by(1.0))
        self.b_out = self._btn("−", "Verkleinern", lambda: self.zoom_by(-1.0))
        self.b_follow = self._btn("◎", "Position folgen (automatisch zentrieren)", self._toggle_follow, True)
        self.b_follow.setChecked(self._follow)
        self.b_fit = self._btn("⤢", "Gesamten Track einpassen", self.fit_track)
        self.b_layers = self._btn("☰", "Kartenebenen", self._layer_menu)
        self.b_geo = self._btn("⊕", "Eigene GeoJSON-Ebene laden (z. B. Grenzen, Wege)", self.load_geojson)
        self.b_clear = self._btn("✕", "Track löschen", self.ctl.clear_track)
        self.buttons = [self.b_in, self.b_out, self.b_follow, self.b_fit, self.b_layers, self.b_geo, self.b_clear]
        self.info = QLabel(self)
        self.info.setStyleSheet(
            f"background: rgba(24,28,34,215); border: 1px solid {theme.LINIE}; border-radius: 8px;"
            f" padding: 6px 10px; color: {theme.TEXT}; font-size: 9pt;")
        self.info.setTextFormat(Qt.TextFormat.RichText)
        self.info.hide()
        self.cursor_label = QLabel(self)
        self.cursor_label.setStyleSheet(
            f"background: rgba(24,28,34,200); border-radius: 6px; padding: 3px 8px;"
            f" color: {theme.TEXT_GEDAEMPFT}; font-size: 8pt;")
        self._layout_controls()

    def _layout_controls(self):
        x = self.width() - 34 - 10
        y = 10
        for b in self.buttons:
            b.move(x, y)
            y += 38
        self.info.move(10, 10)
        self.cursor_label.adjustSize()
        self.cursor_label.move(self.width() - self.cursor_label.width() - 10, self.height() - 28)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._layout_controls()
        if not self._have_view:
            self.set_view_deg(51.0, 10.0, 5.0)

    def _layer_menu(self):
        m = QMenu(self)
        for key, label in LAYER_LABELS:
            a = QAction(label, m, checkable=True)
            a.setChecked(bool(self.opt.get(key, True)))
            a.toggled.connect(lambda v, k=key: self._set_opt(k, v))
            m.addAction(a)
        if self._overlay:
            m.addSeparator()
            a = QAction("Eigene Ebenen entfernen", m)
            a.triggered.connect(self._clear_overlay)
            m.addAction(a)
        m.exec(self.b_layers.mapToGlobal(self.b_layers.rect().bottomLeft()))

    def _set_opt(self, k, v):
        self.opt[k] = v
        self.update()

    def _toggle_follow(self, on):
        self._follow = on
        self.opt["follow"] = on
        if on:
            self.center_on_position()

    # ---- Geometrie -------------------------------------------------------
    @property
    def scale(self) -> float:
        return 256.0 * (2.0 ** self.z)

    def set_view_deg(self, lat, lon, z):
        self.cx, self.cy = float(merc_x(lon)), float(merc_y(lat))
        self.z = max(MIN_Z, min(MAX_Z, z))
        self._have_view = True
        self.update()

    def to_screen(self, wx, wy):
        s = self.scale
        return (wx - self.cx) * s + self.width() / 2.0, (wy - self.cy) * s + self.height() / 2.0

    def to_world(self, px, py):
        s = self.scale
        return (px - self.width() / 2.0) / s + self.cx, (py - self.height() / 2.0) / s + self.cy

    def zoom_by(self, dz, anchor=None):
        nz = max(MIN_Z, min(MAX_Z, self.z + dz))
        if anchor is None:
            anchor = QPointF(self.width() / 2.0, self.height() / 2.0)
        wx, wy = self.to_world(anchor.x(), anchor.y())
        self.z = nz
        s = self.scale
        self.cx = wx - (anchor.x() - self.width() / 2.0) / s
        self.cy = wy - (anchor.y() - self.height() / 2.0) / s
        self._clamp()
        self.update()

    def _clamp(self):
        self.cx = min(1.0, max(0.0, self.cx))
        self.cy = min(1.0, max(0.0, self.cy))

    def center_on_position(self):
        st = self.ctl.state
        if st.has_fix:
            self.cx, self.cy = float(merc_x(st.lon)), float(merc_y(st.lat))
            if not self._have_view or self.z < 6:
                self.z = 13.0
            self._have_view = True
            self.update()

    def fit_track(self):
        tr = self.ctl.track
        if len(tr) < 2:
            self.center_on_position()
            return
        lats = [p["lat"] for p in tr]
        lons = [p["lon"] for p in tr]
        x0, x1 = float(merc_x(min(lons))), float(merc_x(max(lons)))
        y0, y1 = float(merc_y(max(lats))), float(merc_y(min(lats)))
        self.cx, self.cy = (x0 + x1) / 2, (y0 + y1) / 2
        w = max(x1 - x0, 1e-7)
        h = max(y1 - y0, 1e-7)
        zz = min(math.log2(self.width() * 0.8 / (256 * w)), math.log2(self.height() * 0.8 / (256 * h)))
        self.z = max(MIN_Z, min(16.0, zz))
        self._follow = False
        self.b_follow.setChecked(False)
        self.update()

    # ---- Maus -------------------------------------------------------------
    def wheelEvent(self, e):
        d = e.angleDelta().y() / 120.0
        self.zoom_by(d * 0.5, e.position())
        self._set_manual()

    def _set_manual(self):
        pass

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag = (e.position(), self.cx, self.cy)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        wx, wy = self.to_world(e.position().x(), e.position().y())
        lat, lon = unmerc(wx, wy)
        self._cursor_ll = (lat, lon)
        self.cursor_label.setText(f"{lat:.5f}°, {lon:.5f}°  ·  Zoom {self.z:.1f}")
        self.cursor_label.adjustSize()
        self.cursor_label.move(self.width() - self.cursor_label.width() - 10, self.height() - 28)
        self.cursorMoved.emit(lat, lon)
        if self._drag is not None:
            p0, cx0, cy0 = self._drag
            s = self.scale
            self.cx = cx0 - (e.position().x() - p0.x()) / s
            self.cy = cy0 - (e.position().y() - p0.y()) / s
            self._clamp()
            if self._follow and (e.position() - p0).manhattanLength() > 6:
                self._follow = False
                self.b_follow.setChecked(False)
            self.update()

    def mouseReleaseEvent(self, e):
        self._drag = None
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def mouseDoubleClickEvent(self, e):
        self.zoom_by(1.0, e.position())

    def contextMenuEvent(self, e):
        m = QMenu(self)
        wx, wy = self.to_world(e.pos().x(), e.pos().y())
        lat, lon = unmerc(wx, wy)
        a = m.addAction(f"Koordinaten kopieren ({lat:.6f}, {lon:.6f})")
        a.triggered.connect(lambda: QApplication.clipboard().setText(f"{lat:.6f}, {lon:.6f}"))
        m.addAction("Hierhin zentrieren").triggered.connect(
            lambda: (setattr(self, "cx", wx), setattr(self, "cy", wy), self.update()))
        m.exec(e.globalPos())

    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.zoom_by(0.5)
        elif k == Qt.Key.Key_Minus:
            self.zoom_by(-0.5)
        elif k == Qt.Key.Key_Space:
            self.b_follow.setChecked(True)
            self._toggle_follow(True)
        else:
            super().keyPressEvent(e)

    # ---- Eigene GeoJSON-Ebene ---------------------------------------------
    def load_geojson(self):
        path, _ = QFileDialog.getOpenFileName(self, "GeoJSON-Ebene laden", self.settings.get("last_dir", ""),
                                              "GeoJSON (*.geojson *.json)")
        if path:
            self.add_geojson(path)

    def add_geojson(self, path: str):
        with open(path, encoding="utf-8") as f:
            gj = json.load(f)
        feats = gj["features"] if gj.get("type") == "FeatureCollection" else [gj]
        lines, polys, pts = QPainterPath(), QPainterPath(), []

        def ring(coords, target, close):
            xs = merc_x([c[0] for c in coords])
            ys = merc_y([c[1] for c in coords])
            target.moveTo(float(xs[0]), float(ys[0]))
            for i in range(1, len(xs)):
                target.lineTo(float(xs[i]), float(ys[i]))
            if close:
                target.closeSubpath()

        def geom(g):
            t = g.get("type")
            c = g.get("coordinates")
            if t == "Point":
                pts.append((float(merc_x(c[0])), float(merc_y(c[1]))))
            elif t == "MultiPoint":
                for q in c:
                    pts.append((float(merc_x(q[0])), float(merc_y(q[1]))))
            elif t == "LineString":
                ring(c, lines, False)
            elif t == "MultiLineString":
                for l in c:
                    ring(l, lines, False)
            elif t == "Polygon":
                for r in c:
                    ring(r, polys, True)
            elif t == "MultiPolygon":
                for p in c:
                    for r in p:
                        ring(r, polys, True)
            elif t == "GeometryCollection":
                for gg in g.get("geometries", []):
                    geom(gg)

        for ft in feats:
            if ft and ft.get("geometry"):
                geom(ft["geometry"])
        self._overlay.append((lines, polys, pts))
        self.update()

    def _clear_overlay(self):
        self._overlay.clear()
        self.update()

    # ---- Zeichnen -------------------------------------------------------------
    def _cos_pen(self, color, w=1.0):
        p = QPen(QColor(color), w)
        p.setCosmetic(True)
        p.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setCapStyle(Qt.PenCapStyle.RoundCap)
        return p

    def paintEvent(self, ev):
        st = self.ctl.state
        if self._follow and st.has_fix and st.lat is not None:
            self.cx, self.cy = float(merc_x(st.lon)), float(merc_y(st.lat))
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        W, H = self.width(), self.height()
        p.fillRect(self.rect(), C_OCEAN)
        s = self.scale
        x0, y0 = self.to_world(0, 0)
        x1, y1 = self.to_world(W, H)
        z = self.z
        d = self.data

        p.save()
        p.translate(W / 2.0 - self.cx * s, H / 2.0 - self.cy * s)
        p.scale(s, s)
        px = 1.0 / s  # ein Bildschirmpixel in Weltkoordinaten
        # Land
        p.setPen(self._cos_pen(C_LAND_LINE, 1.0) if z < 9 else Qt.PenStyle.NoPen)
        p.setBrush(C_LAND)
        for i in d.land.visible(x0, y0, x1, y1):
            p.drawPath(d.land.path(int(i)))
        # Seen
        p.setPen(self._cos_pen(C_LAND_LINE, 0.8) if z < 9 else Qt.PenStyle.NoPen)
        p.setBrush(C_LAKE)
        for i in d.lakes.visible(x0, y0, x1, y1, min_size=3 * px):
            p.drawPath(d.lakes.path(int(i)))
        # Städte-Flächen
        if self.opt.get("urban", True):
            p.setPen(self._cos_pen(C_URBAN_LINE, 0.8) if z >= 7 else Qt.PenStyle.NoPen)
            a = 120 if z < 8 else 78 if z < 11 else 30
            p.setBrush(QColor(255, 184, 77, a))
            for i in d.urban.visible(x0, y0, x1, y1, min_size=1.5 * px):
                p.drawPath(d.urban.path(int(i)))
        # Flüsse
        if self.opt.get("rivers", True) and z >= 3.5:
            maxr = 4 if z < 5 else 6 if z < 7 else 10
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(self._cos_pen(C_RIVER, 1.0 if z < 8 else 1.6))
            for i in d.rivers.visible(x0, y0, x1, y1, min_size=8 * px):
                if d.rivers.props[int(i)].get("r", 6) <= maxr:
                    p.drawPath(d.rivers.path(int(i)))
        p.setBrush(Qt.BrushStyle.NoBrush)
        # Grenzen
        if self.opt.get("regions", True) and z >= 4.5:
            pen = self._cos_pen(C_BORDER1, 0.8)
            pen.setStyle(Qt.PenStyle.DashLine)
            p.setPen(pen)
            for i in d.border1.visible(x0, y0, x1, y1, min_size=6 * px):
                p.drawPath(d.border1.path(int(i)))
        if self.opt.get("borders", True):
            p.setPen(self._cos_pen(C_BORDER0, 1.2))
            for i in d.border0.visible(x0, y0, x1, y1):
                p.drawPath(d.border0.path(int(i)))
        # eigene Ebenen
        for lines, polys, pts in self._overlay:
            p.setPen(self._cos_pen(theme.BLAU, 1.6))
            p.setBrush(QColor(93, 169, 255, 45))
            p.drawPath(polys)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(lines)
            p.setBrush(QColor(theme.BLAU))
            p.setPen(Qt.PenStyle.NoPen)
        # Track
        if self.opt.get("track", True) and self.ctl.track:
            self._update_track_path()
            tp = self._cos_pen(theme.TEAL, 2.6)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(tp)
            p.drawPath(self._track_path)
        p.restore()

        for lines, polys, pts in self._overlay:
            p.setBrush(QColor(theme.BLAU))
            p.setPen(QPen(QColor(theme.FENSTER), 1.5))
            for (wx, wy) in pts:
                sx, sy = self.to_screen(wx, wy)
                p.drawEllipse(QPointF(sx, sy), 5, 5)

        if self.opt.get("grid", False):
            self._draw_grid(p)
        if self.opt.get("labels", True):
            self._draw_labels(p, x0, y0, x1, y1)
        self._draw_position(p)
        self._draw_scale(p)
        self._update_info()
        p.end()

    def _update_track_path(self):
        tr = self.ctl.track
        n = len(tr)
        if n == 0:
            self._track_path = QPainterPath()
            self._track_n = 0
            return
        if n < self._track_n or self._track_first is not tr[0]:
            self._track_path = QPainterPath()
            self._track_n = 0
            self._track_first = tr[0]
        for i in range(self._track_n, n):
            wx, wy = float(merc_x(tr[i]["lon"])), float(merc_y(tr[i]["lat"]))
            if i == 0 or (self._track_n == 0 and i == 0):
                self._track_path.moveTo(wx, wy)
            else:
                self._track_path.lineTo(wx, wy)
        self._track_n = n

    def _draw_grid(self, p):
        W, H = self.width(), self.height()
        wx0, wy0 = self.to_world(0, 0)
        wx1, wy1 = self.to_world(W, H)
        lat_top, lon_l = unmerc(wx0, wy0)
        lat_bot, lon_r = unmerc(wx1, wy1)
        step = _nice_step(abs(lon_r - lon_l) / max(2.0, W / 160.0))
        p.setPen(QPen(C_GRID, 1))
        f = QFont(theme.SCHRIFT, 7)
        p.setFont(f)
        lon = math.floor(lon_l / step) * step
        while lon <= lon_r:
            sx, _ = self.to_screen(float(merc_x(lon)), 0)
            p.setPen(QPen(C_GRID, 1))
            p.drawLine(QPointF(sx, 0), QPointF(sx, H))
            p.setPen(QColor(theme.TEXT_GEDAEMPFT))
            p.drawText(QPointF(sx + 3, H - 4), f"{lon:g}°")
            lon += step
        lat = math.floor(lat_bot / step) * step
        while lat <= lat_top:
            _, sy = self.to_screen(0, float(merc_y(lat)))
            p.setPen(QPen(C_GRID, 1))
            p.drawLine(QPointF(0, sy), QPointF(W, sy))
            p.setPen(QColor(theme.TEXT_GEDAEMPFT))
            p.drawText(QPointF(4, sy - 3), f"{lat:g}°")
            lat += step

    def _draw_labels(self, p, x0, y0, x1, y1):
        z = self.z
        placed: list[QRectF] = []
        # Länder
        if z < 6.5:
            f = QFont(theme.SCHRIFT, 8)
            f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.5)
            f.setWeight(QFont.Weight.DemiBold)
            p.setFont(f)
            fm = QFontMetricsF(f)
            p.setPen(QColor(95, 108, 128))
            for name, wx, wy, minl in self.data.countries:
                if z < minl - 1.5 and z < 3:
                    continue
                if z < minl - 2.2:
                    continue
                if not (x0 <= wx <= x1 and y0 <= wy <= y1):
                    continue
                sx, sy = self.to_screen(wx, wy)
                t = name.upper()
                r = QRectF(sx - fm.horizontalAdvance(t) / 2, sy - 8, fm.horizontalAdvance(t), 14)
                if any(r.intersects(q) for q in placed):
                    continue
                placed.append(r)
                p.drawText(r, Qt.AlignmentFlag.AlignCenter, t)
        # Orte
        maxrank = 1 if z < 3.5 else 3 if z < 4.5 else 4 if z < 5.5 else 6 if z < 6.5 else 8 if z < 7.5 else 10
        if z >= 3:
            m = (self._pl_x >= x0) & (self._pl_x <= x1) & (self._pl_y >= y0) & (self._pl_y <= y1) & \
                (self._pl_rank <= maxrank)
            idx = np.nonzero(m)[0][:400]
            f = QFont(theme.SCHRIFT, 9)
            p.setFont(f)
            fm = QFontMetricsF(f)
            for i in idx:
                name, wx, wy, lon, lat, pop, rank, cap = self.data.places[int(i)]
                sx, sy = self.to_screen(wx, wy)
                tw = fm.horizontalAdvance(name)
                r = QRectF(sx + 6, sy - 8, tw + 4, 15)
                if any(r.intersects(q) for q in placed):
                    continue
                placed.append(r)
                col = QColor(theme.AMBER) if cap else QColor(theme.TEXT)
                p.setPen(QPen(QColor(10, 17, 24, 230), 3))
                p.setBrush(Qt.BrushStyle.NoBrush)
                path = QPainterPath()
                path.addText(QPointF(sx + 8, sy + 4), f, name)
                p.drawPath(path)
                p.fillPath(path, col)
                p.setPen(QPen(QColor(10, 17, 24), 1.5))
                p.setBrush(col)
                p.drawEllipse(QPointF(sx, sy), 3.2 if cap else 2.6, 3.2 if cap else 2.6)

    def _draw_position(self, p):
        st = self.ctl.state
        if not st.has_fix or st.lat is None:
            return
        wx, wy = float(merc_x(st.lon)), float(merc_y(st.lat))
        sx, sy = self.to_screen(wx, wy)
        if not (-60 <= sx <= self.width() + 60 and -60 <= sy <= self.height() + 60):
            return
        mpp = 156543.03392 * math.cos(math.radians(st.lat)) / (2 ** self.z) * 256.0 / 256.0
        mpp = 40075016.686 * math.cos(math.radians(st.lat)) / (256.0 * 2 ** self.z)
        if self.opt.get("accuracy", True):
            err = None
            if st.lat_err is not None and st.lon_err is not None:
                err = max(st.lat_err, st.lon_err)
            elif st.hdop is not None:
                err = st.hdop * 4.0
            if err:
                r = max(8.0, err / mpp)
                p.setBrush(QColor(53, 208, 186, 36))
                p.setPen(QPen(QColor(53, 208, 186, 120), 1.2))
                p.drawEllipse(QPointF(sx, sy), r, r)
        p.setPen(QPen(QColor(11, 13, 16), 3))
        p.setBrush(QColor(theme.TEAL))
        if st.course is not None and (st.speed_kmh or 0) > 2:
            p.save()
            p.translate(sx, sy)
            p.rotate(st.course)
            tri = QPolygonF([QPointF(0, -13), QPointF(9, 10), QPointF(0, 5), QPointF(-9, 10)])
            p.drawPolygon(tri)
            p.restore()
        else:
            p.drawEllipse(QPointF(sx, sy), 8, 8)
            p.setPen(QPen(QColor(11, 13, 16), 2))
            p.setBrush(QColor(theme.TEXT))
            p.drawEllipse(QPointF(sx, sy), 2.5, 2.5)

    def _draw_scale(self, p):
        lat = unmerc(self.cx, self.cy)[0]
        mpp = 40075016.686 * math.cos(math.radians(lat)) / (256.0 * 2 ** self.z)
        target = mpp * 120
        mag = 10 ** math.floor(math.log10(target))
        for m in (1, 2, 5, 10):
            if mag * m >= target * 0.5:
                dist = mag * m
                break
        px = dist / mpp
        label = f"{dist / 1000:g} km" if dist >= 1000 else f"{dist:g} m"
        x, y = 14, self.height() - 22
        p.setPen(QPen(QColor(theme.TEXT), 2))
        p.drawLine(QPointF(x, y), QPointF(x + px, y))
        p.drawLine(QPointF(x, y - 4), QPointF(x, y + 4))
        p.drawLine(QPointF(x + px, y - 4), QPointF(x + px, y + 4))
        p.setFont(QFont(theme.SCHRIFT, 8))
        p.setPen(QColor(theme.TEXT))
        p.drawText(QPointF(x + px + 8, y + 4), label)

    def _update_info(self):
        st = self.ctl.state
        if not st.has_fix or st.lat is None:
            self.info.hide()
            return
        name, dist = self.data.nearest_place(st.lat, st.lon)
        urban = self.data.urban_area_at(st.lat, st.lon)
        txt = ""
        if name:
            if urban and dist < 40:
                txt = f"<b style='color:{theme.AMBER}'>Stadtgebiet</b> · {name}"
            else:
                txt = f"nächster Ort: <b>{name}</b> ({dist:.1f} km)"
        if txt != getattr(self, "_info_txt", None):
            self._info_txt = txt
            self.info.setText(txt)
            self.info.adjustSize()
        self.info.setVisible(bool(txt))
