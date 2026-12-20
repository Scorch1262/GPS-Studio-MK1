"""Konfiguration (wie u-center 'Configuration View'): Messrate, Nachrichten, Baudrate, Neustart ..."""
from __future__ import annotations

from PySide6.QtWidgets import (QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from .. import ubx
from ..sources import BAUD_RATES
from .common import Card

PRESETS = [
    ("u-blox: GLL aus ($PUBX,40)", "$PUBX,40,GLL,0,0,0,0,0,0"),
    ("u-blox: GSV ein ($PUBX,40)", "$PUBX,40,GSV,0,1,0,0,0,0"),
    ("u-blox: Positionsdaten PUBX,00 einmal abfragen", "$PUBX,00"),
    ("u-blox: Satellitenstatus PUBX,03 abfragen", "$PUBX,03"),
    ("MediaTek: Hotstart (PMTK101)", "$PMTK101"),
    ("MediaTek: Warmstart (PMTK102)", "$PMTK102"),
    ("MediaTek: Kaltstart (PMTK103)", "$PMTK103"),
    ("MediaTek: Messrate 200 ms (PMTK220)", "$PMTK220,200"),
    ("MediaTek: Messrate 1000 ms (PMTK220)", "$PMTK220,1000"),
    ("MediaTek: Firmware-Version abfragen (PMTK605)", "$PMTK605"),
]


class ConfigView(QWidget):
    def __init__(self, controller, parent=None):
        super().__init__(parent)
        self.ctl = controller
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 12, 12, 12)
        note = QLabel("Die Befehle der Karten unten arbeiten mit u-blox-Empfängern (UBX-Protokoll). "
                      "Andere Chipsätze können über die Befehlszeile bzw. die Vorlagen konfiguriert werden. "
                      "Antworten des Empfängers (ACK/NAK) erscheinen rechts und in der Konsole.")
        note.setObjectName("Hinweis")
        note.setWordWrap(True)
        outer.addWidget(note)
        row = QHBoxLayout()
        outer.addLayout(row, 1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        host = QWidget()
        col = QVBoxLayout(host)
        col.setContentsMargins(0, 0, 8, 0)
        col.setSpacing(12)
        scroll.setWidget(host)
        row.addWidget(scroll, 3)

        # --- Empfängerinfo
        c = Card("Empfänger")
        r = QHBoxLayout()
        b = QPushButton("Version abfragen (UBX-MON-VER)")
        b.clicked.connect(lambda: self.ctl.send(ubx.poll(0x0A, 0x04), "UBX-MON-VER (Abfrage)"))
        r.addWidget(b)
        r.addStretch(1)
        c.lay.addLayout(r)
        self.ver = QLabel("–")
        self.ver.setObjectName("Wert")
        self.ver.setWordWrap(True)
        c.add(self.ver)
        col.addWidget(c)

        # --- Messrate
        c = Card("Messrate")
        r = QHBoxLayout()
        self.rate = QComboBox()
        for t, ms in (("0,2 Hz (5 s)", 5000), ("0,5 Hz (2 s)", 2000), ("1 Hz", 1000), ("2 Hz", 500),
                      ("4 Hz", 250), ("5 Hz", 200), ("10 Hz", 100), ("18 Hz", 56), ("20 Hz", 50)):
            self.rate.addItem(t, ms)
        self.rate.setCurrentIndex(2)
        b = QPushButton("Setzen")
        b.setObjectName("Primaer")
        b.clicked.connect(lambda: self.ctl.send(ubx.cfg_rate(self.rate.currentData()),
                                                f"UBX-CFG-RATE {self.rate.currentText()}"))
        r.addWidget(self.rate)
        r.addWidget(b)
        r.addStretch(1)
        c.lay.addLayout(r)
        hint = QLabel("Höhere Raten brauchen eine ausreichende Baudrate (ab 5 Hz mit mehreren Systemen mind. 38400, besser 115200).")
        hint.setObjectName("Gedaempft")
        hint.setWordWrap(True)
        c.add(hint)
        col.addWidget(c)

        # --- NMEA-Nachrichten
        c = Card("NMEA-Nachrichten ein/aus")
        g = QGridLayout()
        self.msg_checks = {}
        for i, name in enumerate(ubx.NMEA_MSGS):
            cb = QCheckBox(name)
            cb.setChecked(name in ("GGA", "RMC", "GSA", "GSV", "VTG", "GLL"))
            g.addWidget(cb, i // 4, i % 4)
            self.msg_checks[name] = cb
        c.lay.addLayout(g)
        r = QHBoxLayout()
        b = QPushButton("Auswahl anwenden")
        b.setObjectName("Primaer")
        b.clicked.connect(self._apply_msgs)
        b2 = QPushButton("Nur Basis (GGA, RMC, GSA, GSV)")
        b2.clicked.connect(lambda: [cb.setChecked(n in ("GGA", "RMC", "GSA", "GSV")) for n, cb in self.msg_checks.items()])
        b3 = QPushButton("Alle")
        b3.clicked.connect(lambda: [cb.setChecked(True) for cb in self.msg_checks.values()])
        for x in (b, b2, b3):
            r.addWidget(x)
        r.addStretch(1)
        c.lay.addLayout(r)
        col.addWidget(c)

        # --- Baudrate
        c = Card("Baudrate des Empfängers (UART1)")
        r = QHBoxLayout()
        self.baud = QComboBox()
        for bd in BAUD_RATES:
            self.baud.addItem(str(bd), bd)
        self.baud.setCurrentText("115200")
        b = QPushButton("Empfänger umstellen und mitwechseln")
        b.clicked.connect(self._set_baud)
        r.addWidget(self.baud)
        r.addWidget(b)
        r.addStretch(1)
        c.lay.addLayout(r)
        col.addWidget(c)

        # --- Dynamikmodell
        c = Card("Dynamikmodell")
        r = QHBoxLayout()
        self.dyn = QComboBox()
        for t in ubx.DYN_MODELS:
            self.dyn.addItem(t, ubx.DYN_MODELS[t])
        self.dyn.setCurrentIndex(0)
        b = QPushButton("Setzen")
        b.clicked.connect(lambda: self.ctl.send(ubx.cfg_nav5_dyn_model(self.dyn.currentData()),
                                                f"UBX-CFG-NAV5 {self.dyn.currentText()}"))
        r.addWidget(self.dyn)
        r.addWidget(b)
        r.addStretch(1)
        c.lay.addLayout(r)
        col.addWidget(c)

        # --- Neustart / Speichern
        c = Card("Neustart und Speicher")
        r = QHBoxLayout()
        for name, mask in ubx.RESET_MASKS.items():
            b = QPushButton(name)
            b.clicked.connect(lambda _=False, n=name, m=mask: self._reset(n, m))
            r.addWidget(b)
        r.addStretch(1)
        c.lay.addLayout(r)
        r = QHBoxLayout()
        b = QPushButton("Konfiguration speichern (BBR/Flash)")
        b.clicked.connect(lambda: self.ctl.send(ubx.cfg_cfg(True), "UBX-CFG-CFG (speichern)"))
        b2 = QPushButton("Werkseinstellungen laden")
        b2.setObjectName("Gefahr")
        b2.clicked.connect(self._factory)
        r.addWidget(b)
        r.addWidget(b2)
        r.addStretch(1)
        c.lay.addLayout(r)
        col.addWidget(c)

        # --- eigene Befehle
        c = Card("Eigener Befehl / Vorlagen")
        r = QHBoxLayout()
        self.preset = QComboBox()
        self.preset.addItem("Vorlage wählen …", "")
        for t, v in PRESETS:
            self.preset.addItem(t, v)
        self.preset.currentIndexChanged.connect(lambda: self.cmd.setText(self.preset.currentData() or self.cmd.text()))
        r.addWidget(self.preset, 1)
        c.lay.addLayout(r)
        r = QHBoxLayout()
        self.cmd = QLineEdit()
        self.cmd.setPlaceholderText("$PUBX,40,GLL,0,0,0,0,0,0   oder   $PMTK220,200")
        b = QPushButton("Senden")
        b.setObjectName("Primaer")
        b.clicked.connect(lambda: self.cmd.text().strip() and self.ctl.send_nmea(self.cmd.text()))
        r.addWidget(self.cmd, 1)
        r.addWidget(b)
        c.lay.addLayout(r)
        col.addWidget(c)
        col.addStretch(1)

        # Antworten
        right = Card("Antworten des Empfängers")
        self.answers = QPlainTextEdit()
        self.answers.setObjectName("Konsole")
        self.answers.setReadOnly(True)
        right.add(self.answers, 1)
        row.addWidget(right, 2)
        self.ctl.ubxReceived.connect(self._answer)

    def _answer(self, text: str):
        self.answers.appendPlainText(text)

    def _apply_msgs(self):
        for name, cb in self.msg_checks.items():
            cls, mid = ubx.NMEA_MSGS[name]
            self.ctl.send(ubx.cfg_msg_all_ports(cls, mid, 1 if cb.isChecked() else 0),
                          f"UBX-CFG-MSG NMEA-{name} {'ein' if cb.isChecked() else 'aus'}")

    def _set_baud(self):
        bd = self.baud.currentData()
        if self.ctl.send(ubx.cfg_prt_uart(bd), f"UBX-CFG-PRT UART1 {bd} Baud"):
            src = self.ctl.source
            if hasattr(src, "set_baud"):
                import time
                time.sleep(0.15)
                src.set_baud(bd)
                self.ctl.status.emit(f"Baudrate auf {bd} umgestellt", "ok")

    def _reset(self, name, mask):
        if QMessageBox.question(self, name, f"{name} des Empfängers auslösen?") == QMessageBox.StandardButton.Yes:
            self.ctl.send(ubx.cfg_rst(mask, 2), f"UBX-CFG-RST {name}")
            self.ctl.reset_data()

    def _factory(self):
        if QMessageBox.warning(self, "Werkseinstellungen",
                               "Alle gespeicherten Einstellungen des Empfängers werden auf Werkszustand "
                               "zurückgesetzt (Baudrate kann sich ändern). Fortfahren?",
                               QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) \
                == QMessageBox.StandardButton.Yes:
            self.ctl.send(ubx.cfg_cfg(False), "UBX-CFG-CFG (Werkseinstellungen)")

    def refresh(self):
        self.ver.setText(self.ctl.version_text or "– (noch nicht abgefragt)")
