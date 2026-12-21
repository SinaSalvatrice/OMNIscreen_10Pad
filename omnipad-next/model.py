"""OmniPad Next: validated, atomic local projects; no firmware writes."""
from __future__ import annotations
import json
from copy import deepcopy
import os
import sys
from pathlib import Path
from key_actions import BUTTON_ACTION_KEYS, BUILTINS, KEY_MODES, LEGACY_EMPTY, LIBRARY_PREFIX, compile_entry, valid_library_id, project_actions

def _find_root() -> Path:
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        for cand in (exe_dir, exe_dir.parent, exe_dir.parent.parent, Path(r"C:\GitHub\OMNIscreen_10Pad")):
            if (cand / "design" / "layer_system.json").exists():
                return cand
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            return Path(meipass)
    return Path(__file__).resolve().parents[1]

ROOT = _find_root()
LAYER_DATA = json.loads((ROOT / "design/layer_system.json").read_text(encoding="utf-8"))
LAYER_IDS = tuple(x["id"] for x in LAYER_DATA["layers"])
SCHEMA = "omnipad-next-v1"
SUBZONES = ("keys", "slider", "encoder", "k0", "display")
ZONES = ("matrix", *SUBZONES, "frame")
NAMES = {"matrix": "Matrix gesamt (30)", "keys": "Tasten (16)", "slider": "Regler (3)",
         "encoder": "Encoder (2)", "k0": "K0 (2)", "display": "Display (7)",
         "frame": "Rahmen (43)"}
BASE_GROUPS = ("matrix", "frame")
MATRIX_GRADIENT_LED_COUNT = 20  # LEDs 21-30 in the matrix chain are behind the opaque module.
EFFECTS = ("Aus", "Statisch", "Atmen", "Wellenlauf", "Lauflicht", "Farbwechsel",
           "Pingpong", "Doppellauflicht", "Glitzern", "Verlauf", "Streifen",
           "Geteilt", "Wandernde Streifen")
REACTIONS = ("Lichtimpuls", "Aufblitzen", "Welle", "Nachleuchten", "Farbsprung",
             "Komet", "Pingpong", "Glitzern")
COLOR_MODES = ("Fest", "Farbwechsel", "Regenbogen")
REACTION_PALETTES = ("Eine Farbe", "Zwei Farben", "Bunt", "Bei jedem Auslösen neu")
REACTION_SCOPES = ("Zonenreaktion", "Gesamtreaktion")
BLENDS = ("Überlagern", "Ersetzen", "Addieren")
TRIGGERS = ("Tastendruck", "Encoder drehen", "Encoder drücken", "Regler bewegen",
            "Zusatzbutton", "Layerwechsel")
MATRIX_TRIGGER_ZONES = dict(zip(TRIGGERS, ("keys", "encoder", "encoder", "slider", "k0", "display")))
GESTURES = ("1×", "2×", "3×", "4×", "Halten")
PROTECTED = {}  # All physical button gestures are editable in the App profile.
SCREENS = ("active-layer", "layer-list", "matrix-tester", "settings")


def physical_zone(i):
    if i >= 30:
        return "frame"
    if i < 0:
        raise ValueError(i)
    row, col = divmod(i, 5)
    if (row == 0 and col <= 3) or (row == 1 and col <= 2):
        return "display"
    if col == 4 and row <= 1:
        return "encoder"
    if (row == 1 and col == 3) or (row == 2 and col == 4):
        return "k0"
    if col == 4 and row >= 3:
        return "slider"
    return "keys"


ZONE_LEDS = {zone: tuple(i for i in range(73) if physical_zone(i) == zone)
             for zone in SUBZONES + ("frame",)}
ZONE_LEDS["matrix"] = tuple(range(30))


