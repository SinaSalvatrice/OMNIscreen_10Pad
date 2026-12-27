"""SpaceMouse 3-Axis 3D Controller VIA + Raw HID client and configuration model."""
from __future__ import annotations

import colorsys
import json
import struct
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

VID = 0x4F4D
PID = 0x5A01
_OMNI_VID, _OMNI_PID = 0xCAFE, 0x3A02

AXIS_COUNT = 3
BUTTON_COUNT = 5
LED_COUNT = 3
LAYERS = 8

AXIS_NAMES = ("X-Achse (GP26)", "Y-Achse (GP27)", "Drehachse Z (GP28)")
BUTTON_NAMES = (
    "Taste 1 (GP2)",
    "Taste 2 (GP3)",
    "Taste 3 (GP4)",
    "Encoder-Taster (GP12)",
    "Joystick-Kopftaster (GP15)",
)
PROFILE_NAMES = (
    "Default (3D-CAD)",
    "Blockbench",
    "Blender",
    "CircuitCurios Studio",
    "Media",
    "Gaming",
    "Custom 1",
    "Custom 2",
)
NAV_MODES = ("Joystick (3D HID)", "Maus & Scroll", "Digital (Tasten)", "Hybrid (Joy + Digi)")
AXIS_MODES = ("Joystick", "Maus X", "Maus Y", "Mausrad horizontal", "Mausrad vertikal", "Digital", "Aus")
OLED_PAGES = ("Status", "Diagnose", "Profil / RGB", "Aus")
RGB_EFFECTS = ("Solid", "Breathing", "Rainbow", "Axis-Reactive", "Off")

CMD_IDENTIFY = 0x70
CMD_GET_LIVE = 0x71
CMD_GET_AXIS = 0x72
CMD_SET_AXIS = 0x73
CMD_CALIBRATE_CENTER = 0x74
CMD_GET_STATE = 0x75
CMD_SET_STATE = 0x76
CMD_RGB_PREVIEW = 0x77
CMD_SAVE_EEPROM = 0x78
CMD_RESET_DEFAULTS = 0x79


class SpaceMouseError(RuntimeError):
    pass


@dataclass
class AxisConfig:
    min_raw: int = 40
    center_raw: int = 512
    max_raw: int = 983
    deadzone_pct: int = 8
    sensitivity_pct: int = 100
    accel_pct: int = 25
    invert: bool = False
    mode: int = 0
    digital_threshold_pct: int = 45
    keycode_neg: int = 0x0004
    keycode_pos: int = 0x0007


@dataclass
class DeviceState:
    active_profile: int = 0
    nav_mode: int = 0
    oled_page: int = 0
    oled_contrast: int = 140
    oled_invert: bool = False
    rgb_hue: int = 128
    rgb_sat: int = 255
    rgb_val: int = 96
    rgb_effect: int = 1
    rgb_speed: int = 128
    rgb_reactive: bool = True
    rgb_reactive_hue: int = 32


@dataclass(frozen=True)
class LiveTelemetry:
    raw: tuple[int, int, int]
    pct: tuple[int, int, int]
    joy: tuple[int, int, int]
    button_mask: int
    encoder_delta: int
    active_profile: int
    active_layer: int
    nav_mode: int
    oled_page: int


@dataclass(frozen=True)
class PinTelemetry:
    adc: dict[int, int]
    gpio: dict[int, bool]
    buttons: int
    cw: int
    ccw: int
    axis_pins: tuple[int, int, int]
    button_pins: tuple[int, int, int]
    encoder_pins: tuple[int, int]


@dataclass(frozen=True)
class DeviceIdentity:
    name: str
    protocol_version: int
    axes: int
    buttons: int
    encoders: int
    leds: int
    profiles: int
    layers: int
    oled_ready: bool


@dataclass
class SpaceMouseSnapshot:
    identity: DeviceIdentity
    state: DeviceState
    axes: list[AxisConfig]
    keys: list[list[int]] = field(default_factory=list)
    encoders: list[list[int]] = field(default_factory=list)


