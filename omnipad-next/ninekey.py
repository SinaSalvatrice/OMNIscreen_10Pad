"""Nine Key Macro Master VIA keymap and custom channel 1 client."""
from __future__ import annotations

import colorsys
import struct
from dataclasses import dataclass

VID, PID = 0xFEED, 0x9B01
ROWS, COLS, LAYERS = 3, 3, 17
KEY_NAMES = tuple(f'K{i}' for i in range(1, ROWS * COLS + 1))
INPUT_NAMES = (*KEY_NAMES, 'Encoder links', 'Encoder rechts', 'Encoder kurz')
LAYER_NAMES = (
    'BASE', 'WINDOW', 'TEXT', 'MEDIA', 'MEDIA GAME', 'DEV', 'VSC', 'RGB',
    'RGBMOD', 'RGBADJ', 'MARK', 'WORK', 'WORK ALT', 'NAV', 'PROMPT', 'SELECT', 'GAME',
)

CUSTOM_CHANNEL = 1
FIRMWARE_ENCODER_VERSION = 0x0000000C
ENCODER_DEFAULT_CODE = 0x0001  # KC_TRNS = firmware layer default

MACRO_BASE = 0x7700
MACRO_COUNT = 16
MACRO_CHUNK = 28

OMNI_TO_QMK_EFFECT = {
    'Aus': 10,
    'Statisch': 5,
    'Atmen': 1,
    'Wellenlauf': 8,
    'Lauflicht': 2,
    'Farbwechsel': 8,
    'Pingpong': 14,
    'Doppellauflicht': 6,
    'Glitzern': 3,
    'Verlauf': 16,
    'Streifen': 7,
    'Geteilt': 17,
    'Wandernde Streifen': 9,
}

QMK_TO_OMNI_EFFECT = {
    0: 'Glitzern',
    1: 'Atmen',
    2: 'Lauflicht',
    3: 'Glitzern',
    4: 'Atmen',
    5: 'Statisch',
    6: 'Doppellauflicht',
    7: 'Streifen',
    8: 'Farbwechsel',
    9: 'Wandernde Streifen',
    10: 'Aus',
    11: 'Wellenlauf',
    12: 'Glitzern',
    13: 'Wellenlauf',
    14: 'Pingpong',
    15: 'Lauflicht',
    16: 'Verlauf',
    17: 'Geteilt',
    18: 'Wellenlauf',
}

RGB_LAYER_NAMES = ('BASE', 'WINDOW', 'TEXT', 'MEDIA', 'GAME', 'VSC', 'RGB', 'PROMPT', 'INK')
LAYER_TO_RGB_SLOT = {
    0: 0, 1: 1, 10: 1, 2: 2, 3: 3, 4: 3, 5: 4, 16: 4,
    6: 5, 13: 5, 7: 6, 8: 6, 9: 6, 14: 7, 11: 8, 12: 8, 15: 0,
}

OLED_PAGES = ('Keys', 'Tap Dance', 'RGB Help', 'System Help')
RGB_EFFECTS = (
    'Wild', 'Breathing', 'Running', 'Twinkle', 'Pulse', 'Solid', 'Comet',
    'Scan', 'Rainbow', 'Stack', 'Off', 'Nav Blink', 'Typewriter',
    'Visualizer', 'Pong', 'Packet', 'Bloom', 'Sweep', 'Tilt',
)
RGB_ZONES = ('key', 'gap', 'frame')
RGB_ZONE_LABELS = {
    'key': 'Tasten-LEDs (9)',
    'gap': 'Zwischenraum-LEDs (6)',
    'frame': 'Rahmen-LEDs (50)',
}

ID_OLED_VIEW = 1
ZONE_VALUE_IDS = {
    'key': (3, 4, 5, 6),       # color, brightness, effect, speed
    'frame': (7, 8, 9, 10),
    'gap': (11, 12, 13, 14),
}
ID_ENCODER_CCW = 15
ID_ENCODER_CW = 16
ID_ENCODER_PRESS = 17
ENCODER_SLOTS = (
    ('Encoder links', ID_ENCODER_CCW),
    ('Encoder rechts', ID_ENCODER_CW),
    ('Encoder kurz', ID_ENCODER_PRESS),
)