def new_light(zone="matrix"):
    return {
        "enabled": True, "animation": "Wellenlauf" if zone == "matrix" else "Statisch",
        "color_a": "#55A69D" if zone != "frame" else "#C28B60",
        "color_b": "#283A53" if zone != "frame" else "#624C80",
        "color_a_mode": COLOR_MODES[0], "color_b_mode": COLOR_MODES[0],
        "color_a_brightness": 100, "color_b_brightness": 100,
        "brightness": 48, "speed": 30, "reverse": False,
        "reactive": {"enabled": False, "triggers": list(TRIGGERS) if zone == "matrix" else ["Layerwechsel"],
                     "palette": REACTION_PALETTES[0],
                     "scope": "Gesamtreaktion" if zone == "frame" else "Zonenreaktion",
                     "effect": "Lichtimpuls", "color": "#FFE7A8",
                     "blend": "Überlagern", "duration": 400},
    }


def group_reaction(layer, group):
    local = layer["groups"][group]["reactive"]
    previous = layer.get("reaction")
    if previous is None:
        return {"palette": REACTION_PALETTES[0],
                "scope": "Gesamtreaktion" if group == "frame" else "Zonenreaktion",
                **local}
    triggers = previous["triggers"]
    if group == "frame":
        # Shared presets only routed layer changes to the frame.
        triggers = [trigger for trigger in triggers if trigger == "Layerwechsel"]
    return {"palette": REACTION_PALETTES[0],
            "scope": "Gesamtreaktion" if group == "frame" else "Zonenreaktion",
            **local, **previous, "triggers": list(triggers)}


def new_project():
    layers = []
    for spec in LAYER_DATA["layers"]:
        groups = {zone: new_light(zone) for zone in ZONES}
        for zone in SUBZONES:
            groups[zone]["override"] = False
        assignments = {f"K{i}": {g: "Unbelegt" for g in GESTURES} for i in range(1, 11)}
        for name in ("Encoder links", "Encoder rechts", "Encoder kurz", "Regler", "K0"):
            assignments[name] = {"1×": "Unbelegt"}
        layers.append({"id": spec["id"], "name": spec["name"], "groups": groups,
                       "led_overrides": {}, "actions": assignments})
    for index, layer in enumerate(layers):
        modes = {}
        if layer["id"] not in ("NUMBERS", "GAME"):
            layer["actions"]["K7"][GESTURES[1]] = "Layer: NUMBERS"
            modes["K7"] = "Tap Dance"
        if index not in (5, 6, 8):  # K5 is a fixed Shift on these layers.
            layer["actions"]["K5"][GESTURES[1]] = (
                "Layer: DEFAULT" if layer["id"] == "GAME" else "Layer: GAME")
            modes["K5"] = "Tap Dance"
        if modes:
            layer["key_modes"] = modes
    return {"schema": SCHEMA, "layer_schema": 2, "default_layer": 1, "active_layer": 1, "layers": layers,
            "display_templates": {name: "" for name in SCREENS}, "library": []}


def valid_color(s):
    return (isinstance(s, str) and len(s) == 7 and s.startswith("#") and
            all(c in "0123456789abcdefABCDEF" for c in s[1:]))


def valid_light(s):
    if not isinstance(s, dict):
        return False
    return (type(s.get("enabled")) is bool and s.get("animation") in EFFECTS
            and type(s.get("brightness")) is int and 0 <= s["brightness"] <= 100
            and type(s.get("speed")) is int and 0 <= s["speed"] <= 100
            and type(s.get("reverse")) is bool
            and valid_color(s.get("color_a")) and valid_color(s.get("color_b"))
            and s.get("color_a_mode", COLOR_MODES[0]) in COLOR_MODES
            and s.get("color_b_mode", COLOR_MODES[0]) in COLOR_MODES
            and all(type(s.get(k, 100)) is int and 0 <= s.get(k, 100) <= 100
                    for k in ("color_a_brightness", "color_b_brightness"))
            and valid_reaction(s.get("reactive")))


def valid_reaction(r):
    return (isinstance(r, dict) and type(r.get("enabled")) is bool
            and r.get("effect") in REACTIONS and r.get("blend") in BLENDS
            and type(r.get("duration")) is int and 50 <= r["duration"] <= 2000
            and isinstance(r.get("triggers"), list)
            and all(t in TRIGGERS for t in r["triggers"])
            and valid_color(r.get("color"))
            and r.get("palette", REACTION_PALETTES[0]) in REACTION_PALETTES
            and r.get("scope", REACTION_SCOPES[0]) in REACTION_SCOPES
            and valid_color(r.get("color_b", r["color"])))


