"""UBX-Binärprotokoll (u-blox): Frames bauen und lesen, Befehle für die Konfiguration."""
from __future__ import annotations

import struct
SYNC = b"\xb5\x62"

CLASSES = {0x01: "NAV", 0x02: "RXM", 0x04: "INF", 0x05: "ACK", 0x06: "CFG", 0x0A: "MON",
           0x0B: "AID", 0x0D: "TIM", 0x10: "ESF", 0x13: "MGA", 0x21: "LOG", 0x27: "SEC"}


def checksum(data: bytes) -> bytes:
    a = b = 0
    for x in data:
        a = (a + x) & 0xFF
        b = (b + a) & 0xFF
    return bytes((a, b))


def frame(cls: int, mid: int, payload: bytes = b"") -> bytes:
    body = bytes((cls, mid)) + struct.pack("<H", len(payload)) + payload
    return SYNC + body + checksum(body)


# ---- Befehle ------------------------------------------------------------
def cfg_rate(meas_ms: int, nav_rate: int = 1, time_ref: int = 1) -> bytes:
    return frame(0x06, 0x08, struct.pack("<HHH", meas_ms, nav_rate, time_ref))


def cfg_msg(cls: int, mid: int, rate: int) -> bytes:
    """Nachrichtenrate für den aktuellen Port setzen (Rate je Navigationslösung)."""
    return frame(0x06, 0x01, bytes((cls, mid, rate)))


def cfg_msg_all_ports(cls: int, mid: int, rate: int) -> bytes:
    return frame(0x06, 0x01, bytes((cls, mid, rate, rate, rate, rate, rate, rate)))


def cfg_prt_uart(baud: int, port_id: int = 1, in_mask: int = 0x0007, out_mask: int = 0x0003) -> bytes:
    payload = struct.pack("<BBHIIHHHH", port_id, 0, 0, 0x000008D0, baud, in_mask, out_mask, 0, 0)
    return frame(0x06, 0x00, payload)


def cfg_rst(nav_bbr_mask: int, reset_mode: int = 2) -> bytes:
    return frame(0x06, 0x04, struct.pack("<HBB", nav_bbr_mask, reset_mode, 0))


def cfg_cfg(save: bool = True) -> bytes:
    clear, save_m, load = (0, 0x0000FFFF, 0) if save else (0xFFFF, 0, 0x0000FFFF)
    return frame(0x06, 0x09, struct.pack("<IIIB", clear, save_m, load, 0x17))


def cfg_gnss_poll() -> bytes:
    return frame(0x06, 0x3E)


def poll(cls: int, mid: int) -> bytes:
    return frame(cls, mid)


def cfg_nav5_dyn_model(model: int) -> bytes:
    """Dynamikmodell setzen (0 Portabel, 2 Stationär, 3 Fußgänger, 4 Auto, 6 Luftfahrt...)."""
    payload = bytearray(36)
    struct.pack_into("<H", payload, 0, 0x0001)
    payload[2] = model
    return frame(0x06, 0x24, bytes(payload))


NMEA_MSGS = {  # Name -> (Klasse, ID) für CFG-MSG
    "GGA": (0xF0, 0x00), "GLL": (0xF0, 0x01), "GSA": (0xF0, 0x02), "GSV": (0xF0, 0x03),
    "RMC": (0xF0, 0x04), "VTG": (0xF0, 0x05), "GRS": (0xF0, 0x06), "GST": (0xF0, 0x07),
    "ZDA": (0xF0, 0x08), "GBS": (0xF0, 0x09), "DTM": (0xF0, 0x0A), "GNS": (0xF0, 0x0D),
}

RESET_MASKS = {"Hotstart": 0x0000, "Warmstart": 0x0001, "Kaltstart": 0xFFFF}

DYN_MODELS = {"Portabel (0)": 0, "Stationär (2)": 2, "Fußgänger (3)": 3, "Auto (4)": 4,
              "See (5)": 5, "Luftfahrt <1g (6)": 6, "Luftfahrt <2g (7)": 7, "Luftfahrt <4g (8)": 8}


class UbxParser:
    """Extrahiert UBX-Frames aus einem gemischten NMEA/UBX-Bytestrom."""

    def __init__(self):
        self.buf = bytearray()

    def feed(self, data: bytes):
        """Gibt Liste (kind, payload) zurück: ('nmea', str) oder ('ubx', (cls, id, payload))."""
        self.buf += data
        out = []
        while self.buf:
            b0 = self.buf[0]
            if b0 == 0xB5:
                if len(self.buf) < 2:
                    break
                if self.buf[1] != 0x62:
                    del self.buf[0]
                    continue
                if len(self.buf) < 6:
                    break
                n = struct.unpack_from("<H", self.buf, 4)[0]
                total = 6 + n + 2
                if n > 4096:
                    del self.buf[0]
                    continue
                if len(self.buf) < total:
                    break
                body = bytes(self.buf[2:6 + n])
                ck = bytes(self.buf[6 + n:total])
                del self.buf[:total]
                if checksum(body) == ck:
                    out.append(("ubx", (body[0], body[1], body[4:])))
                continue
            if b0 == 0x24:  # '$'
                idx = self.buf.find(b"\n")
                if idx < 0:
                    if len(self.buf) > 300:
                        del self.buf[0]
                        continue
                    break
                line = bytes(self.buf[:idx + 1])
                del self.buf[:idx + 1]
                out.append(("nmea", line.decode("ascii", "replace").strip()))
                continue
            # Müll überspringen bis zum nächsten Startzeichen
            nxt = len(self.buf)
            for marker in (0x24, 0xB5):
                p = self.buf.find(bytes((marker,)))
                if p >= 0:
                    nxt = min(nxt, p)
            del self.buf[:max(nxt, 1)]
        return out


def describe(cls: int, mid: int, payload: bytes) -> str:
    name = f"{CLASSES.get(cls, hex(cls))}-{mid:02X}"
    if cls == 0x05 and len(payload) >= 2:
        ref = f"{CLASSES.get(payload[0], hex(payload[0]))}-{payload[1]:02X}"
        return f"UBX-ACK-{'ACK' if mid == 1 else 'NAK'}: Befehl {ref} " + (
            "bestätigt" if mid == 1 else "ABGELEHNT")
    if cls == 0x0A and mid == 0x04:
        sw = payload[:30].split(b"\0")[0].decode("ascii", "replace")
        hw = payload[30:40].split(b"\0")[0].decode("ascii", "replace")
        ext = [payload[i:i + 30].split(b"\0")[0].decode("ascii", "replace")
               for i in range(40, len(payload), 30)]
        return f"UBX-MON-VER: SW {sw}, HW {hw}" + (", " + "; ".join(e for e in ext if e) if ext else "")
    if cls == 0x06 and mid == 0x08 and len(payload) >= 6:
        ms, nav, ref = struct.unpack_from("<HHH", payload)
        return f"UBX-CFG-RATE: {ms} ms ({1000 / ms:.2f} Hz), Navrate {nav}, Zeitbezug {ref}"
    return f"UBX-{name} ({len(payload)} Byte)"


def hexdump(frame_bytes: bytes) -> str:
    return " ".join(f"{b:02X}" for b in frame_bytes)