class ViaError(RuntimeError):
    pass


@dataclass(frozen=True)
class Snapshot:
    path: object
    codes: tuple


@dataclass(frozen=True)
class ZoneLight:
    hue: int
    sat: int
    val: int
    effect: int
    speed: int


@dataclass(frozen=True)
class CustomState:
    path: object
    firmware_version: int
    encoder_supported: bool
    oled_view: int
    encoder_codes: tuple[int, int, int]
    rgb_slot: int
    zones: dict[str, ZoneLight]


def qmk_hs_to_hex(hue: int, sat: int) -> str:
    """Convert QMK hue/saturation (0..255) at full value to #RRGGBB."""
    r, g, b = colorsys.hsv_to_rgb((hue & 0xFF) / 255.0, max(0, min(255, sat)) / 255.0, 1.0)
    return f"#{round(r * 255):02X}{round(g * 255):02X}{round(b * 255):02X}"


def hex_to_qmk_hs(color: str) -> tuple[int, int]:
    """Convert #RRGGBB to QMK hue/saturation (0..255)."""
    text = color.strip()
    if len(text) != 7 or not text.startswith('#'):
        raise ValueError(f"Ungültige Farbe: {color}")
    r = int(text[1:3], 16) / 255.0
    g = int(text[3:5], 16) / 255.0
    b = int(text[5:7], 16) / 255.0
    h, s, _ = colorsys.rgb_to_hsv(r, g, b)
    return round(h * 255) & 0xFF, max(0, min(255, round(s * 255)))


def interface(hid):
    paths = {
        d['path'] for d in hid.enumerate(VID, PID)
        if d.get('vendor_id') == VID and d.get('product_id') == PID
        and d.get('usage_page') == 0xFF60 and d.get('usage') == 0x61
        and d.get('path')
    }
    if len(paths) != 1:
        raise ViaError(
            "9-Key nicht verbunden." if not paths
            else "Mehrere 9-Key-Geräte gefunden. Bitte nur eins anschließen."
        )
    return paths.pop()


def is_ninekey_connected(hid=None) -> bool:
    """Return True iff exactly one 9-Key VIA Raw HID interface is present."""
    try:
        if hid is None:
            from hid_backend import load_hidapi
            hid = load_hidapi()
        interface(hid)
        return True
    except (ImportError, OSError, RuntimeError, ValueError):
        return False


