# GPS-Studio-MK1

Lokales Windows-Programm (normale exe, keine Web-App) zum Auslesen und Analysieren von GPS-/GNSS-Modulen.
Es dekodiert den **NMEA-UART-Datenstrom**, zeigt die Position auf einer **Offline-Karte mit Städten als Flächen**
und orientiert sich funktional an **u-blox u-center**. Optik wie die eigenen Dashboards (dunkel, Teal/Amber).

![Übersicht](assets/screenshot.png)

**Version 1.0.1** · Windows 10/11 · eine einzelne exe, Einstellungen unter `%APPDATA%\GPS-Studio-MK1`

## Funktionen

| Bereich | Was es kann | u-center-Entsprechung |
|---|---|---|
| **Übersicht** | Position (DM, DMS, Dezimal, UTM, Maidenhead), Höhe, Geschwindigkeit, Kurs, Fix, DOPs, Zeit, TTFF, Strecke; Karte; Himmelsansicht; Signalbalken | Data/Map/Sky View |
| **Karte** | Offline, Mausrad-Zoom, Verschieben, Track, Genauigkeitskreis, Kursdreieck, Maßstab, Koordinatennetz, „Stadtgebiet · Name“-Anzeige, eigene GeoJSON-Ebenen | Map View |
| **Satelliten** | Sky View, C/N0-Balken je Satellit und System, Tabelle (System, SV, Band, Elevation, Azimut, C/N0, verwendet) | Sky View, Signal Levels, Table View |
| **Nachrichten** | Alle empfangenen NMEA-Typen mit Anzahl und Rate, Feld-für-Feld-Dekodierung mit Klartext | Messages View |
| **Konsole** | Rohdaten mit Filter, Pause, Zeitstempel; NMEA-/Hex-Befehle senden (Prüfsumme wird ergänzt) | Packet Console |
| **Diagramme** | Höhe, Geschwindigkeit, HDOP, Satellitenzahl, Ø C/N0; Positionsstreuung mit CEP50/CEP95 | Chart View, Statistics |
| **Konfiguration** | Messrate, NMEA-Nachrichten ein/aus, Baudrate, Dynamikmodell, Hot-/Warm-/Kaltstart, Speichern/Werkseinstellung, MON-VER, ACK/NAK-Anzeige, Vorlagen für PUBX/PMTK | Configuration View |
| **Datei** | Aufnahme der Rohdaten, Wiedergabe von NMEA-Logs (Tempo, Springen), Track-Export (GPX, KML, CSV, GeoJSON), Karte als PNG | Record/Playback |
| **Verbindung** | COM-Port-Liste, Baudrate, **Auto-Erkennung der Baudrate**, **Demo-Modus** ohne Hardware | Connection |

Unterstützt werden GPS, GLONASS, Galileo, BeiDou, QZSS und SBAS (Talker GP/GL/GA/GB/BD/GQ/GN, auch NMEA 4.10 mit Signal-ID),
die Sätze GGA, RMC, GSA, GSV, GLL, VTG, ZDA, GST, GNS, TXT und PUBX,00. Falsche Prüfsummen werden verworfen und gezählt.
Ein gemischter NMEA-/UBX-Strom wird verarbeitet (UBX-Antworten erscheinen in Konsole und Konfiguration).

![Satelliten](assets/screenshot-satelliten.png)

## Bedienung

1. Modul per USB-UART-Adapter anschließen, Schnittstelle wählen, Baudrate einstellen (typisch 9600 oder 115200; **Auto** probiert sie durch) und **Verbinden**.
   Ohne Hardware: **Demo** startet einen simulierten Empfänger (Fahrt durch eine Stadt, 4 Satellitensysteme).
2. Karte: Mausrad = Zoom, ziehen = verschieben, Doppelklick = hineinzoomen, Leertaste oder ◎ = Position folgen,
   ⤢ = Track einpassen, ☰ = Ebenen, ⊕ = eigene GeoJSON-Ebene laden, ✕ = Track löschen, Rechtsklick = Koordinaten kopieren.
3. **● Aufnahme** schreibt die Rohdaten in eine Datei; **Log öffnen …** spielt sie (oder fremde NMEA-Logs) wieder ab.

Die Konfigurationsbefehle der Karten arbeiten mit **u-blox-Empfängern** (UBX-Protokoll). Andere Chipsätze (MediaTek, Quectel …)
lassen sich über die Befehlszeile der Konsole bzw. die Vorlagen in der Konfiguration ansprechen.

## Karte (offline)

Die Karte steckt in der exe (`gps_studio/data/mapdata.npz`, ca. 7 MB) und braucht keine Internetverbindung:
Land, Seen, **Stadtflächen (Natural Earth „Urban Areas“)**, Länder- und Regionsgrenzen, Flüsse, Ortsnamen und Ländernamen.
Quelle: [Natural Earth](https://www.naturalearthdata.com) (gemeinfrei), Maßstab 1:10 Mio.

* Die Stadtflächen sind auf diesem Maßstab grob (Genauigkeit etwa 1 km) und enthalten **keine Straßen**. Für feinere Details
  lässt sich jederzeit eine eigene GeoJSON-Datei (z. B. ein OpenStreetMap-Export) als Ebene darüberlegen.
* Neu erzeugen/anpassen: `python tools/build_mapdata.py <natural-earth-vector>/geojson` (benötigt `shapely`).

## exe bauen

**Mit GitHub Actions (empfohlen):** Repository nach GitHub pushen → Workflow *GPS-Studio-MK1 bauen* führt Unit-Tests aus,
baut die exe unter Windows, startet sie mit `--selftest` (prüft Fenster, Karte, Demo-Empfang) und legt sie als Artefakt ab.
Bei einem Tag `v1.0.0` entsteht zusätzlich ein Release mit exe und ZIP.

```
git tag v1.0.0 && git push origin v1.0.0
```

**Lokal:** `pip install -r requirements-dev.txt` und `python build_exe.py` → `dist/GPS-Studio-MK1.exe`.

**Ohne Internet auf dem Win10-Rechner:** Ordner [`Offline-Build-Kit`](Offline-Build-Kit/ANLEITUNG.md) (Mac lädt Pakete, Win10 baut die exe).

## Entwicklung

```
python run.py                      # Programm starten
python -m unittest discover -s tests -v
python run.py --selftest ergebnis.txt   # Selbsttest ohne sichtbares Fenster (QT_QPA_PLATFORM=offscreen)
```

```
gps_studio/            Programm (nmea.py Parser, ubx.py UBX-Rahmen, sources.py Datenquellen, core.py Steuerung,
                       mapdata.py Karte, main_window.py, widgets/ Ansichten, theme.py Design)
gps_studio/data/       Kartendaten, Icon
tests/                 Unit-Tests für Parser, UBX, Simulator
tools/                 Kartenaufbereitung, Icon
Offline-Build-Kit/     Offline-Bau für Windows 10
.github/workflows/     GitHub Actions
build_exe.py           PyInstaller-Aufruf (Actions und Offline-Kit)
```

## Grenzen

* Kein UBX-Binär-Decoder für NAV-Nachrichten (NAV-PVT, NAV-SAT …); es wird NMEA ausgewertet, UBX dient der Konfiguration.
* Keine Firmware-Updates, kein A-GNSS/AssistNow, kein RTK/NTRIP.
* Windows ist das Zielsystem; getestet wurde unter Linux (Unit-Tests, Fenster-Selbsttest, simulierte serielle Schnittstelle).
