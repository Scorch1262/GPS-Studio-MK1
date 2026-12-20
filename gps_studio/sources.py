"""Datenquellen: serielle Schnittstelle, Simulator, Log-Wiedergabe, Baudraten-Suche."""
from __future__ import annotations

import re
import struct
import threading
import time

from PySide6.QtCore import QThread, Signal

from . import ubx
from .nmea import split_sentence
from .simulator import Simulator

BAUD_RATES = [4800, 9600, 19200, 38400, 57600, 115200, 230400, 460800, 921600]


def list_ports():
    try:
        from serial.tools import list_ports as lp
        return [(p.device, "" if (p.description or "") in ("n/a", "") else p.description) for p in sorted(lp.comports(), key=lambda x: x.device)]
    except Exception:
        return []


class BaseSource(QThread):
    data = Signal(bytes)
    error = Signal(str)
    info = Signal(str)

    def __init__(self):
        super().__init__()
        self._stop = threading.Event()

    def stop(self):
        self._stop.set()
        self.wait(2500)

    def write(self, payload: bytes) -> bool:
        return False


class SerialSource(BaseSource):
    def __init__(self, port: str, baud: int):
        super().__init__()
        self.port, self.baud = port, baud
        self._ser = None
        self._wlock = threading.Lock()

    def write(self, payload: bytes) -> bool:
        with self._wlock:
            if self._ser is None:
                return False
            try:
                self._ser.write(payload)
                self._ser.flush()
                return True
            except Exception as e:  # noqa: BLE001
                self.error.emit(f"Senden fehlgeschlagen: {e}")
                return False

    def set_baud(self, baud: int):
        with self._wlock:
            if self._ser is not None:
                self._ser.baudrate = baud
                self.baud = baud

    def run(self):
        import serial
        try:
            self._ser = serial.Serial(self.port, self.baud, timeout=0.1)
        except Exception as e:  # noqa: BLE001
            self.error.emit(f"{self.port} konnte nicht geöffnet werden: {e}")
            return
        self.info.emit(f"{self.port} @ {self.baud} Baud geöffnet")
        try:
            while not self._stop.is_set():
                try:
                    n = self._ser.in_waiting
                    chunk = self._ser.read(n if n else 1)
                except Exception as e:  # noqa: BLE001
                    self.error.emit(f"Verbindung verloren: {e}")
                    break
                if chunk:
                    self.data.emit(bytes(chunk))
        finally:
            with self._wlock:
                try:
                    self._ser.close()
                except Exception:  # noqa: BLE001
                    pass
                self._ser = None


class SimSource(BaseSource):
    """Demo-Empfänger; antwortet auf einfache UBX-Befehle, damit die Konfiguration testbar ist."""

    def __init__(self):
        super().__init__()
        self.sim = Simulator()
        self.rate_hz = 1.0
        self._tx = []
        self._lock = threading.Lock()
        self._off = set()

    def write(self, payload: bytes) -> bool:
        with self._lock:
            self._tx.append(payload)
        return True

    def _handle_tx(self):
        with self._lock:
            tx, self._tx = self._tx, []
        out = bytearray()
        for p in tx:
            parser = ubx.UbxParser()
            for kind, item in parser.feed(p):
                if kind != "ubx":
                    continue
                cls, mid, pl = item
                if cls == 0x0A and mid == 0x04:  # MON-VER
                    sw = b"EXT CORE 1.00 (SIM)".ljust(30, b"\0")
                    hw = b"00190000".ljust(10, b"\0")
                    ext = b"PROTVER=34.00".ljust(30, b"\0") + b"GPS;GLO;GAL;BDS".ljust(30, b"\0")
                    out += ubx.frame(0x0A, 0x04, sw + hw + ext)
                elif cls == 0x06:
                    if mid == 0x08 and len(pl) >= 2:
                        ms = struct.unpack_from("<H", pl)[0]
                        self.rate_hz = max(0.1, min(25.0, 1000.0 / max(ms, 40)))
                        self.info.emit(f"Simulator: Messrate {self.rate_hz:.2f} Hz")
                    if mid == 0x01 and len(pl) >= 3 and pl[0] == 0xF0:
                        names = {v[1]: k for k, v in ubx.NMEA_MSGS.items()}
                        n = names.get(pl[1])
                        if n:
                            (self._off.discard if pl[2] else self._off.add)(n)
                    if pl:  # Befehle mit Nutzdaten bestätigen (reine Abfragen ohne Payload nicht)
                        out += ubx.frame(0x05, 0x01, bytes((cls, mid)))
        if out:
            self.data.emit(bytes(out))

    def run(self):
        self.info.emit("Demo-Empfänger gestartet (simulierte Daten)")
        nxt = time.time()
        while not self._stop.is_set():
            self._handle_tx()
            now = time.time()
            if now >= nxt:
                lines = self.sim.step(1.0 / self.rate_hz)
                lines = [ln for ln in lines if ln[3:6] not in self._off]
                self.data.emit("".join(lines).encode("ascii"))
                nxt = now + 1.0 / self.rate_hz
            time.sleep(0.02)


