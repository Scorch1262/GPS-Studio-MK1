"""NMEA-0183-Parser und GNSS-Zustandsmodell (ohne Qt-Abhängigkeit)."""
from __future__ import annotations

import datetime as dt
import math
import re
import time
from dataclasses import dataclass, field
from typing import Optional

TALKERS = {
    "GP": "GPS", "GL": "GLONASS", "GA": "Galileo", "GB": "BeiDou", "BD": "BeiDou",
    "GQ": "QZSS", "GI": "NavIC", "GN": "Multi-GNSS", "PU": "u-blox", "PM": "MediaTek",
}

SENTENCE_INFO = {
    "GGA": "Fix-Daten (Position, Höhe, Qualität, HDOP)",
    "RMC": "Empfohlene Mindestdaten (Position, Geschwindigkeit, Kurs, Datum)",
    "GSA": "DOP und aktive Satelliten",
    "GSV": "Sichtbare Satelliten (Elevation, Azimut, C/N0)",
    "GLL": "Geografische Position",
    "VTG": "Kurs und Geschwindigkeit über Grund",
    "ZDA": "Zeit und Datum",
    "GST": "Fehlerstatistik der Positionsbestimmung",
    "GBS": "Satelliten-Fehlererkennung (RAIM)",
    "GRS": "Satelliten-Residuen",
    "TXT": "Textmeldung des Empfängers",
    "GNS": "GNSS-Fix-Daten",
    "DTM": "Geodätisches Datum",
    "HDT": "Wahre Richtung",
    "THS": "Wahre Richtung und Status",
    "ROT": "Drehrate",
    "VLW": "Doppler-Wasserdistanz",
    "PUBX": "u-blox-proprietär",
    "PMTK": "MediaTek-proprietär",
}

FIX_QUALITY = {
    0: "Kein Fix", 1: "GPS (SPS)", 2: "DGPS", 3: "PPS", 4: "RTK Fixed",
    5: "RTK Float", 6: "Geschätzt (DR)", 7: "Manuell", 8: "Simulation",
}

NAV_MODE = {"1": "Kein Fix", "2": "2D", "3": "3D"}
POS_MODE = {"N": "Kein Fix", "A": "Autonom", "D": "Differenziell", "E": "Geschätzt (DR)",
            "F": "RTK Float", "R": "RTK Fixed", "M": "Manuell", "S": "Simulator"}

# Signal-ID je Konstellation (NMEA 4.10) -> Bandname
SIGNAL_NAMES = {
    "GP": {"1": "L1 C/A", "6": "L2 CL", "5": "L2 CM", "8": "L5 I", "7": "L5 Q"},
    "GL": {"1": "L1 OF", "3": "L2 OF"},
    "GA": {"7": "E1", "2": "E5a", "3": "E5b", "5": "E6"},
    "GB": {"1": "B1I", "3": "B1C", "5": "B2a", "B": "B2I"},
    "BD": {"1": "B1I", "3": "B1C", "5": "B2a", "B": "B2I"},
    "GQ": {"1": "L1 C/A", "5": "L2C", "7": "L5"},
}


def checksum(body: str) -> int:
    c = 0
    for ch in body:
        c ^= ord(ch)
    return c


def make_sentence(body: str) -> str:
    return f"${body}*{checksum(body):02X}\r\n"


def _f(s: str) -> Optional[float]:
    try:
        return float(s) if s != "" else None
    except ValueError:
        return None


def _i(s: str) -> Optional[int]:
    try:
        return int(s) if s != "" else None
    except ValueError:
        return None


