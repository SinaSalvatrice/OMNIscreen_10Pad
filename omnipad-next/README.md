# OmniPad Next – lokaler Windows-Editor

**Start:** `C:\GitHub\OMNIscreen_10Pad\OmniPad_Next.cmd` oder Desktopverknüpfung **OmniPad Next**.

## Aufbau

- **Gerät:** USB/HID erkennen und den LED-Protokollstand anzeigen.
- **LEDs:** 30 Matrix-LEDs und 43 Rahmen-LEDs; neun persistent gespeicherte Lichtprofile. GAME verwendet bis zur Erweiterung des LED-Speicherformats die DEFAULT-Beleuchtung auf dem Pad.
- **Belegung:** Tasten, Medien, Shortcuts, Maus und Bibliothekseinträge pro Layer. Mehrfachbelegungen über Tap Dance oder Durchschalten.
- **Snippets & Makros:** Textbausteine und am Aufnahmefeld aufgezeichnete Tastensequenzen.
- **Display:** Vier Seiten mit extern bearbeitbaren SVG-Designvorlagen. Keine SVG-Geometrie auf der Firmware.

## GAME-Layer (10. Layer)

**Werkseinstellung:** K5 zweimal kurz drücken → GAME, im GAME-Layer zurück zu DEFAULT. Im App-Profil ist dies jetzt vollständig bearbeitbares Tap Dance. Für sofortiges Shift ohne Tap Dance K5 auf **Direkt → Umschalt** stellen. Im Firmware-Modus bleiben die ursprünglichen Sofort-Modifier erhalten.

Die Tasten liegen wie folgt: K1 R (Nachladen), K2 Q, K3 W (vorwärts), K4 E, K5 Shift (Sprint), K6 A, K7 S, K8 D, K9 Leertaste (Springen), K10 Strg (Ducken). Encoder drehen → Mausrad/Waffenwechsel, Encoder drücken → F. Das 4×4×2-Layout platziert W exakt über S.

In der App erscheint GAME als eigener Layer. Die ursprünglichen neun Layer, Snippets und Benutzerbelegungen bleiben erhalten. Projekt-Backup: `omnipad-next/data/backups/projekt_vor_game_layer_20261203.json`. Für das Gerät **aktuelle UF2 flashen**; bei App-Profilbetrieb anschließend die Belegung neu übertragen, damit zehn Layer im Pad-Profil vorhanden sind.

## Grundanimation und Reaktion

Du stellst die Animation für Matrix und Rahmen getrennt ein. Farbe A und B können fest bleiben, zeitlich wechseln oder als Regenbogen über die LEDs laufen.

Bei **Reaktion aktiv** startet die eingestellte Animation nach einer Eingabe und stoppt nach der eingestellten Reaktionsdauer. Der **Geschwindigkeitsregler gilt auch im reaktiven Modus**; die Reaktionsdauer beschleunigt die Animation nicht.

Unter **Reaktion & Trigger → Reaktionsbereich** stehen zwei Modi zur Auswahl:

- **Zonenreaktion** (Standard): Nur die auslösende Matrix-Unterzone reagiert – Tasten, Encoder, Regler, K0/Zusatzbutton oder Display beim Layerwechsel.
- **Gesamtreaktion**: Ein passender Trigger startet eine gemeinsame Matrix-Animation. Beim Effekt **Verlauf** nutzen Grundanimation und Gesamtreaktion die ersten 20 LEDs der Matrix-Kette. Die letzten zehn sind vom Modul verdeckt.

Die 43 Frame-LEDs lassen sich unabhängig konfigurieren und reagieren in beiden Varianten gemeinsam. Die Auswahl gilt pro Layer und für Matrix/Frame getrennt, bleibt beim lokalen Speichern erhalten und wird im aktuellen MZ05-LED-Protokoll zum Pad übertragen. Das Farbprofil verwendet bei einer oder zwei Farben die Farben der jeweiligen Grundanimation.