APP_PROFILE_PRESETS: dict[str, dict[str, Any]] = {
    "Default (3D-CAD)": {
        "layer": 0,
        "nav_mode": 0,
        "rgb_hue": 128,
        "rgb_effect": 1,
        "axes_modes": [0, 0, 0],
        "keys": [0x7E00, 0x7E01, 0x7E02, 0x7E01, 0x7E00],
        "encoder": [0x00DA, 0x00D9],
    },
    "Blockbench": {
        "layer": 1,
        "nav_mode": 0,
        "rgb_hue": 145,
        "rgb_effect": 3,
        "axes_modes": [0, 0, 0],
        "keys": [0x000A, 0x0015, 0x0016, 0x002C, 0x7E00],
        "encoder": [0x002F, 0x0030],
    },
    "Blender": {
        "layer": 2,
        "nav_mode": 0,
        "rgb_hue": 20,
        "rgb_effect": 3,
        "axes_modes": [0, 0, 0],
        "keys": [0x000A, 0x0015, 0x0016, 0x002B, 0x7E00],
        "encoder": [0x00DA, 0x00D9],
    },
    "CircuitCurios Studio": {
        "layer": 3,
        "nav_mode": 1,
        "rgb_hue": 115,
        "rgb_effect": 0,
        "axes_modes": [1, 2, 4],
        "keys": [0x011D, 0x011C, 0x002C, 0x7E02, 0x7E00],
        "encoder": [0x012D, 0x012E],
    },
}


def qmk_hsv_to_rgb(hue: int, sat: int, val: int) -> tuple[int, int, int]:
    r, g, b = colorsys.hsv_to_rgb(
        (hue & 0xFF) / 255.0,
        max(0, min(255, sat)) / 255.0,
        max(0, min(255, val)) / 255.0,
    )
    return round(r * 255), round(g * 255), round(b * 255)


def qmk_hs_to_hex(hue: int, sat: int) -> str:
    r, g, b = qmk_hsv_to_rgb(hue, sat, 255)
    return f"#{r:02X}{g:02X}{b:02X}"


def hex_to_qmk_hs(color: str) -> tuple[int, int]:
    text = color.strip()
    if len(text) != 7 or not text.startswith("#"):
        raise ValueError(f"Ungültige Farbe: {color}")
    r = int(text[1:3], 16) / 255.0
    g = int(text[3:5], 16) / 255.0
    b = int(text[5:7], 16) / 255.0
    h, s, _ = colorsys.rgb_to_hsv(r, g, b)
    return round(h * 255) & 0xFF, max(0, min(255, round(s * 255)))


def _find_device(hid=None):
    if hid is None:
        from hid_backend import load_hidapi
        hid = load_hidapi()
    for vid, pid, omni in ((VID, PID, False), (_OMNI_VID, _OMNI_PID, True)):
        paths = {
            d["path"]
            for d in hid.enumerate(vid, pid)
            if (d.get("vendor_id"), d.get("product_id"), d.get("usage_page"), d.get("usage"))
            == (vid, pid, 0xFF60, 0x61)
            and d.get("path")
        }
        if len(paths) > 1:
            raise SpaceMouseError("Mehrere SpaceMouse-Geräte gefunden. Bitte nur eins anschließen.")
        if paths:
            return paths.pop(), omni
    raise SpaceMouseError("SpaceMouse nicht verbunden.")


def find_device(hid=None):
    return _find_device(hid)[0]


def is_spacemouse_connected(hid=None) -> bool:
    try:
        _, omni = _find_device(hid)
        if omni:
            client = SpaceMouseClient.connect(hid)
            client.close()
        return True
    except (ImportError, OSError, RuntimeError, ValueError):
        return False


