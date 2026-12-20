"""Hauptfenster von GPS-Studio-MK1."""
from __future__ import annotations

import datetime as dt
import os

from PySide6.QtCore import QByteArray, Qt, QTimer
from PySide6.QtGui import QAction, QIcon, QKeySequence
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QMainWindow,
                               QMessageBox, QPushButton, QScrollArea, QSlider, QSplitter,
                               QTabWidget, QVBoxLayout, QWidget)

from . import APP_NAME, __version__, theme
from .core import Controller
from .export import save_track
from .mapdata import MapData
from .resources import resource_path
from .settings import Settings
from .sources import AutoBaudThread, BAUD_RATES, list_ports
from .widgets.chart_view import ChartPage
from .widgets.common import Card
from .widgets.config_view import ConfigView
from .widgets.console_view import ConsoleView
from .widgets.data_panel import DataPanel
from .widgets.map_view import MapView
from .widgets.messages_view import MessagesView
from .widgets.sky_view import SatTable, SignalBars, SkyView


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = Settings()
        self.setWindowTitle(f"{APP_NAME}  v{__version__}")
        icon = resource_path("data/icon.png")
        if os.path.exists(icon):
            self.setWindowIcon(QIcon(icon))
        avail = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1480, avail.width() - 40), min(900, avail.height() - 60))
        self.ctl = Controller(self.settings)
        self.mapdata = MapData()
        self._autobaud = None

        root = QWidget()
        root.setObjectName("Hauptflaeche")
        self.setCentralWidget(root)
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(self._build_header())
        v.addWidget(self._build_playbar())

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        v.addWidget(self.tabs, 1)
        self._build_overview()
        self.sat_page = self._build_sat_page()
        self.msg_view = MessagesView(self.ctl)
        self.console = ConsoleView(self.ctl)
        self.chart_page = ChartPage(self.ctl)
        self.cfg_view = ConfigView(self.ctl)
        self.tabs.addTab(self.overview, "Übersicht")
        self.tabs.addTab(self.sat_page, "Satelliten")
        self.tabs.addTab(self.msg_view, "Nachrichten")
        self.tabs.addTab(self.console, "Konsole")
        self.tabs.addTab(self.chart_page, "Diagramme")
        self.tabs.addTab(self.cfg_view, "Konfiguration")
        self.tabs.setCurrentIndex(int(self.settings.get("tab", 0)))

        self._build_menu()
        self._build_status()
        self.ctl.stateChanged.connect(self._refresh)
        self.ctl.connectionChanged.connect(self._conn_changed)
        self.ctl.status.connect(self._on_status)
        self.ctl.playbackProgress.connect(self._playback_progress)
        self.refresh_ports()
        g = self.settings.get("geometry")
        if g:
            self.restoreGeometry(QByteArray.fromBase64(g.encode()))
        self._conn_changed("getrennt")
        self._refresh()
        self._slow = QTimer(self)
        self._slow.timeout.connect(self._refresh)
        self._slow.start(1000)

    # ---- Aufbau ----------------------------------------------------------------
    def _build_header(self):
        kopf = QFrame()
        kopf.setObjectName("Kopf")
        h = QHBoxLayout(kopf)
        h.setContentsMargins(16, 10, 16, 10)
        h.setSpacing(10)
        dot = QLabel("●")
        dot.setObjectName("Punkt")
        h.addWidget(dot)
        t = QLabel(APP_NAME)
        t.setObjectName("Titel")
        h.addWidget(t)
        s = QLabel(f"v{__version__}  ·  NMEA-/UBX-Analyse")
        s.setObjectName("Untertitel")
        h.addWidget(s)
        h.addSpacing(18)

        self.port = QComboBox()
        self.port.setEditable(True)
        self.port.setMinimumWidth(230)
        self.port.setToolTip("Serielle Schnittstelle des GPS-Moduls (z. B. COM3 oder /dev/ttyUSB0)")
        h.addWidget(self.port)
        b = QPushButton("⟳")
        b.setToolTip("Schnittstellen neu suchen")
        b.setFixedWidth(36)
        b.clicked.connect(self.refresh_ports)
        h.addWidget(b)
        self.baud = QComboBox()
        for bd in BAUD_RATES:
            self.baud.addItem(f"{bd}", bd)
        self.baud.setCurrentText(str(self.settings.get("baud", 9600)))
        self.baud.setToolTip("Baudrate (UART)")
        h.addWidget(self.baud)
        self.b_auto = QPushButton("Auto")
        self.b_auto.setToolTip("Baudrate automatisch erkennen")
        self.b_auto.clicked.connect(self._auto_baud)
        h.addWidget(self.b_auto)
        self.b_conn = QPushButton("Verbinden")
        self.b_conn.setObjectName("Primaer")
        self.b_conn.clicked.connect(self._toggle_connect)
        h.addWidget(self.b_conn)
        self.b_demo = QPushButton("Demo")
        self.b_demo.setToolTip("Simulierten Empfänger starten (ohne Hardware)")
        self.b_demo.clicked.connect(self._demo)
        h.addWidget(self.b_demo)
        b = QPushButton("Log öffnen …")
        b.setToolTip("Aufgezeichnete NMEA-Datei abspielen")
        b.clicked.connect(self._open_log)
        h.addWidget(b)
        self.b_rec = QPushButton("● Aufnahme")
        self.b_rec.setObjectName("Aufnahme")
        self.b_rec.setCheckable(True)
        self.b_rec.setToolTip("Rohdaten in eine Datei aufzeichnen")
        self.b_rec.clicked.connect(self._toggle_rec)
        h.addWidget(self.b_rec)
        h.addStretch(1)
        self.chip_conn = QLabel("Getrennt")
        self.chip_fix = QLabel("Kein Fix")
        self.chip_sat = QLabel("Sat 0")
        for c in (self.chip_conn, self.chip_fix, self.chip_sat):
            c.setObjectName("Chip")
            h.addWidget(c)
        return kopf

    def _build_playbar(self):
        self.playbar = QFrame()
        self.playbar.setObjectName("Karte")
        h = QHBoxLayout(self.playbar)
        h.setContentsMargins(16, 6, 16, 6)
        self.b_pause = QPushButton("❚❚ Pause")
        self.b_pause.setCheckable(True)
        self.b_pause.clicked.connect(self._pause)
        h.addWidget(self.b_pause)
        h.addWidget(QLabel("Tempo:"))
        self.speed = QComboBox()
        for t, v in (("0,5×", 0.5), ("1×", 1.0), ("2×", 2.0), ("5×", 5.0), ("10×", 10.0), ("50×", 50.0)):
            self.speed.addItem(t, v)
        self.speed.setCurrentIndex(1)
        self.speed.currentIndexChanged.connect(self._speed)
        h.addWidget(self.speed)
        self.seek = QSlider(Qt.Orientation.Horizontal)
        self.seek.setRange(0, 1000)
        self.seek.sliderReleased.connect(lambda: self._seek(self.seek.value() / 1000.0))
        h.addWidget(self.seek, 1)
        self.play_lbl = QLabel("")
        self.play_lbl.setObjectName("Gedaempft")
        h.addWidget(self.play_lbl)
        self.playbar.hide()
        return self.playbar

    def _build_overview(self):
        self.overview = QWidget()
        lay = QHBoxLayout(self.overview)
        lay.setContentsMargins(12, 12, 12, 12)
        sp = QSplitter(Qt.Orientation.Horizontal)
        lay.addWidget(sp)
        self.data_panel = DataPanel(self.ctl, self.mapdata, self.settings)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(self.data_panel)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sc.setMinimumWidth(310)
        sc.setMaximumWidth(380)
        sp.addWidget(sc)
        self.map = MapView(self.ctl, self.mapdata, self.settings)
        mc = Card()
        mc.lay.setContentsMargins(2, 2, 2, 2)
        mc.add(self.map, 1)
        sp.addWidget(mc)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(10)
        c = Card("Himmelsansicht")
        self.sky_small = SkyView(self.ctl)
        c.add(self.sky_small, 1)
        rl.addWidget(c, 3)
        c = Card("Signalstärke  C/N0 [dB-Hz]")
        self.bars_small = SignalBars(self.ctl)
        c.add(self.bars_small, 1)
        rl.addWidget(c, 2)
        right.setMinimumWidth(300)
        right.setMaximumWidth(400)
        sp.addWidget(right)
        sp.setStretchFactor(1, 1)
        sp.setSizes([330, 800, 340])
        self.map.cursorMoved.connect(lambda la, lo: None)
        self.map.center_on_position()

    def _build_sat_page(self):
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(12)
        left = QVBoxLayout()
        c = Card("Himmelsansicht")
        self.sky = SkyView(self.ctl)
        c.add(self.sky, 1)
        left.addWidget(c, 3)
        c = Card("Signalstärke  C/N0 [dB-Hz]")
        self.bars = SignalBars(self.ctl)
        c.add(self.bars, 1)
        left.addWidget(c, 2)
        lay.addLayout(left, 3)
        c = Card("Satellitentabelle")
        self.sat_table = SatTable(self.ctl)
        c.add(self.sat_table, 1)
        hint = QLabel("Gefüllt = für die Lösung verwendet, Umriss = sichtbar aber ungenutzt. "
                      "Mehrere Frequenzbänder desselben Satelliten werden in den Grafiken zusammengefasst.")
        hint.setObjectName("Gedaempft")
        hint.setWordWrap(True)
        c.add(hint)
        lay.addWidget(c, 2)
        return w

    def _build_menu(self):
        mb = self.menuBar()
        mb.setStyleSheet(f"QMenuBar {{ background: {theme.KARTE}; }} QMenuBar::item:selected {{ background: {theme.AUSWAHL}; }}")
        m = mb.addMenu("&Datei")
        for text, slot, key in (("Log abspielen …", self._open_log, "Ctrl+O"),
                                ("Aufnahme starten/stoppen", lambda: self.b_rec.click(), "Ctrl+R"),
                                ("Track exportieren (GPX/KML/CSV/GeoJSON) …", self._export_track, "Ctrl+E"),
                                ("Karte als Bild speichern …", self._save_map, "Ctrl+S")):
            a = QAction(text, self)
            a.setShortcut(QKeySequence(key))
            a.triggered.connect(slot)
            m.addAction(a)
        m.addSeparator()
        a = QAction("Beenden", self)
        a.triggered.connect(self.close)
        m.addAction(a)
        m = mb.addMenu("&Hilfe")
        a = QAction("Über GPS-Studio-MK1", self)
        a.triggered.connect(self._about)
        m.addAction(a)

    def _build_status(self):
        sb = self.statusBar()
        self.st_msg = QLabel("Bereit")
        sb.addWidget(self.st_msg, 1)
        self.st_right = QLabel("")
        sb.addPermanentWidget(self.st_right)
        self.map.cursorMoved.connect(
            lambda la, lo: self.st_right.setText(f"Cursor {la:.5f}°, {lo:.5f}°"))

    # ---- Verbindung ----------------------------------------------------------------
    def refresh_ports(self):
        cur = self.port.currentText() or self.settings.get("port", "")
        self.port.clear()
        for dev, desc in list_ports():
            self.port.addItem(f"{dev}  –  {desc}" if desc else dev, dev)
        if cur:
            for i in range(self.port.count()):
                if self.port.itemData(i) == cur or self.port.itemText(i).startswith(cur):
                    self.port.setCurrentIndex(i)
                    break
            else:
                self.port.setEditText(cur)

    def _port_name(self) -> str:
        d = self.port.currentData()
        txt = self.port.currentText().strip()
        if d and txt.startswith(str(d)):
            return str(d)
        return txt.split("  –")[0].strip()

    def _toggle_connect(self):
        if self.ctl.connected:
            self.ctl.disconnect_source()
            return
        port = self._port_name()
        if not port:
            QMessageBox.information(self, "Verbinden", "Bitte zuerst eine serielle Schnittstelle wählen "
                                    "(oder 'Demo' bzw. 'Log öffnen' benutzen).")
            return
        try:
            baud = int(self.baud.currentText())
        except ValueError:
            baud = 9600
        self.settings["port"], self.settings["baud"] = port, baud
        self.ctl.connect_serial(port, baud)

    def _demo(self):
        if self.ctl.mode == "demo":
            self.ctl.disconnect_source()
        else:
            self.ctl.connect_demo()
            self.map.b_follow.setChecked(True)
            self.map._follow = True
            self.map.set_view_deg(50.9413, 6.9583, 12.0)

    def _auto_baud(self):
        port = self._port_name()
        if not port:
            return
        if self._autobaud and self._autobaud.isRunning():
            self._autobaud.abort()
            return
        self.ctl.disconnect_source()
        self._autobaud = AutoBaudThread(port)
        self._autobaud.trying.connect(lambda b: self._on_status(f"Teste {b} Baud …", "info"))
        self._autobaud.result.connect(self._auto_done)
        self.b_auto.setText("Abbrechen")
        self._autobaud.start()

    def _auto_done(self, baud):
        self.b_auto.setText("Auto")
        if baud:
            self.baud.setCurrentText(str(baud))
            self._on_status(f"Baudrate erkannt: {baud}", "ok")
        else:
            self._on_status("Keine Daten gefunden - Verkabelung, Baudrate und TX/RX prüfen", "warn")

    def _open_log(self):
        path, _ = QFileDialog.getOpenFileName(self, "NMEA-Log abspielen", self.settings.get("last_dir", ""),
                                              "NMEA-Logs (*.nmea *.txt *.log *.ubx *.gps);;Alle Dateien (*)")
        if path:
            self.settings["last_dir"] = os.path.dirname(path)
            self.ctl.play_file(path, self.speed.currentData())
            self.map._follow = True
            self.map.b_follow.setChecked(True)

    def _pause(self, on):
        if hasattr(self.ctl.source, "paused"):
            self.ctl.source.paused = on
            self.b_pause.setText("▶ Weiter" if on else "❚❚ Pause")

    def _speed(self):
        if hasattr(self.ctl.source, "speed"):
            self.ctl.source.speed = self.speed.currentData()

    def _seek(self, f):
        if hasattr(self.ctl.source, "seek"):
            self.ctl.source.seek(f)

    def _playback_progress(self, i, total):
        if not self.seek.isSliderDown():
            self.seek.setValue(int(1000 * i / max(total, 1)))
        self.play_lbl.setText(f"{i} / {total}")

    def _toggle_rec(self, on):
        if on:
            name = dt.datetime.now().strftime("gps_%Y%m%d_%H%M%S.nmea")
            path, _ = QFileDialog.getSaveFileName(self, "Aufzeichnung speichern",
                                                  os.path.join(self.settings.get("last_dir", ""), name),
                                                  "NMEA-Log (*.nmea *.txt *.log)")
            if not path:
                self.b_rec.setChecked(False)
                return
            self.settings["last_dir"] = os.path.dirname(path)
            try:
                self.ctl.start_recording(path)
            except OSError as e:
                QMessageBox.warning(self, "Aufnahme", str(e))
                self.b_rec.setChecked(False)
        else:
            self.ctl.stop_recording()

    def _export_track(self):
        if not self.ctl.track:
            QMessageBox.information(self, "Export", "Es gibt noch keinen Track.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Track exportieren", self.settings.get("last_dir", "") + "/track.gpx",
            "GPX (*.gpx);;KML (*.kml);;CSV (*.csv);;GeoJSON (*.geojson)")
        if path:
            save_track(self.ctl.track, path)
            self._on_status(f"Track gespeichert: {path}", "ok")

    def _save_map(self):
        path, _ = QFileDialog.getSaveFileName(self, "Karte speichern", "karte.png", "PNG (*.png)")
        if path:
            self.map.grab().save(path)
            self._on_status(f"Kartenbild gespeichert: {path}", "ok")

    def _about(self):
        QMessageBox.information(
            self, "Über", f"<b>{APP_NAME}</b> v{__version__}<br><br>"
            "NMEA-/UBX-Analyse für GPS-Module im Stil von u-blox u-center.<br>"
            "Offline-Karte: Natural Earth (gemeinfrei, naturalearthdata.com).<br><br>"
            "Tastatur: Karte – Mausrad = Zoom, ziehen = verschieben, Leertaste = Position folgen.")

    # ---- Anzeige ----------------------------------------------------------------
    def _conn_changed(self, mode: str):
        names = {"getrennt": ("Getrennt", "Chip"), "seriell": (f"Seriell {self.port.currentText().split('  ')[0]}", "ChipAktiv"),
                 "demo": ("Demo-Modus", "ChipArbeit"), "wiedergabe": ("Wiedergabe", "ChipArbeit")}
        t, o = names.get(mode, ("?", "Chip"))
        self.chip_conn.setText(t)
        self._restyle(self.chip_conn, o)
        self.b_conn.setText("Trennen" if mode == "seriell" else "Verbinden")
        self.b_demo.setText("Demo beenden" if mode == "demo" else "Demo")
        self.playbar.setVisible(mode == "wiedergabe")
        if mode == "wiedergabe":
            self.b_pause.setChecked(False)
            self.b_pause.setText("❚❚ Pause")
        self.b_conn.setEnabled(mode in ("getrennt", "seriell"))
        self._refresh()

    @staticmethod
    def _restyle(label: QLabel, name: str):
        label.setObjectName(name)
        label.style().unpolish(label)
        label.style().polish(label)

    def _on_status(self, text: str, kind: str):
        color = {"ok": theme.GRUEN, "warn": theme.AMBER, "error": theme.ROT}.get(kind, theme.TEXT_GEDAEMPFT)
        self.st_msg.setText(f'<span style="color:{color}">{text}</span>')
        if kind == "error":
            self.b_rec.setChecked(self.ctl.recording)

    def _refresh(self):
        st = self.ctl.state
        if st.has_fix:
            self.chip_fix.setText(st.fix_text)
            self._restyle(self.chip_fix, "ChipAktiv" if st.nav_mode == "3" or st.fix_quality > 0 else "ChipArbeit")
        else:
            self.chip_fix.setText("Kein Fix" if self.ctl.connected else "Kein Signal")
            self._restyle(self.chip_fix, "ChipFehler" if self.ctl.connected else "Chip")
        used = st.sats_used
        vis = len({(s.system, s.prn) for s in st.sats.values()})
        self.chip_sat.setText(f"Sat {used if used is not None else '–'}/{vis}")
        self._restyle(self.chip_sat, "ChipAktiv" if (used or 0) >= 4 else "Chip")
        self.data_panel.refresh()
        cur = self.tabs.currentWidget()
        self.map.update()
        self.sky_small.update()
        self.bars_small.update()
        if cur is self.sat_page:
            self.sky.update()
            self.bars.update()
            self.sat_table.refresh()
        elif cur is self.msg_view:
            self.msg_view.refresh()
        elif cur is self.console:
            self.console.refresh()
        elif cur is self.chart_page:
            self.chart_page.refresh()
        elif cur is self.cfg_view:
            self.cfg_view.refresh()
        if self.ctl.recording:
            self.st_msg.setText(f'<span style="color:{theme.ROT}">● Aufnahme: {self.ctl.rec_bytes / 1024:.1f} KB → {self.ctl.rec_path}</span>')

    def closeEvent(self, e):
        self.settings["geometry"] = bytes(self.saveGeometry().toBase64()).decode()
        self.settings["tab"] = self.tabs.currentIndex()
        self.settings.save()
        self.ctl.stop_recording()
        self.ctl.disconnect_source()
        super().closeEvent(e)