def migrate_layers(p):
    if isinstance(p, dict) and p.get("schema") == SCHEMA and isinstance(p.get("layers"), list):
        layers = p["layers"]
        for layer in layers:
            actions = layer.get("actions", {})
            # The old UI called K0 Zusatzbutton but did not transmit it.
            if "K0" not in actions:
                actions["K0"] = dict(actions.get("Zusatzbutton", {g: LEGACY_EMPTY for g in GESTURES}))
        old_count = len(layers)
        if p.get("layer_schema")!=2 and old_count < len(LAYER_IDS) and [x.get("id") for x in layers] == list(LAYER_IDS[:old_count]):
            defaults = new_project()["layers"]
            for i in range(old_count, len(LAYER_IDS)):
                layers.append(defaults[i])
            if old_count < 9:
                for layer in layers[:8]:
                    layer.setdefault("key_modes", {}).setdefault("K7", "Tap Dance")
                    slots = layer["actions"].setdefault("K7", {})
                    slots.setdefault(GESTURES[1], "Layer: NUMBERS")
            # Existing K5 actions take priority over the new GAME shortcut.
            # Add the double tap only if K5 was not customized already.
            for index, layer in enumerate(layers[:old_count]):
                if index in (5, 6, 8):
                    continue
                actions = layer["actions"].setdefault("K5", {})
                if ("K5" not in layer.get("key_modes", {}) and
                        actions.get(GESTURES[1], "Unbelegt") == "Unbelegt"):
                    layer.setdefault("key_modes", {})["K5"] = "Tap Dance"
                    actions[GESTURES[1]] = "Layer: GAME"
        p["layer_schema"]=2
        p.setdefault("default_layer",next((i for i,l in enumerate(layers) if l.get("id")=="DEFAULT"),0))
    return p


def layer_spec(project,index):
    layer=project["layers"][index]
    identity=layer.get("template_id",layer["id"])
    if identity in LAYER_IDS:
        return LAYER_DATA["layers"][LAYER_IDS.index(identity)]
    return {"name":layer["name"],"accent":layer.get("accent","#55A69D"),
            "keys":[{"tap":"KC_NO","label":"-"} for _ in range(10)],
            "encoder":{"press":"KC_NO","cw":"KC_NO","ccw":"KC_NO"}}


