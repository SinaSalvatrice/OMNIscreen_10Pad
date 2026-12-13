"""Merge app assignments into the firmware's transactional OMP2 profile."""

import re
import struct
import unicodedata

from key_actions import (BUILTINS, DEFAULT_ACTION, DISPLAY_SHORTCUTS, InternalMacroCapacityError, KEY_MODES, LEGACY_EMPTY,
                         LIBRARY_PREFIX, MACRO_BYTES, MACRO_CODE, MACRO_SLOTS, NO_ACTION, compile_entry,
                         MOMENTARY_LAYER, momentary_allowed, BUTTON_ACTION_KEYS, SYSTEM_ACTIONS, project_actions)
from model import GESTURES, LAYER_DATA, layer_spec

PROFILE_SIZE = 6124
SD_PROFILE_SIZE = PROFILE_SIZE + 4
SD_FIRST_ACTION, SD_LAST_ACTION = 0x8000, 0xFFFE
LAYER_SIZE = 354
KEY = struct.Struct("<BH5H12s")
U16 = struct.Struct("<H")
MAX_LAYERS = 12
KEY_OFFSET = 18
ENCODER_OFFSET = KEY_OFFSET + KEY.size * 12
SLIDER_OFFSET = ENCODER_OFFSET + 4
MACRO_TABLE = 8 + LAYER_SIZE * MAX_LAYERS + 4 + 16 * 38
MACRO_POOL = MACRO_TABLE + MACRO_SLOTS * 4
TO_LAYER = 0x5200
DEFAULT_DOUBLE = (1, 2, 3, 4, None, 7, 8, 5, 0, None)
KEY_NAMES = tuple(f"K{i}" for i in range(1, 11))
BUTTON_NAMES = BUTTON_ACTION_KEYS
ROTATION_ACTIONS = ("Encoder links", "Encoder rechts")
SLIDER_ACTIONS = ("Regler runter", "Regler hoch")
FIRMWARE_KEYS = {
    "KC_NO": 0, "KC_ESC": 41, "KC_ENT": 40, "KC_TAB": 43, "KC_BSPC": 42,
    "KC_LSFT": 225, "KC_DEL": 76, "KC_LCTL": 224, "KC_LALT": 226,
    "KC_HOME": 74, "KC_PGUP": 75, "KC_UP": 82, "KC_END": 77, "KC_LEFT": 80,
    "KC_DOWN": 81, "KC_RGHT": 79, "KC_SPC": 44,
    "KC_MUTE": 0xA8, "KC_VOLD": 0xAA, "KC_VOLU": 0xA9, "KC_MSTP": 0xAD,
    "KC_MPRV": 0xAC, "KC_MNXT": 0xAB, "KC_MPLY": 0xAE,
    "MS_WHLU": 0xDA, "MS_WHLD": 0xDB, "MS_BTN1": 0xD1,
    "UG_TOGG": 0x7820, "UG_HUED": 0x7824, "UG_HUEU": 0x7823,
    "UG_VALD": 0x7828, "UG_VALU": 0x7827, "UG_SPDU": 0x7829,
}


def firmware_code(symbol):
    if symbol in FIRMWARE_KEYS:
        return FIRMWARE_KEYS[symbol]
    if symbol.startswith("QK_MACRO_"):
        # The native macro bank is selected in Firmware mode, separate from this profile.
        return 0
    if symbol.startswith("KC_"):
        key = symbol[3:]
        return BUILTINS[{"Y": "Z", "Z": "Y"}.get(key, key)]
    modifier, inner = re.fullmatch(r"(LCTL|LSFT|LALT|LGUI)\((.*)\)", symbol).groups()
    return {"LCTL": 0x0100, "LSFT": 0x0200, "LALT": 0x0400, "LGUI": 0x0800}[modifier] | firmware_code(inner)


def packed_text(text, length):
    ascii_text = unicodedata.normalize("NFKD", text.replace("ß","ss").upper()).encode("ascii", "ignore")
    return ascii_text[:length - 1].ljust(length, b"\0")


