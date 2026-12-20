"""Farbpalette und Stylesheet im Design der eigenen Dashboards (dunkel, Teal/Amber)."""
from __future__ import annotations

import sys

FENSTER = "#14171C"
FELD = "#0F1216"
KARTE = "#181C22"
KARTE_HOVER = "#1E232B"
LINIE = "#262B33"
TEXT = "#E6E9EE"
TEXT_GEDAEMPFT = "#8A92A0"
TEAL = "#35D0BA"
TEAL_DUNKEL = "#2AA897"
AMBER = "#FFB84D"
ROT = "#FF5C5C"
GRUEN = "#5BD67A"
BLAU = "#5DA9FF"
LILA = "#B48CFF"
AUSWAHL = "#1D4943"
DUNKEL_SCHRIFT = "#0B0D10"

# Farben je Satellitensystem
SYSTEM_FARBEN = {
    "GPS": "#35D0BA", "GLONASS": "#FF7A59", "Galileo": "#5DA9FF",
    "BeiDou": "#FFB84D", "QZSS": "#B48CFF", "SBAS": "#8A92A0", "NavIC": "#E86AB0",
}

SCHRIFT = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"
MONO = "Consolas" if sys.platform == "win32" else "DejaVu Sans Mono"

STYLESHEET = f"""
* {{ font-family: "{SCHRIFT}"; font-size: 10pt; color: {TEXT}; }}
QMainWindow, QWidget#Hauptflaeche, QDialog {{ background: {FENSTER}; }}
QToolTip {{ background: {KARTE}; color: {TEXT}; border: 1px solid {LINIE};
    padding: 4px 6px; border-radius: 4px; }}

QFrame#Kopf {{ background: {KARTE}; border-bottom: 1px solid {LINIE}; }}
QLabel#Titel {{ font-size: 13pt; font-weight: 600; letter-spacing: 0.5px; }}
QLabel#Untertitel {{ color: {TEXT_GEDAEMPFT}; }}
QLabel#Punkt {{ color: {TEAL}; font-size: 14pt; }}
QLabel#Chip {{ color: {TEXT_GEDAEMPFT}; background: {FELD}; border: 1px solid {LINIE};
    border-radius: 10px; padding: 2px 10px; font-size: 9pt; }}
QLabel#ChipAktiv {{ color: {TEAL}; background: {AUSWAHL}; border: 1px solid {TEAL_DUNKEL};
    border-radius: 10px; padding: 2px 10px; font-size: 9pt; }}
QLabel#ChipArbeit {{ color: {AMBER}; background: #2A2418; border: 1px solid #5A4520;
    border-radius: 10px; padding: 2px 10px; font-size: 9pt; }}
QLabel#ChipFehler {{ color: {ROT}; background: #2A1A1A; border: 1px solid #5A2A2A;
    border-radius: 10px; padding: 2px 10px; font-size: 9pt; }}

QFrame#Karte {{ background: {KARTE}; border: 1px solid {LINIE}; border-radius: 10px; }}
QLabel#KartenTitel {{ color: {TEXT_GEDAEMPFT}; font-size: 8pt; font-weight: 600;
    letter-spacing: 1px; }}
QLabel#Gedaempft {{ color: {TEXT_GEDAEMPFT}; font-size: 9pt; }}
QLabel#Hinweis {{ color: {AMBER}; font-size: 9pt; }}
QLabel#Wert {{ color: {TEXT}; font-size: 11pt; font-weight: 600; }}
QLabel#WertGross {{ color: {TEAL}; font-size: 15pt; font-weight: 600; }}

QPushButton {{ background: {FELD}; border: 1px solid {LINIE}; border-radius: 6px;
    padding: 6px 12px; }}
QPushButton:hover {{ border-color: {TEAL}; color: {TEAL}; }}
QPushButton:pressed {{ background: {AUSWAHL}; }}
QPushButton:disabled {{ color: #4A515C; border-color: {LINIE}; }}
QPushButton:checked {{ background: {AUSWAHL}; border-color: {TEAL}; color: {TEAL}; }}
QPushButton#Primaer {{ background: {TEAL}; color: {DUNKEL_SCHRIFT}; border: 1px solid {TEAL};
    font-weight: 600; }}
QPushButton#Primaer:hover {{ background: #4FE0CB; color: {DUNKEL_SCHRIFT}; }}
QPushButton#Primaer:pressed {{ background: {TEAL_DUNKEL}; }}
QPushButton#Gefahr {{ border-color: #5A2A2A; color: {ROT}; }}
QPushButton#Gefahr:hover {{ border-color: {ROT}; }}
QPushButton#Aufnahme:checked {{ background: #2A1A1A; border-color: {ROT}; color: {ROT}; }}

QToolButton {{ background: {FELD}; border: 1px solid {LINIE}; border-radius: 6px; padding: 5px 9px; }}
QToolButton:hover {{ border-color: {TEAL}; color: {TEAL}; }}
QToolButton:checked {{ background: {AUSWAHL}; border-color: {TEAL}; color: {TEAL}; }}

QTabWidget::pane {{ border: none; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ background: transparent; color: {TEXT_GEDAEMPFT}; padding: 9px 18px;
    border: none; border-bottom: 2px solid transparent; font-weight: 600; }}
QTabBar::tab:hover {{ color: {TEXT}; }}
QTabBar::tab:selected {{ color: {TEAL}; border-bottom: 2px solid {TEAL}; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{
    background: {FELD}; border: 1px solid {LINIE}; border-radius: 6px; padding: 5px 8px;
    selection-background-color: {AUSWAHL}; selection-color: {TEAL}; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {{ border-color: {TEAL_DUNKEL}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {KARTE}; border: 1px solid {LINIE};
    selection-background-color: {AUSWAHL}; selection-color: {TEAL}; outline: none; }}
QPlainTextEdit#Konsole {{ font-family: "{MONO}"; font-size: 9pt; background: {FELD}; }}

QCheckBox {{ spacing: 7px; }}
QCheckBox::indicator {{ width: 15px; height: 15px; border: 1px solid {LINIE};
    border-radius: 4px; background: {FELD}; }}
QCheckBox::indicator:checked {{ background: {TEAL}; border-color: {TEAL}; }}
QCheckBox::indicator:hover {{ border-color: {TEAL}; }}

QSlider::groove:horizontal {{ height: 4px; background: {LINIE}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {TEAL_DUNKEL}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {TEAL}; width: 14px; height: 14px; margin: -6px 0;
    border-radius: 7px; }}

QTableView, QTreeView, QListView {{ background: {FELD}; alternate-background-color: #12161B;
    border: 1px solid {LINIE}; border-radius: 8px; gridline-color: {LINIE};
    selection-background-color: {AUSWAHL}; selection-color: {TEAL}; outline: none; }}
QHeaderView::section {{ background: {KARTE}; color: {TEXT_GEDAEMPFT}; border: none;
    border-bottom: 1px solid {LINIE}; border-right: 1px solid {LINIE}; padding: 5px 8px;
    font-weight: 600; font-size: 9pt; }}
QTableCornerButton::section {{ background: {KARTE}; border: none; }}

QSplitter::handle {{ background: {FENSTER}; }}
QSplitter::handle:horizontal {{ width: 8px; }}
QSplitter::handle:vertical {{ height: 8px; }}

QStatusBar {{ background: {KARTE}; border-top: 1px solid {LINIE}; color: {TEXT_GEDAEMPFT}; }}
QStatusBar QLabel {{ color: {TEXT_GEDAEMPFT}; font-size: 9pt; }}

QScrollBar:vertical {{ background: {FENSTER}; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {LINIE}; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {TEAL_DUNKEL}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: {FENSTER}; height: 10px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: {LINIE}; border-radius: 5px; min-width: 30px; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}

QMessageBox {{ background: {FENSTER}; }}
QMenu {{ background: {KARTE}; border: 1px solid {LINIE}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 4px; }}
QMenu::item:selected {{ background: {AUSWAHL}; color: {TEAL}; }}
QMenu::separator {{ height: 1px; background: {LINIE}; margin: 4px 6px; }}
"""


def dunkle_titelleiste(fenster) -> None:
    """Schaltet unter Windows 10/11 die dunkle Titelleiste ein."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        hwnd = int(fenster.winId())
        wert = ctypes.c_int(1)
        for attribut in (20, 19):
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, attribut, ctypes.byref(wert), ctypes.sizeof(wert)) == 0:
                break
        farbe = ctypes.c_int(0x001C1714)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(farbe), ctypes.sizeof(farbe))
    except Exception:
        pass