_TIME_RE = re.compile(rb"^\$[A-Z]{2}(?:GGA|RMC|GNS|GLL|ZDA),(\d{6}(?:\.\d+)?)")


class PlaybackSource(BaseSource):
    progress = Signal(int, int)
    finished_playback = Signal()

    def __init__(self, path: str, speed: float = 1.0, loop: bool = False):
        super().__init__()
        self.path = path
        self.speed = speed
        self.loop = loop
        self.paused = False
        self._seek = None

    def seek(self, fraction: float):
        self._seek = max(0.0, min(1.0, fraction))

    @staticmethod
    def _secs(tok: bytes) -> float:
        return int(tok[0:2]) * 3600 + int(tok[2:4]) * 60 + float(tok[4:])

    def run(self):
        try:
            with open(self.path, "rb") as f:
                raw = f.read()
        except OSError as e:
            self.error.emit(f"Datei nicht lesbar: {e}")
            return
        lines = [ln for ln in raw.replace(b"\r\n", b"\n").split(b"\n") if ln.strip()]
        total = len(lines)
        self.info.emit(f"Wiedergabe: {self.path} ({total} Zeilen)")
        i = 0
        last_t = None
        while not self._stop.is_set():
            if self._seek is not None:
                i = int(self._seek * total)
                self._seek = None
                last_t = None
            if self.paused:
                time.sleep(0.05)
                continue
            if i >= total:
                if self.loop:
                    i, last_t = 0, None
                    continue
                self.finished_playback.emit()
                break
            batch = []
            wait = 0.0
            while i < total:
                ln = lines[i]
                m = _TIME_RE.match(ln)
                if m:
                    try:
                        t = self._secs(m.group(1))
                    except ValueError:
                        t = None
                    if t is not None:
                        if last_t is not None and t != last_t:
                            if batch:
                                break  # neue Epoche: erst Batch senden
                            d = t - last_t
                            wait = d if 0 < d < 5 else 1.0
                        last_t = t
                batch.append(ln + b"\r\n")
                i += 1
            if batch:
                self.data.emit(b"".join(batch))
                self.progress.emit(i, total)
            end = time.time() + wait / max(self.speed, 0.01)
            while time.time() < end and not self._stop.is_set() and self._seek is None:
                time.sleep(0.01)


class AutoBaudThread(QThread):
    """Probiert Baudraten durch und meldet die erste mit gültigen NMEA-/UBX-Daten."""
    trying = Signal(int)
    result = Signal(int)

    def __init__(self, port: str):
        super().__init__()
        self.port = port
        self._abort = False

    def abort(self):
        self._abort = True

    def run(self):
        import serial
        order = [9600, 115200, 38400, 4800, 57600, 19200, 230400, 460800, 921600]
        for baud in order:
            if self._abort:
                break
            self.trying.emit(baud)
            try:
                ser = serial.Serial(self.port, baud, timeout=0.2)
            except Exception:  # noqa: BLE001
                continue
            try:
                end = time.time() + 2.2
                buf = bytearray()
                while time.time() < end and not self._abort:
                    buf += ser.read(512)
                    good = 0
                    for ln in bytes(buf).split(b"\n"):
                        if ln.startswith(b"$") and split_sentence(ln.decode("ascii", "ignore")).checksum_ok:
                            good += 1
                    if good >= 2 or buf.count(b"\xb5\x62") >= 2:
                        self.result.emit(baud)
                        return
            finally:
                ser.close()
        self.result.emit(0)