## Licht direkt am Pad

| Tasten halten | Encoder drehen | Encoder drücken |
|---|---|---|
| K5 + K9 | Displayhelligkeit ändern | Displaybeleuchtung ein oder aus |
| K9 + K10 | LED-Helligkeit ändern | LEDs ein oder aus |

Diese Kombinationen gelten im **Firmware-Modus** unabhängig vom Layer. Im **App-Profil** fangen sie keine Tasten oder Encoder-Eingaben mehr ab.

## Projekt speichern vs. LED-Einstellungen aufs Pad

**Projekt speichern** legt ausschließlich ein lokales JSON unter `omnipad-next/data/projekt.json` ab.

**LEDs auf Pad speichern** schreibt die Beleuchtung der neun bisherigen Layer im aktuellen Format. Die App prüft zuerst die Firmware-Version und liest die übertragenen Werte nach dem Speichern zurück. Die bestehende physische LED-Zuordnung wird übernommen. Die Live-Vorschau schreibt nicht ins EEPROM.

Die neue Firmware wird über `C:\GitHub\OMNIscreen_10Pad\build\OmniPad.uf2` geflasht. Die QMK-`keymap.c` wurde für den gewünschten GAME-Layer um genau einen Layer erweitert. Der Wechsel zwischen Firmware- und App-Profil bleibt eine Aktion direkt in den Geräteeinstellungen. Die zehnte GAME-Lichtkonfiguration ist vorerst nur in der PC-Vorschau individuell; hardwareseitig verwendet GAME die DEFAULT-Lichtkonfiguration. Ein LED-Speichern auf GAME wird mit einer Erklärung abgewiesen, statt andere Lichtdaten zu überschreiben.

## Belegung und Bibliothek aufs Pad

Unter **Snippets & Makros** legst du einen Textbaustein an oder nimmst eine Tastensequenz auf. Unter **Belegung** stehen beide Typen als Aktionen zur Verfügung. **Belegung auf Pad speichern** überträgt die Zuordnungen und die damit verknüpften Einträge. Aktiviere am Pad **Settings → Config Source → App Profile**. Text-Snippets verwenden die deutsche Tastaturbelegung. Der interne Speicher bietet 16 gemeinsame Plätze und insgesamt 1152 Byte. SD-Einträge werden beim Abspielen von der Karte gelesen und nutzen diesen internen Platz nicht.

Im App-Profil sind **K1–K10, K0 und Encoder-Druck auf allen Layern frei belegbar**:
Direkt, Tap Dance (1× bis 4× und Halten) oder Durchschalten. Auch die früher festen
Modifier-Grundfunktionen können ersetzt oder mit **Keine Aktion** abgeschaltet werden.
Die Kategorie **System** bietet Layerliste, Einstellungen, Matrixtester, Startansicht,
SD-Massenspeicher und Tasten lösen als frei zuweisbare Aktionen.

**Encoder-Halten öffnet keine feste Layerliste mehr.** Druck und Loslassen werden
sofort an die Belegung weitergegeben. Mit **Direkt → Momentary Layer** am Encoder
werden beim Halten und Drehen die Drehbelegungen des Ziel-Layers verwendet;
Loslassen kehrt zum vorherigen Layer zurück. Alternativ lässt sich unter
**Tap Dance → Halten** eine eigene Halteaktion festlegen.

Im App-Profil sind K0+Encoder, K0+K10, K5+K9+K10 und die festen Lichtkombinationen
nicht reserviert. USB-Startschutz und Freigabe gedrückter Tasten beim Trennen bleiben
aktiv. Die Bedienung eines ausdrücklich geöffneten Gerätemenüs bleibt menügesteuert.

## Momentary Layer bearbeiten

