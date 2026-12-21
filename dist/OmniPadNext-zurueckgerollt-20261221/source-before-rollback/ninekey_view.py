"""9-Key Macro Master adapter for the unified OmniPad Next editor."""
from __future__ import annotations

import copy
import time
import tkinter as tk
from tkinter import messagebox, simpledialog

from direct_capture import parse_keyboard_action
from key_actions import (
    FACTORY_ACTIONS,
    FUNCTIONS,
    LETTERS,
    LIBRARY_PREFIX,
    MEDIA,
    NAVIGATION,
    NUMBERS,
    RECORDED_LABELS,
    SHORTCUTS,
    project_actions,
    step_label,
)
from model import TRIGGERS, new_light
from ninekey import (
    ENCODER_DEFAULT_CODE,
    ENCODER_SLOTS,
    INPUT_NAMES,
    KEY_NAMES,
    LAYER_NAMES,
    LAYER_TO_RGB_SLOT,
    LAYERS,
    MACRO_BASE,
    MACRO_COUNT,
    OLED_PAGES,
    RGB_EFFECTS,
    RGB_LAYER_NAMES,
    RGB_ZONES,
    ViaError,
    ZoneLight,
    compile_qmk_macro,
    is_ninekey_connected,
    omni_light_to_zonelight,
    preview_rgb_slot,
    read_device_state,
    write_ninekey_layer,
    write_oled_page,
    write_rgb_all_slots,
    write_rgb_slot,
    zonelight_to_omni_light,
)
from renderer import Pulse, base_color

OMNI = "OmniPad"
NINE = "9-Key Macro Master"

MUTED = "#A3B5C4"

NINEKEY_MOUSE = {
    "Maus: Linksklick": 0x00D1,
    "Maus: Rechtsklick": 0x00D2,
    "Maus: Mittelklick": 0x00D3,
    "Maus: Taste 4": 0x00D4,
    "Maus: Taste 5": 0x00D5,
    "Maus: Hoch": 0x00CD,
    "Maus: Runter": 0x00CE,
    "Maus: Links": 0x00CF,
    "Maus: Rechts": 0x00D0,
    "Mausrad hoch": 0x00D9,
    "Mausrad runter": 0x00DA,
    "Mausrad links": 0x00DB,
    "Mausrad rechts": 0x00DC,
}

_KB_CUSTOM_NAMES = (
    ("9-Key: Auswahl BASE (SEL_BASE)", "SEL BASE"),
    ("9-Key: Auswahl WINDOW (SEL_WINDOW)", "SEL WIN"),
    ("9-Key: Auswahl TEXT (SEL_TEXT)", "SEL TXT"),
    ("9-Key: Auswahl MEDIA (SEL_MEDIA)", "SEL MED"),
    ("9-Key: Auswahl INK/WORK (SEL_WORK)", "SEL INK"),
    ("9-Key: Auswahl RGB (SEL_RGB)", "SEL RGB"),
    ("9-Key: Auswahl GAME (SEL_DEV)", "SEL GAME"),
    ("9-Key: Auswahl VSC (SEL_VSC)", "SEL VSC"),
    ("9-Key: Auswahl PROMPT (SEL_PROMPT)", "SEL PRM"),
    ("9-Key: Prompt Bilder (PRM_PICS)", "PICS"),
    ("9-Key: Prompt Etsy (PRM_ETSY)", "ETSY"),
    ("9-Key: Game NAV-Modus (GM_NAV)", "GM NAV"),
    ("9-Key: Game WASD-Modus (GM_MOUSE)", "GM WASD"),
    ("9-Key: Game Tilt umschalten (GM_TILT)", "GM TILT"),
    ("9-Key: Game Slot 1 (GM_1)", "GM 1"),
    ("9-Key: Game Slot 2 (GM_2)", "GM 2"),
    ("9-Key: Game Slot 3 (GM_3)", "GM 3"),
    ("9-Key: Game Slot 4 (GM_4)", "GM 4"),
    ("9-Key: Game Slot 5 (GM_5)", "GM 5"),
    ("9-Key: Game Slot 6 (GM_6)", "GM 6"),
    ("9-Key: Window Browser-Modus (WIN_BRO)", "WIN BRO"),
    ("9-Key: Window Snap-Modus (WIN_AUX)", "WIN SNAP"),
    ("9-Key: Window Slot 1 (WIN_1)", "WIN 1"),
    ("9-Key: Window Slot 2 (WIN_2)", "WIN 2"),
    ("9-Key: Window Slot 3 (WIN_3)", "WIN 3"),
    ("9-Key: Window Slot 4 (WIN_4)", "WIN 4"),
    ("9-Key: Window Slot 5 (WIN_5)", "WIN 5"),
    ("9-Key: Window Slot 6 (WIN_6)", "WIN 6"),
)

