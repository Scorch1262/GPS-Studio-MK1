"""Diagramme: Zeitverläufe (Höhe, Geschwindigkeit, HDOP, Satelliten, C/N0) und Positionsstreuung."""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QWidget

from .. import theme
from .common import Card

SERIES = [
    ("alt", "Höhe über NN", "m", theme.TEAL),
    ("speed", "Geschwindigkeit", "km/h", theme.AMBER),
    ("hdop", "HDOP", "", theme.BLAU),
    ("sats", "Satelliten (genutzt)", "", theme.GRUEN),
    ("cn0", "Ø C/N0 (genutzte Sat.)", "dB-Hz", theme.LILA),
]


class TimeChart(QWidget):
    def __init__(self, controller, key, title, unit, color, parent=None):
        super().__init__(parent)
        self.ctl, self.key, self.title, self.unit, self.color = controller, key, title, unit, color
        self.window_s = 300
        self.setMinimumHeight(110)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        left, right, top, bottom = 46, 10, 22, 16
        pw, ph = w - left - right, h - top - bottom
        p.setFont(QFont(theme.SCHRIFT, 8, QFont.Weight.DemiBold))
        p.setPen(QColor(theme.TEXT_GEDAEMPFT))
        p.drawText(QPointF(left, 14), self.title.upper() + (f"  [{self.unit}]" if self.unit else ""))
        hist = list(self.ctl.history)
        now = hist[-1]["t"] if hist else time.time()
        if self.window_s:
            hist = [e for e in hist if now - e["t"] <= self.window_s]
        pts = [(e["t"], e[self.key]) for e in hist if e.get(self.key) is not None]
        p.setPen(QPen(QColor(theme.LINIE), 1))
        p.setBrush(QColor(theme.FELD))
        p.drawRoundedRect(QRectF(left, top, pw, ph), 6, 6)
        if len(pts) < 2:
            p.setPen(QColor(theme.TEXT_GEDAEMPFT))
            p.drawText(QRectF(left, top, pw, ph), Qt.AlignmentFlag.AlignCenter, "Warte auf Daten …")
            p.end()
            return
        t0, t1 = pts[0][0], pts[-1][0]
        if self.window_s:
            t0, t1 = now - self.window_s, now
        vals = [v for _, v in pts]
        lo, hi = min(vals), max(vals)
        if hi - lo < 1e-9:
            lo, hi = lo - 1, hi + 1
        pad = (hi - lo) * 0.1
        lo, hi = lo - pad, hi + pad
        if self.key in ("sats", "speed", "hdop") and lo < 0:
            lo = 0
        # Gitter
        p.setFont(QFont(theme.SCHRIFT, 7))
        for i in range(5):
            v = lo + (hi - lo) * i / 4
            y = top + ph * (1 - i / 4)
            p.setPen(QPen(QColor(theme.LINIE), 1, Qt.PenStyle.DotLine))
            p.drawLine(QPointF(left, y), QPointF(left + pw, y))
            p.setPen(QColor(theme.TEXT_GEDAEMPFT))
            p.drawText(QRectF(0, y - 8, left - 5, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       f"{v:.1f}" if hi - lo < 20 else f"{v:.0f}")
        path = QPainterPath()
        span = max(t1 - t0, 1e-6)
        for i, (t, v) in enumerate(pts):
            x = left + pw * (t - t0) / span
            y = top + ph * (1 - (v - lo) / (hi - lo))
            if i == 0:
                path.moveTo(x, y)
            else:
                path.lineTo(x, y)
        p.save()
        p.setClipRect(QRectF(left, top, pw, ph))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(self.color), 2))
        p.drawPath(path)
        p.restore()
        # aktueller Wert
        p.setPen(QColor(self.color))
        p.setFont(QFont(theme.SCHRIFT, 9, QFont.Weight.Bold))
        p.drawText(QRectF(left, 2, pw, 16), Qt.AlignmentFlag.AlignRight, f"{vals[-1]:.2f}")
        p.end()


