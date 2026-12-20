# Änderungen

## 1.0.1
* Offline-Build-Kit: numpy wird für Python 3.10 bis 3.13 geladen (vorher nur eine Version, Installation scheiterte z. B. unter Python 3.11).

## 1.0.0
* Erste Version: lokales Windows-Programm (exe, keine Web-App) zur Analyse von GPS-Modulen im Stil von u-blox u-center.
* NMEA-0183-Dekodierung (GGA, RMC, GSA, GSV inkl. Signal-ID, GLL, VTG, ZDA, GST, GNS, TXT, PUBX,00), Prüfsummen-Kontrolle,
  Multi-GNSS (GPS, GLONASS, Galileo, BeiDou, QZSS, SBAS).
* Gemischter NMEA-/UBX-Datenstrom; UBX-Befehle (Messrate, Nachrichten, Baudrate, Dynamikmodell, Neustart, Speichern, MON-VER).
* Offline-Karte (Natural Earth) mit Städten als Flächen, Grenzen, Flüssen, Ortsnamen; Track, Genauigkeitskreis, eigene GeoJSON-Ebenen.
* Ansichten: Übersicht, Satelliten (Sky View, C/N0-Balken, Tabelle), Nachrichten, Konsole, Diagramme (inkl. CEP50/CEP95), Konfiguration.
* Aufnahme und Wiedergabe von NMEA-Logs, Track-Export (GPX, KML, CSV, GeoJSON), Demo-Modus ohne Hardware, Baudraten-Erkennung.
* Build per GitHub Actions (Tests, exe, Selbsttest, Release bei Tag) und Offline-Build-Kit.