class SpaceMouseClient:
    def __init__(self, dev):
        self.dev = dev
        self._req_id = 1

    @classmethod
    def connect(cls, hid=None) -> "SpaceMouseClient":
        if hid is None:
            from hid_backend import load_hidapi
            hid = load_hidapi()
        path, omni = _find_device(hid)
        dev = hid.device()
        try:
            dev.open_path(path)
            return _OmniSpaceReadAdapter(dev, path) if omni else cls(dev)
        except Exception:
            dev.close()
            raise

    def close(self) -> None:
        try:
            self.dev.close()
        except Exception:
            pass

    def _next_id(self) -> int:
        rid = self._req_id
        self._req_id = (self._req_id % 250) + 1
        return rid

    def exchange_raw(self, payload: bytes, *, timeout_ms: int = 450) -> bytes:
        if len(payload) > 32:
            raise ValueError("HID-Paket zu lang")
        if self.dev.write(b"\x00" + payload.ljust(32, b"\x00")) not in (32, 33):
            raise SpaceMouseError("USB-Übertragung fehlgeschlagen.")
        res = bytes(self.dev.read(33, timeout_ms))
        if len(res) == 33 and res[0] == 0:
            res = res[1:]
        if len(res) != 32:
            raise SpaceMouseError("Ungültige oder fehlende HID-Antwort.")
        return res

    def _sm_cmd(self, cmd: int, body: bytes = b"") -> bytes:
        rid = self._next_id()
        res = self.exchange_raw(bytes([cmd, rid]) + body)
        if res[0] != cmd or res[1] != rid:
            raise SpaceMouseError(f"Unerwartete HID-Antwort ({res[0]:#x}).")
        if res[2] != 0:
            raise SpaceMouseError(f"SpaceMouse-Fehlercode {res[2]} bei Befehl {cmd:#x}.")
        return res

    def identify(self) -> DeviceIdentity:
        res = self._sm_cmd(CMD_IDENTIFY)
        name = res[3:13].decode("ascii", errors="replace").rstrip("\x00")
        if name != "SPACEMOUSE":
            raise SpaceMouseError(f"Unbekanntes Gerät: {name!r}")
        return DeviceIdentity(
            name=name,
            protocol_version=res[13],
            axes=res[14],
            buttons=res[15],
            encoders=res[16],
            leds=res[17],
            profiles=res[18],
            layers=res[19],
            oled_ready=bool(res[20]),
        )

    def get_live(self) -> LiveTelemetry:
        res = self._sm_cmd(CMD_GET_LIVE)
        raw = struct.unpack_from("<HHH", res, 3)
        pct = struct.unpack_from("<bbb", res, 9)
        joy = struct.unpack_from("<hhh", res, 16)
        enc_delta = struct.unpack_from("<b", res, 13)[0]
        return LiveTelemetry(
            raw=raw,
            pct=pct,
            joy=joy,
            button_mask=res[12],
            encoder_delta=enc_delta,
            active_profile=res[14],
            active_layer=res[15],
            nav_mode=res[22],
            oled_page=res[23],
        )

    def get_pins(self) -> PinTelemetry:
        raise SpaceMouseError("Pin-Monitor wird nur von der OmniSpace-Firmware unterstützt.")

    def get_axis(self, axis: int) -> AxisConfig:
        res = self._sm_cmd(CMD_GET_AXIS, bytes([axis]))
        min_r, ctr_r, max_r = struct.unpack_from("<HHH", res, 4)
        k_neg, k_pos = struct.unpack_from("<HH", res, 16)
        return AxisConfig(
            min_raw=min_r,
            center_raw=ctr_r,
            max_raw=max_r,
            deadzone_pct=res[10],
            sensitivity_pct=res[11],
            accel_pct=res[12],
            invert=bool(res[13]),
            mode=res[14],
            digital_threshold_pct=res[15],
            keycode_neg=k_neg,
            keycode_pos=k_pos,
        )

    def set_axis(self, axis: int, cfg: AxisConfig) -> None:
        body = struct.pack(
            "<BHHHBBBBBBHH",
            axis,
            max(0, min(1023, cfg.min_raw)),
            max(0, min(1023, cfg.center_raw)),
            max(0, min(1023, cfg.max_raw)),
            max(0, min(40, cfg.deadzone_pct)),
            max(10, min(250, cfg.sensitivity_pct)),
            max(0, min(100, cfg.accel_pct)),
            1 if cfg.invert else 0,
            max(0, min(len(AXIS_MODES) - 1, cfg.mode)),
            max(10, min(90, cfg.digital_threshold_pct)),
            cfg.keycode_neg & 0xFFFF,
            cfg.keycode_pos & 0xFFFF,
        )
        self._sm_cmd(CMD_SET_AXIS, body)

    def calibrate_center(self, axis_mask: int = 0x07) -> tuple[int, int, int]:
        res = self._sm_cmd(CMD_CALIBRATE_CENTER, bytes([axis_mask & 0x07]))
        return struct.unpack_from("<HHH", res, 4)

    def get_state(self) -> DeviceState:
        res = self._sm_cmd(CMD_GET_STATE)
        return DeviceState(
            active_profile=res[3],
            nav_mode=res[4],
            oled_page=res[5],
            oled_contrast=res[6],
            oled_invert=bool(res[7]),
            rgb_hue=res[8],
            rgb_sat=res[9],
            rgb_val=res[10],
            rgb_effect=res[11],
            rgb_speed=res[12],
            rgb_reactive=bool(res[13]),
            rgb_reactive_hue=res[14],
        )

    def set_state(self, state: DeviceState) -> None:
        body = bytes([
            state.active_profile & 0x07,
            state.nav_mode % len(NAV_MODES),
            state.oled_page % len(OLED_PAGES),
            state.oled_contrast & 0xFF,
            1 if state.oled_invert else 0,
            state.rgb_hue & 0xFF,
            state.rgb_sat & 0xFF,
            state.rgb_val & 0xFF,
            state.rgb_effect % len(RGB_EFFECTS),
            state.rgb_speed & 0xFF,
            1 if state.rgb_reactive else 0,
            state.rgb_reactive_hue & 0xFF,
        ])
        self._sm_cmd(CMD_SET_STATE, body)

    def send_rgb_preview(self, enable: bool, colors: list[tuple[int, int, int]] | None = None) -> None:
        if not enable or not colors:
            self._sm_cmd(CMD_RGB_PREVIEW, bytes([0]))
            return
        flat = bytearray([1])
        for i in range(LED_COUNT):
            r, g, b = colors[i] if i < len(colors) else (0, 0, 0)
            flat.extend((r & 0xFF, g & 0xFF, b & 0xFF))
        self._sm_cmd(CMD_RGB_PREVIEW, bytes(flat))

    def save_eeprom(self) -> None:
        self._sm_cmd(CMD_SAVE_EEPROM)

    def reset_defaults(self, *, save: bool = True) -> None:
        self._sm_cmd(CMD_RESET_DEFAULTS, bytes([1 if save else 0]))

    def read_key(self, layer: int, col: int) -> int:
        res = self.exchange_raw(bytes([0x04, layer, 0, col]))
        if res[0] != 0x04:
            raise SpaceMouseError("VIA Key-Lesen fehlgeschlagen.")
        return int.from_bytes(res[4:6], "big")

    def write_key(self, layer: int, col: int, keycode: int) -> None:
        pkt = bytes([0x05, layer, 0, col]) + int(keycode).to_bytes(2, "big")
        res = self.exchange_raw(pkt)
        if res[0] != 0x05:
            raise SpaceMouseError("VIA Key-Schreiben fehlgeschlagen.")

    def read_encoder(self, layer: int, clockwise: bool) -> int:
        res = self.exchange_raw(bytes([0x14, layer, 0, 1 if clockwise else 0]))
        if res[0] != 0x14:
            raise SpaceMouseError("VIA Encoder-Lesen fehlgeschlagen.")
        return int.from_bytes(res[4:6], "big")

    def write_encoder(self, layer: int, clockwise: bool, keycode: int) -> None:
        pkt = bytes([0x15, layer, 0, 1 if clockwise else 0]) + int(keycode).to_bytes(2, "big")
        res = self.exchange_raw(pkt)
        if res[0] != 0x15:
            raise SpaceMouseError("VIA Encoder-Schreiben fehlgeschlagen.")

    def read_snapshot(self) -> SpaceMouseSnapshot:
        ident = self.identify()
        state = self.get_state()
        axes = [self.get_axis(i) for i in range(AXIS_COUNT)]
        keys = [[self.read_key(layer, col) for col in range(BUTTON_COUNT)] for layer in range(LAYERS)]
        encoders = [[self.read_encoder(layer, False), self.read_encoder(layer, True)] for layer in range(LAYERS)]
        return SpaceMouseSnapshot(ident, state, axes, keys, encoders)