_USER_CUSTOM_NAMES = (
    ("9-Key: Text Aktionen (TXT_ACT)", "TXT ACT"),
    ("9-Key: Text Edit-Tools (TXT_EDT)", "TXT EDT"),
    ("9-Key: Text Slot 1 (TXT_1)", "TXT 1"),
    ("9-Key: Text Slot 2 (TXT_2)", "TXT 2"),
    ("9-Key: Text Slot 3 (TXT_3)", "TXT 3"),
    ("9-Key: Text Slot 4 (TXT_4)", "TXT 4"),
    ("9-Key: Text Slot 5 (TXT_5)", "TXT 5"),
    ("9-Key: Text Slot 6 (TXT_6)", "TXT 6"),
    ("9-Key: VSC Navigation (VSC_BAR)", "VSC NAV"),
    ("9-Key: VSC AI-Prompts (VSC_CHAT)", "VSC AI"),
    ("9-Key: VSC Slot 1 (VSC_1)", "VSC 1"),
    ("9-Key: VSC Slot 2 (VSC_2)", "VSC 2"),
    ("9-Key: VSC Slot 3 (VSC_3)", "VSC 3"),
    ("9-Key: VSC Slot 4 (VSC_4)", "VSC 4"),
    ("9-Key: VSC Slot 5 (VSC_5)", "VSC 5"),
    ("9-Key: VSC Slot 6 (VSC_6)", "VSC 6"),
    ("9-Key: RGB Profil (RGB_PROFILE)", "RGB PROF"),
    ("9-Key: RGB Zone halten (RGB_MODE)", "RGB ZONE"),
    ("9-Key: RGB Anim/Alle (RGB_TOG)", "RGB ANIM"),
    ("9-Key: RGB Farbton+ / Frame (RGB_HUEU)", "HUE+"),
    ("9-Key: RGB Farbton- / Key (RGB_HUED)", "HUE-"),
    ("9-Key: RGB Helligkeit+ / Gap (RGB_VALU)", "VAL+"),
    ("9-Key: RGB Helligkeit- (RGB_VALD)", "VAL-"),
    ("9-Key: RGB Sättigung+ (RGB_SATU)", "SAT+"),
    ("9-Key: RGB Sättigung- (RGB_SATD)", "SAT-"),
    ("9-Key: GitHub öffnen (WRK_APP)", "WRK APP"),
    ("9-Key: git pull (WRK_PULL)", "PULL"),
    ("9-Key: git commit starten (WRK_COMMIT)", "COMMIT"),
    ("9-Key: git push (WRK_PUSH)", "PUSH"),
    ("9-Key: git branch (WRK_BRANCH)", "BRANCH"),
    ("9-Key: gh pr create (WRK_PR)", "PR"),
    ("9-Key: git status (WRK_SYNC)", "STATUS"),
)

_TAPDANCE_NAMES = (
    ("Tap Dance: SEL / Layer-Auswahl (TD_LAYER_SELECT)", "TD SEL"),
    ("Tap Dance: WINDOW / MARK (TD_SEL_WIN_MARK)", "WIN+"),
    ("Tap Dance: MEDIA / MED+ (TD_SEL_MEDIA_GAME)", "MED+"),
    ("Tap Dance: INK / INK2 (TD_SEL_WORK_INK)", "INK+"),
    ("Tap Dance: GAME / MOUSE (TD_SEL_DEV_GAME)", "GAME+"),
    ("Tap Dance: VSC / NAV (TD_SEL_VSC_SYS)", "VSC+"),
)

NINEKEY_CUSTOM_CODES: dict[str, int] = {}
SHORT_LABELS: dict[int, str] = {}

for _idx, (_label, _short) in enumerate(_KB_CUSTOM_NAMES):
    _code = 0x7E00 + _idx
    NINEKEY_CUSTOM_CODES[_label] = _code
    SHORT_LABELS[_code] = _short

for _idx, (_label, _short) in enumerate(_USER_CUSTOM_NAMES):
    _code = 0x7E40 + _idx
    NINEKEY_CUSTOM_CODES[_label] = _code
    SHORT_LABELS[_code] = _short

for _idx, (_label, _short) in enumerate(_TAPDANCE_NAMES):
    _code = 0x5700 + _idx
    NINEKEY_CUSTOM_CODES[_label] = _code
    SHORT_LABELS[_code] = _short

NINEKEY_CUSTOM_CODES["9-Key: Tap Enter / Hold NAV (LT)"] = 0x4D28
SHORT_LABELS[0x4D28] = "LT NAV/ENT"
NINEKEY_CUSTOM_CODES["9-Key: Tap TXT_2 / Hold NAV (LT)"] = 0x4D44
SHORT_LABELS[0x4D44] = "LT NAV/T2"

NINEKEY_FACTORY = {k: v for k, v in FACTORY_ACTIONS.items() if v < 0x7E00}
LAYER_TO_ACTIONS = {f"Zu Layer {i} ({name}) wechseln": 0x5200 + i for i, name in enumerate(LAYER_NAMES)}
LAYER_MO_ACTIONS = {f"Layer {i} ({name}) halten": 0x5220 + i for i, name in enumerate(LAYER_NAMES)}
MACRO_SLOT_ACTIONS = {f"QMK Makro-Slot M{i} (0x{MACRO_BASE + i:04X})": MACRO_BASE + i for i in range(MACRO_COUNT)}
BASE_SYSTEM_ACTIONS = {
    "Keine Aktion (Deaktiviert)": 0x0000,
    "Transparent / Firmware-Standard": 0x0001,
}

NINEKEY_CATEGORIES: dict[str, dict[str, int]] = {
    "9-Key Funktionen": NINEKEY_CUSTOM_CODES,
    "Tasten": {**LETTERS, **NUMBERS, **FUNCTIONS, **NAVIGATION},
    "Medien": MEDIA,
    "Shortcuts": {**SHORTCUTS, **NINEKEY_FACTORY},
    "Maus": NINEKEY_MOUSE,
    "Layerwechsel": {**LAYER_TO_ACTIONS, **LAYER_MO_ACTIONS},
    "QMK Makro-Slots": MACRO_SLOT_ACTIONS,
    "Basis / System": BASE_SYSTEM_ACTIONS,
}

ACTIONS: dict[str, int] = {
    "Keine Aktion": 0,
    "Transparent (unterer Layer)": 1,
    **LETTERS,
    **NUMBERS,
    **FUNCTIONS,
    **NAVIGATION,
    **MEDIA,
    **SHORTCUTS,
    **NINEKEY_FACTORY,
    **NINEKEY_MOUSE,
    **NINEKEY_CUSTOM_CODES,
    **MACRO_SLOT_ACTIONS,
    **{f"Zu Layer {i} wechseln": 0x5200 + i for i in range(LAYERS)},
    **{f"Layer {i} halten": 0x5220 + i for i in range(LAYERS)},
}

