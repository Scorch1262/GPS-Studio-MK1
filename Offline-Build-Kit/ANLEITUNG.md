# Offline-Build-Kit für GPS-Studio-MK1

Baut die Windows-exe ohne GitHub und ohne Internet auf dem Windows-10-Rechner.
Der Mac (oder ein anderer Rechner mit Internet) lädt vorher nur die Pakete herunter.

## Ablauf

| Schritt | Wo | Was |
|---|---|---|
| 1 | Mac / Rechner mit Internet | `./1_mac_pakete_herunterladen.sh` – lädt alle Windows-Pakete in den Ordner `pakete/` und erzeugt Prüfsummen |
| – | Kopieren | Den **ganzen** Ordner `Offline-Build-Kit` (mit `pakete/`) per USB-Stick auf den Win10-Rechner kopieren. Die Projekt-ZIP (z. B. `GPS-Studio-MK1_v1.0.0.zip`) dazulegen – **nur eine ZIP** im Ordner |
| 2 | Win10, offline | `2_win10_pakete_installieren.bat` – prüft die Prüfsummen und installiert die Pakete in eine eigene Umgebung (`venv/`) |
| 3 | Win10, offline | `3_win10_exe_aus_zip_bauen.bat` – entpackt die ZIP, baut die exe, startet den Selbsttest und legt `ausgabe\GPS-Studio-MK1.exe` ab |

Liegt das Kit im entpackten Projekt (Ordner `Offline-Build-Kit` neben `run.py`), braucht es keine ZIP – Schritt 3 baut dann direkt aus dem übergeordneten Ordner.

## Voraussetzungen auf dem Win10-Rechner

* Python **64 Bit** (Standard: 3.12) ist installiert, „Add python.exe to PATH“ war angekreuzt.
* Hat der Rechner eine andere Python-Version, beim Mac-Skript angeben: `./1_mac_pakete_herunterladen.sh 3.11`
  (die Version muss zur installierten passen, sonst meldet Schritt 2 einen Fehler).

## Hinweise

* Die Kartendaten (Natural Earth) stecken bereits im Projekt – es wird nichts nachgeladen.
* Die fertige exe ist eine einzelne Datei; Einstellungen liegen unter `%APPDATA%\GPS-Studio-MK1`.
* Eine macOS-App lässt sich mit diesem Kit nicht bauen (dafür braucht es einen Mac).
* Fehlersuche: `ausgabe\selftest.txt` zeigt das Ergebnis des automatischen Programmtests.