class NineKey:
    def __init__(self, dev):
        self.dev = dev

    def request(self, command, argument=b'', echo=0):
        payload = bytes([command]) + argument
        if self.dev.write(b'\0' + payload.ljust(32, b'\0')) not in (32, 33):
            raise ViaError("USB-Übertragung fehlgeschlagen.")
        result = bytes(self.dev.read(33, 450))
        if len(result) == 33 and result[0] == 0:
            result = result[1:]
        if len(result) != 32 or result[:1 + echo] != payload[:1 + echo]:
            raise ViaError("Ungültige oder fehlende VIA-Antwort.")
        return result

    def handshake(self):
        if self.request(1)[1:3] not in (b'\x00\x0c', b'\x00\x0d') or self.request(0x11)[1] != LAYERS:
            raise ViaError("Firmware nicht unterstützt (VIA 12/13 und 17 Layer erwartet).")

    def firmware_version(self) -> int:
        res = self.request(2, b'\x04', 1)
        return int.from_bytes(res[2:6], 'big')

    @staticmethod
    def location(layer, index):
        if not (0 <= layer < LAYERS and 0 <= index < ROWS * COLS):
            raise ValueError("Taste oder Layer außerhalb der 9-Key-Matrix.")
        return bytes((layer, *divmod(index, COLS)))

    def read(self, layer, index):
        addr = self.location(layer, index)
        return int.from_bytes(self.request(4, addr, 3)[4:6], 'big')

    def write(self, layer, index, expected, code):
        addr = self.location(layer, index)
        data = code.to_bytes(2, 'big')
        if expected is not None and self.read(layer, index) != expected:
            raise ViaError("Belegung wurde inzwischen geändert. Bitte neu einlesen.")
        if expected != code:
            self.request(5, addr + data, 5)
        if self.read(layer, index) != code:
            raise ViaError("Speichern nicht bestätigt. Bitte neu einlesen.")

    def custom_get(self, value_id: int, *args: int) -> bytes:
        res = self.request(8, bytes((CUSTOM_CHANNEL, value_id, *args)), 2)
        if res[0] == 0xFF:
            raise ViaError("Benutzerdefinierter VIA-Befehl nicht unterstützt.")
        return res[3:]

    def custom_set(self, value_id: int, *args: int) -> None:
        res = self.request(7, bytes((CUSTOM_CHANNEL, value_id, *args)), 2)
        if res[0] == 0xFF:
            raise ViaError("Benutzerdefinierter VIA-Befehl nicht unterstützt.")

    def custom_save(self) -> None:
        res = self.request(9, bytes((CUSTOM_CHANNEL, 0)), 1)
        if res[0] == 0xFF:
            raise ViaError("EEPROM-Speichern nicht unterstützt.")

    def read_oled_view(self) -> int:
        return self.custom_get(ID_OLED_VIEW, 0)[0]

    def write_oled_view(self, view: int) -> int:
        self.custom_set(ID_OLED_VIEW, view)
        self.custom_save()
        actual = self.read_oled_view()
        if actual != view:
            raise ViaError("OLED-Startseite wurde vom Gerät nicht bestätigt.")
        return actual

    def read_encoder_code(self, value_id: int, layer: int) -> int:
        if not 0 <= layer < LAYERS:
            raise ValueError("Layer außerhalb des 9-Key-Bereichs.")
        data = self.custom_get(value_id, layer, 0, 0)
        return int.from_bytes(data[1:3], 'big')

    def write_encoder_code(self, value_id: int, layer: int, expected: int | None, code: int) -> int:
        if not 0 <= layer < LAYERS:
            raise ValueError("Layer außerhalb des 9-Key-Bereichs.")
        if expected is not None and self.read_encoder_code(value_id, layer) != expected:
            raise ViaError("Encoder-Belegung wurde inzwischen geändert. Bitte neu einlesen.")
        self.custom_set(value_id, layer, (code >> 8) & 0xFF, code & 0xFF)
        self.custom_save()
        actual = self.read_encoder_code(value_id, layer)
        if actual != code:
            raise ViaError("Encoder-Speicherung nicht bestätigt. Bitte neu einlesen.")
        return actual

    def read_zone_light(self, zone: str, slot: int) -> ZoneLight:
        if not 0 <= slot < len(RGB_LAYER_NAMES):
            raise ValueError("RGB-Slot außerhalb 0..8.")
        id_color, id_val, id_eff, id_spd = ZONE_VALUE_IDS[zone]
        col = self.custom_get(id_color, slot, 0, 0)
        val = self.custom_get(id_val, slot, 0)[1]
        eff = self.custom_get(id_eff, slot, 0)[1]
        spd = self.custom_get(id_spd, slot, 0)[1]
        return ZoneLight(hue=col[1], sat=col[2], val=val, effect=eff, speed=spd)

    def write_zone_light(self, zone: str, slot: int, light: ZoneLight) -> ZoneLight:
        if not 0 <= slot < len(RGB_LAYER_NAMES):
            raise ValueError("RGB-Slot außerhalb 0..8.")
        id_color, id_val, id_eff, id_spd = ZONE_VALUE_IDS[zone]
        self.custom_set(id_color, slot, light.hue & 0xFF, light.sat & 0xFF)
        self.custom_set(id_val, slot, max(0, min(255, light.val)))
        self.custom_set(id_eff, slot, max(0, min(len(RGB_EFFECTS) - 1, light.effect)))
        self.custom_set(id_spd, slot, max(1, min(255, light.speed)))
        return self.read_zone_light(zone, slot)

    def macro_count(self) -> int:
        res = self.request(0x0C)
        if res[0] == 0xFF:
            raise ViaError("QMK VIA Makros werden von dieser Firmware nicht unterstützt.")
        return res[1]

    def macro_buffer_size(self) -> int:
        res = self.request(0x0D)
        if res[0] == 0xFF:
            raise ViaError("QMK Makro-Puffergröße konnte nicht gelesen werden.")
        return int.from_bytes(res[1:3], 'big')

    def read_macro_buffer(self) -> bytes:
        total = self.macro_buffer_size()
        out = bytearray()
        offset = 0
        while offset < total:
            chunk = min(MACRO_CHUNK, total - offset)
            res = self.request(0x0E, bytes((offset >> 8, offset & 0xFF, chunk)), 3)
            out.extend(res[4:4 + chunk])
            offset += chunk
        return bytes(out[:total])

    def write_macro_buffer(self, data: bytes, *, existing: bytes | None = None) -> bytes:
        total = self.macro_buffer_size()
        if len(data) != total:
            raise ValueError("Makropuffer-Größe stimmt nicht mit dem Gerät überein.")
        if total and data[-1] != 0:
            raise ValueError("Makropuffer muss mit 0x00 enden.")
        base = existing if existing is not None and len(existing) == total else None
        offset = 0
        while offset < total:
            chunk = min(MACRO_CHUNK, total - offset)
            slice_bytes = data[offset:offset + chunk]
            if base is None or base[offset:offset + chunk] != slice_bytes:
                self.request(0x0F, bytes((offset >> 8, offset & 0xFF, chunk)) + slice_bytes, 3)
            offset += chunk
        readback = self.read_macro_buffer()
        if readback != data:
            raise ViaError("Makropuffer wurde vom 9-Key nicht bestätigt.")
        return readback

    def read_macros(self) -> list[bytes]:
        count = self.macro_count()
        return split_macro_buffer(self.read_macro_buffer(), count)

    def write_macro_slots(self, slot_updates: dict[int, bytes]) -> list[bytes]:
        if not slot_updates:
            return self.read_macros()
        count = self.macro_count()
        total = self.macro_buffer_size()
        existing_raw = self.read_macro_buffer()
        slots = split_macro_buffer(existing_raw, count)
        for slot, payload in slot_updates.items():
            if not 0 <= slot < count:
                raise ValueError(f"QMK Makro-Slot M{slot} außerhalb 0..{count - 1}.")
            if b'\x00' in payload:
                raise ValueError("Kompiliertes QMK-Makro enthält unzulässiges Nullbyte.")
            slots[slot] = payload
        packed = pack_macro_buffer(slots, count, total)
        self.write_macro_buffer(packed, existing=existing_raw)
        return split_macro_buffer(packed, count)