_REVERSE_ACTIONS: dict[int, str] = {}
for _mapping in (
    NINEKEY_CUSTOM_CODES,
    MACRO_SLOT_ACTIONS,
    LETTERS,
    NUMBERS,
    FUNCTIONS,
    NAVIGATION,
    MEDIA,
    SHORTCUTS,
    NINEKEY_FACTORY,
    NINEKEY_MOUSE,
    LAYER_TO_ACTIONS,
    LAYER_MO_ACTIONS,
):
    for _name, _code in _mapping.items():
        _REVERSE_ACTIONS.setdefault(_code, _name)


def format_qmk_code(code: int, *, encoder: bool = False) -> str:
    """Return a human-readable German label for any 16-bit QMK keycode."""
    if code == 0x0000:
        return "Deaktiviert" if encoder else "Keine Aktion"
    if code == 0x0001:
        return "Firmware-Standard" if encoder else "Transparent"
    if code in _REVERSE_ACTIONS:
        return _REVERSE_ACTIONS[code]
    if 0x5200 <= code <= 0x521F:
        layer = code & 0x1F
        name = LAYER_NAMES[layer] if layer < len(LAYER_NAMES) else str(layer)
        return f"Zu Layer {layer} ({name}) wechseln"
    if 0x5220 <= code <= 0x523F:
        layer = code & 0x1F
        name = LAYER_NAMES[layer] if layer < len(LAYER_NAMES) else str(layer)
        return f"Layer {layer} ({name}) halten"
    if 0x4000 <= code <= 0x4FFF:
        layer = (code >> 8) & 0x0F
        tap = format_qmk_code(code & 0xFF)
        lname = LAYER_NAMES[layer] if layer < len(LAYER_NAMES) else str(layer)
        return f"LT({lname}, {tap})"
    if 0x5700 <= code <= 0x57FF:
        return f"Tap Dance #{code & 0xFF}"
    if 0x0100 <= code <= 0x1FFF:
        mods = (code >> 8) & 0x1F
        right = bool(mods & 0x10)
        parts = []
        if mods & 0x01:
            parts.append("RStrg" if right else "Strg")
        if mods & 0x02:
            parts.append("RUmschalt" if right else "Umschalt")
        if mods & 0x04:
            parts.append("AltGr" if right else "Alt")
        if mods & 0x08:
            parts.append("RWin" if right else "Win")
        basic = code & 0xFF
        base = RECORDED_LABELS.get(basic) or _REVERSE_ACTIONS.get(basic)
        if base is None:
            base = step_label([1, basic]).split(" – ", 1)[-1]
        parts.append(base)
        return "+".join(parts)
    if code in RECORDED_LABELS:
        return RECORDED_LABELS[code]
    return f"QMK 0x{code:04X}"


def short_qmk_label(code: int, *, encoder: bool = False) -> str:
    """Return compact button label for the 3x3 key grid and encoder tiles."""
    if code in SHORT_LABELS:
        return SHORT_LABELS[code]
    if code == 0x0000:
        return "Aus" if encoder else "Leer"
    if code == 0x0001:
        return "Standard" if encoder else "TRNS"
    if 0x5200 <= code <= 0x521F:
        layer = code & 0x1F
        return f"> {LAYER_NAMES[layer] if layer < len(LAYER_NAMES) else layer}"
    if 0x5220 <= code <= 0x523F:
        layer = code & 0x1F
        return f"MO {LAYER_NAMES[layer] if layer < len(LAYER_NAMES) else layer}"
    if MACRO_BASE <= code < MACRO_BASE + MACRO_COUNT:
        return f"M{code - MACRO_BASE}"
    label = format_qmk_code(code, encoder=encoder)
    return label if len(label) <= 15 else label[:14] + "…"


def _parse_hex_code(text: str) -> int | None:
    raw = text.strip()
    if not raw:
        return None
    try:
        value = int(raw[2:], 16) if raw.lower().startswith("0x") else int(raw, 10)
    except ValueError:
        return None
    return value if 0 <= value <= 0xFFFF else None


def _default_rgb_slot_groups() -> dict[str, dict]:
    key_l = new_light("keys")
    gap_l = new_light("slider")
    gap_l.update(brightness=20, animation="Statisch")
    frame_l = new_light("frame")
    return {"key": key_l, "gap": gap_l, "frame": frame_l}


def default_ninekey_state() -> dict:
    """Build default persistent 9-Key state embedded inside the OmniPad project."""
    return {
        "active_layer": 0,
        "oled_view": 0,
        "macro_slots": {},
        "rgb_slots": [_default_rgb_slot_groups() for _ in RGB_LAYER_NAMES],
        "layers": [
            {
                "name": name,
                "codes": [0] * 9,
                "encoder": [ENCODER_DEFAULT_CODE, ENCODER_DEFAULT_CODE, ENCODER_DEFAULT_CODE],
                "actions": {},
            }
            for name in LAYER_NAMES
        ],
    }


def draw_ninekey_shapes(canvas: tk.Canvas, render_items: dict) -> None:
    """Draw the 65-LED 9-Key physical layout (9 keys + 6 gaps + 50 frame LEDs)."""
    canvas.delete("all")
    render_items.clear()
    w, h = max(canvas.winfo_width(), 450), max(canvas.winfo_height(), 355)
    x1, y1, x2, y2 = 31, 31, w - 32, h - 30
    canvas.create_rectangle(x1, y1, x2, y2, outline="#425C6A", width=2)
    canvas.create_text(w / 2, 58, text="9-KEY MACRO MASTER", fill=MUTED, font=("Consolas", 10, "bold"))
    total = 2 * ((x2 - x1) + (y2 - y1))
    width = x2 - x1
    height = y2 - y1
    for idx in range(50):
        s = idx / 50 * total
        if s < width:
            x, y = x1 + s, y1
        elif s < width + height:
            x, y = x2, y1 + s - width
        elif s < 2 * width + height:
            x, y = x2 - (s - width - height), y2
        else:
            x, y = x1, y2 - (s - 2 * width - height)
        render_items[15 + idx] = canvas.create_oval(x - 6, y - 6, x + 6, y + 6, fill="#314350", outline="")
    x0, y0 = w / 2 - 110, h / 2 - 58
    key_idx = 0
    gap_idx = 9
    for i in range(15):
        row, col = divmod(i, 5)
        x, y = x0 + col * 55, y0 + row * 66
        is_gap = col in (1, 3)
        radius = 7 if is_gap else 11
        led_idx = gap_idx if is_gap else key_idx
        if is_gap:
            gap_idx += 1
        else:
            key_idx += 1
        render_items[led_idx] = canvas.create_oval(
            x - radius, y - radius, x + radius, y + radius, fill="#314350", outline=""
        )


