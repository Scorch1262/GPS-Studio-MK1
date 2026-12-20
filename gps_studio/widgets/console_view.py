"""Paket-Konsole (Rohdaten) mit Filter, Pause und Sendefeld."""
from __future__ import annotations

import datetime as dt
import html

from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
                               QPushButton, QVBoxLayout, QWidget)

from .. import theme


class ConsoleView(QWidget):
    def __init__(self, controller, parent=None):
        super().__init__(parent)
        self.ctl = controller
        self._seen = 0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(8)
        bar = QHBoxLayout()
        bar.addWidget(QLabel("Anzeige:"))
        self.filter = QComboBox()
        for t in ("Alles", "Nur NMEA", "Nur UBX / Antworten", "Nur Gesendetes", "Nur Fehler"):
            self.filter.addItem(t)
        bar.addWidget(self.filter)
        self.name_filter = QLineEdit()
        self.name_filter.setPlaceholderText("Textfilter, z. B. GGA oder GSV")
        self.name_filter.setMaximumWidth(240)
        bar.addWidget(self.name_filter)
        self.pause = QCheckBox("Anhalten")
        self.scroll = QCheckBox("Automatisch scrollen")
        self.scroll.setChecked(True)
        self.stamp = QCheckBox("Zeitstempel")
        self.stamp.setChecked(True)
        for w in (self.pause, self.scroll, self.stamp):
            bar.addWidget(w)
        bar.addStretch(1)
        b = QPushButton("Leeren")
        b.clicked.connect(self.clear)
        bar.addWidget(b)
        lay.addLayout(bar)
        self.text = QPlainTextEdit()
        self.text.setObjectName("Konsole")
        self.text.setReadOnly(True)
        self.text.setMaximumBlockCount(5000)
        lay.addWidget(self.text, 1)
        send = QHBoxLayout()
        self.cmd = QLineEdit()
        self.cmd.setPlaceholderText("Befehl senden, z. B. $PUBX,40,GLL,0,0,0,0,0,0  (Prüfsumme wird ergänzt)")
        self.cmd.returnPressed.connect(self._send)
        self.hex = QCheckBox("Hex (UBX-Bytes)")
        btn = QPushButton("Senden")
        btn.setObjectName("Primaer")
        btn.clicked.connect(self._send)
        send.addWidget(self.cmd, 1)
        send.addWidget(self.hex)
        send.addWidget(btn)
        lay.addLayout(send)
        self._cursor = self.text.textCursor()

    def clear(self):
        self.text.clear()

    def _send(self):
        t = self.cmd.text().strip()
        if not t:
            return
        if self.hex.isChecked():
            try:
                data = bytes.fromhex(t.replace("0x", "").replace(",", " "))
            except ValueError:
                self.text.appendPlainText("! Ungültige Hex-Eingabe")
                return
            self.ctl.send(data)
        else:
            self.ctl.send_nmea(t)
        self.cmd.clear()

    def _match(self, direction, text, ok):
        f = self.filter.currentIndex()
        if f == 1 and (not text.startswith("$")):
            return False
        if f == 2 and not text.startswith("[UBX]"):
            return False
        if f == 3 and direction != "tx":
            return False
        if f == 4 and ok:
            return False
        nf = self.name_filter.text().strip().upper()
        if nf and nf not in text.upper():
            return False
        return True

    def refresh(self):
        if self.pause.isChecked():
            self._seen = self.ctl.log_seq
            return
        new = [e for e in self.ctl.log if e[0] > self._seen]
        if not new:
            return
        self._seen = new[-1][0]
        out = []
        for seq, ts, d, text, ok in new[-400:]:
            if not self._match(d, text, ok):
                continue
            col = theme.TEXT
            if d == "tx":
                col = theme.AMBER
            elif not ok:
                col = theme.ROT
            elif text.startswith("[UBX]"):
                col = theme.BLAU
            prefix = ""
            if self.stamp.isChecked():
                prefix = dt.datetime.fromtimestamp(ts).strftime("%H:%M:%S.%f")[:-3] + "  "
            arrow = "→ " if d == "tx" else "  "
            out.append(f'<span style="color:{theme.TEXT_GEDAEMPFT}">{prefix}</span>'
                       f'<span style="color:{col}">{arrow}{html.escape(text)}</span>')
        if out:
            self.text.appendHtml("<br>".join(out))
            if self.scroll.isChecked():
                sb = self.text.verticalScrollBar()
                sb.setValue(sb.maximum())
