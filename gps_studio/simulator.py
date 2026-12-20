"""Erzeugt realistische NMEA-Daten für den Demo-Modus (ohne Hardware)."""
from __future__ import annotations

import datetime as dt
import math
import random

from .nmea import make_sentence

# Demo-Startpunkt: Köln-Innenstadt (große Stadtfläche in der Offline-Karte)
START = (50.9413, 6.9583)

# (Talker, PRN-Basis) - simulierte Konstellationen
_CONSTELLATIONS = [("GP", list(range(1, 33, 3))), ("GL", [65, 67, 70, 75, 80, 84, 88]),
                   ("GA", [301, 303, 305, 308, 312, 315]), ("GB", [201, 203, 206, 209, 213, 216])]


class Simulator:
    def __init__(self, lat=START[0], lon=START[1], seed=7):
        self.rng = random.Random(seed)
        self.lat, self.lon = lat, lon
        self.heading = 70.0
        self.speed_kmh = 28.0
        self.target_speed = 28.0
        self.alt = 55.0
        self.t = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
        self.step_n = 0
        self.sats = []
        for talker, prns in _CONSTELLATIONS:
            for p in prns:
                self.sats.append({"talker": talker, "prn": p,
                                  "az": self.rng.uniform(0, 360),
                                  "phase": self.rng.uniform(0, math.tau),
                                  "base": self.rng.uniform(30, 48)})

    def _sat_state(self):
        out = []
        for s in self.sats:
            frac = abs(((s["phase"] + self.step_n / 400.0) / math.pi) % 2.0 - 1.0)
            elev = 8 + 78 * frac
            az = (s["az"] + self.step_n * 0.05) % 360
            if elev < 4:
                continue
            cn0 = int(max(12, min(52, s["base"] * (0.55 + 0.45 * math.sin(math.radians(min(90, elev)))) +
                                self.rng.uniform(-2, 2))))
            out.append((s["talker"], s["prn"], int(elev), int(az), cn0))
        return out

    def step(self, dt_s: float = 1.0) -> list[str]:
        """Einen Simulationsschritt ausführen und die NMEA-Zeilen zurückgeben."""
        self.step_n += 1
        self.t += dt.timedelta(seconds=dt_s)
        # Fahrverhalten: sanfte Kurven, gelegentliche Geschwindigkeitsänderung
        if self.step_n % 25 == 0:
            self.target_speed = self.rng.choice([0, 12, 25, 35, 50, 60])
        self.speed_kmh += (self.target_speed - self.speed_kmh) * 0.15
        self.heading = (self.heading + self.rng.uniform(-6, 6) + 2.0 * math.sin(self.step_n / 40.0)) % 360
        d = self.speed_kmh / 3.6 * dt_s
        self.lat += d * math.cos(math.radians(self.heading)) / 111320.0
        self.lon += d * math.sin(math.radians(self.heading)) / (111320.0 * math.cos(math.radians(self.lat)))
        self.alt += self.rng.uniform(-0.3, 0.3)
        sats = self._sat_state()
        used = sats[:12]
        lines = []
        hms = self.t.strftime("%H%M%S") + ".00"
        dmy = self.t.strftime("%d%m%y")
        lat_s, lon_s = self._fmt(self.lat, True), self._fmt(self.lon, False)
        kn = self.speed_kmh / 1.852
        hdop = 0.8 + 0.5 * abs(math.sin(self.step_n / 60.0))
        lines.append(make_sentence(f"GNGGA,{hms},{lat_s},N,{lon_s},E,1,{len(used):02d},{hdop:.2f},{self.alt:.1f},M,47.0,M,,"))
        lines.append(make_sentence(f"GNRMC,{hms},A,{lat_s},N,{lon_s},E,{kn:.2f},{self.heading:.1f},{dmy},,,A,V"))
        lines.append(make_sentence(f"GNVTG,{self.heading:.1f},T,,M,{kn:.2f},N,{self.speed_kmh:.2f},K,A"))
        lines.append(make_sentence(f"GNGLL,{lat_s},N,{lon_s},E,{hms},A,A"))
        lines.append(make_sentence(f"GNZDA,{hms},{self.t.day:02d},{self.t.month:02d},{self.t.year},00,00"))
        lines.append(make_sentence(f"GNGST,{hms},1.5,2.1,1.8,45.0,1.9,1.6,3.4"))
        # GSA je System (u-blox-Stil: Systemkennung am Ende)
        sysid = {"GP": 1, "GL": 2, "GA": 3, "GB": 4}
        for talker, _ in _CONSTELLATIONS:
            prns = [str(p) for t, p, *_ in used if t == talker][:12]
            if not prns:
                continue
            f = prns + [""] * (12 - len(prns))
            lines.append(make_sentence(f"GNGSA,A,3,{','.join(f)},{hdop * 1.6:.2f},{hdop:.2f},{hdop * 1.3:.2f},{sysid[talker]}"))
        # GSV je Talker
        for talker, _ in _CONSTELLATIONS:
            sv = [(p, e, a, c) for t, p, e, a, c in sats if t == talker]
            n_msg = max(1, math.ceil(len(sv) / 4))
            for m in range(n_msg):
                chunk = sv[m * 4:(m + 1) * 4]
                body = f"{talker}GSV,{n_msg},{m + 1},{len(sv):02d}"
                for p, e, a, c in chunk:
                    body += f",{p:02d},{e:02d},{a:03d},{c:02d}"
                lines.append(make_sentence(body))
        return lines

    @staticmethod
    def _fmt(v: float, is_lat: bool) -> str:
        v = abs(v)
        d = int(v)
        m = (v - d) * 60
        return f"{d:02d}{m:09.6f}" if is_lat else f"{d:03d}{m:09.6f}"