def find_device(hid=None):
    if hid is None:
        from hid_backend import load_hidapi
        hid = load_hidapi()
    return interface(hid)


def _open_client(hid=None, expected_path=None):
    if hid is None:
        from hid_backend import load_hidapi
        hid = load_hidapi()
    path = interface(hid)
    if expected_path is not None and path != expected_path:
        raise ViaError("Gerät wurde gewechselt. Bitte neu einlesen.")
    ctor = getattr(hid, 'device', None)
    dev = hid.Device(path=path) if ctor is None else ctor()
    if ctor is not None:
        dev.open_path(path)
    return path, dev


def transact(layer, *, change=None, hid=None):
    path, dev = _open_client(hid, expected_path=change[0] if change is not None else None)
    try:
        qmk = NineKey(dev)
        qmk.handshake()
        if change is not None:
            _, index, expected, code = change
            qmk.write(layer, index, expected, code)
        return Snapshot(path, tuple(qmk.read(layer, i) for i in range(ROWS * COLS)))
    finally:
        dev.close()


def read_device_state(layer: int, rgb_slot: int | None = None, *, hid=None) -> tuple[Snapshot, CustomState]:
    """Read keymap, firmware capabilities, OLED view, encoder bindings, and RGB slot."""
    if rgb_slot is None:
        rgb_slot = LAYER_TO_RGB_SLOT.get(layer, 0)
    path, dev = _open_client(hid)
    try:
        qmk = NineKey(dev)
        qmk.handshake()
        codes = tuple(qmk.read(layer, i) for i in range(ROWS * COLS))
        fw_ver = qmk.firmware_version()
        enc_ok = fw_ver >= FIRMWARE_ENCODER_VERSION
        oled_view = qmk.read_oled_view()
        if enc_ok:
            enc_codes = (
                qmk.read_encoder_code(ID_ENCODER_CCW, layer),
                qmk.read_encoder_code(ID_ENCODER_CW, layer),
                qmk.read_encoder_code(ID_ENCODER_PRESS, layer),
            )
        else:
            enc_codes = (ENCODER_DEFAULT_CODE, ENCODER_DEFAULT_CODE, ENCODER_DEFAULT_CODE)
        zones = {zone: qmk.read_zone_light(zone, rgb_slot) for zone in RGB_ZONES}
        return Snapshot(path, codes), CustomState(
            path=path,
            firmware_version=fw_ver,
            encoder_supported=enc_ok,
            oled_view=oled_view,
            encoder_codes=enc_codes,
            rgb_slot=rgb_slot,
            zones=zones,
        )
    finally:
        dev.close()