class _OmniSpaceReadAdapter(SpaceMouseClient):
    """Translate OmniSpace v1 into the existing SpaceMouse view's data model."""

    # GP15 goes to the existing joystick-head target, GP10/11 to two side buttons.
    is_omnispace = True
    _ui_slots = (4, 0, 1)
    _axes = struct.Struct("<HHHHHBBBB")
    _encoder_samples = {}

    def __init__(self, dev, path):
        super().__init__(dev)
        self.path = path
        info = self._request(1)
        if (info[:10] != b"OmniSpace\0" or tuple(info[10:14]) != (3, 3, 1, 6)
                or struct.unpack_from("<HH", info, 14) != (1023, 2047)):
            raise SpaceMouseError("Kein kompatibles OmniSpace-Raw-HID-Gerät.")

    def _request(self, command, body=b""):
        header = b"OS" + bytes((1, command, self._next_id()))
        res = self.exchange_raw(header + b"\0" + body)
        if res[:5] != header or res[5] != 0:
            raise SpaceMouseError("OmniSpace: Ungültige HID-Antwort oder Gerät noch nicht bereit.")
        return res[6:]

    def identify(self):
        return DeviceIdentity("OmniSpace", 1, 3, 3, 1, 0, 1, 1, False)

    def get_live(self):
        r = self._request(2)
        raw = struct.unpack_from("<3H", r)
        joy = struct.unpack_from("<3h", r, 12)
        mask = sum(1 << slot for bit, slot in enumerate(self._ui_slots) if r[18] & (1 << bit))
        cw, ccw = struct.unpack_from("<HH", r, 20)
        now = time.monotonic()
        prev = self._encoder_samples.get(self.path)
        self._encoder_samples[self.path] = (cw, ccw, now)
        delta = 0
        if prev is not None and now - prev[2] < 2:
            dcw, dccw = (cw - prev[0]) & 0xFFFF, (ccw - prev[1]) & 0xFFFF
            if dcw < 512 and dccw < 512:  # Reject a device counter reset, not genuine wraparound.
                delta = dcw - dccw
        return LiveTelemetry(raw, tuple(round(v * 100 / 2047) for v in joy),
                             joy, mask, delta, 0, 0, 0, 0)

    def get_pins(self) -> PinTelemetry:
        r = self._request(11)
        gpio_mask = struct.unpack_from("<I", r, 8)[0]
        return PinTelemetry(
            adc={26 + i: struct.unpack_from("<H", r, 2 * i)[0] for i in range(4)},
            gpio={i: bool((gpio_mask >> i) & 1) for i in range(30)},
            buttons=r[12],
            cw=struct.unpack_from("<H", r, 13)[0],
            ccw=struct.unpack_from("<H", r, 15)[0],
            axis_pins=(r[17], r[18], r[19]),
            button_pins=(r[20], r[21], r[22]),
            encoder_pins=(r[23], r[24]),
        )

    def get_state(self):
        return DeviceState()

    def get_axis(self, axis):
        r = self._request(3, bytes((axis,)))
        if r[0] != axis:
            raise SpaceMouseError("OmniSpace: Achsennummer stimmt nicht überein.")
        low, center, high, deadzone, gain, invert, bank0, _, mode = self._axes.unpack_from(r, 1)
        return AxisConfig(low, center, high, round(100 * deadzone / max(center-low, high-center, 1)),
                          gain, 0, bool(invert), 6 if bank0 == 255 else mode)

    def _keycode(self, index):
        r = self._request(5, bytes((index,)))
        if r[0] != index:
            raise SpaceMouseError("OmniSpace: Eingangsnummer stimmt nicht überein.")
        if r[1] == 1 and r[2] < 16:
            return 0x7400 + r[2]
        if r[1] == 2:
            return r[2]
        if r[1] == 3:
            return 0x7E00
        return 0

    @staticmethod
    def _encode_binding(keycode: int) -> tuple[int, int]:
        code = int(keycode) & 0xFFFF
        if code == 0:
            return 0, 0
        if 0x7400 <= code <= 0x740F:
            return 1, code - 0x7400
        if (0x04 <= code <= 0x73) or (0xE0 <= code <= 0xE7):
            return 2, code
        if code == 0x7E00:
            return 3, 0
        raise SpaceMouseError(
            f"OmniSpace unterstützt Code 0x{code:04X} nicht direkt "
            "(nur einfache Tasten, Joystick-Buttons oder Bank-Wechsel)."
        )

    def _write_binding(self, index: int, keycode: int) -> None:
        b_type, b_val = self._encode_binding(keycode)
        self._request(6, bytes((index, b_type, b_val)))

    def read_key(self, layer, col):
        return self._keycode(self._ui_slots.index(col)) if self._ui_slots.count(col) else 0

    def read_encoder(self, layer, clockwise):
        return self._keycode(3 if clockwise else 4)

    def read_snapshot(self):
        keys = [self.read_key(0, i) for i in range(BUTTON_COUNT)]
        encoders = [self.read_encoder(0, False), self.read_encoder(0, True)]
        return SpaceMouseSnapshot(self.identify(), self.get_state(),
                                  [self.get_axis(i) for i in range(AXIS_COUNT)],
                                  [keys.copy() for _ in range(LAYERS)],
                                  [encoders.copy() for _ in range(LAYERS)])

    def set_state(self, state):
        return

    def set_axis(self, axis, cfg):
        r = self._request(3, bytes((axis,)))
        if r[0] != axis:
            raise SpaceMouseError("OmniSpace: Achsennummer stimmt nicht überein.")
        _, _, _, _, _, _, bank0, bank1, _ = self._axes.unpack_from(r, 1)
        center = max(1, min(1022, int(cfg.center_raw)))
        low = max(0, min(center - 1, int(cfg.min_raw)))
        high = max(center + 1, min(1023, int(cfg.max_raw)))
        min_span = min(center - low, high - center)
        max_span = max(center - low, high - center)
        deadzone = max(0, min(min_span - 1, round(int(cfg.deadzone_pct) * max_span / 100)))
        gain = max(25, min(300, int(cfg.sensitivity_pct)))
        invert = 1 if cfg.invert else 0
        mode = max(0, min(6, int(cfg.mode)))
        if mode == 6:
            bank0 = 255
        elif bank0 == 255:
            bank0 = axis
        self._request(4, bytes((axis,)) + self._axes.pack(low, center, high, deadzone, gain, invert, bank0, bank1, mode))

    def calibrate_center(self, axis_mask=0x07):
        self._request(9)
        return tuple(self.get_axis(i).center_raw for i in range(AXIS_COUNT))

    def save_eeprom(self):
        self._request(7)

    def reset_defaults(self, *, save=True):
        self._request(10)
        if save:
            time.sleep(0.75)
            self._request(7)

    def _sm_cmd(self, cmd, body=b""):
        raise SpaceMouseError("OmniSpace: Hier ist nur das Auslesen aktiviert.")

    def write_key(self, layer, col, keycode):
        if col not in self._ui_slots:
            raise SpaceMouseError(
                "OmniSpace hat an dieser Position keinen physischen Taster "
                "(unterstützt: Taste 1, Taste 2, Joy-Btn)."
            )
        self._write_binding(self._ui_slots.index(col), keycode)

    def write_encoder(self, layer, clockwise, keycode):
        self._write_binding(3 if clockwise else 4, keycode)