def validate(p):
    if not isinstance(p, dict) or p.get("schema") != SCHEMA:
        raise ValueError("Unbekanntes OmniPad-Projektformat.")
    if not isinstance(p.get("layers"),list) or not 1<=len(p["layers"])<=12:
        raise ValueError("Das Projekt benötigt 1 bis 12 Layer.")
    if type(p.get("active_layer")) is not int or not 0<=p["active_layer"]<len(p["layers"]):
        raise ValueError("Ungültiger aktiver Layer.")
    if type(p.get("default_layer",0)) is not int or not 0<=p.get("default_layer",0)<len(p["layers"]):
        raise ValueError("Ungültiger Startlayer.")
    for layer in p["layers"]:
        if (not isinstance(layer,dict) or not isinstance(layer.get("id"),str) or not layer["id"]
                or not isinstance(layer.get("name"),str)):
            raise ValueError("Ungültiger Layer.")
        if (not isinstance(layer.get("wire_names",[]),list) or
                any(not isinstance(name,str) for name in layer.get("wire_names",[]))):
            raise ValueError("Ungültige Layer-Namenshistorie.")
    manifest=p.get("device_layers",[])
    if (not isinstance(manifest,list) or len(manifest)>12 or any(
        not isinstance(item,dict) or not isinstance(item.get("id"),str) or not item["id"]
        or not isinstance(item.get("name"),str) for item in manifest)):
        raise ValueError("Ungültige Zuordnung der gespeicherten Gerätelayer.")
    if len({item["id"] for item in manifest})!=len(manifest):
        raise ValueError("Doppelte Identität in gespeicherten Gerätelayern.")
    if 'slider_calibration' in p:
        from slider_settings import validate_calibration
        validate_calibration(p['slider_calibration'])
    ids = set()
    entries = p.get("library", [])
    if not isinstance(entries, list):
        raise ValueError("Ungültige Snippetbibliothek.")
    for entry in entries:
        if (not isinstance(entry, dict) or not valid_library_id(entry.get("id")) or entry["id"] in ids
                or entry.get("storage", "internal") not in ("internal", "sd")
                or not isinstance(entry.get("name"), str) or not entry["name"].strip()
                or not (entry.get("kind") == "text" and isinstance(entry.get("text"), str)
                        or entry.get("kind") == "macro" and isinstance(entry.get("steps"), list)
                        and all(isinstance(step, list) and len(step) == 2 for step in entry["steps"]))):
            raise ValueError("Ungültiger Eintrag in der Snippetbibliothek.")
        compile_entry(entry,action_codes=project_actions(p["layers"]))
        ids.add(entry["id"])
    choices = set(project_actions(p["layers"])) | {LEGACY_EMPTY} | {LIBRARY_PREFIX + identifier for identifier in ids}
    for i, layer in enumerate(p["layers"]):
        from layer_operations import check_name
        if (not isinstance(layer,dict) or not isinstance(layer.get("id"),str) or not layer["id"]
                or any(previous.get("id")==layer["id"] for previous in p["layers"][:i])):
            raise ValueError("Layer-Identität ist ungültig.")
        check_name(p,layer.get("name"),i)
        if "accent" in layer and not valid_color(layer["accent"]):
            raise ValueError("Ungültige Layerfarbe.")
        if layer.get("template_id") is not None and layer["template_id"] not in LAYER_IDS:
            raise ValueError("Unbekannte Layer-Vorlage.")
        groups = layer.get("groups")
        if not isinstance(groups, dict) or any(not valid_light(groups.get(z)) for z in ZONES):
            raise ValueError("Ungültige LED-Einstellungen.")
        if any(type(groups[z].get("override")) is not bool for z in SUBZONES):
            raise ValueError("Ungültige Unterzonen.")
        if "reaction" in layer and not valid_reaction(layer["reaction"]):
            raise ValueError("Ungültige Reaktionseinstellungen.")
        overrides = layer.get("led_overrides")
        if not isinstance(overrides, dict):
            raise ValueError("Ungültige Einzel-LEDs.")
        for key, value in overrides.items():
            if not key.isdigit() or not 0 <= int(key) < 73 or not valid_light(value):
                raise ValueError(f"Ungültige Einzel-LED {key}.")
        if not isinstance(layer.get("actions"), dict):
            raise ValueError("App-Tasten fehlen.")
        modes = layer.get("key_modes", {})
        if not isinstance(modes, dict) or any(
            name not in BUTTON_ACTION_KEYS or mode not in KEY_MODES
            for name, mode in modes.items()
        ):
            raise ValueError("Ungültiger Modus für eine Taste.")
        terms=layer.get('key_terms',{})
        if not isinstance(terms,dict) or any(k not in BUTTON_ACTION_KEYS or type(v) is not int or not 80<=v<=2000 for k,v in terms.items()):
            raise ValueError('Ungültige Tap-Dance-Zeit.')
        for gestures in layer["actions"].values():
            if not isinstance(gestures, dict) or any(
                k not in GESTURES or not isinstance(v, str) or v not in choices
                for k, v in gestures.items()
            ):
                raise ValueError("Ungültige App-Belegung.")
    if not isinstance(p.get("display_templates"), dict) or set(p["display_templates"]) != set(SCREENS):
        raise ValueError("Display-Vorlagen fehlen.")
    return p


def save_project(p, path):
    validate(p)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)


def load_project(path):
    with Path(path).open("r", encoding="utf-8") as f:
        project = validate(migrate_layers(json.load(f)))
    project.setdefault("library", [])
    from workflow import refresh_project_workflows
    refresh_project_workflows(project)
    for layer in project["layers"]:
        for group in BASE_GROUPS:
            light = layer["groups"][group]
            light["reactive"] = group_reaction(layer, group)
            light.setdefault("color_a_mode", COLOR_MODES[0])
            light.setdefault("color_b_mode", COLOR_MODES[0])
            light.setdefault("color_a_brightness", 100)
            light.setdefault("color_b_brightness", 100)
        layer.pop("reaction", None)
    return project
