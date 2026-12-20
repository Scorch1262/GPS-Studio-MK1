"""Nachrichten-Ansicht (wie u-center 'Messages View'): Liste aller Typen + Feld-Dekodierung."""
from __future__ import annotations

import datetime as dt

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QHeaderView, QHBoxLayout, QLabel, QSplitter, QTableWidget,
                               QTableWidgetItem, QWidget)

from .. import theme
from ..nmea import FIX_QUALITY, POS_MODE, SENTENCE_INFO, TALKERS, parse_latlon
from .common import Card

FIELDS = {
    "GGA": ["UTC-Zeit", "Breite", "N/S", "Länge", "O/W", "Fix-Qualität", "Satelliten genutzt", "HDOP",
            "Höhe MSL (m)", "Einheit", "Geoidhöhe (m)", "Einheit", "Alter Korrekturdaten (s)", "Referenzstation"],
    "RMC": ["UTC-Zeit", "Status (A=gültig)", "Breite", "N/S", "Länge", "O/W", "Geschwindigkeit (kn)",
            "Kurs (°)", "Datum", "Magn. Missweisung", "Richtung", "Modus", "Navigationsstatus"],
    "GSA": ["Modus (A=auto)", "Fix (1/2/3)"] + [f"Sat {i}" for i in range(1, 13)] + ["PDOP", "HDOP", "VDOP", "System-ID"],
    "GLL": ["Breite", "N/S", "Länge", "O/W", "UTC-Zeit", "Status", "Modus"],
    "VTG": ["Kurs wahr (°)", "T", "Kurs magn. (°)", "M", "Geschw. (kn)", "N", "Geschw. (km/h)", "K", "Modus"],
    "ZDA": ["UTC-Zeit", "Tag", "Monat", "Jahr", "Zeitzone Std.", "Zeitzone Min."],
    "GST": ["UTC-Zeit", "RMS", "Halbachse groß", "Halbachse klein", "Orientierung (°)", "σ Breite (m)",
            "σ Länge (m)", "σ Höhe (m)"],
    "GNS": ["UTC-Zeit", "Breite", "N/S", "Länge", "O/W", "Modus je System", "Satelliten", "HDOP", "Höhe",
            "Geoidhöhe", "Alter", "Referenzstation", "Navigationsstatus"],
    "TXT": ["Gesamt", "Nummer", "Typ", "Text"],
}


def _gsv_names(n):
    names = ["Anzahl Nachrichten", "Nachricht Nr.", "Satelliten in Sicht"]
    for i in range(1, 5):
        names += [f"Sat {i} PRN", f"Sat {i} Elevation °", f"Sat {i} Azimut °", f"Sat {i} C/N0"]
    names.append("Signal-ID")
    return names


_LATLON = {"GGA": {1: "N", 3: "E"}, "RMC": {2: "N", 4: "E"}, "GLL": {0: "N", 2: "E"}, "GNS": {1: "N", 3: "E"}}


def meaning(kind: str, idx: int, val: str, fields=None) -> str:
    try:
        if fields and kind in _LATLON and idx in _LATLON[kind] and val:
            hemi = fields[idx + 1] if idx + 1 < len(fields) else ""
            dd = parse_latlon(val, hemi)
            if dd is not None:
                return f"{dd:.6f}°"
        if kind == "GGA" and idx == 5:
            return FIX_QUALITY.get(int(val), "")
        if kind == "RMC" and idx == 11:
            return POS_MODE.get(val, "")
        if kind == "GSA" and idx == 1:
            return {"1": "kein Fix", "2": "2D", "3": "3D"}.get(val, "")
        if kind == "GSA" and idx == 17:
            return {"1": "GPS", "2": "GLONASS", "3": "Galileo", "4": "BeiDou", "5": "QZSS"}.get(val, "")
        if kind in ("RMC", "GLL") and val in ("A", "V") and idx in (1, 5):
            return "gültig" if val == "A" else "ungültig"
    except ValueError:
        pass
    return ""