def default_snapshot() -> SpaceMouseSnapshot:
    return SpaceMouseSnapshot(
        identity=DeviceIdentity("SPACEMOUSE", 1, 3, 5, 1, 3, 8, 8, True),
        state=DeviceState(),
        axes=[AxisConfig(), AxisConfig(), AxisConfig()],
        keys=[list(APP_PROFILE_PRESETS["Default (3D-CAD)"]["keys"]) for _ in range(LAYERS)],
        encoders=[[0x00DA, 0x00D9] for _ in range(LAYERS)],
    )


def export_config_json(snapshot: SpaceMouseSnapshot, path: str | Path) -> None:
    data = {
        "device": "SpaceMouse",
        "version": 1,
        "state": asdict(snapshot.state),
        "axes": [asdict(a) for a in snapshot.axes],
        "keys": snapshot.keys,
        "encoders": snapshot.encoders,
    }
    Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")


def import_config_json(path: str | Path) -> SpaceMouseSnapshot:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("device") != "SpaceMouse":
        raise SpaceMouseError("Die JSON-Datei ist keine gültige SpaceMouse-Konfiguration.")
    snap = default_snapshot()
    st = data.get("state", {})
    snap.state = DeviceState(**{k: st.get(k, getattr(snap.state, k)) for k in asdict(snap.state)})
    raw_axes = data.get("axes", [])
    for i in range(min(AXIS_COUNT, len(raw_axes))):
        a = raw_axes[i]
        snap.axes[i] = AxisConfig(**{k: a.get(k, getattr(snap.axes[i], k)) for k in asdict(snap.axes[i])})
    keys = data.get("keys", [])
    for l_idx in range(min(LAYERS, len(keys))):
        for b_idx in range(min(BUTTON_COUNT, len(keys[l_idx]))):
            snap.keys[l_idx][b_idx] = int(keys[l_idx][b_idx])
    encoders = data.get("encoders", [])
    for l_idx in range(min(LAYERS, len(encoders))):
        if len(encoders[l_idx]) >= 2:
            snap.encoders[l_idx] = [int(encoders[l_idx][0]), int(encoders[l_idx][1])]
    return snap