def parse_latlon(val: str, hemi: str) -> Optional[float]:
    """ddmm.mmmm / dddmm.mmmm + N/S/E/W -> Dezimalgrad."""
    if not val or not hemi:
        return None
    try:
        v = float(val)
    except ValueError:
        return None
    deg = int(v // 100)
    minutes = v - deg * 100
    res = deg + minutes / 60.0
    if hemi in ("S", "W"):
        res = -res
    return res


def parse_time(s: str) -> Optional[dt.time]:
    if not s or len(s) < 6:
        return None
    try:
        hh, mm = int(s[0:2]), int(s[2:4])
        sec = float(s[4:])
        us = int(round((sec - int(sec)) * 1e6))
        return dt.time(hh, mm, int(sec), min(us, 999999))
    except ValueError:
        return None


def parse_date(s: str) -> Optional[dt.date]:
    if not s or len(s) != 6:
        return None
    try:
        yy = int(s[4:6])
        year = 2000 + yy if yy < 80 else 1900 + yy
        return dt.date(year, int(s[2:4]), int(s[0:2]))
    except ValueError:
        return None


@dataclass
class Sentence:
    raw: str
    talker: str = ""
    kind: str = ""
    fields: list = field(default_factory=list)
    valid: bool = False
    checksum_ok: bool = False
    has_checksum: bool = False
    stamp: float = 0.0

    @property
    def name(self) -> str:
        return f"{self.talker}{self.kind}"


_SENT_RE = re.compile(r"^\$([^*]+)(?:\*([0-9A-Fa-f]{2}))?\s*$")


def split_sentence(line: str) -> Sentence:
    """Zerlegt eine NMEA-Zeile und prüft die Prüfsumme."""
    line = line.strip()
    s = Sentence(raw=line, stamp=time.time())
    m = _SENT_RE.match(line)
    if not m:
        return s
    body, cs = m.group(1), m.group(2)
    parts = body.split(",")
    head = parts[0]
    s.fields = parts[1:]
    if head.startswith("P"):
        if head.startswith("PUBX"):
            s.talker, s.kind = "P", "UBX"
        elif head.startswith("PMTK"):
            s.talker, s.kind = "P", "MTK"
        else:
            s.talker, s.kind = "P", head[1:]
    elif len(head) >= 5:
        s.talker, s.kind = head[:2], head[2:]
    else:
        return s
    if cs is not None:
        s.has_checksum = True
        s.checksum_ok = checksum(body) == int(cs, 16)
    s.valid = (not s.has_checksum) or s.checksum_ok
    return s


@dataclass
class SatInfo:
    system: str
    prn: int
    elev: Optional[int] = None
    azim: Optional[int] = None
    cn0: Optional[int] = None
    signal: str = ""
    used: bool = False
    stamp: float = 0.0

    @property
    def key(self):
        return (self.system, self.prn, self.signal)

    @property
    def label(self) -> str:
        prefix = {"GPS": "G", "GLONASS": "R", "Galileo": "E", "BeiDou": "C",
                  "QZSS": "J", "NavIC": "I", "SBAS": "S"}.get(self.system, "?")
        return f"{prefix}{self.prn:02d}"


def system_from_prn(talker: str, prn: int) -> str:
    """Konstellation aus Talker und PRN/SV-Nummer (NMEA-Nummerierung) ableiten."""
    base = {"GP": "GPS", "GL": "GLONASS", "GA": "Galileo", "GB": "BeiDou",
            "BD": "BeiDou", "GQ": "QZSS", "GI": "NavIC"}.get(talker)
    if base:
        if base == "GPS" and 33 <= prn <= 64:
            return "SBAS"
        if base == "GPS" and prn >= 193:
            return "QZSS"
        return base
    if talker == "GN" or talker == "":
        if 1 <= prn <= 32:
            return "GPS"
        if 33 <= prn <= 64:
            return "SBAS"
        if 65 <= prn <= 96:
            return "GLONASS"
        if 193 <= prn <= 202:
            return "QZSS"
        if 201 <= prn <= 237:
            return "BeiDou"
        if 301 <= prn <= 336:
            return "Galileo"
    return "GPS"


def normalize_prn(system: str, prn: int) -> int:
    """NMEA-PRN auf die übliche Anzeige-Nummer je System umrechnen."""
    if system == "GLONASS" and 65 <= prn <= 96:
        return prn - 64
    if system == "SBAS" and 33 <= prn <= 64:
        return prn + 87
    if system == "QZSS" and prn >= 193:
        return prn - 192
    if system == "BeiDou" and prn >= 201:
        return prn - 200
    if system == "Galileo" and prn >= 301:
        return prn - 300
    return prn


@dataclass
class GnssState:
    """Zusammengefasster aktueller Zustand des Empfängers."""
    lat: Optional[float] = None
    lon: Optional[float] = None
    alt: Optional[float] = None          # m über MSL
    geoid_sep: Optional[float] = None
    speed_kn: Optional[float] = None
    speed_kmh: Optional[float] = None
    course: Optional[float] = None
    mag_var: Optional[float] = None
    utc_time: Optional[dt.time] = None
    utc_date: Optional[dt.date] = None
    fix_quality: int = 0
    nav_mode: str = "1"                  # 1 kein, 2 2D, 3 3D
    pos_mode: str = "N"
    rmc_valid: bool = False
    sats_used: Optional[int] = None
    hdop: Optional[float] = None
    vdop: Optional[float] = None
    pdop: Optional[float] = None
    hdop_gsa: Optional[float] = None
    age_diff: Optional[float] = None
    lat_err: Optional[float] = None
    lon_err: Optional[float] = None
    alt_err: Optional[float] = None
    rms: Optional[float] = None
    sats: dict = field(default_factory=dict)       # key -> SatInfo
    used_prns: dict = field(default_factory=dict)  # system -> set(prn)
    last_fix_time: float = 0.0
    text_messages: list = field(default_factory=list)
    counts: dict = field(default_factory=dict)
    bad_checksums: int = 0
    total: int = 0

    @property
    def has_fix(self) -> bool:
        return self.lat is not None and self.lon is not None and (
            self.fix_quality > 0 or self.rmc_valid)

    @property
    def fix_text(self) -> str:
        if not self.has_fix:
            return "Kein Fix"
        mode = {"2": "2D", "3": "3D"}.get(self.nav_mode, "")
        q = FIX_QUALITY.get(self.fix_quality, "")
        if self.fix_quality == 0 and self.rmc_valid:
            q = POS_MODE.get(self.pos_mode, "Fix")
        return f"{mode} {q}".strip()

    @property
    def utc_datetime(self) -> Optional[dt.datetime]:
        if self.utc_time and self.utc_date:
            return dt.datetime.combine(self.utc_date, self.utc_time, tzinfo=dt.timezone.utc)
        return None


class NmeaDecoder:
    """Nimmt NMEA-Zeilen entgegen und pflegt den GnssState."""

    def __init__(self):
        self.state = GnssState()
        self._gsv_seen: dict = {}
        self._gsa_used: dict = {}

    def reset(self):
        self.__init__()

    def feed(self, line: str) -> Sentence:
        s = split_sentence(line)
        st = self.state
        st.total += 1
        if not s.valid:
            if s.has_checksum:
                st.bad_checksums += 1
            return s
        st.counts[s.name] = st.counts.get(s.name, 0) + 1
        h = getattr(self, f"_on_{s.kind}", None)
        if h:
            try:
                h(s)
            except (IndexError, ValueError):
                pass
        return s

    # ---- Handler -------------------------------------------------
    def _set_pos(self, lat, lon):
        if lat is not None and lon is not None:
            self.state.lat, self.state.lon = lat, lon
            self.state.last_fix_time = time.time()

    def _on_GGA(self, s: Sentence):
        f, st = s.fields, self.state
        st.utc_time = parse_time(f[0]) or st.utc_time
        q = _i(f[5]) or 0
        st.fix_quality = q
        if q > 0:
            self._set_pos(parse_latlon(f[1], f[2]), parse_latlon(f[3], f[4]))
        st.sats_used = _i(f[6])
        st.hdop = _f(f[7])
        st.alt = _f(f[8])
        st.geoid_sep = _f(f[10]) if len(f) > 10 else None
        st.age_diff = _f(f[12]) if len(f) > 12 else None

    def _on_RMC(self, s: Sentence):
        f, st = s.fields, self.state
        st.utc_time = parse_time(f[0]) or st.utc_time
        st.rmc_valid = f[1] == "A"
        if st.rmc_valid:
            self._set_pos(parse_latlon(f[2], f[3]), parse_latlon(f[4], f[5]))
        st.speed_kn = _f(f[6])
        st.speed_kmh = st.speed_kn * 1.852 if st.speed_kn is not None else None
        st.course = _f(f[7])
        st.utc_date = parse_date(f[8]) or st.utc_date
        mv = _f(f[9]) if len(f) > 9 else None
        if mv is not None and len(f) > 10 and f[10] == "W":
            mv = -mv
        st.mag_var = mv
        if len(f) > 11 and f[11]:
            st.pos_mode = f[11]

    def _on_GLL(self, s: Sentence):
        f = s.fields
        if len(f) > 5 and f[5] == "A":
            self._set_pos(parse_latlon(f[0], f[1]), parse_latlon(f[2], f[3]))
        self.state.utc_time = parse_time(f[4]) or self.state.utc_time

    def _on_GNS(self, s: Sentence):
        f, st = s.fields, self.state
        st.utc_time = parse_time(f[0]) or st.utc_time
        mode = f[5] if len(f) > 5 else ""
        if mode and any(c not in "N" for c in mode):
            self._set_pos(parse_latlon(f[1], f[2]), parse_latlon(f[3], f[4]))
            st.pos_mode = next((c for c in mode if c != "N"), "N")
        st.sats_used = _i(f[6]) if len(f) > 6 else st.sats_used
        st.hdop = _f(f[7]) if len(f) > 7 else st.hdop
        if len(f) > 8:
            st.alt = _f(f[8]) if _f(f[8]) is not None else st.alt

    def _on_VTG(self, s: Sentence):
        f, st = s.fields, self.state
        c = _f(f[0])
        if c is not None:
            st.course = c
        kn, kmh = _f(f[4]) if len(f) > 4 else None, _f(f[6]) if len(f) > 6 else None
        if kn is not None:
            st.speed_kn = kn
        if kmh is not None:
            st.speed_kmh = kmh

    def _on_ZDA(self, s: Sentence):
        f, st = s.fields, self.state
        st.utc_time = parse_time(f[0]) or st.utc_time
        try:
            st.utc_date = dt.date(int(f[3]), int(f[2]), int(f[1]))
        except (ValueError, IndexError):
            pass

    def _on_GSA(self, s: Sentence):
        f, st = s.fields, self.state
        st.nav_mode = f[1] or "1"
        prns = [int(x) for x in f[2:14] if x.isdigit()]
        st.pdop, st.hdop_gsa, st.vdop = _f(f[14]), _f(f[15]), _f(f[16])
        if st.hdop is None:
            st.hdop = st.hdop_gsa
        system_id = f[17] if len(f) > 17 else ""
        sysname = {"1": "GPS", "2": "GLONASS", "3": "Galileo", "4": "BeiDou",
                   "5": "QZSS", "6": "NavIC"}.get(system_id)
        used = set()
        for p in prns:
            sy = sysname or system_from_prn(s.talker, p)
            used.add((sy, normalize_prn(sy, p)))
        key = sysname or s.talker
        self._gsa_used[key] = used
        # Gesamtmenge neu berechnen
        allused = set().union(*self._gsa_used.values()) if self._gsa_used else set()
        for sat in st.sats.values():
            sat.used = (sat.system, sat.prn) in allused

    def _on_GSV(self, s: Sentence):
        f, st = s.fields, self.state
        total_msgs, msg_no = _i(f[0]), _i(f[1])
        if total_msgs is None or msg_no is None:
            return
        # optionale Signal-ID am Ende (NMEA 4.10): Felder nach 3 + 4*n
        body = f[3:]
        sig_id = ""
        if len(body) % 4 == 1:
            sig_id = body[-1]
            body = body[:-1]
        sig_name = SIGNAL_NAMES.get(s.talker, {}).get(sig_id, sig_id)
        gkey = (s.talker, sig_id)
        if msg_no == 1:
            self._gsv_seen[gkey] = set()
        allused = set().union(*self._gsa_used.values()) if self._gsa_used else set()
        for i in range(0, len(body) - 3, 4):
            prn = _i(body[i])
            if prn is None:
                continue
            sysn = system_from_prn(s.talker, prn)
            prn_n = normalize_prn(sysn, prn)
            sat = SatInfo(system=sysn, prn=prn_n, elev=_i(body[i + 1]), azim=_i(body[i + 2]),
                          cn0=_i(body[i + 3]), signal=sig_name, stamp=time.time())
            sat.used = (sysn, prn_n) in allused
            st.sats[sat.key] = sat
            self._gsv_seen.setdefault(gkey, set()).add(sat.key)
        if msg_no == total_msgs:
            # veraltete Satelliten dieses Talkers/Signals entfernen
            seen = self._gsv_seen.get(gkey, set())
            sysname = {"GP": "GPS", "GL": "GLONASS", "GA": "Galileo", "GB": "BeiDou",
                       "BD": "BeiDou", "GQ": "QZSS", "GI": "NavIC"}.get(s.talker)
            for k in list(st.sats.keys()):
                sat = st.sats[k]
                if k in seen:
                    continue
                if sat.signal == sig_name and (sysname is None or sat.system == sysname
                                               or (sysname == "GPS" and sat.system == "SBAS")):
                    del st.sats[k]

    def _on_GST(self, s: Sentence):
        f, st = s.fields, self.state
        st.rms = _f(f[1])
        st.lat_err, st.lon_err, st.alt_err = _f(f[5]), _f(f[6]), _f(f[7])

    def _on_TXT(self, s: Sentence):
        f = s.fields
        if len(f) >= 4:
            msg = f[3]
            self.state.text_messages.append(msg)
            del self.state.text_messages[:-50]

    def _on_UBX(self, s: Sentence):
        f, st = s.fields, self.state
        if not f:
            return
        if f[0] == "00" and len(f) > 18:       # PUBX,00 Positionsdaten
            st.utc_time = parse_time(f[1]) or st.utc_time
            self._set_pos(parse_latlon(f[2], f[3]), parse_latlon(f[4], f[5]))
            st.alt = _f(f[6]) if _f(f[6]) is not None else st.alt
            st.hdop, st.vdop = _f(f[15]), _f(f[16])


# ---- Hilfsfunktionen für die Anzeige --------------------------------
def format_dm(value: Optional[float], is_lat: bool) -> str:
    if value is None:
        return "–"
    hemi = ("N" if value >= 0 else "S") if is_lat else ("E" if value >= 0 else "W")
    v = abs(value)
    d = int(v)
    m = (v - d) * 60
    return f"{d:02d}° {m:07.4f}' {hemi}" if is_lat else f"{d:03d}° {m:07.4f}' {hemi}"


def format_dms(value: Optional[float], is_lat: bool) -> str:
    if value is None:
        return "–"
    hemi = ("N" if value >= 0 else "S") if is_lat else ("E" if value >= 0 else "W")
    v = abs(value)
    d = int(v)
    m = int((v - d) * 60)
    sec = (v - d - m / 60) * 3600
    return f"{d}° {m:02d}' {sec:05.2f}\" {hemi}"


def maidenhead(lat: float, lon: float) -> str:
    lon += 180.0
    lat += 90.0
    A = ord("A")
    s = chr(A + int(lon // 20)) + chr(A + int(lat // 10))
    s += str(int((lon % 20) // 2)) + str(int(lat % 10))
    s += chr(A + int((lon % 2) * 12)).lower() + chr(A + int((lat % 1) * 24)).lower()
    return s


def haversine(lat1, lon1, lat2, lon2) -> float:
    R = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(min(1.0, math.sqrt(a)))


def utm(lat: float, lon: float) -> str:
    """UTM-Koordinate (WGS84) als Text."""
    a, f = 6378137.0, 1 / 298.257223563
    k0 = 0.9996
    zone = int((lon + 180) // 6) + 1
    lon0 = math.radians((zone - 1) * 6 - 180 + 3)
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    phi, lam = math.radians(lat), math.radians(lon)
    N = a / math.sqrt(1 - e2 * math.sin(phi) ** 2)
    T = math.tan(phi) ** 2
    C = ep2 * math.cos(phi) ** 2
    A_ = math.cos(phi) * (lam - lon0)
    M = a * ((1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256) * phi
             - (3 * e2 / 8 + 3 * e2 ** 2 / 32 + 45 * e2 ** 3 / 1024) * math.sin(2 * phi)
             + (15 * e2 ** 2 / 256 + 45 * e2 ** 3 / 1024) * math.sin(4 * phi)
             - (35 * e2 ** 3 / 3072) * math.sin(6 * phi))
    x = k0 * N * (A_ + (1 - T + C) * A_ ** 3 / 6
                  + (5 - 18 * T + T ** 2 + 72 * C - 58 * ep2) * A_ ** 5 / 120) + 500000.0
    y = k0 * (M + N * math.tan(phi) * (A_ ** 2 / 2 + (5 - T + 9 * C + 4 * C ** 2) * A_ ** 4 / 24
              + (61 - 58 * T + T ** 2 + 600 * C - 330 * ep2) * A_ ** 6 / 720))
    if lat < 0:
        y += 10000000.0
    bands = "CDEFGHJKLMNPQRSTUVWXX"
    band = bands[int((lat + 80) // 8)] if -80 <= lat <= 84 else "Z"
    return f"{zone}{band} {x:.0f} E {y:.0f} N"