class MessagesView(QWidget):
    HEAD = ["Nachricht", "Anzahl", "Rate Hz", "Letzter Empfang"]

    def __init__(self, controller, parent=None):
        super().__init__(parent)
        self.ctl = controller
        self.selected = None
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        sp = QSplitter(Qt.Orientation.Horizontal)
        lay.addWidget(sp)
        left = Card("Empfangene Nachrichten")
        self.table = QTableWidget(0, len(self.HEAD))
        self.table.setHorizontalHeaderLabels(self.HEAD)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.itemSelectionChanged.connect(self._select)
        left.add(self.table, 1)
        self.stats = QLabel("")
        self.stats.setObjectName("Gedaempft")
        left.add(self.stats)
        sp.addWidget(left)
        right = Card("Dekodierung")
        self.title = QLabel("Nachricht links auswählen")
        self.title.setObjectName("Wert")
        right.add(self.title)
        self.desc = QLabel("")
        self.desc.setObjectName("Gedaempft")
        self.desc.setWordWrap(True)
        right.add(self.desc)
        self.raw = QLabel("")
        self.raw.setWordWrap(True)
        self.raw.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.raw.setStyleSheet(f"font-family: {theme.MONO}; font-size: 9pt; color: {theme.AMBER};")
        right.add(self.raw)
        self.fields = QTableWidget(0, 3)
        self.fields.setHorizontalHeaderLabels(["Feld", "Wert", "Bedeutung"])
        self.fields.verticalHeader().hide()
        self.fields.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.fields.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.fields.setShowGrid(False)
        self.fields.setAlternatingRowColors(True)
        right.add(self.fields, 1)
        sp.addWidget(right)
        sp.setSizes([480, 520])

    def _select(self):
        rows = self.table.selectionModel().selectedRows()
        if rows:
            self.selected = self.table.item(rows[0].row(), 0).text()
        self._show()

    def refresh(self):
        names = sorted(self.ctl.last_sentence.keys())
        sel = self.selected
        self.table.blockSignals(True)
        self.table.setRowCount(len(names))
        for r, n in enumerate(names):
            s = self.ctl.last_sentence[n]
            cnt = self.ctl.state.counts.get(n, 0)
            vals = [n, str(cnt), f"{self.ctl.rate_of(n):.2f}", dt.datetime.fromtimestamp(s.stamp).strftime("%H:%M:%S")]
            for c, v in enumerate(vals):
                it = self.table.item(r, c)
                if it is None:
                    it = QTableWidgetItem()
                    self.table.setItem(r, c, it)
                it.setText(v)
                it.setTextAlignment(Qt.AlignmentFlag.AlignCenter if c else Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                it.setForeground(QColor(theme.TEAL if c == 0 else theme.TEXT))
            if n == sel:
                self.table.selectRow(r)
        self.table.blockSignals(False)
        st = self.ctl.state
        bad = st.bad_checksums
        self.stats.setText(f"{st.total} Zeilen gesamt · {bad} mit falscher Prüfsumme · {self.ctl.rx_bytes} Byte empfangen")
        self._show()

    def _show(self):
        n = self.selected
        s = self.ctl.last_sentence.get(n) if n else None
        if not s:
            return
        talker = TALKERS.get(s.talker, s.talker)
        self.title.setText(f"{s.name}  –  {talker}")
        self.desc.setText(SENTENCE_INFO.get(s.kind, "Unbekannter Nachrichtentyp"))
        self.raw.setText(s.raw)
        names = FIELDS.get(s.kind)
        if s.kind == "GSV":
            names = _gsv_names(len(s.fields))
        self.fields.setRowCount(len(s.fields))
        for i, v in enumerate(s.fields):
            label = names[i] if names and i < len(names) else f"Feld {i + 1}"
            for c, t in enumerate((label, v, meaning(s.kind, i, v, s.fields))):
                it = self.fields.item(i, c)
                if it is None:
                    it = QTableWidgetItem()
                    self.fields.setItem(i, c, it)
                it.setText(t)
                it.setForeground(QColor(theme.TEXT_GEDAEMPFT if c == 0 else theme.TEAL if c == 2 else theme.TEXT))
