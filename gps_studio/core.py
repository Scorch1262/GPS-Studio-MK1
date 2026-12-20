"""Steuerung: verbindet Datenquelle, Dekoder, Track, Verlauf und Aufzeichnung."""
from __future__ import annotations

import time
from collections import deque

from PySide6.QtCore import QObject, QTimer, Signal

from . import ubx
from .nmea import NmeaDecoder, Sentence, haversine
from .sources import AutoBaudThread, BaseSource, PlaybackSource, SerialSource, SimSource


class Controller(QObject):
    stateChanged = Signal()          # gedrosselt (ca. 10x pro Sekunde)
    sentenceReceived = Signal(object)
    ubxReceived = Signal(str)
    status = Signal(str, str)        # (Text, Art: info|ok|warn|error)
    connectionChanged = Signal(str)  # "getrennt" | "seriell" | "demo" | "wiedergabe"
    playbackProgress = Signal(int, int)

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.decoder = NmeaDecoder()
        self.ubx_parser = ubx.UbxParser()
        self.source: BaseSource | None = None
        self.mode = "getrennt"
        self.track: list = []
        self.history: deque = deque(maxlen=7200)   # je Epoche: Dict
        self.log: deque = deque(maxlen=4000)       # (seq, zeit, richtung, text, ok)
        self.log_seq = 0
        self.last_sentence: dict[str, Sentence] = {}
        self.arrivals: dict[str, deque] = {}
        self.rx_bytes = 0
        self.connect_time = 0.0
        self.ttff: float | None = None
        self.distance_m = 0.0
        self.max_speed = 0.0
        self.paused_log = False
        self._rec = None
        self.rec_path = ""
        self.rec_bytes = 0
        self._dirty = False
        self._last_epoch = None
        self.ubx_log: list[str] = []
        self.version_text = ""
        self.autobaud: AutoBaudThread | None = None
        self.timer = QTimer(self)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self._tick)
        self.timer.start()

    # ---- Verbindung ---------------------------------------------------
    @property
    def state(self):
        return self.decoder.state

    @property
    def connected(self) -> bool:
        return self.source is not None

    def _attach(self, src: BaseSource, mode: str):
        self.disconnect_source()
        self.reset_data()
        self.source = src
        self.mode = mode
        src.data.connect(self._on_data)
        src.error.connect(self._on_error)
        src.info.connect(lambda t: self.status.emit(t, "info"))
        self.connect_time = time.time()
        src.start()
        self.connectionChanged.emit(mode)

    def connect_serial(self, port: str, baud: int):
        self._attach(SerialSource(port, baud), "seriell")

    def connect_demo(self):
        self._attach(SimSource(), "demo")
        self.status.emit("Demo-Modus aktiv - simulierte Fahrt, keine echte Hardware", "info")

    def play_file(self, path: str, speed: float = 1.0, loop: bool = False):
        src = PlaybackSource(path, speed, loop)
        src.progress.connect(self.playbackProgress)
        src.finished_playback.connect(lambda: self.status.emit("Wiedergabe beendet", "ok"))
        self._attach(src, "wiedergabe")

    def disconnect_source(self):
        if self.source is not None:
            src, self.source = self.source, None
            try:
                src.data.disconnect(self._on_data)
            except (RuntimeError, TypeError):
                pass
            src.stop()
        if self.mode != "getrennt":
            self.mode = "getrennt"
            self.connectionChanged.emit("getrennt")

    def reset_data(self):
        self.decoder.reset()
        self.ubx_parser = ubx.UbxParser()
        self.track.clear()
        self.history.clear()
        self.last_sentence.clear()
        self.arrivals.clear()
        self.rx_bytes = 0
        self.ttff = None
        self.distance_m = 0.0
        self.max_speed = 0.0
        self._last_epoch = None
        self.version_text = ""
        self._dirty = True

    def clear_track(self):
        self.track.clear()
        self.distance_m = 0.0
        self.max_speed = 0.0
        self._dirty = True

    def send(self, payload: bytes, label: str = "") -> bool:
        if self.source is None:
            self.status.emit("Nicht verbunden - Befehl nicht gesendet", "warn")
            return False
        ok = self.source.write(payload)
        text = label or " ".join(f"{b:02X}" for b in payload)
        self._append_log("tx", text, ok)
        return ok

    def send_nmea(self, text: str) -> bool:
        text = text.strip()
        if text.startswith("$") and "*" not in text:
            from .nmea import make_sentence
            text = make_sentence(text[1:]).strip()
        return self.send((text + "\r\n").encode("ascii", "replace"), text)

    # ---- Aufzeichnung -------------------------------------------------
    def start_recording(self, path: str):
        self.stop_recording()
        self._rec = open(path, "wb")
        self.rec_path = path
        self.rec_bytes = 0
        self.status.emit(f"Aufzeichnung gestartet: {path}", "ok")

    def stop_recording(self):
        if self._rec:
            self._rec.close()
            self._rec = None
            self.status.emit(f"Aufzeichnung beendet ({self.rec_bytes} Byte)", "ok")

    @property
    def recording(self) -> bool:
        return self._rec is not None

    # ---- Datenverarbeitung ---------------------------------------------
    def _on_error(self, text: str):
        self.status.emit(text, "error")
        if self.source is not None:
            QTimer.singleShot(0, self.disconnect_source)

    def _append_log(self, direction: str, text: str, ok: bool = True):
        self.log_seq += 1
        self.log.append((self.log_seq, time.time(), direction, text, ok))

    def _on_data(self, chunk: bytes):
        self.rx_bytes += len(chunk)
        if self._rec:
            self._rec.write(chunk)
            self.rec_bytes += len(chunk)
        for kind, item in self.ubx_parser.feed(chunk):
            if kind == "nmea":
                self._on_nmea(item)
            else:
                cls, mid, payload = item
                text = ubx.describe(cls, mid, payload)
                self._append_log("rx", "[UBX] " + text, True)
                self.ubx_log.append(text)
                if cls == 0x0A and mid == 0x04:
                    self.version_text = text.replace("UBX-MON-VER: ", "")
                self.ubxReceived.emit(text)
        self._dirty = True

    def _on_nmea(self, line: str):
        s = self.decoder.feed(line)
        self._append_log("rx", line, s.valid)
        name = s.name
        if s.valid and name:
            self.last_sentence[name] = s
            self.arrivals.setdefault(name, deque(maxlen=30)).append(s.stamp)
        self.sentenceReceived.emit(s)
        if s.valid and s.kind in ("GGA", "RMC", "GNS"):
            self._epoch()

    def _epoch(self):
        st = self.state
        if not st.has_fix or st.lat is None:
            return
        if self.ttff is None:
            self.ttff = time.time() - self.connect_time
        key = (st.utc_time,)
        if key == self._last_epoch:
            return
        self._last_epoch = key
        # Zeitstempel: GPS-Zeit (UTC) wenn vorhanden - so stimmen Diagramme auch bei schneller Wiedergabe
        dtm = st.utc_datetime
        ts = dtm.timestamp() if dtm else time.time()
        cn = [s.cn0 for s in st.sats.values() if s.cn0 and s.used]
        self.history.append({
            "t": ts, "alt": st.alt, "speed": st.speed_kmh, "hdop": st.hdop, "pdop": st.pdop,
            "sats": st.sats_used, "cn0": (sum(cn) / len(cn)) if cn else None,
            "visible": len(st.sats)})
        if self.track:
            last = self.track[-1]
            d = haversine(last["lat"], last["lon"], st.lat, st.lon)
            if (st.speed_kmh or 0) > 1.0 and d < 100000:
                self.distance_m += d
        self.track.append({"t": ts, "lat": st.lat, "lon": st.lon, "alt": st.alt,
                           "speed": st.speed_kmh, "course": st.course, "hdop": st.hdop,
                           "sats": st.sats_used})
        mx = self.settings.get("track_max", 100000)
        if len(self.track) > mx:
            del self.track[:len(self.track) - mx]
        if st.speed_kmh:
            self.max_speed = max(self.max_speed, st.speed_kmh)

    def rate_of(self, name: str) -> float:
        a = self.arrivals.get(name)
        if not a or len(a) < 2:
            return 0.0
        span = a[-1] - a[0]
        if time.time() - a[-1] > 5:
            return 0.0
        return (len(a) - 1) / span if span > 0 else 0.0

    def _tick(self):
        if self._dirty:
            self._dirty = False
            self.stateChanged.emit()