def write_keys(layer: int, changes: list[tuple[int, int | None, int]], expected_path=None, *, hid=None) -> Snapshot:
    """Apply one or more keycode updates on a layer and verify readback."""
    path, dev = _open_client(hid, expected_path=expected_path)
    try:
        qmk = NineKey(dev)
        qmk.handshake()
        for index, expected, _code in changes:
            if expected is not None and qmk.read(layer, index) != expected:
                raise ViaError("Belegung wurde inzwischen geändert. Bitte neu einlesen.")
        for index, expected, code in changes:
            qmk.write(layer, index, None if expected is None else expected, code)
        return Snapshot(path, tuple(qmk.read(layer, i) for i in range(ROWS * COLS)))
    finally:
        dev.close()


def write_encoder(layer: int, value_id: int, expected: int | None, code: int, expected_path=None, *, hid=None) -> int:
    """Write one encoder action (CCW/CW/press) for a layer and persist to EEPROM."""
    path, dev = _open_client(hid, expected_path=expected_path)
    try:
        qmk = NineKey(dev)
        qmk.handshake()
        if qmk.firmware_version() < FIRMWARE_ENCODER_VERSION:
            raise ViaError("Aktuelle 9-Key-UF2 flashen, um den Encoder über USB zu belegen.")
        return qmk.write_encoder_code(value_id, layer, expected, code)
    finally:
        dev.close()


def write_oled_page(view: int, expected_path=None, *, hid=None) -> int:
    """Persist the default OLED legend page (0..3)."""
    if not 0 <= view < len(OLED_PAGES):
        raise ValueError("OLED-Seite außerhalb 0..3.")
    path, dev = _open_client(hid, expected_path=expected_path)
    try:
        qmk = NineKey(dev)
        qmk.handshake()
        return qmk.write_oled_view(view)
    finally:
        dev.close()


def preview_rgb_slot(slot: int, zones: dict[str, ZoneLight], expected_path=None, *, hid=None) -> None:
    """Write Key/Gap/Frame LED settings to RAM only (no EEPROM save) for live preview."""
    _, dev = _open_client(hid, expected_path=expected_path)
    try:
        qmk = NineKey(dev)
        qmk.handshake()
        for zone in RGB_ZONES:
            if zone in zones:
                qmk.write_zone_light(zone, slot, zones[zone])
    finally:
        dev.close()


def write_rgb_slot(slot: int, zones: dict[str, ZoneLight], expected_path=None, *, hid=None) -> dict[str, ZoneLight]:
    """Write Key/Gap/Frame LED settings for an RGB layer slot and persist to EEPROM."""
    path, dev = _open_client(hid, expected_path=expected_path)
    try:
        qmk = NineKey(dev)
        qmk.handshake()
        written = {}
        for zone in RGB_ZONES:
            if zone in zones:
                written[zone] = qmk.write_zone_light(zone, slot, zones[zone])
        qmk.custom_save()
        for zone in list(written):
            readback = qmk.read_zone_light(zone, slot)
            if readback != written[zone]:
                raise ViaError(f"LED-Daten für {RGB_ZONE_LABELS[zone]} nicht bestätigt.")
            written[zone] = readback
        return written
    finally:
        dev.close()


