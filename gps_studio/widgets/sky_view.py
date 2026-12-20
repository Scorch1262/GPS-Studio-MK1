"""Satelliten-Ansichten: Himmelsansicht (Sky View), Signalstärke-Balken, Satellitentabelle."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QHeaderView, QTableWidget, QTableWidgetItem, QWidget, QAbstractItemView

from .. import theme
from .common import cn0_color

SYS_ORDER = ["GPS", "GLONASS", "Galileo", "BeiDou", "QZSS", "SBAS", "NavIC"]


def _best_sats(state):
    """Je (System, PRN) den Eintrag mit dem besten C/N0 (mehrere Bänder zusammenfassen)."""
    best = {}
    for s in state.sats.values():
        k = (s.system, s.prn)
        if k not in best or (s.cn0 or 0) > (best[k].cn0 or 0):
            best[k] = s
        if s.used:
            best[k].used = True
    return sorted(best.values(), key=lambda s: (SYS_ORDER.index(s.system) if s.system in SYS_ORDER else 9, s.prn))


class SkyView(QWidget):
    def __init__(self, controller, parent=None):
        super().__init__(parent)
        self.ctl = controller
        self.setMinimumSize(220, 220)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        legend_h = 22
        side = min(w, h - legend_h) - 30
        c = QPointF(w / 2, (h - legend_h) / 2)
        R = side / 2
        # Ringe
        p.setPen(QPen(QColor(theme.LINIE), 1))
        p.setBrush(QColor(theme.FELD))
        p.drawEllipse(c, R, R)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for el in (60, 30):
            r = R * (90 - el) / 90
            p.drawEllipse(c, r, r)
        p.drawLine(QPointF(c.x() - R, c.y()), QPointF(c.x() + R, c.y()))
        p.drawLine(QPointF(c.x(), c.y() - R), QPointF(c.x(), c.y() + R))
        f = QFont(theme.SCHRIFT, 8)
        p.setFont(f)
        p.setPen(QColor(theme.TEXT_GEDAEMPFT))
        for txt, dx, dy in (("N", 0, -R - 11), ("O", R + 11, 0), ("S", 0, R + 11), ("W", -R - 11, 0)):
            p.drawText(QRectF(c.x() + dx - 10, c.y() + dy - 8, 20, 16), Qt.AlignmentFlag.AlignCenter, txt)
        p.setPen(QColor("#4A515C"))
        for el in (30, 60):
            p.drawText(QPointF(c.x() + 3, c.y() - R * (90 - el) / 90 - 2), f"{el}°")
        st = self.ctl.state
        sats = _best_sats(st)
        p.setFont(QFont(theme.SCHRIFT, 7, QFont.Weight.DemiBold))
        for s in sats:
            if s.elev is None or s.azim is None:
                continue
            r = R * (90 - max(0, min(90, s.elev))) / 90
            a = math.radians(s.azim)
            pt = QPointF(c.x() + r * math.sin(a), c.y() - r * math.cos(a))
            col = QColor(theme.SYSTEM_FARBEN.get(s.system, theme.TEXT_GEDAEMPFT))
            rad = max(6.5, min(10.0, R / 9))
            if s.used:
                p.setBrush(col)
                p.setPen(QPen(QColor(theme.DUNKEL_SCHRIFT), 1.5))
            else:
                fill = QColor(col)
                fill.setAlpha(45)
                p.setBrush(fill)
                p.setPen(QPen(col, 1.4))
            p.drawEllipse(pt, rad, rad)
            p.setPen(QColor(theme.DUNKEL_SCHRIFT) if s.used else col)
            p.drawText(QRectF(pt.x() - 14, pt.y() - 8, 28, 16), Qt.AlignmentFlag.AlignCenter, f"{s.prn}")
        # Legende
        p.setFont(QFont(theme.SCHRIFT, 7))
        present = [n for n in SYS_ORDER if any(s.system == n for s in sats)] or SYS_ORDER[:4]
        x = 8
        y = h - 10
        for n in present:
            p.setBrush(QColor(theme.SYSTEM_FARBEN[n]))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(x + 4, y - 3), 4, 4)
            p.setPen(QColor(theme.TEXT_GEDAEMPFT))
            p.drawText(QPointF(x + 12, y), n)
            x += 18 + p.fontMetrics().horizontalAdvance(n) + 6
        p.end()


class SignalBars(QWidget):
    """Balkendiagramm der Signalstärke (C/N0 in dB-Hz) je Satellit - wie u-center 'Signal Levels'."""

    def __init__(self, controller, parent=None):
        super().__init__(parent)
        self.ctl = controller
        self.setMinimumHeight(150)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        left, bottom, top = 30, 28, 8
        ph = h - bottom - top
        f = QFont(theme.SCHRIFT, 7)
        p.setFont(f)
        # Raster
        for db in (10, 20, 30, 40, 50):
            y = top + ph * (1 - db / 55.0)
            p.setPen(QPen(QColor(theme.LINIE), 1, Qt.PenStyle.DotLine))
            p.drawLine(QPointF(left, y), QPointF(w - 4, y))
            p.setPen(QColor(theme.TEXT_GEDAEMPFT))
            p.drawText(QRectF(0, y - 8, left - 4, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, str(db))
        sats = [s for s in _best_sats(self.ctl.state)]
        if not sats:
            p.setPen(QColor(theme.TEXT_GEDAEMPFT))
            p.drawText(QRectF(left, top, w - left, ph), Qt.AlignmentFlag.AlignCenter, "Keine Satelliten-Daten")
            p.end()
            return
        n = len(sats)
        slot = (w - left - 6) / max(n, 1)
        bw = max(4.0, min(22.0, slot - 3))
        for i, s in enumerate(sats):
            x = left + i * slot + (slot - bw) / 2
            v = s.cn0 or 0
            hh = ph * min(v, 55) / 55.0
            col = QColor(theme.SYSTEM_FARBEN.get(s.system, theme.TEXT_GEDAEMPFT))
            if v > 0:
                if s.used:
                    p.setBrush(col)
                    p.setPen(Qt.PenStyle.NoPen)
                else:
                    c2 = QColor(col)
                    c2.setAlpha(60)
                    p.setBrush(c2)
                    p.setPen(QPen(col, 1))
                p.drawRoundedRect(QRectF(x, top + ph - hh, bw, hh), 2, 2)
                if bw >= 12:
                    p.setPen(QColor(theme.TEXT))
                    p.drawText(QRectF(x - 6, top + ph - hh - 13, bw + 12, 12), Qt.AlignmentFlag.AlignCenter, str(v))
            p.setPen(QColor(theme.TEXT_GEDAEMPFT))
            if slot >= 17:
                p.drawText(QRectF(x - 6, h - bottom + 3, bw + 12, 14), Qt.AlignmentFlag.AlignCenter, f"{s.prn}")
            else:
                p.save()
                p.translate(x + bw / 2 + 3, h - bottom + 4)
                p.rotate(90)
                p.drawText(QPointF(0, 0), s.label)
                p.restore()
        p.end()


class SatTable(QTableWidget):
    HEAD = ["System", "SV", "Band", "Elev. °", "Azim. °", "C/N0 dB-Hz", "Verwendet"]

    def __init__(self, controller, parent=None):
        super().__init__(0, len(self.HEAD), parent)
        self.ctl = controller
        self.setHorizontalHeaderLabels(self.HEAD)
        self.verticalHeader().hide()
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setAlternatingRowColors(True)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.setShowGrid(False)

    def refresh(self):
        sats = sorted(self.ctl.state.sats.values(),
                      key=lambda s: (SYS_ORDER.index(s.system) if s.system in SYS_ORDER else 9, s.prn, s.signal))
        self.setRowCount(len(sats))
        for r, s in enumerate(sats):
            vals = [s.system, s.label, s.signal or "–", "–" if s.elev is None else str(s.elev),
                    "–" if s.azim is None else str(s.azim), "–" if s.cn0 is None else str(s.cn0),
                    "ja" if s.used else "nein"]
            for c, v in enumerate(vals):
                it = self.item(r, c)
                if it is None:
                    it = QTableWidgetItem()
                    self.setItem(r, c, it)
                it.setText(v)
                it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                col = None
                if c == 0:
                    col = theme.SYSTEM_FARBEN.get(s.system)
                elif c == 5:
                    col = cn0_color(s.cn0)
                elif c == 6:
                    col = theme.GRUEN if s.used else theme.TEXT_GEDAEMPFT
                it.setForeground(QColor(col or theme.TEXT))