def render_ninekey(groups: dict[str, dict], layer: int, now: float, events: list[Pulse]) -> list[tuple[int, int, int]]:
    """Render all 65 LEDs of a 9-Key RGB slot using OmniPad's lighting engine."""
    counts = {"key": 9, "gap": 6, "frame": 50}
    trigger_zone = {
        "Tastendruck": "key",
        "Encoder drehen": "frame",
        "Encoder drücken": "frame",
        "Regler bewegen": "gap",
        "Zusatzbutton": "key",
        "Layerwechsel": "frame",
    }
    active: dict[str, Pulse] = {}
    for event in events:
        if event.layer != layer:
            continue
        age = now - event.at
        for zone in RGB_ZONES:
            reaction = groups[zone]["reactive"]
            if reaction["enabled"] and 0 <= age < reaction["duration"] / 1000 and event.trigger in reaction["triggers"]:
                target = "all" if reaction.get("scope", "Zonenreaktion") == "Gesamtreaktion" else trigger_zone.get(event.trigger, zone)
                active[target] = event
                if zone == "frame" and event.trigger == "Layerwechsel":
                    active["frame"] = event

    out: list[tuple[int, int, int]] = []
    for zone in ("key", "gap", "frame"):
        count = counts[zone]
        light = groups[zone]
        reaction = light["reactive"]
        if reaction["enabled"]:
            event = active.get("all") or active.get(zone)
            for pos in range(count):
                if event is None:
                    out.append((0, 0, 0))
                else:
                    out.append(
                        base_color(
                            light,
                            pos,
                            count,
                            now - event.at,
                            palette=reaction["palette"],
                            event_hue=event.hue,
                            duration=reaction["duration"] / 1000,
                        )
                    )
        else:
            for pos in range(count):
                out.append(base_color(light, pos, count, now))
    return out