def factory_key(layer, index, spec):
    if index == 11:
        return KEY.pack(1, 240, 0, SYSTEM_ACTIONS["System: Startansicht"],
                        SYSTEM_ACTIONS["System: Matrixtester"], 0,
                        SYSTEM_ACTIONS["System: Einstellungen"], packed_text("K0", 12))
    if index >= 10:
        code = firmware_code(spec["encoder"]["press"]) if index == 10 else 0
        return KEY.pack(0, 180, code, 0, 0, 0, 0, packed_text("PUSH" if index == 10 else "K0", 12))
    key = spec["keys"][index]
    code = firmware_code(key["tap"])
    if index == 4 and layer not in (5, 6, 8):
        # K5 keeps immediate Shift and also offers an independent second tap.
        target = 1 if layer == 9 else 9
        return KEY.pack(1, 240, 0xE1, TO_LAYER + target,
                        0, 0, 0xE1, packed_text("SHIFT", 12))
    target = None if layer in (8, 9) else DEFAULT_DOUBLE[index]
    if index == 8 and layer not in (4, 5, 9):
        target = None  # Immediate Ctrl double-tap is handled by firmware.
    return KEY.pack(int(target is not None), 180, code, TO_LAYER + target if target is not None else 0,
                    0, 0, code if target is not None else 0, packed_text(key["label"], 12))


def level_slider(layer):
    if layer == 3:
        return 0xDB, 0xDA
    if layer == 7:
        return 0xAA, 0xA9
    if layer in (0, 1, 2, 4):
        return 0x0156, 0x0157
    return 0, 0


def factory_profile(project=None):
    if project is not None:
        from layer_profile import project_factory
        from slider_settings import apply_calibration
        return apply_calibration(project,project_factory(project,factory_profile()))
    profile = bytearray(PROFILE_SIZE)
    specs = LAYER_DATA["layers"]
    struct.pack_into("<4s4B", profile, 0, b"OMP2", len(specs), 1, 0, 0)
    for index, spec in enumerate(specs):
        start = 8 + index * LAYER_SIZE
        hex_color = spec["accent"]
        r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
        struct.pack_into("<16sH", profile, start, packed_text(spec["name"], 16),
                         (r >> 3) << 11 | (g >> 2) << 5 | b >> 3)
        for key in range(12):
            offset = start + KEY_OFFSET + key * KEY.size
            profile[offset:offset + KEY.size] = factory_key(index, key, spec)
        struct.pack_into("<2H", profile, start + ENCODER_OFFSET,
                         firmware_code(spec["encoder"]["ccw"]), firmware_code(spec["encoder"]["cw"]))
        low, high = level_slider(index)
        struct.pack_into("<4B4H", profile, start + SLIDER_OFFSET, int(bool(low or high)),
                         0, 4, 64, low, high, 0, 1023)
        # The separate LED profile supplies current lighting. These are valid legacy defaults.
        struct.pack_into("<4B2H2B", profile, start + SLIDER_OFFSET + 12, 0, 24, 128, 1, 0xCC2B, 0x74F7, 7, 50)
        struct.pack_into("<4B2H2B", profile, start + SLIDER_OFFSET + 22, 0, 24, 128, 1, 0x74F7, 0xCC2B, 7, 50)
    profile[-40:-36] = b"SCR1"
    for view in range(6):
        struct.pack_into("<BBHH", profile, PROFILE_SIZE - 36 + view * 6, 0, 0, 0x10A3, 0xCC2B)
    return profile


FIXED_DANCE_MODE = 3
FIXED_LABELS = {0xE1: "Umschalt", 0xE0: "Strg", 0xE2: "Alt", 0x2C: "Leertaste"}


def fixed_key_code(layer, key):
    # Kept for older callers; no key base is locked in OmniPad Next.
    return 0

def fixed_double(code, layer=None, key=None):
    if code == 0xE1 and key == "K5":
        return TO_LAYER + (1 if layer == 9 else 9)
    return TO_LAYER if code == 0xE0 and key == "K9" else 0


def locked_key(layer, key, gesture=GESTURES[0]):
    return False

def inferred_mode(actions):
    return "Tap Dance" if any(actions.get(gesture, LEGACY_EMPTY) not in
                             (LEGACY_EMPTY, DEFAULT_ACTION) for gesture in GESTURES[1:]) else "Direkt"