def write_rgb_all_slots(
    slot_zones: dict[int, dict[str, ZoneLight]],
    expected_path=None,
    *,
    hid=None,
) -> dict[int, dict[str, ZoneLight]]:
    """Persist RGB settings across multiple 9-Key RGB slots in one USB session."""
    path, dev = _open_client(hid, expected_path=expected_path)
    try:
        qmk = NineKey(dev)
        qmk.handshake()
        written: dict[int, dict[str, ZoneLight]] = {}
        for slot, zones in sorted(slot_zones.items()):
            slot_out = {}
            for zone in RGB_ZONES:
                if zone in zones:
                    slot_out[zone] = qmk.write_zone_light(zone, slot, zones[zone])
            written[slot] = slot_out
        qmk.custom_save()
        for slot, slot_out in written.items():
            for zone, expected in slot_out.items():
                readback = qmk.read_zone_light(zone, slot)
                if readback != expected:
                    raise ViaError(f"LED-Daten für Slot {slot} ({RGB_ZONE_LABELS[zone]}) nicht bestätigt.")
        return written
    finally:
        dev.close()


def split_macro_buffer(raw: bytes, count: int) -> list[bytes]:
    """Decode QMK VIA NUL-delimited dynamic macro buffer into slot payloads."""
    slots: list[bytes] = []
    pos = 0
    for _ in range(count):
        end = raw.find(0, pos)
        if end == -1:
            slots.append(raw[pos:] if pos < len(raw) else b'')
            pos = len(raw)
        else:
            slots.append(raw[pos:end])
            pos = end + 1
    return slots


def pack_macro_buffer(slots: list[bytes] | tuple[bytes, ...], count: int, buffer_size: int) -> bytes:
    """Pack NUL-delimited macro slots into a fixed-size zero-terminated VIA buffer."""
    if len(slots) != count:
        raise ValueError(f"Erwartet {count} Makro-Slots, erhalten: {len(slots)}.")
    buf = bytearray()
    for slot in slots:
        if b'\x00' in slot:
            raise ValueError("Makrodaten dürfen kein 0x00-Byte enthalten.")
        buf.extend(slot)
        buf.append(0)
    if len(buf) > buffer_size:
        raise ViaError(
            f"9-Key Makrospeicher voll ({len(buf)}/{buffer_size} Byte). "
            "Bitte nicht genutzte Snippets/Makros kürzen oder freigeben."
        )
    if buffer_size > len(buf):
        buf.extend(b'\x00' * (buffer_size - len(buf)))
    return bytes(buf)


def compile_qmk_macro(entry: dict, *, action_codes=None) -> bytes:
    """Compile an OmniPad library entry into QMK VIA send_string bytecode."""
    from key_actions import compile_entry

    packed = compile_entry({**entry, 'storage': 'sd'}, action_codes=action_codes)
    out = bytearray()
    for op, value in struct.iter_unpack('<BH', packed):
        if op >= 5:
            raise ValueError(
                "Erweiterte OmniPad-System-/Layer-Schritte werden über QMK-Makros "
                "auf dem 9-Key nicht unterstützt."
            )
        if op == 4:
            out.extend((1, 4))
            out.extend(str(value).encode('ascii'))
            out.append(ord('|'))
            continue
        keycode = value & 0xFF
        if keycode == 0:
            raise ValueError("Ungültiger Tastencode 0 im QMK-Makro.")
        mods: list[int] = []
        if value & 0x0100:
            mods.append(0xE0)
        if value & 0x0200:
            mods.append(0xE1)
        if value & 0x1000:
            mods.append(0xE6)  # AltGr (RAlt)
        elif value & 0x0400:
            mods.append(0xE2)
        if value & 0x0800:
            mods.append(0xE3)
        if op == 1:
            for mod in mods:
                out.extend((1, 2, mod))
            out.extend((1, 1, keycode))
            for mod in reversed(mods):
                out.extend((1, 3, mod))
        elif op == 2:
            for mod in mods:
                out.extend((1, 2, mod))
            out.extend((1, 2, keycode))
        elif op == 3:
            out.extend((1, 3, keycode))
            for mod in reversed(mods):
                out.extend((1, 3, mod))
    return bytes(out)


def read_macro_slots(expected_path=None, *, hid=None) -> tuple[int, list[bytes]]:
    """Read buffer size and current raw payloads of all VIA dynamic macro slots."""
    _path, dev = _open_client(hid, expected_path=expected_path)
    try:
        qmk = NineKey(dev)
        qmk.handshake()
        return qmk.macro_buffer_size(), qmk.read_macros()
    finally:
        dev.close()