class NineKeyView:
    """Controller synchronizing 9-Key QMK state with the unified OmniPad App."""

    def __init__(self, app):
        self.app = app
        self.snapshot = None
        self.custom = None
        self.future = None
        self.pending_action = None
        self.usb_op = None
        self.last_probe = 0.0
        self._rgb_preview_dirty = False
        self._last_rgb_preview = 0.0
        self.encoder_supported = False
        self.oled_page = 0

    def ensure_state(self) -> dict:
        state = self.app.project.get("ninekey")
        defaults = default_ninekey_state()
        if not isinstance(state, dict):
            state = defaults
            self.app.project["ninekey"] = state
        state.setdefault("active_layer", 0)
        if not isinstance(state["active_layer"], int) or not 0 <= state["active_layer"] < LAYERS:
            state["active_layer"] = 0
        state.setdefault("oled_view", 0)
        if not isinstance(state["oled_view"], int) or not 0 <= state["oled_view"] < len(OLED_PAGES):
            state["oled_view"] = 0
        if not isinstance(state.get("macro_slots"), dict):
            state["macro_slots"] = {}
        slots = state.get("rgb_slots")
        if not isinstance(slots, list) or len(slots) != len(RGB_LAYER_NAMES):
            state["rgb_slots"] = defaults["rgb_slots"]
        else:
            for slot in slots:
                for zone in RGB_ZONES:
                    if zone not in slot:
                        slot[zone] = _default_rgb_slot_groups()[zone]
        layers = state.get("layers")
        if not isinstance(layers, list) or len(layers) != LAYERS:
            state["layers"] = defaults["layers"]
        else:
            for idx, layer in enumerate(layers):
                layer.setdefault("name", LAYER_NAMES[idx])
                if not isinstance(layer.get("codes"), list) or len(layer["codes"]) != 9:
                    layer["codes"] = [0] * 9
                if not isinstance(layer.get("encoder"), list) or len(layer["encoder"]) != 3:
                    layer["encoder"] = [ENCODER_DEFAULT_CODE, ENCODER_DEFAULT_CODE, ENCODER_DEFAULT_CODE]
                if not isinstance(layer.get("actions"), dict):
                    layer["actions"] = {}
        return state

    def active_layer(self) -> int:
        return self.ensure_state()["active_layer"]

    def set_active_layer(self, index: int) -> None:
        if 0 <= index < LAYERS:
            self.ensure_state()["active_layer"] = index

    def rgb_slot(self, layer_idx: int | None = None) -> int:
        layer = self.active_layer() if layer_idx is None else layer_idx
        return LAYER_TO_RGB_SLOT.get(layer, 0)

    def current_layer_dict(self) -> dict:
        return self.ensure_state()["layers"][self.active_layer()]

    def current_rgb_groups(self) -> dict[str, dict]:
        return self.ensure_state()["rgb_slots"][self.rgb_slot()]

    def oled_view(self) -> int:
        return self.ensure_state()["oled_view"]

    def choose(self, parent):
        bar = tk.Frame(parent, bg="#223344", padx=10, pady=8)
        bar.pack(fill="x", pady=(0, 12))
        self.app.text(bar, "Gerät", color=MUTED, size=10).pack(side="left", padx=(0, 10))
        for kind in (OMNI, NINE, "SpaceMouse"):
            active = self.app.device_kind == kind
            tk.Button(
                bar,
                text="OmniSpace" if kind == "SpaceMouse" else kind,
                bd=0,
                relief="flat",
                padx=12,
                pady=6,
                bg="#67B5A9" if active else "#1A2734",
                fg="#111923" if active else "#F3F6F8",
                command=lambda k=kind: self.app.switch_device(k, manual=True),
            ).pack(side="left", padx=(0, 6))
        auto_lbl = "Auto-Erkennung aktiv" if self.app.auto_device else "Manuelle Auswahl"
        self.app.text(bar, auto_lbl, color=MUTED, size=9).pack(side="right")

    @staticmethod
    def encoder_index(key_name: str) -> int | None:
        names = tuple(name for name, _ in ENCODER_SLOTS)
        return names.index(key_name) if key_name in names else None

    def get_input_value(self, layer_dict: dict, key_name: str):
        override = layer_dict.get("actions", {}).get(key_name)
        if isinstance(override, str) and override.startswith(LIBRARY_PREFIX):
            return override
        enc_idx = self.encoder_index(key_name)
        if enc_idx is not None:
            return layer_dict["encoder"][enc_idx]
        if key_name in KEY_NAMES:
            return layer_dict["codes"][int(key_name[1:]) - 1]
        return 0

    def get_input_code(self, layer_dict: dict, key_name: str) -> int:
        enc_idx = self.encoder_index(key_name)
        if enc_idx is not None:
            return int(layer_dict["encoder"][enc_idx])
        if key_name in KEY_NAMES:
            return int(layer_dict["codes"][int(key_name[1:]) - 1])
        return 0

    def library_entry(self, entry_id: str) -> dict | None:
        return next((e for e in self.app.project.get("library", []) if e["id"] == entry_id), None)

    def slot_for_entry(self, entry_id: str) -> int | None:
        slots = self.ensure_state()["macro_slots"]
        for k, v in slots.items():
            if v == entry_id and k.isdigit() and 0 <= int(k) < MACRO_COUNT:
                return int(k)
        return None

    def allocate_macro_slot(self, entry_id: str) -> int:
        state = self.ensure_state()
        existing = self.slot_for_entry(entry_id)
        if existing is not None:
            return existing
        referenced_ids: set[str] = set()
        used_codes: set[int] = set()
        for layer in state["layers"]:
            for key_name in INPUT_NAMES:
                val = self.get_input_value(layer, key_name)
                if isinstance(val, str) and val.startswith(LIBRARY_PREFIX):
                    referenced_ids.add(val[len(LIBRARY_PREFIX):])
                elif isinstance(val, int) and MACRO_BASE <= val < MACRO_BASE + MACRO_COUNT:
                    used_codes.add(val - MACRO_BASE)
        slots = state["macro_slots"]
        # Reclaim stale mappings whose entry no longer exists or is unassigned.
        for k in list(slots):
            if slots[k] not in referenced_ids or self.library_entry(slots[k]) is None:
                del slots[k]
        occupied = {int(k) for k in slots if k.isdigit()} | used_codes
        for idx in range(MACRO_COUNT):
            if idx not in occupied:
                slots[str(idx)] = entry_id
                return idx
        raise ValueError(
            "Alle 16 QMK-Makro-Slots (M0–M15) des 9-Key sind belegt. "
            "Bitte eine nicht mehr benötigte Makro-Zuweisung entfernen."
        )

    def prune_deleted_entry(self, entry_id: str) -> None:
        state = self.ensure_state()
        target = LIBRARY_PREFIX + entry_id
        for layer in state["layers"]:
            for key_name, val in list(layer.get("actions", {}).items()):
                if val == target:
                    layer["actions"].pop(key_name, None)
        for k in list(state["macro_slots"]):
            if state["macro_slots"][k] == entry_id:
                del state["macro_slots"][k]

    def display_label(self, key_name: str, *, short: bool = False) -> str:
        layer_dict = self.current_layer_dict()
        val = self.get_input_value(layer_dict, key_name)
        if isinstance(val, str) and val.startswith(LIBRARY_PREFIX):
            entry = self.library_entry(val[len(LIBRARY_PREFIX):])
            if entry is not None:
                slot = self.slot_for_entry(entry["id"])
                name = entry["name"]
                if short:
                    prefix = f"M{slot}:" if slot is not None else "★"
                    label = f"{prefix} {name}"
                    return label if len(label) <= 15 else label[:14] + "…"
                return f"{name} (QMK M{slot})" if slot is not None else name
        code = self.get_input_code(layer_dict, key_name)
        enc = self.encoder_index(key_name) is not None
        return short_qmk_label(code, encoder=enc) if short else format_qmk_code(code, encoder=enc)

    def categories_and_actions(self, current_val) -> tuple[dict[str, tuple[str, ...]], dict[str, object], str, str]:
        """Build OmniPad-style categories and action map for the 9-Key assignment panel."""
        library = self.app.project.get("library", [])
        state = self.ensure_state()
        categories: dict[str, list[str]] = {
            "9-Key Funktionen": list(NINEKEY_CUSTOM_CODES),
            "Tasten": [*LETTERS, *NUMBERS, *FUNCTIONS, *NAVIGATION],
            "Tastatur-Direkteingabe": [],
            "Medien": list(MEDIA),
            "Shortcuts": [*SHORTCUTS, *NINEKEY_FACTORY],
            "Maus": list(NINEKEY_MOUSE),
            "Layerwechsel": [*LAYER_TO_ACTIONS, *LAYER_MO_ACTIONS],
            "Makros": [],
            "Text-Snippets": [],
            "Öffnen": [],
            "Erweiterte Makros": [],
            "QMK Makro-Slots": list(MACRO_SLOT_ACTIONS),
            "Basis / System": [*BASE_SYSTEM_ACTIONS, "QMK Hex-Code eingeben …"],
        }
        action_options: dict[str, object] = {}
        for cat_map in (
            NINEKEY_CUSTOM_CODES,
            LETTERS,
            NUMBERS,
            FUNCTIONS,
            NAVIGATION,
            MEDIA,
            SHORTCUTS,
            NINEKEY_FACTORY,
            NINEKEY_MOUSE,
            LAYER_TO_ACTIONS,
            LAYER_MO_ACTIONS,
            MACRO_SLOT_ACTIONS,
            BASE_SYSTEM_ACTIONS,
        ):
            action_options.update(cat_map)
        action_options["QMK Hex-Code eingeben …"] = "__hex__"

        for layer in state["layers"]:
            for key_name in INPUT_NAMES:
                code = self.get_input_code(layer, key_name)
                if 0x0100 <= code <= 0x1FFF and code not in _REVERSE_ACTIONS:
                    lbl = f"Tastatur: {format_qmk_code(code)}"
                    if lbl not in action_options:
                        action_options[lbl] = code
                        categories["Tastatur-Direkteingabe"].append(lbl)

        for idx, entry in enumerate(library, 1):
            cat = (
                "Erweiterte Makros" if entry.get("workflow")
                else "Öffnen" if entry.get("launcher")
                else "Text-Snippets" if entry["kind"] == "text"
                else "Makros"
            )
            display = f"{idx}. {entry['name']}"
            categories[cat].append(display)
            action_options[display] = LIBRARY_PREFIX + entry["id"]

        if isinstance(current_val, str) and current_val.startswith(LIBRARY_PREFIX):
            selected = next((k for k, v in action_options.items() if v == current_val), "Keine Aktion (Deaktiviert)")
        else:
            selected = next((k for k, v in action_options.items() if v == current_val), None)
            if selected is None and isinstance(current_val, int):
                lbl = f"Tastatur: {format_qmk_code(current_val)}" if 0x0100 <= current_val <= 0x1FFF else format_qmk_code(current_val)
                action_options[lbl] = current_val
                target_cat = "Tastatur-Direkteingabe" if 0x0100 <= current_val <= 0x1FFF else "Basis / System"
                categories[target_cat].append(lbl)
                selected = lbl
            elif selected is None:
                selected = "Keine Aktion (Deaktiviert)"
        category = next((name for name, items in categories.items() if selected in items), "9-Key Funktionen")
        return {k: tuple(v) for k, v in categories.items()}, action_options, category, selected

    def resolve_action(self, action) -> tuple[int, str | None]:
        """Resolve an OmniPad action name, library reference, or int code to (qmk_code, library_ref)."""
        if isinstance(action, int):
            return action, None
        if action == "__hex__":
            raw = simpledialog.askstring(
                "QMK Hex-Code",
                "16-Bit QMK-Keycode eingeben (z. B. 0x7E00 oder 0x0106):",
                parent=self.app.root,
            )
            if raw is None:
                raise InterruptedError()
            parsed = _parse_hex_code(raw)
            if parsed is None:
                raise ValueError("Ungültiger 16-Bit QMK-Code (0x0000..0xFFFF).")
            return parsed, None
        if isinstance(action, str) and action.startswith(LIBRARY_PREFIX):
            entry = self.library_entry(action[len(LIBRARY_PREFIX):])
            if entry is None:
                raise ValueError("Bibliothekseintrag wurde nicht gefunden.")
            compile_qmk_macro(entry, action_codes=project_actions(self.app.project["layers"]))
            slot = self.allocate_macro_slot(entry["id"])
            return MACRO_BASE + slot, action
        if action in ACTIONS:
            return ACTIONS[action], None
        if action in ("Keine Aktion", "Werkseinstellung"):
            return 0x0000, None
        if isinstance(action, str) and action.startswith("Tastatur: "):
            parsed = parse_keyboard_action(action)
            if parsed is not None:
                return parsed, None
        parsed_kb = parse_keyboard_action(action) if isinstance(action, str) else None
        if parsed_kb is not None:
            return parsed_kb, None
        raise ValueError(f"Die Aktion „{action}“ wird vom 9-Key nicht unterstützt.")

    def _write_slot(self, layer_dict: dict, key_name: str, code: int, lib_ref: str | None) -> None:
        enc_idx = self.encoder_index(key_name)
        if enc_idx is not None:
            layer_dict["encoder"][enc_idx] = code
        elif key_name in KEY_NAMES:
            layer_dict["codes"][int(key_name[1:]) - 1] = code
        if lib_ref is not None:
            layer_dict.setdefault("actions", {})[key_name] = lib_ref
        else:
            layer_dict.get("actions", {}).pop(key_name, None)

    def apply_assignment(self, keys: set[str] | list[str], action) -> bool:
        try:
            code, lib_ref = self.resolve_action(action)
        except InterruptedError:
            return False
        except (ValueError, KeyError) as exc:
            messagebox.showerror("Belegung", str(exc), parent=self.app.root)
            return False
        layer_dict = self.current_layer_dict()
        for key_name in keys:
            if key_name in INPUT_NAMES:
                target_code = ENCODER_DEFAULT_CODE if action == "Keine Aktion" and self.encoder_index(key_name) is not None else code
                self._write_slot(layer_dict, key_name, target_code, lib_ref)
        self.app.mark_changed()
        self.app.refresh_key_captions()
        self.app.update_key_panel()
        return True

    def copy_keys(self, selected: set[str]) -> list[dict]:
        layer_dict = self.current_layer_dict()
        items = []
        for key_name in INPUT_NAMES:
            if key_name in selected:
                val = self.get_input_value(layer_dict, key_name)
                code = self.get_input_code(layer_dict, key_name)
                items.append({"key": key_name, "code": code, "lib": val if isinstance(val, str) else None})
        if not items:
            raise ValueError("Bitte zuerst Tasten auswählen.")
        return items

    def paste_keys(self, selected: set[str], clipboard: list[dict]) -> None:
        targets = [k for k in INPUT_NAMES if k in selected]
        if not targets or not clipboard:
            raise ValueError("Bitte Belegungen kopieren und Zieltasten auswählen.")
        if len(clipboard) != 1 and len(clipboard) != len(targets):
            raise ValueError(
                "Bei mehreren kopierten Tasten bitte gleich viele Zieltasten auswählen. "
                "Eine einzelne Kopie kann auf mehrere Tasten eingefügt werden."
            )
        layer_dict = self.current_layer_dict()
        source = clipboard * len(targets) if len(clipboard) == 1 else clipboard
        for key_name, item in zip(targets, source):
            if "code" in item:
                self._write_slot(layer_dict, key_name, int(item["code"]), item.get("lib"))
            elif "actions" in item:
                action = item["actions"].get("1×", "Keine Aktion")
                code, lib_ref = self.resolve_action(action)
                self._write_slot(layer_dict, key_name, code, lib_ref)
        self.app.mark_changed()
        self.app.refresh_key_captions()
        self.app.update_key_panel()

    def clear_bindings(self, whole_layer: bool, keys=None) -> list[dict]:
        state = self.ensure_state()
        idx = self.active_layer()
        layer_dict = state["layers"][idx]
        backup = {
            "device": NINE,
            "layer": idx,
            "codes": list(layer_dict["codes"]),
            "encoder": list(layer_dict["encoder"]),
            "actions": copy.deepcopy(layer_dict["actions"]),
        }
        targets = list(INPUT_NAMES) if whole_layer else [k for k in (keys or ()) if k in INPUT_NAMES]
        changed = False
        for key_name in targets:
            default_code = ENCODER_DEFAULT_CODE if self.encoder_index(key_name) is not None else 0x0000
            if self.get_input_code(layer_dict, key_name) != default_code or key_name in layer_dict["actions"]:
                self._write_slot(layer_dict, key_name, default_code, None)
                changed = True
        if not changed:
            return []
        self.app.mark_changed()
        self.app.refresh_key_captions()
        self.app.update_key_panel()
        return [backup]

    def restore_clear(self, snapshot: list[dict]) -> None:
        state = self.ensure_state()
        for entry in snapshot:
            idx = entry["layer"]
            if 0 <= idx < LAYERS:
                layer = state["layers"][idx]
                layer["codes"] = list(entry["codes"])
                layer["encoder"] = list(entry["encoder"])
                layer["actions"] = copy.deepcopy(entry["actions"])
        self.app.mark_changed()
        self.app.refresh_key_captions()
        self.app.update_key_panel()

    # ── USB Communication ─────────────────────────────────────────────────────
    def _run_usb(self, label: str, fn, action: str):
        if self.future is not None:
            self.app.status.set("Bitte laufende 9-Key-Aktion abwarten.")
            return False
        self.usb_op = label
        self.pending_action = action
        self.app.usb_busy = True
        self.app.status.set(label)
        self.app.live_status.set("USB-Übertragung läuft …")
        if hasattr(self.app, "upload_button") and self.app.upload_button.winfo_exists():
            self.app.upload_button.configure(state="disabled")
        self.future = self.app.usb_worker.submit(fn)
        return True

    def load(self):
        layer = self.active_layer()
        self._run_usb(
            f"Lese 9-Key Layer {LAYER_NAMES[layer]} …",
            lambda: (layer, *read_device_state(layer)),
            "load",
        )

    def _collect_macro_updates(self, layer_dict: dict) -> dict[int, bytes]:
        updates: dict[int, bytes] = {}
        action_codes = project_actions(self.app.project["layers"])
        for key_name in INPUT_NAMES:
            val = self.get_input_value(layer_dict, key_name)
            if isinstance(val, str) and val.startswith(LIBRARY_PREFIX):
                entry = self.library_entry(val[len(LIBRARY_PREFIX):])
                if entry is None:
                    raise ValueError(f"Fehlender Bibliothekseintrag auf {key_name}.")
                slot = self.allocate_macro_slot(entry["id"])
                updates[slot] = compile_qmk_macro(entry, action_codes=action_codes)
                enc_idx = self.encoder_index(key_name)
                if enc_idx is not None:
                    layer_dict["encoder"][enc_idx] = MACRO_BASE + slot
                elif key_name in KEY_NAMES:
                    layer_dict["codes"][int(key_name[1:]) - 1] = MACRO_BASE + slot
        return updates

    def save_keys_to_pad(self):
        layer = self.active_layer()
        layer_dict = copy.deepcopy(self.current_layer_dict())
        try:
            macro_updates = self._collect_macro_updates(layer_dict)
        except (ValueError, KeyError) as exc:
            messagebox.showerror("9-Key Belegung", str(exc), parent=self.app.root)
            return
        # Sync any newly allocated macro slot codes back to draft layer dict.
        self.current_layer_dict()["codes"] = list(layer_dict["codes"])
        self.current_layer_dict()["encoder"] = list(layer_dict["encoder"])
        codes = tuple(layer_dict["codes"])
        enc = tuple(layer_dict["encoder"])
        path = self.snapshot.path if self.snapshot else None
        self._run_usb(
            f"Speichere Belegung & Makros auf 9-Key (Layer {LAYER_NAMES[layer]}) …",
            lambda: write_ninekey_layer(layer, codes, enc, macro_updates, expected_path=path),
            "save_keys",
        )

    def queue_live_rgb_preview(self) -> None:
        if self.snapshot is not None:
            self._rgb_preview_dirty = True

    def save_leds_to_pad(self, *, all_slots: bool = False):
        state = self.ensure_state()
        path = self.snapshot.path if self.snapshot else None
        if all_slots:
            payload = {
                slot_idx: {zone: omni_light_to_zonelight(slot_groups[zone]) for zone in RGB_ZONES}
                for slot_idx, slot_groups in enumerate(state["rgb_slots"])
            }
            self._run_usb(
                "Speichere alle 9 RGB-Slots aufs 9-Key …",
                lambda: write_rgb_all_slots(payload, expected_path=path),
                "save_rgb_all",
            )
            return
        slot = self.rgb_slot()
        groups = self.current_rgb_groups()
        zones = {zone: omni_light_to_zonelight(groups[zone]) for zone in RGB_ZONES}
        self._run_usb(
            f"Speichere RGB-Profil „{RGB_LAYER_NAMES[slot]}“ aufs 9-Key …",
            lambda: write_rgb_slot(slot, zones, expected_path=path),
            "save_rgb",
        )

    def save_oled_to_pad(self, view_idx: int):
        if not 0 <= view_idx < len(OLED_PAGES):
            return
        self.ensure_state()["oled_view"] = view_idx
        self.oled_page = view_idx
        self.app.mark_changed()
        path = self.snapshot.path if self.snapshot else None
        self._run_usb(
            f"Speichere OLED-Startseite „{OLED_PAGES[view_idx]}“ …",
            lambda: write_oled_page(view_idx, expected_path=path),
            "save_oled",
        )

    def poll(self):
        if self.future is not None and self.future.done():
            future, self.future = self.future, None
            action, self.pending_action = self.pending_action, None
            self.app.usb_busy = False
            if hasattr(self.app, "upload_button") and self.app.upload_button.winfo_exists():
                self.app.upload_button.configure(state="normal")
            try:
                res = future.result()
            except (ViaError, OSError, RuntimeError, ValueError) as exc:
                self.app.device_status.set(f"9-Key Fehler: {exc}")
                self.app.live_status.set(str(exc))
                self.app.status.set(str(exc))
                if action != "probe":
                    messagebox.showerror("9-Key Macro Master", str(exc), parent=self.app.root)
                return

            if action == "probe":
                connected = bool(res)
                if not connected:
                    self.app.device_status.set("9-Key Macro Master nicht verbunden.")
                    self.app.live_status.set("Warte auf 9-Key …")
                    self.app.maybe_auto_switch(nine_connected=False)
                else:
                    self.app.live_status.set("9-Key verbunden (VIA Custom Channel 1)")
                return

            if action == "load":
                loaded_layer, snap, custom = res
                self.snapshot = snap
                self.custom = custom
                self.encoder_supported = custom.encoder_supported
                state = self.ensure_state()
                state["oled_view"] = custom.oled_view
                self.oled_page = custom.oled_view
                layer_dict = state["layers"][loaded_layer]
                old_codes = list(layer_dict["codes"])
                old_enc = list(layer_dict["encoder"])
                for idx, code in enumerate(snap.codes):
                    key_name = KEY_NAMES[idx]
                    if old_codes[idx] != code:
                        layer_dict.get("actions", {}).pop(key_name, None)
                    layer_dict["codes"][idx] = code
                for enc_idx, (key_name, _) in enumerate(ENCODER_SLOTS):
                    code = custom.encoder_codes[enc_idx]
                    if old_enc[enc_idx] != code:
                        layer_dict.get("actions", {}).pop(key_name, None)
                    layer_dict["encoder"][enc_idx] = code
                slot_groups = state["rgb_slots"][custom.rgb_slot]
                for zone in RGB_ZONES:
                    slot_groups[zone] = zonelight_to_omni_light(custom.zones[zone], slot_groups.get(zone))
                enc_msg = " · Encoder über USB" if custom.encoder_supported else " · UF2 v12+ für Encoder nötig"
                self.app.device_status.set(
                    f"Verbunden: 9-Key Macro Master (0xFEED:0x9B01)\n"
                    f"Layer {LAYER_NAMES[loaded_layer]} · RGB-Slot {RGB_LAYER_NAMES[custom.rgb_slot]} · "
                    f"OLED: {OLED_PAGES[custom.oled_view]}{enc_msg}"
                )
                self.app.live_status.set(f"9-Key eingelesen · Layer {LAYER_NAMES[loaded_layer]}")
                self.app.status.set(f"9-Key Layer {LAYER_NAMES[loaded_layer]} eingelesen.")
                self.app.build_page()
                return

            if action == "save_keys":
                snap, enc_codes = res
                self.snapshot = snap
                layer_dict = self.current_layer_dict()
                layer_dict["codes"] = list(snap.codes)
                layer_dict["encoder"] = list(enc_codes)
                self.app.live_status.set("Belegung & Makros auf 9-Key gespeichert.")
                self.app.status.set("9-Key Belegung & Makros gespeichert.")
                self.app.refresh_key_captions()
                self.app.update_key_panel()
                return

            if action == "preview_rgb":
                return

            if action in ("save_rgb", "save_rgb_all"):
                self.app.live_status.set("RGB-Einstellungen auf 9-Key gespeichert.")
                self.app.status.set("9-Key RGB im EEPROM gespeichert.")
                return

            if action == "save_oled":
                self.oled_page = res
                self.ensure_state()["oled_view"] = res
                self.app.live_status.set(f"OLED-Startseite „{OLED_PAGES[res]}“ gespeichert.")
                self.app.status.set(f"OLED-Startseite „{OLED_PAGES[res]}“ auf 9-Key gespeichert.")
                self.app.build_page()
                return

        if self.future is None and not self.app.usb_busy:
            now = time.monotonic()
            if self._rgb_preview_dirty and self.snapshot is not None and (now - self._last_rgb_preview >= 0.12):
                self._rgb_preview_dirty = False
                self._last_rgb_preview = now
                slot = self.rgb_slot()
                groups = self.current_rgb_groups()
                zones = {zone: omni_light_to_zonelight(groups[zone]) for zone in RGB_ZONES}
                path = self.snapshot.path
                self.pending_action = "preview_rgb"
                self.future = self.app.usb_worker.submit(
                    lambda: preview_rgb_slot(slot, zones, expected_path=path)
                )
                return
            if now - self.last_probe >= 1.5:
                self.last_probe = now
                self.pending_action = "probe"
                self.future = self.app.usb_worker.submit(is_ninekey_connected)