def key_display_state(project, layer, key):
    """Resolve project overrides and factory defaults without modifying the project."""
    target = project["layers"][layer]
    slots = target["actions"].get(key, {})
    modes = target.get("key_modes", {})
    spec = layer_spec(project,layer)
    base = factory_profile(project)
    names = {entry["id"]: entry["name"] for entry in project.get("library", [])}
    factory_codes = (0,) * 5
    factory_labels = {}
    fixed = fixed_key_code(layer, key)
    inherited = key not in modes and all(v == LEGACY_EMPTY for v in slots.values())
    if key in BUTTON_NAMES:
        index = BUTTON_NAMES.index(key)
        factory = KEY.unpack_from(base,8+layer*LAYER_SIZE+KEY_OFFSET+index*KEY.size)
        factory_codes = factory[2:7]
        if index < 10:
            factory_labels[0] = spec["keys"][index]["label"]
            factory_labels[4] = factory_labels[0]
        if fixed:
            factory_codes = (fixed, fixed_double(fixed, layer, key), 0, 0, 0)
            factory_labels[0] = FIXED_LABELS[fixed]
            mode = ("Tap Dance" if modes.get(key) == "Tap Dance" or
                    (key not in modes and factory[0] == FIXED_DANCE_MODE) else "Direkt")
            inherited = key not in modes and all(v == LEGACY_EMPTY for v in slots.values())
        else:
            # Previously shipped GAME/MEDIA profiles may inherit the old
            # fixed-dance Shift default; present it as editable Tap Dance.
            default_mode = ("Tap Dance" if factory[0] == FIXED_DANCE_MODE
                            else KEY_MODES[factory[0]])
            mode = default_mode if inherited else modes.get(key, inferred_mode(slots))
    else:
        mode = "Direkt"
        if key in ROTATION_ACTIONS:
            field = ("ccw", "cw")[ROTATION_ACTIONS.index(key)]
            factory_codes = (firmware_code(spec["encoder"][field]), 0, 0, 0, 0)
        elif key in SLIDER_ACTIONS:
            factory_codes = (level_slider(layer)[SLIDER_ACTIONS.index(key)], 0, 0, 0, 0)
            if all(v == LEGACY_EMPTY for v in slots.values()):
                slots = target["actions"].get("Regler", {})
    def code_label(code, index):
        if not code:
            return NO_ACTION
        for prefix,first in (("Layer: ",TO_LAYER),("Momentary Layer: ",MOMENTARY_LAYER)):
            if first<=code<first+len(project["layers"]):
                return prefix+project["layers"][code-first]["name"]
        if index in factory_labels:
            return factory_labels[index]
        return next((name for name, value in BUILTINS.items() if value == code), f"0x{code:04X}")
    rows = []
    for i, gesture in enumerate(GESTURES[:(1, 5, 4)[KEY_MODES.index(mode)]]):
        value = slots.get(gesture, LEGACY_EMPTY)
        if inherited or locked_key(layer, key, gesture):
            label = code_label(factory_codes[i], i)
        elif (value == DEFAULT_ACTION or fixed and value == LEGACY_EMPTY) and mode == "Tap Dance":
            label = code_label(factory_codes[i], i)
        elif value in (LEGACY_EMPTY, DEFAULT_ACTION):
            label = (code_label(factory_codes[i], i) if i == 4 and mode == "Tap Dance" else
                     code_label(factory_codes[0], 0) if i == 0 and mode != "Durchschalten" else NO_ACTION)
        elif value.startswith(("Layer: ","Momentary Layer: ")):
            prefix="Momentary Layer: " if value.startswith("Momentary Layer: ") else "Layer: "
            identity=value[len(prefix):]
            label=prefix+next((l["name"] for l in project["layers"] if l["id"]==identity),"Fehlender Layer")
        elif value.startswith(LIBRARY_PREFIX):
            label = names.get(value[len(LIBRARY_PREFIX):], "Fehlender Bibliothekseintrag")
        else:
            label = value
        rows.append((gesture, label))
    if fixed_double(fixed, layer, key) and mode == "Direkt":
        rows.append((GESTURES[1], code_label(fixed_double(fixed, layer, key), 1)))
    return mode, rows


def action_offsets(profile):
    """All action slots, including encoder and slider, in the active layer records."""
    for layer in range(profile[4]):
        start = 8 + layer * LAYER_SIZE
        for key in range(12):
            yield from range(start + KEY_OFFSET + key * KEY.size + 3,
                             start + KEY_OFFSET + key * KEY.size + 13, 2)
        yield from (start + ENCODER_OFFSET, start + ENCODER_OFFSET + 2,
                    start + SLIDER_OFFSET + 4, start + SLIDER_OFFSET + 6)


def internal_macros(profile):
    macros = {}
    for index in range(profile[6]):
        offset, length = struct.unpack_from("<2H", profile, MACRO_TABLE + index * 4)
        macros[index] = profile[MACRO_POOL + offset:MACRO_POOL + offset + length]
    return macros


