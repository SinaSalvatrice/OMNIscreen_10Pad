"""OmniSpace Raw HID v1: keyboards/omnispace in SinaSalvatrice/omnispace_joystick."""
from __future__ import annotations

import struct
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

REPOSITORY = Path(r"C:\GitHub\omnispace_joystick")
REPOSITORY_URL = "https://github.com/SinaSalvatrice/omnispace_joystick"
VID, PID, PAGE, USAGE = 0xCAFE, 0x3A02, 0xFF60, 0x61
AXIS_NAMES = ("X (GP26)", "Y (GP27)", "Drehachse (GP28)")
INPUT_NAMES = ("Kopftaster (GP15)", "Zusatzbutton (GP14)", "Zusatzbutton (GP13)",
               "Encoder rechts (GP9/10)", "Encoder links (GP9/10)")
AXES = struct.Struct("<HHHHHBBB")
TARGETS = {"X": 0, "Y": 1, "Z": 2, "Rx": 3, "Ry": 4, "Rz": 5, "Aus": 255}
BINDINGS = ("Aus", "Joystick-Taste (1–16)", "USB-HID-Tastencode", "Achsenbank wechseln")
INFO, LIVE, GET_AXIS, SET_AXIS, GET_BIND, SET_BIND, SAVE, BANK, CENTER, DEFAULTS = range(1, 11)


class OmniSpaceError(RuntimeError):
    pass


@dataclass(frozen=True)
class Axis:
    low: int
    center: int
    high: int
    deadzone: int
    gain: int
    invert: int
    bank0: int
    bank1: int

    def pack(self, adc_max: int) -> bytes:
        if not (0 <= self.low < self.center < self.high <= adc_max and
                0 <= self.deadzone < min(self.center - self.low, self.high - self.center) and
                25 <= self.gain <= 300 and self.invert in (0, 1) and
                self.bank0 in TARGETS.values() and self.bank1 in TARGETS.values()):
            raise ValueError("Ungültige Achse: Min < Mitte < Max; Totzone kleiner als beide Wege; Verstärkung 25–300 %.")
        return AXES.pack(self.low, self.center, self.high, self.deadzone,
                         self.gain, self.invert, self.bank0, self.bank1)


@dataclass(frozen=True)
class Binding:
    kind: int
    value: int

    def pack(self) -> bytes:
        if not ((self.kind in (0, 3) and self.value == 0) or
                (self.kind == 1 and 0 <= self.value <= 15) or
                (self.kind == 2 and (0x04 <= self.value <= 0x73 or 0xE0 <= self.value <= 0xE7))):
            raise ValueError("Ungültige Belegung: Joystick-Taste 1–16 oder gültigen USB-HID-Tastencode eingeben.")
        return bytes((self.kind, self.value))


@dataclass(frozen=True)
class Live:
    raw: tuple[int, ...]
    filtered: tuple[int, ...]
    scaled: tuple[int, ...]
    buttons: int
    bank: int
    cw: int
    ccw: int
    starting: bool
    ready: bool


class OmniSpaceClient:
    def __init__(self, dev):
        self.dev = dev
        self.seq = 0
        self.adc_max = 0
        self.hid_max = 0

    @classmethod
    @contextmanager
    def connect(cls, hid=None):
        if hid is None:
            from hid_backend import load_hidapi
            hid = load_hidapi()
        paths = {d["path"] for d in hid.enumerate(VID, PID)
                 if (d.get("vendor_id"), d.get("product_id"),
                     d.get("usage_page"), d.get("usage")) == (VID, PID, PAGE, USAGE)
                 and d.get("path")}
        if len(paths) != 1:
            raise OmniSpaceError("OmniSpace nicht verbunden." if not paths
                                 else "Mehr als ein OmniSpace angeschlossen.")
        dev = hid.device()
        try:
            dev.open_path(paths.pop())
            client = cls(dev)
            info = client.request(INFO)
            name = info[:10].split(b"\0", 1)[0]
            if name != b"OmniSpace" or tuple(info[10:14]) != (3, 3, 1, 6):
                raise OmniSpaceError("Unpassende Firmware: OmniSpace Raw HID v1 erwartet.")
            client.adc_max, client.hid_max = struct.unpack_from("<HH", info, 14)
            if (client.adc_max, client.hid_max) != (1023, 2047):
                raise OmniSpaceError("Unpassender OmniSpace-Wertebereich.")
            yield client
        finally:
            dev.close()

    def request(self, command: int, payload: bytes = b"") -> bytes:
        if len(payload) > 26:
            raise ValueError("HID-Payload zu lang.")
        self.seq = (self.seq + 1) % 256
        header = b"OS" + bytes((1, command, self.seq))
        report = b"\0" + (header + b"\0" + payload).ljust(32, b"\0")
        if self.dev.write(report) <= 0:
            raise OmniSpaceError("OmniSpace: HID-Schreibfehler.")
        response = bytes(self.dev.read(32, 500))
        if len(response) != 32 or response[:5] != header:
            raise OmniSpaceError("OmniSpace antwortet nicht mit einem passenden Report.")
        if response[5]:
            raise OmniSpaceError({1: "Ungültiger Parameter.", 2: "OmniSpace startet noch.",
                                  3: "Befehl wird nicht unterstützt."}.get(response[5], "Firmwarefehler."))
        return response[6:]

    def live(self) -> Live:
        r = self.request(LIVE)
        return Live(struct.unpack_from("<3H", r), struct.unpack_from("<3H", r, 6),
                    struct.unpack_from("<3h", r, 12), r[18], r[19],
                    *struct.unpack_from("<HH", r, 20), bool(r[24]), bool(r[25]))

    def axis(self, index: int) -> Axis:
        data = self.request(GET_AXIS, bytes((index,)))
        if data[0] != index:
            raise OmniSpaceError("Antwort gehört zu einer anderen Achse.")
        return Axis(*AXES.unpack_from(data, 1))

    def binding(self, index: int) -> Binding:
        data = self.request(GET_BIND, bytes((index,)))
        if data[0] != index:
            raise OmniSpaceError("Antwort gehört zu einem anderen Eingang.")
        return Binding(data[1], data[2])

    def set_axis(self, index: int, value: Axis):
        self.request(SET_AXIS, bytes((index,)) + value.pack(self.adc_max))
        if self.axis(index) != value:
            raise OmniSpaceError("Die Achseneinstellung wurde nicht bestätigt.")

    def set_binding(self, index: int, value: Binding):
        self.request(SET_BIND, bytes((index,)) + value.pack())
        if self.binding(index) != value:
            raise OmniSpaceError("Die neue Belegung wurde nicht bestätigt.")


def is_omnispace_connected(hid=None) -> bool:
    try:
        with OmniSpaceClient.connect(hid):
            return True
    except (ImportError, OSError, RuntimeError, ValueError):
        return False
