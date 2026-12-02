# OmniPad Next – lokaler Windows-Editor

**Start:** `C:\GitHub\OMNIscreen_10Pad\OmniPad_Next.cmd` oder Desktopverknüpfung **OmniPad Next**.

## Aufbau

- **Gerät:** USB/HID erkennen und den LED-Protokollstand anzeigen.
- **LEDs:** 30 Matrix-LEDs und 43 Rahmen-LEDs mit getrennten Grundanimationen für acht Layer.
- **Belegung:** Tasten, Medien, Shortcuts, Maus und Bibliothekseinträge pro Layer. Mehrfachbelegungen über Tap Dance oder Durchschalten.
- **Snippets & Makros:** Textbausteine und am Aufnahmefeld aufgezeichnete Tastensequenzen.
- **Display:** Vier Seiten mit extern bearbeitbaren SVG-Designvorlagen. Keine SVG-Geometrie auf der Firmware.

## Grundanimation und Reaktion

Du stellst die Animation für Matrix und Rahmen getrennt ein. Farbe A und B können fest bleiben, zeitlich wechseln oder als Regenbogen über die LEDs laufen.

Bei **Reaktion aktiv** startet die eingestellte Animation nach einer Eingabe und stoppt nach der eingestellten Reaktionsdauer. Der **Geschwindigkeitsregler gilt auch im reaktiven Modus**; die Reaktionsdauer beschleunigt die Animation nicht.

Unter **Reaktion & Trigger → Reaktionsbereich** stehen zwei Modi zur Auswahl:

- **Zonenreaktion** (Standard): Nur die auslösende Matrix-Unterzone reagiert – Tasten, Encoder, Regler, K0/Zusatzbutton oder Display beim Layerwechsel.
- **Gesamtreaktion**: Ein passender Trigger startet eine gemeinsame Matrix-Animation. Beim Effekt **Verlauf** nutzen Grundanimation und Gesamtreaktion die ersten 20 LEDs der Matrix-Kette. Die letzten zehn sind vom Modul verdeckt.

Die 43 Frame-LEDs lassen sich unabhängig konfigurieren und reagieren in beiden Varianten gemeinsam. Die Auswahl gilt pro Layer und für Matrix/Frame getrennt, bleibt beim lokalen Speichern erhalten und wird im aktuellen MZ04-LED-Protokoll zum Pad übertragen. Das Farbprofil verwendet bei einer oder zwei Farben die Farben der jeweiligen Grundanimation.

## Licht direkt am Pad

| Tasten halten | Encoder drehen | Encoder drücken |
|---|---|---|
| K5 + K9 | Displayhelligkeit ändern | Displaybeleuchtung ein oder aus |
| K9 + K10 | LED-Helligkeit ändern | LEDs ein oder aus |

Die Kombinationen gelten unabhängig vom gewählten Layer. Die Helligkeitsschritte gelten für die laufende Sitzung.

## Projekt speichern vs. LED-Einstellungen aufs Pad

**Projekt speichern** legt ausschließlich ein lokales JSON unter `omnipad-next/data/projekt.json` ab.

**LEDs auf Pad speichern** schreibt die Beleuchtung aller acht Layer im aktuellen Format. Die App prüft zuerst die Firmware-Version und liest die übertragenen Werte nach dem Speichern zurück. Die bestehende physische LED-Zuordnung wird übernommen. Die Live-Vorschau schreibt nicht ins EEPROM.

Die neue Firmware wird über `C:\GitHub\OMNIscreen_10Pad\build\OmniPad.uf2` geflasht. Die vorhandene QMK-`keymap.c` wird **nicht geändert**; auch der Wechsel zwischen Firmware- und App-Profil bleibt eine Aktion direkt in den Geräteeinstellungen.

## Belegung und Bibliothek aufs Pad

Unter **Snippets & Makros** legst du einen Textbaustein an oder nimmst eine Tastensequenz auf. Unter **Belegung** stehen beide Typen als Aktionen zur Verfügung. **Belegung auf Pad speichern** überträgt die Zuordnungen und die damit verknüpften Einträge. Aktiviere am Pad **Settings → Config Source → App Profile**. Text-Snippets verwenden die deutsche Tastaturbelegung. Der interne Speicher bietet 16 gemeinsame Plätze und insgesamt 1152 Byte. SD-Einträge werden beim Abspielen von der Karte gelesen und nutzen diesen internen Platz nicht.

Auf fest belegten K5/K9/K10 kannst du im Tastenmodus **Tap Dance** für 2×, 3×, 4× und **Halten** eigene Aktionen hinzufügen. Die Grundfunktion reagiert wie gewohnt auf Tastenkombinationen am Pad. Eine eigene Halteaktion wird beim Loslassen ausgelöst, wenn die Taste am Pad allein betätigt wurde.

## SD-Karte

**USB-Massenspeichermodus.** Auf dem normalen Layer-Bildschirm K0 gedrückt halten, K10 dazunehmen und beide Tasten zwei Sekunden halten. Das Display wechselt auf **Massenspeicher**. Windows erkennt die SD-Karte als Laufwerk. Währenddessen pausieren die Tastatur und OmniPad Next.

Zum Beenden das Laufwerk unter Windows auswerfen. Bei einem an das Pad gemeldeten Auswurf kehrt es nach Abschluss der Schreibvorgänge in den Tastaturmodus zurück. Falls Windows nur die Verbindung freigibt, kannst du das Pad nach der Windows-Bestätigung abziehen und wieder anschließen.

Unter **SD-Karte** kannst du Kapazität, Belegung und Dateisystem sehen, Ordner anlegen und Dateien importieren, exportieren oder löschen. Die FAT32-Formatierung erfordert eine Sicherheitsabfrage und löscht die eingelegte Karte. Für eine bestehende Belegung muss dieselbe Karte mit demselben Dateisystem eingelegt bleiben.

Im Snippet- oder Makroeditor bestimmt **Auf SD-Karte speichern** das Speicherziel. **Auf SD sichern** kopiert die ausgewählten SD-Einträge der Projektbibliothek mit Quelltext. **Belegung speichern & aktivieren** überträgt referenzierte Dateien und deren Zuordnungen. Der Ordner **OMNIPAD** enthält die verwendeten Dateien. Eine solche Datei lässt sich in der SD-Ansicht exportieren oder zurück in die Bibliothek übernehmen.

**Vorhandene Einträge auf SD migrieren** kopiert die Projektbibliothek und die in einem vorhandenen App-Profil gespeicherten Makros. Die Tastenbelegungen wechseln erst nach dem vollständigen Kopieren auf SD. Die internen Makrodaten und die lokale Bibliothek bleiben erhalten.


## Grenzen und Sicherheit

- SVG-Dateien bleiben im App-Projekt.
- Das Projekt und eine vor dem Update nur lesend erstellte Sicherung der bisherigen MZ01-Zonen bleiben lokal. Die Sicherung ist `omnipad-next/data/backups/leds_mz01_pre_update_2026-11-24.json`.
- Für HID wird der mit `hidapi` installierte kompilierte Windows-Treiber direkt geladen; das kollidierende Python-Paket `hid` muss nicht global deinstalliert werden.