class ScatterView(QWidget):
    """Positionsstreuung um den Mittelpunkt (wie u-center 'Chart View') inkl. CEP50/CEP95."""

    def __init__(self, controller, parent=None):
        super().__init__(parent)
        self.ctl = controller
        self.setMinimumSize(240, 240)
        self.info = ""

    def compute(self):
        tr = self.ctl.track[-1500:]
        if len(tr) < 3:
            return None
        lat0 = sum(q["lat"] for q in tr) / len(tr)
        lon0 = sum(q["lon"] for q in tr) / len(tr)
        pts = []
        for q in tr:
            dn = (q["lat"] - lat0) * 111320.0
            de = (q["lon"] - lon0) * 111320.0 * math.cos(math.radians(lat0))
            pts.append((de, dn))
        d = sorted(math.hypot(x, y) for x, y in pts)
        cep50 = d[int(len(d) * 0.5)]
        cep95 = d[min(len(d) - 1, int(len(d) * 0.95))]
        return pts, cep50, cep95, (lat0, lon0), max(d)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        side = min(w, h) - 30
        c = QPointF(w / 2, h / 2)
        R = side / 2
        p.setPen(QPen(QColor(theme.LINIE), 1))
        p.setBrush(QColor(theme.FELD))
        p.drawRoundedRect(QRectF(c.x() - R - 10, c.y() - R - 10, side + 20, side + 20), 8, 8)
        res = self.compute()
        p.setFont(QFont(theme.SCHRIFT, 8))
        if not res:
            p.setPen(QColor(theme.TEXT_GEDAEMPFT))
            p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, "Zu wenige Positionen\n(Streuung wird nach 3 Punkten berechnet)")
            p.end()
            return
        pts, cep50, cep95, mean, dmax = res
        # Maßstab: sinnvolle Rundung
        rng = max(cep95 * 1.3, 0.5)
        mag = 10 ** math.floor(math.log10(rng))
        for m in (1, 2, 5, 10):
            if mag * m >= rng:
                rng = mag * m
                break
        sc = R / rng
        p.setBrush(Qt.BrushStyle.NoBrush)
        for k in (0.25, 0.5, 0.75, 1.0):
            p.setPen(QPen(QColor(theme.LINIE), 1))
            p.drawEllipse(c, R * k, R * k)
            p.setPen(QColor(theme.TEXT_GEDAEMPFT))
            p.drawText(QPointF(c.x() + 3, c.y() - R * k - 2), f"{rng * k:g} m")
        p.setPen(QPen(QColor(theme.LINIE), 1))
        p.drawLine(QPointF(c.x() - R, c.y()), QPointF(c.x() + R, c.y()))
        p.drawLine(QPointF(c.x(), c.y() - R), QPointF(c.x(), c.y() + R))
        p.setPen(QPen(QColor(theme.AMBER), 1.5, Qt.PenStyle.DashLine))
        p.drawEllipse(c, cep50 * sc, cep50 * sc)
        p.setPen(QPen(QColor(theme.ROT), 1.5, Qt.PenStyle.DashLine))
        p.drawEllipse(c, min(cep95 * sc, R * 1.2), min(cep95 * sc, R * 1.2))
        p.setPen(Qt.PenStyle.NoPen)
        n = len(pts)
        for i, (e, nn) in enumerate(pts):
            a = 60 + int(195 * i / n)
            p.setBrush(QColor(53, 208, 186, a))
            p.drawEllipse(QPointF(c.x() + e * sc, c.y() - nn * sc), 2.4, 2.4)
        p.setPen(QColor(theme.AMBER))
        p.drawText(QPointF(c.x() - R - 6, c.y() + R + 24), f"CEP50 {cep50:.2f} m")
        p.setPen(QColor(theme.ROT))
        p.drawText(QPointF(c.x() - 20, c.y() + R + 24), f"CEP95 {cep95:.2f} m")
        p.setPen(QColor(theme.TEXT_GEDAEMPFT))
        p.drawText(QPointF(c.x() + R - 50, c.y() + R + 24), f"n = {n}")
        p.end()


class ChartPage(QWidget):
    def __init__(self, controller, parent=None):
        super().__init__(parent)
        self.ctl = controller
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(12)
        left = Card("Zeitverläufe")
        top = QWidget()
        tl = QHBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.addWidget(QLabel("Zeitfenster:"))
        self.win = QComboBox()
        for t, s in (("1 Minute", 60), ("5 Minuten", 300), ("30 Minuten", 1800), ("alles", 0)):
            self.win.addItem(t, s)
        self.win.setCurrentIndex(1)
        self.win.currentIndexChanged.connect(self._win)
        tl.addWidget(self.win)
        tl.addStretch(1)
        left.add(top)
        self.charts = []
        for key, title, unit, color in SERIES:
            c = TimeChart(controller, key, title, unit, color)
            left.add(c, 1)
            self.charts.append(c)
        lay.addWidget(left, 3)
        right = Card("Positionsstreuung")
        self.scatter = ScatterView(controller)
        right.add(self.scatter, 1)
        hint = QLabel("Abweichung der gemessenen Positionen vom Mittelwert (Ost/Nord). "
                      "CEP50 / CEP95: Kreis, in dem 50 % / 95 % der Messungen liegen. "
                      "Sinnvoll bei stillstehender Antenne.")
        hint.setObjectName("Gedaempft")
        hint.setWordWrap(True)
        right.add(hint)
        lay.addWidget(right, 2)

    def _win(self):
        for c in self.charts:
            c.window_s = self.win.currentData()
        self.refresh()

    def refresh(self):
        for c in self.charts:
            c.update()
        self.scatter.update()