def _selftest(app, result_path: str | None) -> int:
    """Startet das Fenster unsichtbar, prüft Kartendaten + Demo-Empfang (für den CI-Test der exe)."""
    import time
    msgs, ok = [], True
    try:
        w = MainWindow()  # bewusst nicht angezeigt (kein Fensterflackern beim Test)
        w.ctl.connect_demo()
        end = time.time() + 3.0
        while time.time() < end:
            app.processEvents()
            time.sleep(0.02)
        st = w.ctl.state
        msgs.append(f"Fix={st.has_fix} Satelliten={len(st.sats)} Zeilen={st.total} falsche_Pruefsummen={st.bad_checksums}")
        msgs.append(f"Karte: {w.mapdata.land.n} Land, {w.mapdata.urban.n} Stadtflaechen, {len(w.mapdata.places)} Orte")
        img = w.map.grab()
        ok = st.has_fix and st.bad_checksums == 0 and w.mapdata.urban.n > 1000 and not img.isNull()
        w.ctl.disconnect_source()
        w.close()
    except Exception as e:  # noqa: BLE001
        ok = False
        msgs.append(f"FEHLER: {e!r}")
    text = ("SELFTEST OK" if ok else "SELFTEST FEHLGESCHLAGEN") + "\n" + "\n".join(msgs) + "\n"
    if result_path:
        with open(result_path, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        print(text)
    return 0 if ok else 1


def run():
    import sys
    selftest = "--selftest" in sys.argv
    if selftest and sys.platform != "win32":
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyleSheet(theme.STYLESHEET)
    if selftest:
        i = sys.argv.index("--selftest")
        path = sys.argv[i + 1] if len(sys.argv) > i + 1 else None
        return _selftest(app, path)
    w = MainWindow()
    w.show()
    theme.dunkle_titelleiste(w)
    return app.exec()
