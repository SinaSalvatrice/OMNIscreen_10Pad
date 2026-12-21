# OmniPad Next – lokaler Windows-Editor

**Start:** `C:\GitHub\OMNIscreen_10Pad\OmniPad_Next.cmd` oder Desktopverknüpfung **OmniPad Next**.

## Aufbau

- **Gerät:** USB/HID erkennen und den LED-Protokollstand anzeigen.
- **LEDs:** 30 Matrix-LEDs und 43 Rahmen-LEDs; neun persistent gespeicherte Lichtprofile. Layer oberhalb der ersten neun verwenden am Pad das Licht des Startlayers.
- **Belegung:** Tasten, Medien, Shortcuts, Maus und Bibliothekseinträge pro Layer. Mehrfachbelegungen über Tap Dance oder Durchschalten.
- **Snippets & Makros:** Textbausteine und am Aufnahmefeld aufgezeichnete Tastensequenzen.
- **Display:** Vier Seiten mit extern bearbeitbaren SVG-Designvorlagen. Keine SVG-Geometrie auf der Firmware.

## OmniSpace-Joystick (bisher SpaceMouse)

**Gerät → OmniSpace** verbindet sich mit der Firmware aus
[CircuitCurios OmniSpace](https://github.com/SinaSalvatrice/omnispace_joystick)
(lokal: C:\GitHub\omnispace_joystick). Verwendet wird der Firmware-Target
keyboards/omnispace (USB CAFE:3A02, Raw HID v1), nicht der ältere CC-SpaceMouse.
Gerät zeigt Live-Werte, Kalibrierung und Achsenbank; Belegung bietet drei Taster
und beide Encoderrichtungen. Diese Variante hat weder Display noch LEDs.
„Übernehmen“ schreibt RAM und prüft das Rücklesen; nur „Konfiguration im Flash
speichern“ schreibt dauerhaft. Firmware wird dabei nicht geändert oder geflasht.

## Layer verwalten

Neben der Layerauswahl öffnet **Layer verwalten** die Verwaltung. Du kannst Layer
anlegen, duplizieren, umbenennen, ihre Displayfarbe ändern, verschieben, zum
Startlayer machen und löschen. **Rückgängig** stellt Änderungen innerhalb des
geöffneten Fensters wieder her. Auch die ursprünglichen Layer können gelöscht
werden; mindestens ein Layer bleibt erhalten. Das Geräteprofil bietet **1 bis 12 Layer**.

Neue Layer sind leer. Kopien übernehmen Belegungen, Licht und Bibliotheksverweise.
Layer-Ziele besitzen eine stabile Identität: Umbenennen und Verschieben erhalten
Layerwechsel und Momentary-Ziele. Beim Löschen werden Verweise auf das entfernte
Ziel zu **Keine Aktion**, einschließlich geerbter Werkseinstellungen. Gelöschte
Layer werden beim nächsten Öffnen nicht automatisch wieder hinzugefügt.

**Projekt speichern** sichert den lokalen Entwurf. Mit **Belegung speichern &
aktivieren** werden Anzahl, Namen, Reihenfolge, Farben, Startlayer und Belegungen
übertragen. Nach einer Strukturänderung zusätzlich alle LED-Profile übertragen:
MZ05 speichert neun eigene Lichtprofile; weitere Layer verwenden das Licht des
Startlayers (beziehungsweise Slot 0, wenn der Startlayer selbst oberhalb Slot 8 liegt).
Gerätebelegungen und Kalibrierung werden beim Umordnen anhand ihrer bisherigen
Layeridentität übernommen; Makro-/SD-Daten bleiben erhalten.

Unter **Shortcuts → Task-Manager** ist Strg+Umschalt+Esc direkt zuweisbar. Die Aktion
ersetzt keine vorhandene Belegung automatisch. Strg+Alt+Entf ist unter Windows
der Sicherheitsbildschirm, kein direkter Task-Manager-Aufruf.

## GAME-Layer (10. Layer der Werkseinstellung)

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

## TEXT: Encoder halten und markieren

Im aktuellen Projekt ist TEXT → Encoder-Druck auf **Direkt → Text markieren
(Linksklick + Umschalt)** eingestellt. Beide bleiben vom Drücken bis zum
Loslassen gehalten. Die normale Drehbelegung **Pfeil links/rechts** bleibt
unverändert und markiert während des Haltens mit Umschalt. Ohne Druck bewegt
der Encoder den Cursor normal. Im Firmware-Modus gilt dasselbe Verhalten.

Die Aktion bleibt im Editor unter **Maus** frei austauschbar. Beim Loslassen,
globalen Freigeben und im Firmware-Modus beim Layerwechsel werden die zugehörigen
gedrückten Komponenten freigegeben. Ein separat gehaltener Shift-Key oder
Linksklick behält seine eigene Belegung. Zum Einsatz am Pad die neue UF2 flashen
und das App-Profil mit **Belegung speichern & aktivieren** übertragen.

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

## Makros mit gehaltenen Tasten aufnehmen

Die Windows-Aufnahme erfasst die physischen Tasten vom Drücken bis zum Loslassen,
einschließlich überlappender Kombinationen wie **Win + Strg + Pfeil links/rechts**.
Solange das Aufnahmefeld aktiv ist, werden diese Kombinationen aufgezeichnet und
nicht als Desktop-Wechsel ausgeführt. Nach **Stopp**, Fokusverlust oder Schließen
wird die Aufnahme beendet; gehaltene Makrotasten erhalten passende Loslasseschritte.
Außerhalb des aktiven Aufnahmefelds werden keine Tastendrücke aufgenommen oder blockiert.

Programmgenerierte Tastendrücke, Unicode-/IME-Pakete und Windows-Pseudo-Umschaltsignale
werden nicht als physische Tasten aufgenommen. Drücken und Loslassen von Umschalt,
Strg und Alt werden pro Seite zugeordnet, auch wenn Windows beim Loslassen keinen
Scan-Code liefert. Die Statuszeile zeigt die aktuell gehaltenen Tasten; die Liste
darunter bleibt der Verlauf. Eine echte, lange gehaltene Taste wird nicht durch
einen Zeitablauf abgeschnitten.

Wiederholungen derselben gehaltenen Taste erzeugen keine zusätzlichen Drückschritte.
Links/rechts bei Umschalt, Strg, Alt und Windows bleiben unterscheidbar. Nicht
unterstützte Zusatztasten und die Geräte-Grenze von 16 gleichzeitig gehaltenen
Tasten beenden die Aufnahme mit einer Meldung, statt Schritte still auszulassen.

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


## Belegungen kopieren und Layer leeren

Unter **Belegung** mehrere Eingaben per **Mehrfachauswahl**, Strg+Klick oder
Umschalt+Klick wählen. **Auswahl kopieren**, Ziel-Layer wählen, dann **Einfügen**.
Die Auswahl bleibt beim Layerwechsel erhalten. Eine einzelne kopierte Belegung
kann auf mehrere Zieltasten eingefügt werden. Bei mehreren Kopien müssen gleich
viele Ziele ausgewählt sein; die Zuordnung folgt K1–K10, Encoder links/rechts,
Encoder-Druck, Regler runter/hoch, K0. Strg+C/V funktionieren bei fokussierten
Tasten. Die rechte Einzelbearbeitung bearbeitet nur die zuletzt gewählte Taste.

Die Kopie enthält Modus, Tipp-/Halteaktionen und Tap-Dance-Zeit. Geerbte
Werkbelegungen werden an der Quelle aufgelöst. Bibliotheks- und Layerverweise
bleiben erhalten; inzwischen gelöschte Verweise werden vor dem Einfügen gemeldet.

Unter **Layer verwalten** Layer mit Strg/Umschalt auswählen und **Ausgewählte
Layer leeren** bestätigen. Das leert alle Tasten, Encoder und Regler. Namen,
Licht und Bibliothek bleiben erhalten; **Rückgängig** stellt den Entwurf wieder her.
Zum Anwenden am Pad anschließend **Belegung speichern & aktivieren** verwenden.

## App-Belegung als feste Firmware

Unter **Gerät → App-Belegung als feste Firmware …** erzeugt die App nach einer
Bestätigung eine Momentaufnahme der aktuellen Layer und Belegungen und baut
`build/OmniPad.uf2`. Zuweisungen auf interne und SD-Makros/Textschnipsel werden
einschließlich Timing und Drücken/Loslassen in den Programmspeicher eingebettet;
diese benötigen anschließend keine SD-Karte. Es gilt die verfügbare Flashgröße.
Die normalen QMK-Buildwerkzeuge müssen installiert sein.

Die bisherige Firmware-Vorgabe und der Projektstand werden unter
`omnipad-next/data/backups/firmware_override/<Zeitpunkt>/` gesichert. Schlägt
der Build fehl, wird die vorige Vorgabe wiederhergestellt. Das lokale Projekt
und die gespeicherten Gerätebelegungen werden nicht überschrieben. **Die App
flasht niemals automatisch.** Erst das separate Flashen aktiviert den Override.

Ein aktiver fester Override hat bei jedem Start Vorrang. Belegungs-Uploads sind
solange gesperrt, damit die feste und die gespeicherte Belegung nicht
auseinanderlaufen. **Firmware-Override entfernen …** baut nach Bestätigung eine
normale UF2. Diese separat flashen, dann können App-Belegungen wieder übertragen
werden. LED-Profile und Display-Vorlagen gehören nicht zu dieser
Belegungs-Momentaufnahme.


## Desktop-, Fenster- und Tab-Shortcuts

Unter **Belegung → Shortcuts** stehen zusätzlich bereit:

- Desktop links/rechts: Strg+Win+Pfeil links/rechts.
- Fenster wechseln: Alt+Tab; zurück mit Alt+Umschalt+Tab.
- Tab wechseln: Strg+Tab; zurück mit Strg+Umschalt+Tab.
- Strg+Umschalt+D, Umschalt+S und Umschalt+R.
- Rechner (Windows-Rechner-Taste).
- Neuer Tab, Tab schließen, geschlossenen Tab wieder öffnen sowie Fenster links/rechts anordnen.

## Apps, URLs und GIMP-Vorlagen belegen

Unter **Snippets & Makros → App, URL oder GIMP-Vorlage anlegen** eine Öffnen-Aktion
erstellen. Danach lässt sie sich unter **Belegung → Öffnen** einer Taste oder
einem Tipp-/Halte-Slot zuweisen. Ein vorhandener Eintrag ist per Doppelklick
wieder vollständig bearbeitbar. Es werden keine bestehenden Tasten automatisch
umgelegt. Die Vorbelegungen enthalten **Google Fotos in Chrome**, **Rechner** und
**GIMP-Vorlage**.

Webadressen können im Standardbrowser oder ausdrücklich in Chrome, Edge,
Firefox bzw. einem ausgewählten Browser geöffnet werden. Für Programme lassen
sich die Programmdatei und optionale Parameter eingeben. Bei einer GIMP-Vorlage
die Bilddatei (z. B. XCF mit Ebenen) und bei Bedarf die GIMP-Programmdatei wählen.
**Als neues Bild öffnen** nutzt GIMPs `--as-new`; die Vorlagendatei bleibt das
Original. Gemeint ist eine Bild-/XCF-Datei, kein benannter Größen-Preset aus dem
GIMP-Dialog „Neues Bild“.

Diese Aktionen senden Win+R, warten auf den Windows-Ausführen-Dialog, geben den
angezeigten Aufruf ein und bestätigen mit Enter. Der Aufruf wird im Editor zur
Kontrolle angezeigt. Die Wartezeit ist zwischen 200 und 5000 ms einstellbar.
Windows und deutsches Tastaturlayout werden vorausgesetzt; während der Aktion
keine anderen Tasten halten oder den Fokus wechseln. Für Programm-/Vorlagenpfade
sind die Ziele auf dem jeweiligen PC nötig. Nicht unterstützte Zeichen meldet
der Editor vor dem Speichern.

Es wird das vorhandene Makroformat verwendet. Interner Speicher, SD-Quelle,
Kopieren/Einfügen und der feste Firmware-Export bleiben nutzbar. Neue
Firmware-Protokolle oder eine ständig laufende Begleit-App sind dafür nicht
erforderlich. Die Definitionen und erzeugten Makroschritte bleiben zusammen im
Projekt und in der SD-Sicherung erhalten. Zum Anwenden die App neu starten,
Aktionen anlegen/zuweisen und **Belegung speichern & aktivieren** verwenden.


## Tasten und Layer per Kontextmenü leeren

Unter **Belegung** eine Taste rechts anklicken: **Taste leeren** entfernt alle
Tipp-/Halteaktionen der angeklickten Taste und stellt sie auf Direkt ohne Aktion.
Bei Mehrfachauswahl steht zusätzlich **Ausgewählte Tasten leeren** bereit.
Ein Rechtsklick auf eine bisher nicht ausgewählte Taste wählt nur diese aus.
Encoder-Druck, Drehrichtungen, Regler-Richtungen und K0 unterstützen dasselbe Menü.
Mit fokussierten Tasten ist auch **Entf** möglich.

**Aktuellen Layer leeren** im Tasten-Kontextmenü oder per Rechtsklick auf die
Layerauswahl leert nach Bestätigung sämtliche Belegungen dieses Layers. Unter
**Layer verwalten** lassen sich auch mehrere markierte Layer per Rechtsklick
gemeinsam leeren. Namen, Licht und Bibliothek bleiben erhalten.

Die Belegungsansicht enthält außerdem **Ausgewählte leeren**, **Layer leeren**
und **Leeren rückgängig**. Rückgängig stellt nur die betroffenen Belegungen wieder
her, auch nach einem Layerwechsel oder Umordnen. Spätere Änderungen an anderen
Tasten bleiben erhalten; Änderungen an derselben geleerten Taste werden vor dem
Rückgängigmachen gemeldet. Die Änderungen bleiben zunächst im lokalen Entwurf.
Zum Anwenden am Pad **Belegung speichern & aktivieren** verwenden.


## Zur letzten Layer und Öffnen direkt bearbeiten

Unter **Belegung → Layerwechsel → Zur letzten Layer** kehrt eine Taste zur
vorherigen aktiven Ebene zurück. Erneutes Drücken wechselt zwischen den letzten
beiden Ebenen; Loslassen löst keinen zweiten Wechsel aus. Direkt nach dem Start
oder dem Ersetzen eines Profils gibt es zunächst keinen früheren Layer.

Bei einer zugewiesenen Öffnen-Aktion steht direkt im Tasteneditor **Öffnen
bearbeiten …** bereit. Webadresse, Browser, Programm, Parameter und GIMP-Datei
bleiben vollständig bearbeitbar. Die Änderung wirkt auf den gemeinsamen
Bibliothekseintrag. **Eigene Kopie für diese Taste bearbeiten …** erzeugt stattdessen
eine unabhängige Variante. **App / URL / Vorlage für diese Taste …** erstellt und
weist eine neue Öffnen-Aktion direkt zu.

## Erweitertes Makro: Abläufe zusammensetzen

Unter **Snippets & Makros → Erweitertes Makro anlegen** oder direkt im Tasteneditor
**Erweitertes Makro für diese Taste …** den Ablaufeditor öffnen. Links sind alle
verfügbaren Aktionen, Shortcuts und Bibliothekseinträge suchbar. Einen Eintrag in
die waagerechte Leiste ziehen oder per Doppelklick hinzufügen. Die Leiste lässt
sich horizontal scrollen; beim Ziehen wird die Einfügestelle markiert.

Schritte in der Leiste ziehen oder mit **← / →** verschieben. **Bearbeiten** oder
Doppelklick passt den einzelnen Schritt an. Text, Aufnahme und Öffnen lassen
sich auch neu innerhalb des Ablaufs anlegen. Weitere Steuerung: **Pause** (1 bis
60000 ms), **Wiederholungen** (1 bis 100), Duplizieren, Entfernen und Rückgängig.
Beispiel: Shortcut → Text-Snippet → Google Fotos in Chrome → Pause → weiterer
Shortcut. Für App-Starts passende Pausen einplanen; vor Öffnen-Schritten gehaltene
Modifikatortasten loslassen und während der Wiedergabe den Fokus nicht wechseln.

Bibliothekseinträge werden als bearbeitbare Kopien eingebettet. Änderungen am
ursprünglichen Snippet ändern einen vorhandenen Ablauf dadurch nicht nachträglich.
Abläufe können andere gespeicherte Abläufe enthalten (maximal acht Ebenen).
**Drücken / halten** und ein späterer **Loslassen**-Schritt bilden gehaltene Tasten
ab. Jede gehaltene Taste muss wieder losgelassen werden; gleichzeitig ist maximal
ein Momentary-Layer-Schritt im Ablauf möglich. Menü, Tester, USB-Massenspeicher und
„Tasten lösen“ beenden die Wiedergabe und müssen als letzter Schritt stehen.

Die Ablaufstruktur und die erzeugten Schritte werden gemeinsam im Projekt und
auf SD gespeichert. Kopieren, SD-Rückimport und fester Firmware-Export unterstützen
die Abläufe. Layerziele behalten ihre Identität beim Umordnen; gelöschte Ziele
werden deaktiviert. Für lange Abläufe **Auf SD-Karte speichern** verwenden; intern
gelten weiterhin 16 Plätze und 1152 Byte Gesamtpool. Die Struktur erlaubt maximal
512 Blöcke je Ebene und bis zu 2 MB erzeugte Schritte; Flash/SD-Kapazität bleiben
zusätzliche tatsächliche Grenzen.

Für **Zur letzten Layer** und Layer-/Systemaktionen innerhalb eines Ablaufs ist
die neue `build/OmniPad.uf2` erforderlich. Die App prüft die Unterstützung vor
jeder Übertragung. Abläufe aus bestehenden Tastatur-Shortcuts, Text und Öffnen
verwenden weiterhin die bisherigen Makrobefehle. Es erfolgt kein automatisches
Flashen. Danach App neu starten, Belegung zuweisen und **speichern & aktivieren**.


## Regler kalibrieren und Lautstärkebereich

Zuerst die aktuelle `build/OmniPad.uf2` flashen und die App neu starten. Unter
**Gerät → Regler kalibrieren …** oder bei den Reglerbelegungen den Dialog öffnen.
Den Regler ganz nach unten bewegen, kurz ruhig halten und **Unteren Anschlag
erfassen** wählen. Dann ganz nach oben bewegen und den oberen Anschlag erfassen.
**Kalibrierung übernehmen** speichert Endpunkte und Bewegungsrichtung im Entwurf.
Mit **Belegung speichern & aktivieren** aufs Pad übertragen; für einen festen
Override die Firmware mit dieser Kalibrierung neu exportieren und separat flashen.

Die Kalibrierung gilt für alle Layer, neue Layer und den Firmware-Export. Während
der Live-Erfassung sind Regleraktionen pausiert. Ohne Verbindung werden keine
alten Messwerte übernommen. Beim Abbrechen bleibt die bisherige Kalibrierung
erhalten. Bricht die App ab, läuft die Messpause nach spätestens 1,5 Sekunden aus.
**Standardwerte** stellt 0–1023 mit der ursprünglichen Orientierung im Entwurf ein.

**Lautstärke (voller Bereich) belegen** setzt die beiden Regler-Richtungen auf
Leiser/Lauter. Vorhandene Leiser/Lauter-Paare und der bisherige Lautstärkemodus
nutzen mit der neuen Firmware ebenfalls den ganzen Weg: 50 statt etwa 16
Lautstärkeschritte. Nach dem Übertragen einmal ganz herunter und wieder ganz
hinauf fahren. Unter Windows entsprechen 50 Schritte normalerweise 100
Prozentpunkten; nach einem vollen Durchlauf lassen sich 0 und 100 % erreichen.
Die Signale sind weiterhin relative Lautstärketasten. Andere Lautstärkeänderungen
am PC synchronisieren die mechanische Faderposition nicht automatisch.

## Screenshot-Ausgabe

**Screenshot** bleibt Win+Umschalt+S (Windows-Screenshot-Auswahl). Die neue Firmware
sendet zuerst die Modifikatortasten, dann S; beim Loslassen zuerst S und danach
die Modifikatoren. Der Screenshot-Puls bleibt mindestens 40 ms bestehen. Das
gilt auch für den Shortcut in Makros und schnelle aufgenommene Win+Umschalt+S-
Folgen. Abbrechen/USB-Trennung gibt alle gehaltenen Komponenten weiterhin frei.
Für die Korrektur ist die neue UF2 erforderlich. Während einer laufenden
Makroaufnahme werden Tastendrücke aufgezeichnet und unterdrückt; die Aufnahme
vor einem Screenshot-Funktionstest beenden.


### Kompakte Layer-Ansicht auf dem Pad

Die Tastenfelder zeigen alle aktiven Belegungen statt K-Nummer und TD/SEQ.
Die kleinen Ziffern 1–4 bezeichnen die Tippzahl (bei Durchschalten den Schritt),
H die Haltebelegung. Leere Gesten werden ausgelassen. Namen umbrechen, soweit
Platz vorhanden ist; ein abschließendes + kennzeichnet eine gekürzte Anzeige.
Ein > vor dem Layernamen bedeutet Wechseln, ~ bedeutet Momentary.
Bei nicht benannten Tastenkombinationen stehen C/S/A/W für Strg/Umschalt/Alt/Win,
ein vorangestelltes R für rechte Modifikatortasten.
Das unveränderte OMP2-Profil enthält einen Anzeigenamen pro Taste. SD-Öffnen-Aktionen, Snippets und Makros laden ihren eigenen Namen aus dem
Quelltext der vorhandenen OMS1-Datei, auch in weiteren Tipp- und Halteslots.
Das geschieht im SD-Hintergrunddienst, ohne Datei-I/O im Tasteneingabe- oder
Anzeigepfad; Wiedergabe, Dateiübertragungen und Windows-Massenspeicher behalten
Vorrang. Bis zum Laden bzw. bei fehlender Datei erscheint der vorhandene
Hauptname oder MAKRO. Bis zu 31 Zeichen werden gelesen und für die Schrift
vereinfacht (ä → AE, ö → OE, ü → UE, ß → SS); die Tastenfläche bestimmt den
sichtbaren Umbruch bzw. die Kürzung. Bereits vorhandene OMS1-Dateien benötigen
keinen erneuten Upload. Nach einer Umbenennung in der App die Belegung erneut
übertragen. Interne Makros ohne eigene Hauptbelegung nutzen weiterhin einen
anderen passenden Hauptnamen oder MACRO1…16. Der Matrixtester behält seine
technischen Angaben. Prüfungen: `python scripts/test_layer_map.py` und
`python scripts/test_sd_names.py`.
