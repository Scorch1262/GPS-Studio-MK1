"""Kleine Bausteine im Dashboard-Design: Karten, Wertezeilen, Hilfsfunktionen."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout,
                               QWidget)

from .. import theme


class Card(QFrame):
    """Karte mit Titel und freiem Inhalt."""

    def __init__(self, title: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("Karte")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(14, 10, 14, 12)
        self.lay.setSpacing(6)
        self.title_label = None
        if title:
            self.title_label = QLabel(title.upper())
            self.title_label.setObjectName("KartenTitel")
            self.title_label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
            self.lay.addWidget(self.title_label)

    def add(self, w, stretch=0):
        self.lay.addWidget(w, stretch)
        return w


class ValueGrid(QWidget):
    """Zweispaltige Liste Bezeichnung -> Wert."""

    def __init__(self, rows, parent=None, big_first=False):
        super().__init__(parent)
        g = QGridLayout(self)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(5)
        self.values: dict[str, QLabel] = {}
        for r, (key, label) in enumerate(rows):
            lab = QLabel(label)
            lab.setObjectName("Gedaempft")
            val = QLabel("–")
            val.setObjectName("WertGross" if (big_first and r == 0) else "Wert")
            val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            g.addWidget(lab, r, 0)
            g.addWidget(val, r, 1)
            self.values[key] = val
        g.setColumnStretch(1, 1)

    def set(self, key: str, text: str, color: str | None = None):
        lab = self.values[key]
        lab.setText(text)
        lab.setStyleSheet(f"color: {color};" if color else "")


def hbox(*widgets, spacing=8, margins=(0, 0, 0, 0)):
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(*margins)
    lay.setSpacing(spacing)
    for x in widgets:
        if x == "stretch":
            lay.addStretch(1)
        else:
            lay.addWidget(x)
    return w


def fmt(v, digits=1, unit="", none="–"):
    if v is None:
        return none
    return f"{v:.{digits}f}{(' ' + unit) if unit else ''}"


def cn0_color(cn0):
    if cn0 is None or cn0 <= 0:
        return theme.LINIE
    if cn0 >= 40:
        return theme.GRUEN
    if cn0 >= 30:
        return theme.TEAL
    if cn0 >= 22:
        return theme.AMBER
    return theme.ROT