def write_ninekey_layer(
    layer: int,
    key_codes: list[int] | tuple[int, ...],
    encoder_codes: list[int] | tuple[int, int, int],
    macro_updates: dict[int, bytes] | None = None,
    *,
    expected_path=None,
    hid=None,
) -> tuple[Snapshot, tuple[int, int, int]]:
    """Persist QMK dynamic macros, matrix keys and encoder codes for one 9-Key layer."""
    if len(key_codes) != ROWS * COLS or len(encoder_codes) != 3:
        raise ValueError("Ungültige Anzahl an Tasten- oder Encoder-Codes für 9-Key.")
    path, dev = _open_client(hid, expected_path=expected_path)
    try:
        qmk = NineKey(dev)
        qmk.handshake()
        if macro_updates:
            qmk.write_macro_slots(macro_updates)
        current_keys = [qmk.read(layer, i) for i in range(ROWS * COLS)]
        for i, code in enumerate(key_codes):
            if current_keys[i] != code:
                qmk.write(layer, i, current_keys[i], code)
        encoder_ids = (ID_ENCODER_CCW, ID_ENCODER_CW, ID_ENCODER_PRESS)
        fw_ver = qmk.firmware_version()
        if fw_ver >= FIRMWARE_ENCODER_VERSION:
            actual_enc = []
            for value_id, target_code in zip(encoder_ids, encoder_codes):
                cur = qmk.read_encoder_code(value_id, layer)
                if cur != target_code:
                    actual_enc.append(qmk.write_encoder_code(value_id, layer, cur, target_code))
                else:
                    actual_enc.append(cur)
        else:
            if any(code != ENCODER_DEFAULT_CODE for code in encoder_codes):
                raise ViaError("Aktuelle 9-Key-UF2 flashen, um den Encoder über USB zu belegen.")
            actual_enc = [ENCODER_DEFAULT_CODE, ENCODER_DEFAULT_CODE, ENCODER_DEFAULT_CODE]
        snap = Snapshot(path, tuple(qmk.read(layer, i) for i in range(ROWS * COLS)))
        return snap, (actual_enc[0], actual_enc[1], actual_enc[2])
    finally:
        dev.close()


def omni_light_to_zonelight(light: dict) -> ZoneLight:
    """Convert a unified OmniPad light dictionary to a 9-Key QMK ZoneLight."""
    enabled = bool(light.get('enabled', True)) and light.get('animation', 'Statisch') != 'Aus'
    hue, sat = hex_to_qmk_hs(light.get('color_a', '#55A69D'))
    val = max(0, min(255, round(int(light.get('brightness', 50)) * 255 / 100)))
    speed = max(1, min(255, round(int(light.get('speed', 30)) * 255 / 100)))
    if not enabled:
        effect = 10  # Off
    else:
        anim = light.get('animation', 'Statisch')
        effect = OMNI_TO_QMK_EFFECT.get(anim, 5)
        if effect == 5 and light.get('color_a_mode') in ('Farbwechsel', 'Regenbogen'):
            effect = 8  # Rainbow
    return ZoneLight(hue=hue, sat=sat, val=val, effect=effect, speed=speed)


def zonelight_to_omni_light(zl: ZoneLight, base: dict | None = None) -> dict:
    """Convert a 9-Key QMK ZoneLight into a unified OmniPad light dictionary."""
    from model import COLOR_MODES, new_light

    light = dict(base) if base is not None else new_light('matrix')
    effect_name = QMK_TO_OMNI_EFFECT.get(zl.effect, 'Wellenlauf')
    light['enabled'] = zl.effect != 10
    light['animation'] = effect_name if light['enabled'] else 'Aus'
    light['color_a'] = qmk_hs_to_hex(zl.hue, zl.sat)
    light['color_a_mode'] = COLOR_MODES[2] if zl.effect == 8 else COLOR_MODES[0]
    light['brightness'] = max(0, min(100, round(zl.val * 100 / 255)))
    light['speed'] = max(0, min(100, round(zl.speed * 100 / 255)))
    return light
