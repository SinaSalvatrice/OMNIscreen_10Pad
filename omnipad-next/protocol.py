"""OmniPad Next fixed lighting zones, volatile previews and input feedback.

No VIA keymap writes, no K0/encoder system menu writes, no app profile writes.
EEPROM changes occur only on explicit user initiated "LEDs auf Pad speichern".
All writes are staged; only one final commit publishes them. The device is
read back and byte-compared afterwards. Firmware MZ01 is never written to.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from uuid import NAMESPACE_OID, uuid5

from hid_backend import load_hidapi
from key_actions import BUILTINS, TEXT_SELECTION, MACRO_CODE, compile_entry
from pad_profile import (PROFILE_SIZE, SD_FIRST_ACTION, SD_LAST_ACTION, SD_PROFILE_SIZE,
                         U16, action_offsets, internal_macros, profile_with_assignments)
from model import (BASE_GROUPS, COLOR_MODES, EFFECTS, MATRIX_TRIGGER_ZONES,
                   REACTION_PALETTES, SUBZONES, TRIGGERS, ZONE_LEDS, group_reaction, new_light)

VIDS = {(0x4F4D, 0x7789), (0xFEED, 0x7789)}
MATRIX_LAYERS = 9
PALETTE_OFFSET = 36
BRIGHTNESS_BYTES = MATRIX_LAYERS * 4
COLOR_BYTES = PALETTE_OFFSET + MATRIX_LAYERS * 2
LIGHTING_VERSION = 5
LIVE_LED_COUNT = 73
LIVE_CHUNK_BYTES = 27
TRIGGER_FLAGS = {name: 1 << i for i, name in enumerate(TRIGGERS)}
EFFECT_IDS = {value: index for index, value in enumerate(EFFECTS)}
ZONE_MAP = [next(i for i, name in enumerate(SUBZONES) if led in ZONE_LEDS[name])
            for led in range(30)]
SERPENTINE_MAP = [ZONE_MAP[row * 5 + (4 - col if row % 2 else col)]
                  for row in range(6) for col in range(5)]


class ProtocolError(RuntimeError):
    pass


class UnsupportedFirmware(ProtocolError):
    pass


def rgb565(hex_color):
    rgb = [int(hex_color[i:i+2], 16) for i in (1, 3, 5)]
    return (rgb[0] >> 3) << 11 | (rgb[1] >> 2) << 5 | (rgb[2] >> 3)


def zone_record(light, reaction, *, zone):
    """Pack the selected triggers and both animation color modes."""
    enabled = bool(light["enabled"]) and light["animation"] != "Aus"
    # MZ04 flag bit 3: all five Matrix zones respond together instead of
    # responding only in the physical group corresponding to the trigger.
    overall = reaction.get("scope", "Zonenreaktion") == "Gesamtreaktion"
    flags = (int(enabled) | (int(light["reverse"]) << 1) |
             (int(reaction["enabled"]) << 2) | (int(overall) << 3))
    triggers = sum(TRIGGER_FLAGS[t] for t in TRIGGERS if t in reaction["triggers"]
                   and (zone == "frame" or overall or MATRIX_TRIGGER_ZONES[t] == zone))
    color_a = COLOR_MODES.index(light.get("color_a_mode", COLOR_MODES[0]))
    color_b = COLOR_MODES.index(light.get("color_b_mode", COLOR_MODES[0]))
    animation = EFFECT_IDS[light["animation"]] | ((color_a + 3 * color_b) << 4)
    return struct.pack("<BBBBHHBB", animation,
                       round(light["brightness"] * 64 / 100),
                       round(light["speed"] * 255 / 100), flags,
                       rgb565(light["color_a"]), rgb565(light["color_b"]),
                       triggers, max(1, round(reaction["duration"] / 10)))


@dataclass
class LightingPayload:
    zones: dict[tuple[int, int], bytes]
    tints: bytes
    mapping: bytes


@dataclass(frozen=True)
class LiveInputs:
    held: int
    pressed: int
    layer: int
    triggers: int
    preview_allowed: bool
    slider_raw: int | None = None
    slider_percent: int | None = None
    slider_valid: bool = False
    slider_mode: int = 0
    slider_calibrating: bool = False


def prepare_lighting(project):
    if not 1<=len(project["layers"])<=12:
        raise ProtocolError("Unerwartete Layer-Anzahl für das LED-Profil.")
    # MZ05 has room for nine independent lighting profiles. The tenth
    # (GAME) currently displays DEFAULT lighting on the device. Never write
    # a fabricated tenth profile over the stored palette/brightness bytes.
    records = {}
    colors = bytearray(COLOR_BYTES)
    layers=list(project["layers"][:MATRIX_LAYERS])
    layers += [{"groups":{g:new_light(g) for g in BASE_GROUPS}} for _ in range(MATRIX_LAYERS-len(layers))]
    for layer_id, layer in enumerate(layers):
        matrix, frame = (layer["groups"][group] for group in BASE_GROUPS)
        matrix_reaction, frame_reaction = (group_reaction(layer, group) for group in BASE_GROUPS)
        for i, group in enumerate(SUBZONES):
            records[(layer_id, i)] = zone_record(matrix, matrix_reaction, zone=group)
        # Firmware spare storage: rows 8 and 9, slots 0..7.
        records[(MATRIX_LAYERS + layer_id // 5, layer_id % 5)] = zone_record(frame, frame_reaction, zone="frame")
        offset = layer_id * 4
        colors[offset:offset + 4] = bytes(
            light.get(f"color_{channel}_brightness", 100)
            for light in (matrix, frame) for channel in ("a", "b"))
        colors[PALETTE_OFFSET + layer_id] = REACTION_PALETTES.index(matrix_reaction["palette"])
        colors[PALETTE_OFFSET + MATRIX_LAYERS + layer_id] = REACTION_PALETTES.index(frame_reaction["palette"])
    return LightingPayload(records, bytes(colors), bytes(ZONE_MAP))


class Usb:
    def __init__(self, handle):
        self.handle = handle
        self.preview_sequence = 0

    @classmethod
    def connect(cls):
        hid = load_hidapi()
        matches = [e for e in hid.enumerate()
                   if (e.get("vendor_id"), e.get("product_id")) in VIDS
                   and e.get("usage_page") == 0xFF60 and e.get("usage") == 0x61]
        if len(matches) != 1:
            raise ProtocolError("Bitte genau ein OmniPad über VIA/HID verbinden.")
        handle = hid.device()
        handle.open_path(matches[0]["path"])
        return cls(handle)

    def close(self):
        self.handle.close()

    def exchange(self, data, *, timeout=4500):
        packet = bytes(data)
        if len(packet) > 32:
            raise ValueError("HID-Befehl zu lang")
        sent = self.handle.write(b"\x00" + packet.ljust(32, b"\x00"))
        if sent != 33:
            raise ProtocolError("HID-Schreibfehler")
        response = bytes(self.handle.read(32, timeout))
        if len(response) != 32:
            raise ProtocolError("HID-Antwort fehlt oder ist unvollständig")
        if response[0] == 0xFF:
            raise UnsupportedFirmware("Nicht unterstützter Firmwarebefehl")
        if response[:3] != packet[:3]:
            raise ProtocolError(f"Falsche HID-Antwort: {response[:3].hex()}")
        return response

    def sd_card(self):
        from sd_card import SdCard
        return SdCard(self)

    def sync_sd_library(self, entries, cancel=None):
        card = self.sd_card()
        volume = card.volume()
        for entry in entries:
            card.store_macro(compile_entry(entry), entry, volume, cancel)
        return len(entries)

    def capabilities(self):
        info = self.exchange((0x08, 0, 0x71))
        if info[3:7] != b"OMP2":
            raise UnsupportedFirmware("OmniPad-Profil nicht erkannt")
        zones = self.exchange((0x08, 0, 0x7B))
        if zones[3:7] != b"MZ01" or zones[7:10] != bytes((5, 30, 43)):
            raise UnsupportedFirmware("LED-Zonen fehlen")
        try:
            advanced = self.exchange((0x08, 0, 0x7D, 255, 0))
        except UnsupportedFirmware as exc:
            raise UnsupportedFirmware(
                "Die angeschlossene Firmware ist noch MZ01. "
                "Bitte zuerst die neue UF2 flashen; nichts wurde geschrieben."
            ) from exc
        if (advanced[3:7] != b"LX02" or advanced[7:10] != bytes((MATRIX_LAYERS, 6, PALETTE_OFFSET))
                or advanced[10] != LIGHTING_VERSION):
            raise UnsupportedFirmware(
                "Zum Speichern der neuen Farb- und Animationsmodi bitte die aktuelle UF2 flashen.")
        return advanced[11]

    def read_zone(self, row, col):
        return self.exchange((0x08, 0, 0x7A, row, col))[5:15]

    def read_map(self):
        return b"".join(self.exchange((0x08, 0, 0x7A, 255, i))[5:20]
                        for i in range(2))

    def read_live_inputs(self, *, calibrating=False):
        status = self.exchange((0x08, 0, 0x7F, *b'SL02', int(calibrating)), timeout=240)
        if status[3:7] != b"NL01":
            raise UnsupportedFirmware("Firmware ohne Live-Feedback")
        values=struct.unpack_from("<HHBBB", status, 7)
        if status[14:18]==b'SL02':
            return LiveInputs(*values,struct.unpack_from('<H',status,18)[0],status[20],bool(status[21]),status[22],bool(status[23]))
        return LiveInputs(*values)

    def send_preview(self, colors, *, serpentine):
        if len(colors) != LIVE_LED_COUNT:
            raise ValueError("Ein Vorschauframe muss 73 LEDs enthalten.")
        ordered = list(colors)
        if serpentine:
            for offset in (5, 15, 25):
                ordered[offset:offset + 5] = reversed(ordered[offset:offset + 5])
        frame = bytes(component for rgb in ordered for component in rgb)
        self.preview_sequence = (self.preview_sequence + 1) % 256
        for chunk, offset in enumerate(range(0, len(frame), LIVE_CHUNK_BYTES)):
            reply = self.exchange(
                (0x07, 0, 0x7E, chunk, self.preview_sequence,
                 *frame[offset:offset + LIVE_CHUNK_BYTES]), timeout=240)
            if reply[3] == 255:
                return False
            if reply[3:5] != bytes((chunk, self.preview_sequence)):
                raise ProtocolError("Vorschauframe wurde nicht bestätigt.")
        return True

    def stop_preview(self):
        self.exchange((0x07, 0, 0x7E, 255), timeout=240)

    def read_key_profile(self, size=PROFILE_SIZE):
        data = bytearray()
        for offset in range(0, size, 25):
            count = min(25, size - offset)
            reply = self.exchange(struct.pack("<3BHB", 0x08, 0, 0x72, offset, count))
            data.extend(reply[6:6 + count])
        return bytes(data)

    def read_active_profile(self):
        reply = self.exchange((0x08, 0, 0x7C, 255, 0))
        if reply[5] != 1:
            raise ProtocolError("Das Pad meldet ein unbekanntes Anzeigeformat.")
        return bool(reply[6]), reply[8], struct.unpack_from("<I", reply, 10)[0]

    def upload_assignments(self, project, *, migrate_sd=False, cancel=None):
        info = self.exchange(b"\x08\x00\x71SDP1")
        size, generation = struct.unpack_from("<HI", info, 9)
        if info[3:7] != b"OMP2" or size not in (PROFILE_SIZE, SD_PROFILE_SIZE):
            raise UnsupportedFirmware("Die Firmware unterstützt dieses Tastenprofil nicht.")
        if info[19]:
            raise UnsupportedFirmware('Ein fester Firmware-Override ist aktiv. Unter Gerät den Override entfernen, neu bauen und die neue UF2 flashen, bevor App-Belegungen übertragen werden.')
        if len(project['layers']) in (7,8) and info[20]<2:
            raise UnsupportedFirmware('Für genau sieben oder acht frei verwaltete Layer bitte zuerst die aktuelle UF2 flashen. Ältere Firmware würde gelöschte Layer beim Neustart wieder ergänzen.')
        if not info[17] & 4:
            raise UnsupportedFirmware("Für frei belegbare Tasten, K0 und Encoder-Halten bitte die neue UF2 flashen.")
        if not info[17] & 8 and any(BUILTINS.get(action) == TEXT_SELECTION
                for layer in project["layers"] for slots in layer["actions"].values()
                for action in slots.values()):
            raise UnsupportedFirmware("Für Text markieren mit gehaltenem Linksklick und Umschalt bitte die neue UF2 flashen.")
        from key_actions import PREVIOUS_LAYER_ACTION,PREVIOUS_LAYER,compile_entry,project_actions
        referenced={action[8:] for layer in project['layers'] for slots in layer['actions'].values()
                    for action in slots.values() if action.startswith('library:')}
        data_steps=[step for entry in project.get('library',[]) if entry['id'] in referenced
                    for step in struct.iter_unpack('<BH',compile_entry(entry,action_codes=project_actions(project['layers'])))]
        previous=any(action==PREVIOUS_LAYER_ACTION for layer in project['layers'] for slots in layer['actions'].values() for action in slots.values())
        if (previous or any(code==PREVIOUS_LAYER and op>=5 for op,code in data_steps)) and not info[21]&1:
            raise UnsupportedFirmware('Für „Zur letzten Layer“ bitte zuerst die aktuelle UF2 flashen.')
        if any(op>=5 for op,code in data_steps) and not info[21]&2:
            raise UnsupportedFirmware('Für Layer-/Systemaktionen im erweiterten Makro bitte zuerst die aktuelle UF2 flashen.')
        if project.get('slider_calibration') is not None and not info[22]&1:
            raise UnsupportedFirmware('Für die Reglerkalibrierung bitte zuerst die aktuelle UF2 flashen.')
        screenshot=any(action=='Screenshot' for layer in project['layers'] for slots in layer['actions'].values() for action in slots.values())
        if (screenshot or any(code==0x0A16 and op!=4 for op,code in data_steps)) and not info[22]&4:
            raise UnsupportedFirmware('Für die korrigierte Screenshot-Ausgabe bitte zuerst die aktuelle UF2 flashen.')
        sd_enabled = size == SD_PROFILE_SIZE and bool(info[16] & 128)
        if migrate_sd and not sd_enabled:
            raise UnsupportedFirmware("Bitte die Firmware mit der SD-Dateiverwaltung flashen.")
        if info[8] and len(project["layers"])>info[8]:
            raise UnsupportedFirmware(f"Dieses Pad unterstützt höchstens {info[8]} Layer.")
        current = self.read_key_profile(size) if info[7] else None
        entries = project.get("library", ())
        card = self.sd_card() if sd_enabled and (migrate_sd or any(
            entry.get("storage") == "sd" for entry in entries)) else None
        if card is not None:
            card.cancel = cancel
        payload = profile_with_assignments(project, current, encoder_push=bool(info[16] & 32),
                                           sd_enabled=sd_enabled, card=card, fixed_gestures=bool(info[17] & 1),
                                           momentary_layers=bool(info[17] & 2))
        if migrate_sd:
            payload = self.migrate_sd_macros(payload, entries, card, cancel)
        if card is not None:
            card.check_cancel(cancel)
        updated = payload != current
        if updated:
            self.write_key_profile(payload, generation)
            generation = (generation + 1) & 0xFFFFFFFF
        layer = project["active_layer"]
        layer_name = project["layers"][layer]["name"]
        if info[16] & 64:
            self.exchange(struct.pack("<5BI", 0x07, 0, 0x7C, 1, layer, generation))
            if self.read_active_profile() != (True, layer, generation):
                raise ProtocolError("Die Belegung ist gespeichert. Der gewünschte Layer wurde am Pad nicht aktiv.")
            return f"App-Profil aktiv · Display zeigt {layer_name}"
        active, active_layer, _ = self.read_active_profile()
        if not active:
            return "Belegung gespeichert · am Pad App Profile unter Config Source wählen."
        if active_layer != layer:
            return f"Belegung gespeichert · am Pad Layer {layer_name} öffnen."
        return f"App-Profil aktiv · Display zeigt {layer_name}"

    def write_key_profile(self, payload, generation):
        checksum = 2166136261
        for value in payload:
            checksum = ((checksum ^ value) * 16777619) & 0xFFFFFFFF
        self.exchange(struct.pack("<3BII", 0x07, 0, 0x73, checksum, generation))
        for offset in range(0, len(payload), 25):
            chunk = payload[offset:offset + 25]
            self.exchange(struct.pack("<3BHB", 0x07, 0, 0x74, offset, len(chunk)) + chunk)
        self.exchange((0x07, 0, 0x75), timeout=12000)
        if self.read_key_profile(len(payload)) != payload:
            raise ProtocolError("Die zurückgelesene Belegung stimmt nicht mit dem Projekt überein.")

    @staticmethod
    def migrate_sd_macros(payload, entries, card, cancel):
        volume = card.volume()
        macros = internal_macros(payload)
        profile = bytearray(payload)
        offsets = tuple(action_offsets(profile))
        old_volume, = struct.unpack_from("<I", payload, PROFILE_SIZE)
        if old_volume != volume and any(SD_FIRST_ACTION <= U16.unpack_from(profile, offset)[0] <= SD_LAST_ACTION
                                        for offset in offsets):
            raise ProtocolError("Bestehende Zuordnungen verweisen auf eine andere SD-Karte.")
        for entry in entries:
            card.store_macro(compile_entry(entry), entry, volume, cancel)
        migrated = {}
        for index, bytecode in macros.items():
            if not bytecode:
                continue
            identifier = uuid5(NAMESPACE_OID, f"omnipad-slot-{index}:{bytecode.hex()}").hex
            entry = {"id": identifier, "kind": "macro", "storage": "sd",
                     "name": f"Pad-Makro {index + 1}",
                     "steps": [list(step) for step in struct.iter_unpack("<BH", bytecode)]}
            # Keep the original internal pool and require a valid SD sequence before switching.
            compile_entry(entry)
            migrated[MACRO_CODE + index] = card.store_macro(bytecode, entry, volume, cancel)
        for offset in offsets:
            old_code, = U16.unpack_from(profile, offset)
            if old_code in migrated:
                U16.pack_into(profile, offset, migrated[old_code])
        struct.pack_into("<I", profile, PROFILE_SIZE, volume)
        return bytes(profile)

    def read_tints(self):
        output = bytearray()
        for offset in range(0, COLOR_BYTES, 25):
            size = min(25, COLOR_BYTES - offset)
            output.extend(self.exchange((0x08, 0, 0x7D, offset, size))[5:5 + size])
        return bytes(output)

    def read_state(self):
        result = {}
        for layer in range(MATRIX_LAYERS):
            for zone in range(5):
                result[(layer, zone)] = self.read_zone(layer, zone)
        for layer in range(MATRIX_LAYERS):
            result[(MATRIX_LAYERS + layer // 5, layer % 5)] = self.read_zone(
                MATRIX_LAYERS + layer // 5, layer % 5)
        return LightingPayload(result, self.read_tints(), self.read_map())

    def upload(self, project, on_progress=None, *, layer=None):
        payload = prepare_lighting(project)
        stored_version = self.capabilities()
        current = self.read_state()
        # Never rewrite the physical winding (straight vs serpentine).
        # Matrix/Frame editing only changes animations and trigger overlays.
        if current.mapping not in (bytes(ZONE_MAP), bytes(SERPENTINE_MAP)):
            raise ProtocolError("Physische LED-Zonen weichen von der erkannten Verdrahtung ab. "
                                "Keine Änderung, um die Zonenzuordnung zu schützen.")
        payload.mapping = current.mapping
        payload.tints = (payload.tints[:BRIGHTNESS_BYTES]
                         + current.tints[BRIGHTNESS_BYTES:PALETTE_OFFSET]
                         + payload.tints[PALETTE_OFFSET:])
        if layer is not None:
            if not 0 <= layer < MATRIX_LAYERS:
                raise ProtocolError("Das Pad speichert neun eigene Lichtprofile. Weitere Layer verwenden "
                                    "das Startlayer-Licht; ihre eigenen LED-Einstellungen bleiben im PC-Projekt.")
            if stored_version != LIGHTING_VERSION:
                raise ProtocolError("Einmalig alle Layer speichern, um das LED-Speicherformat zu aktualisieren.")
            selected = {(layer, z) for z in range(len(SUBZONES))}
            selected.add((MATRIX_LAYERS + layer // 5, layer % 5))
            payload.zones = {key: payload.zones[key] if key in selected else value
                             for key, value in current.zones.items()}
            colors = bytearray(current.tints)
            start = layer * 4
            colors[start:start + 4] = payload.tints[start:start + 4]
            for offset in (PALETTE_OFFSET + layer, PALETTE_OFFSET + MATRIX_LAYERS + layer):
                colors[offset] = payload.tints[offset]
            payload.tints = bytes(colors)
        if stored_version == LIGHTING_VERSION and current == payload:
            return "Die LED-Konfiguration ist bereits identisch."
        try:
            actions = list(sorted(payload.zones.items()))
            for index, ((layer, zone), data) in enumerate(actions):
                self.exchange((0x07, 0, 0x7A, layer, zone, *data))
                if on_progress:
                    on_progress(index + 1, len(actions))
            for index in range(2):
                offset = index * 15
                self.exchange((0x07, 0, 0x7A, 255, index,
                               *payload.mapping[offset:offset + 15]))
            for offset in range(0, len(payload.tints), 25):
                chunk = payload.tints[offset:offset + 25]
                self.exchange((0x07, 0, 0x7D, offset, len(chunk), *chunk))
            # Stage is valid. Publish only once, after every preceding HID ACK.
            self.exchange((0x07, 0, 0x7B, LIGHTING_VERSION))
        except Exception:
            try:
                self.exchange((0x07, 0, 0x7B, 0))
            except Exception:
                pass
            raise
        applied = self.read_state()
        if applied != payload:
            raise ProtocolError("Gerät antwortet, aber zurückgelesene LEDs weichen ab.")
        return "LEDs auf dem Pad gespeichert und vollständig zurückgelesen."
