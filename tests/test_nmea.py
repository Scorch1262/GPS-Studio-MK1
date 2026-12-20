"""Tests für Parser, UBX und Hilfsfunktionen (laufen ohne Qt/Hardware)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gps_studio import nmea, ubx  # noqa: E402
from gps_studio.simulator import Simulator  # noqa: E402

GGA = "$GPGGA,123519,4807.038,N,01131.000,E,1,08,0.9,545.4,M,46.9,M,,*47"
RMC = "$GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,230394,003.1,W*6A"


class ChecksumTests(unittest.TestCase):
    def test_known_sentences(self):
        for s in (GGA, RMC):
            self.assertTrue(nmea.split_sentence(s).checksum_ok, s)

    def test_bad_checksum_rejected(self):
        bad = GGA[:-2] + "00"
        sen = nmea.split_sentence(bad)
        self.assertFalse(sen.valid)
        d = nmea.NmeaDecoder()
        d.feed(bad)
        self.assertEqual(d.state.bad_checksums, 1)
        self.assertIsNone(d.state.lat)

    def test_make_sentence_roundtrip(self):
        s = nmea.make_sentence("GPGGA,1,2,3")
        self.assertTrue(nmea.split_sentence(s).checksum_ok)


class DecodeTests(unittest.TestCase):
    def test_gga(self):
        d = nmea.NmeaDecoder()
        d.feed(GGA)
        st = d.state
        self.assertAlmostEqual(st.lat, 48 + 7.038 / 60, 6)
        self.assertAlmostEqual(st.lon, 11 + 31.0 / 60, 6)
        self.assertEqual(st.sats_used, 8)
        self.assertEqual(st.alt, 545.4)
        self.assertEqual(st.geoid_sep, 46.9)
        self.assertEqual(st.fix_quality, 1)
        self.assertTrue(st.has_fix)

    def test_rmc(self):
        d = nmea.NmeaDecoder()
        d.feed(RMC)
        st = d.state
        self.assertTrue(st.rmc_valid)
        self.assertAlmostEqual(st.speed_kn, 22.4)
        self.assertAlmostEqual(st.speed_kmh, 22.4 * 1.852, 3)
        self.assertEqual(st.course, 84.4)
        self.assertEqual(str(st.utc_date), "1994-03-23")
        self.assertEqual(st.mag_var, -3.1)

    def test_southwest_hemisphere(self):
        d = nmea.NmeaDecoder()
        d.feed(nmea.make_sentence("GPGGA,000000,3351.000,S,15112.000,W,1,05,1.0,10.0,M,0.0,M,,").strip())
        self.assertLess(d.state.lat, 0)
        self.assertLess(d.state.lon, 0)

    def test_no_fix_has_no_position(self):
        d = nmea.NmeaDecoder()
        d.feed(nmea.make_sentence("GPGGA,000000,,,,,0,00,99.99,,,,,,").strip())
        self.assertFalse(d.state.has_fix)

    def test_gsv_and_gsa(self):
        d = nmea.NmeaDecoder()
        for body in ("GPGSV,2,1,08,01,40,083,46,02,17,308,41,12,07,344,39,14,22,228,45",
                     "GPGSV,2,2,08,15,42,175,42,17,12,297,38,19,63,010,46,24,09,042,31"):
            d.feed(nmea.make_sentence(body).strip())
        # Die Wikipedia-Zeile mit bekannter Prüfsumme muss ebenfalls gültig sein
        self.assertTrue(nmea.split_sentence(
            "$GPGSV,2,1,08,01,40,083,46,02,17,308,41,12,07,344,39,14,22,228,45*75").checksum_ok)
        self.assertEqual(len(d.state.sats), 8)
        d.feed(nmea.make_sentence("GPGSA,A,3,01,02,12,14,,,,,,,,,1.8,1.0,1.5").strip())
        used = [s for s in d.state.sats.values() if s.used]
        self.assertEqual({s.prn for s in used}, {1, 2, 12, 14})
        self.assertEqual(d.state.nav_mode, "3")
        self.assertEqual(d.state.pdop, 1.8)

    def test_gsv_with_signal_id(self):
        d = nmea.NmeaDecoder()
        d.feed(nmea.make_sentence("GAGSV,1,1,02,01,40,083,46,02,17,308,41,7").strip())
        sats = list(d.state.sats.values())
        self.assertEqual(len(sats), 2)
        self.assertEqual(sats[0].system, "Galileo")
        self.assertEqual(sats[0].signal, "E1")

    def test_glonass_prn_normalised(self):
        self.assertEqual(nmea.normalize_prn("GLONASS", 70), 6)
        self.assertEqual(nmea.system_from_prn("GL", 70), "GLONASS")
        self.assertEqual(nmea.system_from_prn("GN", 70), "GLONASS")

    def test_gsv_cleanup(self):
        d = nmea.NmeaDecoder()
        d.feed(nmea.make_sentence("GPGSV,1,1,02,01,40,083,46,02,17,308,41").strip())
        d.feed(nmea.make_sentence("GPGSV,1,1,01,02,17,308,41").strip())
        self.assertEqual({s.prn for s in d.state.sats.values()}, {2})

    def test_gll_vtg_zda(self):
        d = nmea.NmeaDecoder()
        d.feed(nmea.make_sentence("GPVTG,054.7,T,034.4,M,005.5,N,010.2,K,A").strip())
        self.assertEqual(d.state.speed_kmh, 10.2)
        d.feed(nmea.make_sentence("GPZDA,160012.71,11,03,2004,-1,00").strip())
        self.assertEqual(str(d.state.utc_date), "2004-03-11")

    def test_gst_and_txt(self):
        d = nmea.NmeaDecoder()
        d.feed(nmea.make_sentence("GPGST,172814.0,0.006,0.023,0.020,273.6,0.023,0.020,0.031").strip())
        self.assertEqual(d.state.lat_err, 0.023)
        d.feed(nmea.make_sentence("GNTXT,01,01,02,u-blox AG - www.u-blox.com").strip())
        self.assertIn("u-blox", d.state.text_messages[-1])

    def test_garbage_does_not_crash(self):
        d = nmea.NmeaDecoder()
        for s in ("", "$", "$GPGGA", "hallo", "$GPGGA,,,*00", "$GPRMC,1,2*FF", "\x00\x01"):
            d.feed(s)


class FormatTests(unittest.TestCase):
    def test_format_dm(self):
        self.assertEqual(nmea.format_dm(48.1173, True), "48° 07.0380' N")
        self.assertEqual(nmea.format_dm(-11.5167, False), "011° 31.0020' W")

    def test_utm(self):
        self.assertTrue(nmea.utm(48.1173, 11.5167).startswith("32U"))
        self.assertTrue(nmea.utm(-33.85, 151.2).startswith("56H"))

    def test_maidenhead(self):
        self.assertEqual(nmea.maidenhead(48.1473, 11.6089).upper()[:4], "JN58")

    def test_haversine(self):
        self.assertAlmostEqual(nmea.haversine(0, 0, 0, 1), 111195, delta=200)


class UbxTests(unittest.TestCase):
    def test_known_frames(self):
        self.assertEqual(ubx.hexdump(ubx.cfg_rate(200)), "B5 62 06 08 06 00 C8 00 01 00 01 00 DE 6A")
        self.assertEqual(ubx.hexdump(ubx.poll(0x0A, 0x04)), "B5 62 0A 04 00 00 0E 34")

    def test_mixed_stream(self):
        p = ubx.UbxParser()
        data = (GGA + "\r\n").encode() + ubx.frame(0x05, 0x01, b"\x06\x08") + (RMC + "\r\n").encode()
        out = []
        for i in range(0, len(data), 7):  # stückweise zuführen
            out += p.feed(data[i:i + 7])
        kinds = [k for k, _ in out]
        self.assertEqual(kinds, ["nmea", "ubx", "nmea"])
        self.assertIn("bestätigt", ubx.describe(*out[1][1]))

    def test_corrupt_ubx_skipped(self):
        p = ubx.UbxParser()
        f = bytearray(ubx.frame(0x05, 0x01, b"\x06\x08"))
        f[-1] ^= 0xFF
        out = p.feed(bytes(f) + (GGA + "\r\n").encode())
        self.assertEqual([k for k, _ in out], ["nmea"])


class SimulatorTests(unittest.TestCase):
    def test_simulated_stream_is_valid_and_gets_fix(self):
        sim = Simulator()
        d = nmea.NmeaDecoder()
        for _ in range(30):
            for ln in sim.step(1.0):
                d.feed(ln)
        self.assertEqual(d.state.bad_checksums, 0)
        self.assertTrue(d.state.has_fix)
        self.assertEqual(d.state.nav_mode, "3")
        self.assertGreater(len(d.state.sats), 15)
        self.assertGreaterEqual(len({s.system for s in d.state.sats.values()}), 4)


if __name__ == "__main__":
    unittest.main()
