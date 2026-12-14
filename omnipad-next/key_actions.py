"""Keyboard actions and macro bytecode shared by the editor and the pad upload."""

import re
import os
import struct
from time import monotonic

DEFAULT_ACTION = "Werkseinstellung"
NO_ACTION = "Keine Aktion"
LIBRARY_PREFIX = "library:"
KEY_MODES = ("Direkt", "Tap Dance", "Durchschalten")
MACRO_CODE = 0x7700
MACRO_SLOTS = 16
MACRO_BYTES = 1152
LEGACY_EMPTY = "Unbelegt"


class InternalMacroCapacityError(ValueError):
    """An assignment exceeds the internal EEPROM macro pool."""

# HID key positions, matching the German layout used by the hardware.
LETTERS = {letter: 4 + index for index, letter in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ")}
LETTERS["Y"], LETTERS["Z"] = LETTERS["Z"], LETTERS["Y"]
NUMBERS = {digit: 30 + index for index, digit in enumerate("1234567890")}
FUNCTIONS = {f"F{i}": 57 + i if i <= 12 else 91 + i for i in range(1, 25)}
NAVIGATION = {
    "Enter": 40, "Escape": 41, "Zurück": 42, "Tab": 43, "Leertaste": 44,
    "Einfügen (Taste)": 73, "Pos1": 74, "Bild hoch": 75, "Entfernen": 76,
    "Ende": 77, "Bild runter": 78, "Pfeil rechts": 79, "Pfeil links": 80,
    "Pfeil runter": 81, "Pfeil hoch": 82,
    "Strg": 224, "Umschalt": 225, "Alt": 226, "Windows": 227, "AltGr": 230,
}
MEDIA = {
    "Play/Pause": 0xAE, "Wiedergabe stoppen": 0xAD, "Nächster Titel": 0xAB,
    "Vorheriger Titel": 0xAC, "Lauter": 0xA9, "Leiser": 0xAA, "Stumm": 0xA8,
    "Vorspulen": 0xBB, "Zurückspulen": 0xBC,
}
SHORTCUTS = {
    "Desktop wechseln: links": 0x0950, "Desktop wechseln: rechts": 0x094F,
    "Fenster wechseln: zurück": 0x062B,
    "Tab wechseln": 0x012B, "Tab wechseln: zurück": 0x032B,
    "Strg+Umschalt+D": 0x0307, "Umschalt+S": 0x0216, "Umschalt+R": 0x0215,
    "Rechner": 0x00B2,
    "Neuer Tab": 0x0117, "Tab schließen": 0x011A, "Geschlossenen Tab öffnen": 0x0317,
    "Fenster links anordnen": 0x0850, "Fenster rechts anordnen": 0x084F,
    "Task-Manager": 0x0329,  # Ctrl+Shift+Esc
    "Kopieren": 0x0100 | LETTERS["C"], "Einfügen": 0x0100 | LETTERS["V"],
    "Ausschneiden": 0x0100 | LETTERS["X"], "Alles auswählen": 0x0100 | LETTERS["A"],
    "Speichern": 0x0100 | LETTERS["S"], "Rückgängig": 0x0100 | LETTERS["Z"],
    "Wiederholen": 0x0100 | LETTERS["Y"], "Drucken": 0x0100 | LETTERS["P"],
    "Suchen": 0x0100 | LETTERS["F"], "Screenshot": 0x0A16,
    "Fenster wechseln": 0x042B, "Browser zurück": 0xB6, "Browser vor": 0xB7,
}
DISPLAY_SHORTCUTS = {
    "Desktop wechseln: links":"DESKTOP <", "Desktop wechseln: rechts":"DESKTOP >",
    "Fenster wechseln: zurück":"ALT SHIFT TAB", "Tab wechseln":"CTRL TAB",
    "Tab wechseln: zurück":"CTRL SHIFT TAB", "Strg+Umschalt+D":"CTRL SHIFT D",
    "Umschalt+S":"SHIFT S", "Umschalt+R":"SHIFT R", "Rechner":"CALCULATOR",
    "Neuer Tab":"NEW TAB", "Tab schließen":"CLOSE TAB", "Geschlossenen Tab öffnen":"RESTORE TAB",
    "Fenster links anordnen":"WINDOW <", "Fenster rechts anordnen":"WINDOW >",
    "Task-Manager": "TASKMGR",
    "Kopieren": "CTRL C", "Einfügen": "CTRL V", "Ausschneiden": "CTRL X",
    "Alles auswählen": "CTRL A", "Speichern": "CTRL S", "Rückgängig": "CTRL Z",
    "Wiederholen": "CTRL Y", "Drucken": "CTRL P", "Suchen": "CTRL F",
    "Screenshot": "SNIP", "Fenster wechseln": "ALT TAB", "Browser zurück": "WEB BACK",
    "Browser vor": "WEB NEXT",
}
PREVIOUS_LAYER = 0x7E50
PREVIOUS_LAYER_ACTION = "Zur letzten Layer"
DISPLAY_SHORTCUTS[PREVIOUS_LAYER_ACTION] = "PREV LAYER"
TEXT_SELECTION = 0x7E4F
TEXT_SELECTION_ACTION = "Text markieren (Linksklick + Umschalt)"
DISPLAY_SHORTCUTS[TEXT_SELECTION_ACTION] = "TEXT SELECT"
MOUSE = {TEXT_SELECTION_ACTION: TEXT_SELECTION, "Linksklick": 0xD1, "Rechtsklick": 0xD2,
         "Mausrad hoch": 0xDA, "Mausrad runter": 0xDB}
LAYER_NAMES = ("CCSTUDIO", "DEFAULT", "NAV", "TEXT", "SHORTCUT", "MACROS", "SETTINGS", "MEDIA", "NUMBERS", "GAME")
LAYER_ACTIONS = {f"Layer: {name}": 0x5200 + i for i, name in enumerate(LAYER_NAMES)}
BUTTON_ACTION_KEYS = (*(f"K{i}" for i in range(1, 11)), "Encoder kurz", "K0")
SYSTEM_ACTIONS = {"System: Layerliste": 0x7E40, "System: Matrixtester": 0x7E42,
                  "System: Einstellungen": 0x7E43, "System: Startansicht": 0x7E44,
                  "System: SD-Massenspeicher": 0x7E4D, "System: Tasten lösen": 0x7E4E}
MOMENTARY_LAYER = 0x5220  # QMK QK_MOMENTARY (MO).
MOMENTARY_ACTIONS = {f"Momentary Layer: {name}": MOMENTARY_LAYER + i
                     for i, name in enumerate(LAYER_NAMES)}
DISPLAY_SHORTCUTS.update({action: "MO " + name
                          for action, name in zip(MOMENTARY_ACTIONS, LAYER_NAMES)})


def layer_actions(layers):
    return {f"{prefix}{layer['id']}":base+i for i,layer in enumerate(layers)
            for prefix,base in (("Layer: ",0x5200),("Momentary Layer: ",MOMENTARY_LAYER))}

def project_actions(layers):
    from direct_capture import parse_keyboard_action
    actions={**{name:code for name,code in BUILTINS.items()
               if not name.startswith(("Layer: ","Momentary Layer: "))},**layer_actions(layers)}
    for layer in layers:
        for slots in layer.get("actions",{}).values():
            if not isinstance(slots,dict):continue
            for value in slots.values():
                code=parse_keyboard_action(value)
                if code is not None:actions[value]=code
    return actions

def momentary_allowed(key, mode, gesture, fixed=False):
    """Only physical key down/up or a real hold may own a momentary action."""
    return (not fixed and key in (*BUTTON_ACTION_KEYS, "Zusatzbutton") and
            ((mode == "Direkt" and gesture == "1×") or
             (mode == "Tap Dance" and gesture == "Halten")))

FACTORY_ACTIONS = {
    'Fett (Strg+B)':0x0105, 'Kursiv (Strg+I)':0x010C,
    'Zoom verkleinern':0x0156, 'Zoom vergrößern':0x0157,
    'Desktop anzeigen':0x0807, 'Explorer öffnen':0x0808, 'Zwischenablageverlauf':0x0819,
    'Licht umschalten':0x7820, 'Farbton erhöhen':0x7823, 'Farbton verringern':0x7824,
    'Licht heller':0x7827, 'Licht dunkler':0x7828, 'Licht schneller':0x7829,
    **{f'Strg+Alt+{digit}':0x0500|code for digit,code in NUMBERS.items()},
}
BUILTINS = {PREVIOUS_LAYER_ACTION:PREVIOUS_LAYER, **FACTORY_ACTIONS, DEFAULT_ACTION: None, NO_ACTION: 0, **LETTERS, **NUMBERS, **FUNCTIONS,
            **NAVIGATION, **MEDIA, **SHORTCUTS, **MOUSE, **LAYER_ACTIONS, **MOMENTARY_ACTIONS, **SYSTEM_ACTIONS}
MODIFIERS = {"Control": (224, 228), "Shift": (225, 229), "Alt": (226, 230),
             "Win": (227, 231), "Super": (227, 231), "Meta": (227, 231)}
KEYSYMS = {
    "Caps_Lock": 57, "Num_Lock": 83, "Scroll_Lock": 71, "Menu": 101, "App": 101,
    "Return": 40, "KP_Enter": 40, "Escape": 41, "BackSpace": 42, "Tab": 43,
    "ISO_Left_Tab": 43, "space": 44, "Print": 70, "Pause": 72, "Insert": 73,
    "Home": 74, "Prior": 75, "Delete": 76, "End": 77, "Next": 78, "Right": 79,
    "Left": 80, "Down": 81, "Up": 82, "ISO_Level3_Shift": 230,
    "KP_Divide": 84, "KP_Multiply": 85, "KP_Subtract": 86, "KP_Add": 87,
    "KP_Decimal": 99, "KP_0": 98,
    **{f"KP_{i}": 88 + i for i in range(1, 10)},
    **{f"{name}_{side}": codes[index] for name, codes in MODIFIERS.items()
       for index, side in enumerate(("L", "R"))},
}
PLAIN = {" ": 44, "\n": 40, "\t": 43, "ß": 45, "ü": 47, "ö": 51, "ä": 52,
         "+": 48, "#": 50, ",": 54, ".": 55, "-": 56, "<": 100,
         "^": 53, "´": 46, "`": 0x022E}
SHIFTED = dict(zip('!"§$%&/()=?ÜÖÄ*\';:_>', (30, 31, 32, 33, 34, 35, 36, 37, 38,
                                             39, 45, 47, 51, 52, 48, 50, 54, 55, 56, 100)))
ALTGR = {"@": 20, "€": 8, "{": 36, "[": 37, "]": 38, "}": 39,
         "\\": 45, "|": 100, "~": 48}
SYMBOLS = {
    "comma": ",", "period": ".", "minus": "-", "plus": "+", "numbersign": "#",
    "less": "<", "greater": ">", "ssharp": "ß", "adiaeresis": "ä", "odiaeresis": "ö",
    "udiaeresis": "ü", "asterisk": "*", "semicolon": ";", "colon": ":",
    "underscore": "_", "exclam": "!", "question": "?", "at": "@", "backslash": "\\",
    "slash": "/", "equal": "=", "bracketleft": "[", "bracketright": "]",
    "braceleft": "{", "braceright": "}", "parenleft": "(", "parenright": ")",
    "bar": "|", "quotedbl": '"', "apostrophe": "'", "ampersand": "&",
    "percent": "%", "EuroSign": "€", "dollar": "$",
}


def german_key(char):
    if char.upper() in LETTERS:
        return LETTERS[char.upper()] | (0x0200 if char.isupper() else 0)
    if char in NUMBERS:
        return NUMBERS[char]
    if char in PLAIN:
        return PLAIN[char]
    if char in SHIFTED:
        return SHIFTED[char] | 0x0200
    if char in ALTGR:
        return ALTGR[char] | 0x1400
    raise ValueError(f"„{char}“ lässt sich mit dem deutschen Tastaturlayout nicht eingeben.")


# Windows interprets Alt + keypad 0nnn as an ANSI/Windows-1252 character.
# The keypad keys, NOT the number-row keys, are essential.
KEYPAD_DIGITS = {"0": 98, **{str(digit): 88 + digit for digit in range(1, 10)}}


def text_key_steps(char):
    """Compile text without silently changing typographic punctuation.

    Use the German HID layout when available; for CP1252 characters that
    do not have a direct key, hold Alt and explicitly press/release the
    keypad digits. Avoid queued tap operations: the macro scheduler could
    otherwise release Alt before the final queued digit is emitted.
    """
    try:
        code = german_key(char)
    except ValueError:
        try:
            encoded = char.encode("cp1252")
        except UnicodeEncodeError:
            raise ValueError(
                f"Das Zeichen „{char}“ (U+{ord(char):04X}) kann das Pad "
                "nicht als Tastendruck übertragen. Windows-Alt-Codes "
                "unterstützen hier Zeichen aus Windows-1252."
            ) from None
        if len(encoded) != 1 or encoded[0] < 128:
            raise ValueError(f"„{char}“ kann nicht als Tastendruck übertragen werden.")
        steps = [(2, NAVIGATION["Alt"])]
        for digit in f"0{encoded[0]:03d}":
            keypad = KEYPAD_DIGITS[digit]
            steps.extend(((2, keypad), (3, keypad)))
        steps.append((3, NAVIGATION["Alt"]))
        return steps
    steps = [(1, code)]
    if char in ("~", "^", "`", "´"):
        steps.append((1, 44))  # Flush the German layout's dead key.
    return steps


def compile_entry(entry, *, action_codes=None, _depth=0):
    """Encode a standalone keyboard snippet in the existing OMP2 bytecode."""
    if _depth>8:raise ValueError('Zu tief verschachtelter Makroablauf.')
    if 'workflow' in entry:
        if entry.get('kind')!='macro':raise ValueError('Ein Ablauf muss als Makro gespeichert werden.')
        if 'launcher' in entry:raise ValueError('Ein Makro kann nicht gleichzeitig Öffnen-Aktion und Ablauf sein.')
        from workflow import workflow_steps
        steps=workflow_steps(entry['workflow'],action_codes,_depth)
    elif entry["kind"] == "text":
        steps = []
        for char in entry["text"].replace("\r\n", "\n").replace("\r", "\n"):
            steps.extend(text_key_steps(char))
    else:
        steps = entry["steps"]
        if "launcher" in entry:
            from launch_actions import launcher_steps
            generated=launcher_steps(entry['launcher'])
            if steps!=generated:
                raise ValueError('Die Öffnen-Aktion passt nicht zu ihren Makroschritten. Bitte im Öffnen-Editor erneut übernehmen.')
    if not steps:
        raise ValueError("Der Eintrag ist leer.")
    if entry.get("storage", "internal") == "internal" and len(steps) * 3 > MACRO_BYTES:
        raise ValueError(f"Der Eintrag ist zu lang. Das Pad hat {MACRO_BYTES} Byte Makrospeicher.")
    payload = bytearray()
    held = set()
    for op, value in steps:
        if type(op) is not int or type(value) is not int or op not in (1, 2, 3, 4, 5, 6, 7):
            raise ValueError("Ungültiger Makroschritt.")
        if op == 4:
            if not 1 <= value <= 60000:
                raise ValueError("Makropausen müssen zwischen 1 und 60000 ms liegen.")
        elif op>=5:
            from workflow import extended_code,extended_hold
            if not extended_code(value) or op in (6,7) and not extended_hold(value) or op==5 and 0x5220<=value<0x5240:
                raise ValueError('Ungültige erweiterte Makroaktion.')
        elif not 4 <= value <= 0x1FFF:
            raise ValueError("Ein Makro kann nur Tasten und Tastenkombinationen abspielen.")
        if op in (2,6):
            if value in held or len(held) >= 16:
                raise ValueError("Ungültige gehaltene Tasten im Makro.")
            if 0x5220<=value<0x5240 and any(0x5220<=code<0x5240 for code in held):
                raise ValueError('Ein Ablauf kann nur einen Momentary Layer gleichzeitig halten.')
            held.add(value)
        elif op in (3,7):
            if value not in held:
                raise ValueError("Das Makro lässt eine Taste los, die es nicht gedrückt hat.")
            held.remove(value)
        payload.extend(struct.pack("<BH", op, value))
    if held:
        raise ValueError("Im Makro muss jede gedrückte Taste wieder losgelassen werden.")
    return bytes(payload)


def recorded_code(keysym, char="", keycode=None):
    known = KEYSYMS.get(keysym) or FUNCTIONS.get(keysym) or LETTERS.get(keysym.upper())
    if known:
        return known
    # Tk's keysym/char can already contain the shifted symbol. On Windows
    # its virtual key still identifies the physical number-row key. Record
    # real Shift separately instead of baking it into every digit.
    if os.name == 'nt' and keycode is not None and 0x30 <= keycode <= 0x39:
        return NUMBERS[chr(keycode)]
    symbol = SYMBOLS.get(keysym, char or keysym)
    try:
        return german_key(symbol) if len(symbol) == 1 else None
    except ValueError:
        return None


class MacroCapture:
    """Record only events delivered to the explicit Tk recording control."""

    def __init__(self, clock=monotonic):
        self.clock = clock
        self.steps = []
        self.pressed = {}
        self.last = None

    def event(self, pressed, keysym, keycode, char=""):
        identity=(keycode,keysym) if keysym in {key for name in MODIFIERS for key in (name+"_L",name+"_R")} else keycode
        if pressed and identity in self.pressed:return
        code=recorded_code(keysym,char,keycode) if pressed else None
        if pressed and code is None:
            raise ValueError(f"Taste „{keysym}“ wird nicht unterstützt.")
        return self.physical_event(pressed,code,identity)

    def physical_event(self, pressed, code, keycode, now=None):
        if pressed:
            if keycode in self.pressed:
                return
            if code in self.pressed.values():
                return
        else:
            if keycode not in self.pressed:
                return
            code = self.pressed[keycode]
        now = self.clock() if now is None else now
        elapsed = min(60000, round((now - self.last) * 1000)) if self.last is not None else 0
        if pressed and (type(code) is not int or not 4<=code<=0x1FFF):
            raise ValueError("Diese Taste kann nicht als Makro aufgezeichnet werden.")
        pending = len(self.pressed) + (1 if pressed else -1)
        if pending > 16:
            raise ValueError("Aufnahmelimit erreicht.")
        if elapsed >= 20:
            self.steps.append((4, elapsed))
        self.steps.append((2 if pressed else 3, code))
        if pressed:
            self.pressed[keycode] = code
        else:
            del self.pressed[keycode]
        self.last = now

    def finish(self):
        self.steps.extend((3, code) for code in reversed(tuple(self.pressed.values())))
        self.pressed.clear()
        return [list(step) for step in self.steps]


RECORDED_LABELS={57:"Feststelltaste",70:"Druck",71:"Rollen",72:"Pause",83:"Num-Lock",
                 84:"Ziffernblock /",85:"Ziffernblock *",86:"Ziffernblock -",87:"Ziffernblock +",
                 88:"Ziffernblock Enter",98:"Ziffernblock 0",99:"Ziffernblock Komma",
                 100:"< >",101:"Kontextmenü",228:"Strg rechts",229:"Umschalt rechts",231:"Windows rechts",
                 **{89+i:f"Ziffernblock {i+1}" for i in range(9)}}

def step_label(step):
    op, value = step
    if op == 4:
        return f"Pause · {value} ms"
    name = RECORDED_LABELS.get(value) or next((name for name, code in BUILTINS.items() if code == value), None)
    if name is None and 0x0100 <= value <= 0x1FFF:
        basic=value & 255
        key=RECORDED_LABELS.get(basic) or next((n for n,c in BUILTINS.items() if c==basic),f'0x{basic:02X}')
        side=' rechts' if value & 0x1000 else ''
        modifiers=[n+side for i,n in enumerate(('Strg','Umschalt','Alt','Windows')) if (value>>8)&(1<<i)]
        name=' + '.join([*modifiers,key])
    label={1:'Tippen',2:'Drücken',3:'Loslassen',5:'Aktion',6:'Halten',7:'Loslassen'}.get(op,'Schritt')
    return f"{label} · {name or f'0x{value:04X}'}"


def valid_library_id(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{32}", value) is not None