def profile_with_assignments(project, existing=None, *, encoder_push=False, sd_enabled=False,
                             card=None, fixed_gestures=False, momentary_layers=False):
    base = factory_profile(project)
    if existing is not None:
        if len(existing) not in (PROFILE_SIZE,SD_PROFILE_SIZE) or existing[:4]!=b"OMP2" or not 1<=existing[4]<=MAX_LAYERS:
            raise ValueError("Das gespeicherte Geräteprofil hat eine andere Layer-Struktur.")
        from layer_profile import merge_layers
        profile=merge_layers(project,existing,base)
    else:
        profile=bytearray(base)
    from slider_settings import apply_calibration
    apply_calibration(project,profile)
    action_codes=project_actions(project["layers"])
    if sd_enabled and len(profile) == PROFILE_SIZE:
        profile.extend(bytes(4))
    from workflow import resolve_entry
    library = {entry["id"]: resolve_entry(entry,action_codes) for entry in project.get("library", [])}
    pending = {}

    def set_action(offset, value, factory=0):
        if value in (None, LEGACY_EMPTY, DEFAULT_ACTION):
            code = factory
        elif value.startswith(LIBRARY_PREFIX):
            identifier = value.removeprefix(LIBRARY_PREFIX)
            if identifier not in library:
                raise ValueError("Eine Belegung verweist auf einen fehlenden Bibliothekseintrag.")
            pending[offset] = identifier
            code = 0
        else:
            code = action_codes[value]
        U16.pack_into(profile, offset, code)
        return code

    for layer, config in enumerate(project["layers"]):
        start = 8 + layer * LAYER_SIZE
        actions = config["actions"]
        modes = config.get("key_modes", {})
        for index, name in enumerate(BUTTON_NAMES):
            slots = actions.get(name, {})
            offset = start + KEY_OFFSET + index * KEY.size
            if name not in modes and all(v == LEGACY_EMPTY for v in slots.values()):
                # Earlier firmware ignored K0's empty direct profile record.
                # Migrate that record to the editable defaults, preserving any
                # actual custom device binding.
                previous = KEY.unpack_from(profile, offset)
                if name == "K0" and previous[0] == 0 and not any(previous[2:7]):
                    profile[offset:offset + KEY.size] = base[offset:offset + KEY.size]
                continue
            if name == "Encoder kurz" and not encoder_push:
                raise ValueError("Für eine eigene Aktion am Encoder-Druck braucht das Pad die aktuelle Firmware.")
            factory = KEY.unpack_from(base, offset)
            mode = KEY_MODES.index(modes.get(name, inferred_mode(slots)))
            active = (1, 5, 4)[mode]
            profile[offset:offset + KEY.size] = KEY.pack(mode, config.get("key_terms", {}).get(name, factory[1]), 0, 0, 0, 0, 0, b"")
            label = ""
            for slot in range(active):
                value = slots.get(GESTURES[slot])
                default = factory[2] if slot == 0 and mode != 2 else factory[6] if slot == 4 and mode == 1 else 0
                if value == DEFAULT_ACTION and mode == 1:
                    default = factory[2 + slot]
                action_offset = offset + 3 + 2 * slot
                code = set_action(action_offset, value, default)
                if not label:
                    if action_offset in pending:
                        label = library[pending[action_offset]]["name"]
                    elif code and value in (None, LEGACY_EMPTY, DEFAULT_ACTION):
                        label = factory[-1].decode("ascii").rstrip("\0")
                    elif code and value != NO_ACTION:
                        label = DISPLAY_SHORTCUTS.get(value, value)
                        if value.startswith(("Layer: ","Momentary Layer: ")):
                            prefix="Momentary Layer: " if value.startswith("Momentary Layer: ") else "Layer: "
                            identity=value[len(prefix):]
                            label=("MO " if prefix.startswith("Momentary") else "> ")+next(
                                l["name"] for l in project["layers"] if l["id"]==identity)
            profile[offset + KEY.size - 12:offset + KEY.size] = packed_text(label or "-", 12)
        for index, name in enumerate(ROTATION_ACTIONS):
            action = actions.get(name, {}).get("1×", LEGACY_EMPTY)
            if action != LEGACY_EMPTY:
                offset = start + ENCODER_OFFSET + index * 2
                set_action(offset, action, U16.unpack_from(base, offset)[0])
        slider = tuple(actions.get(name, {}).get("1×", LEGACY_EMPTY) for name in SLIDER_ACTIONS)
        legacy = actions.get("Regler", {}).get("1×", LEGACY_EMPTY)
        if legacy != LEGACY_EMPTY and slider == (LEGACY_EMPTY, LEGACY_EMPTY):
            slider = (legacy, legacy)
        if slider != (LEGACY_EMPTY, LEGACY_EMPTY):
            profile[start + SLIDER_OFFSET] = 1
            for index, (value, default) in enumerate(zip(slider, level_slider(layer))):
                set_action(start + SLIDER_OFFSET + 4 + index * 2, value, default)

    # MO needs a real physical release; synthetic taps (encoder, slider,
    # cycle and fixed-base extra gestures) cannot provide a held layer.
    for layer in range(profile[4]):
        start = 8 + layer * LAYER_SIZE
        for index in range(12):
            key = KEY.unpack_from(profile, start + KEY_OFFSET + index * KEY.size)
            for slot, code in enumerate(key[2:7]):
                if not MOMENTARY_LAYER <= code < MOMENTARY_LAYER + 32:
                    continue
                if code - MOMENTARY_LAYER >= profile[4]:
                    raise ValueError("Der Momentary-Ziel-Layer fehlt im Geräteprofil.")
                mode = KEY_MODES[key[0]] if key[0] < len(KEY_MODES) else "System"
                if not momentary_allowed(BUTTON_NAMES[index], mode, GESTURES[slot]):
                    raise ValueError("Momentary Layer ist nur auf Tasten im Modus "
                                     "Direkt oder bei Tap Dance unter Halten möglich.")
        for relative in (ENCODER_OFFSET, ENCODER_OFFSET + 2, SLIDER_OFFSET + 4, SLIDER_OFFSET + 6):
            code = U16.unpack_from(profile, start + relative)[0]
            if MOMENTARY_LAYER <= code < MOMENTARY_LAYER + 32:
                raise ValueError("Momentary Layer benötigt eine gehaltene Taste, keinen Encoder oder Regler.")
    if not momentary_layers and any(MOMENTARY_LAYER <= U16.unpack_from(profile, offset)[0] < MOMENTARY_LAYER + 32
                                    for offset in action_offsets(profile)):
        raise ValueError("Für Momentary Layer braucht das Pad die aktuelle Firmware. Bitte zuerst die neue UF2 flashen.")

    macros = internal_macros(existing) if existing is not None else {}
    codes = tuple(U16.unpack_from(profile, offset)[0] for offset in action_offsets(profile))
    retained = {code - MACRO_CODE for code in codes if MACRO_CODE <= code < MACRO_CODE + MACRO_SLOTS}
    pending_sd = {identifier for identifier in pending.values()
                  if library[identifier].get("storage") == "sd"}
    if pending_sd:
        if card is None or not sd_enabled:
            raise ValueError("Fuer diese Belegungen wird die SD-Karte im OmniPad benoetigt.")
        volume = card.volume()
        previous = struct.unpack_from("<I", profile, PROFILE_SIZE)[0]
        if previous != volume and any(SD_FIRST_ACTION <= code <= SD_LAST_ACTION for code in codes):
            raise ValueError("Ein Teil der bestehenden Belegung verweist auf eine andere SD-Karte.")
        struct.pack_into("<I", profile, PROFILE_SIZE, volume)
    sd_encoded = {}
    encoded = {}
    for offset, identifier in pending.items():
        if identifier in pending_sd:
            if identifier not in sd_encoded:
                entry = library[identifier]
                sd_encoded[identifier] = card.store_macro(compile_entry(entry), entry, volume)
            U16.pack_into(profile, offset, sd_encoded[identifier])
            continue
        if identifier not in encoded:
            data = compile_entry(library[identifier])
            index = next((i for i, content in macros.items() if content == data), None)
            if index is None:
                index = next((i for i in range(MACRO_SLOTS) if i not in retained and not macros.get(i)), None)
                if index is None:
                    index = next((i for i in range(MACRO_SLOTS) if i not in retained), None)
                if index is None:
                    raise InternalMacroCapacityError(f"Alle {MACRO_SLOTS} internen Makro- und Snippetplätze sind belegt.")
                macros[index] = data
            encoded[identifier] = index
            retained.add(index)
        U16.pack_into(profile, offset, MACRO_CODE + encoded[identifier])
    for index in sorted(macros.keys() - retained, reverse=True):
        if sum(map(len, macros.values())) <= MACRO_BYTES:
            break
        del macros[index]
    if sum(map(len, macros.values())) > MACRO_BYTES:
        raise InternalMacroCapacityError(f"Die internen Zuordnungen benötigen mehr als {MACRO_BYTES} Byte.")
    profile[6] = max(macros, default=-1) + 1
    profile[MACRO_TABLE:MACRO_POOL + MACRO_BYTES] = bytes(MACRO_SLOTS * 4 + MACRO_BYTES)
    used = 0
    for index, data in sorted(macros.items()):
        struct.pack_into("<2H", profile, MACRO_TABLE + index * 4, used, len(data))
        profile[MACRO_POOL + used:MACRO_POOL + used + len(data)] = data
        used += len(data)
    return bytes(profile)