Unter **Belegung** eine frei belegbare Taste wählen, den Tastenmodus **Direkt**
einstellen und in der Aktionskategorie **Momentary Layer** den Ziel-Layer auswählen.
Der Ziel-Layer gilt ab Tastendruck bis zum Loslassen. Danach wird der vorherige
Layerzustand wiederhergestellt, auch bei niedrigeren Ziel-Layern und mehreren
gehaltenen Momentary-Tasten. Eine vorhandene Momentary-Aktion lässt sich dort
jederzeit ändern oder durch eine andere Aktion ersetzen.

Bei **Tap Dance → Halten** ist Momentary ebenfalls möglich: Aktivierung nach der
Haltezeit, Rückkehr beim Loslassen. Die bisherigen Tipp-Aktionen bleiben erhalten.
Momentary ist auf allen zwölf Drucktasten einschließlich K0 und Encoder-Druck
möglich. Encoder-Drehen und Reglerbewegungen haben kein gehaltenes Loslassereignis
und bieten deshalb keine Momentary-Aktion.

Zum Einsatz am Pad sind die neue `build/OmniPad.uf2`, ein Neustart der App und
**Belegung speichern & aktivieren** erforderlich. Die App prüft die Unterstützung
vor dem Übertragen; ältere Firmware erhält keine neue Momentary-Belegung.
Die Erweiterung ändert vorhandene Projektbelegungen nicht automatisch.

Gezielte Tests: `python -m unittest discover -s omnipad-next/tests -p test_momentary_layers.py -v`
und `python scripts/test_momentary_runtime.py` (Host-C-Compiler erforderlich).

## SD-Karte

**USB-Massenspeichermodus.** Im App-Profil eine Taste mit **System: SD-Massenspeicher** belegen. Im Firmware-Modus K0 gedrückt halten, K10 dazunehmen und beide Tasten zwei Sekunden halten. Das Display wechselt auf **Massenspeicher**. Windows erkennt die SD-Karte als Laufwerk. Währenddessen pausieren die Tastatur und OmniPad Next.

Zum Beenden das Laufwerk unter Windows auswerfen. Bei einem an das Pad gemeldeten Auswurf kehrt es nach Abschluss der Schreibvorgänge in den Tastaturmodus zurück. Falls Windows nur die Verbindung freigibt, kannst du das Pad nach der Windows-Bestätigung abziehen und wieder anschließen.

Unter **SD-Karte** kannst du Kapazität, Belegung und Dateisystem sehen, Ordner anlegen und Dateien importieren, exportieren oder löschen. Die FAT32-Formatierung erfordert eine Sicherheitsabfrage und löscht die eingelegte Karte. Für eine bestehende Belegung muss dieselbe Karte mit demselben Dateisystem eingelegt bleiben.

Im Snippet- oder Makroeditor bestimmt **Auf SD-Karte speichern** das Speicherziel. **Auf SD sichern** kopiert die ausgewählten SD-Einträge der Projektbibliothek mit Quelltext. **Belegung speichern & aktivieren** überträgt referenzierte Dateien und deren Zuordnungen. Der Ordner **OMNIPAD** enthält die verwendeten Dateien. Eine solche Datei lässt sich in der SD-Ansicht exportieren oder zurück in die Bibliothek übernehmen.

**Vorhandene Einträge auf SD migrieren** kopiert die Projektbibliothek und die in einem vorhandenen App-Profil gespeicherten Makros. Die Tastenbelegungen wechseln erst nach dem vollständigen Kopieren auf SD. Die internen Makrodaten und die lokale Bibliothek bleiben erhalten.


## Grenzen und Sicherheit

- SVG-Dateien bleiben im App-Projekt.
- Das Projekt und eine vor dem Update nur lesend erstellte Sicherung der bisherigen MZ01-Zonen bleiben lokal. Die Sicherung ist `omnipad-next/data/backups/leds_mz01_pre_update_2026-11-24.json`.
- Für HID wird der mit `hidapi` installierte kompilierte Windows-Treiber direkt geladen; das kollidierende Python-Paket `hid` muss nicht global deinstalliert werden.
