import struct
import tempfile
import unittest
from pathlib import Path

from spacemouse import (
    APP_PROFILE_PRESETS,
    AxisConfig,
    CMD_CALIBRATE_CENTER,
    CMD_GET_AXIS,
    CMD_GET_LIVE,
    CMD_GET_STATE,
    CMD_IDENTIFY,
    CMD_RESET_DEFAULTS,
    CMD_RGB_PREVIEW,
    CMD_SAVE_EEPROM,
    CMD_SET_AXIS,
    CMD_SET_STATE,
    DeviceState,
    PID,
    SpaceMouseClient,
    SpaceMouseError,
    VID,
    default_snapshot,
    export_config_json,
    import_config_json,
    is_spacemouse_connected,
)
from spacemouse_view import SPACEMOUSE, sm_format_code, sm_short_label


class MockSmDevice:
    def __init__(self, hid):
        self.hid = hid
        self.resp = bytes(32)

    def open_path(self, path):
        self.hid.opened.append(path)

    def close(self):
        pass

    def write(self, packet):
        assert len(packet) == 33 and packet[0] == 0
        p = packet[1:]
        cmd, rid = p[0], p[1]
        out = bytearray(32)
        out[0] = cmd
        out[1] = rid
        out[2] = 0

        if cmd == CMD_IDENTIFY:
            out[3:13] = b"SPACEMOUSE"
            out[13:21] = bytes([1, 3, 5, 1, 3, 8, 8, 1])
        elif cmd == CMD_GET_LIVE:
            struct.pack_into("<HHH", out, 3, 512, 700, 300)
            struct.pack_into("<bbb", out, 9, 0, 36, -42)
            out[12] = 0b00101
            struct.pack_into("<b", out, 13, 2)
            out[14] = self.hid.state[0]
            out[15] = self.hid.state[0]
            struct.pack_into("<hhh", out, 16, 0, 184, -214)
            out[22] = self.hid.state[1]
            out[23] = self.hid.state[2]
        elif cmd == CMD_GET_AXIS:
            ax = p[2]
            out[3] = ax
            out[4:20] = self.hid.axes[ax]
        elif cmd == CMD_SET_AXIS:
            ax = p[2]
            self.hid.axes[ax] = bytes(p[3:19])
            out[3] = ax
        elif cmd == CMD_CALIBRATE_CENTER:
            struct.pack_into("<HHH", out, 4, 510, 515, 508)
        elif cmd == CMD_GET_STATE:
            out[3:15] = self.hid.state
        elif cmd == CMD_SET_STATE:
            self.hid.state = bytearray(p[2:14])
        elif cmd == CMD_RGB_PREVIEW:
            self.hid.preview_on = bool(p[2])
            out[3] = p[2]
        elif cmd == CMD_SAVE_EEPROM:
            self.hid.saved += 1
            out[3] = 1
        elif cmd == CMD_RESET_DEFAULTS:
            self.hid.reset_calls += 1
            out[3] = 1
        elif cmd == 0x04:
            layer, col = p[1], p[3]
            out[4:6] = self.hid.keys.get((layer, col), 0x0004).to_bytes(2, "big")
        elif cmd == 0x05:
            layer, col = p[1], p[3]
            self.hid.keys[(layer, col)] = int.from_bytes(p[4:6], "big")
        elif cmd == 0x14:
            layer, cw = p[1], p[3]
            out[4:6] = self.hid.encoders.get((layer, cw), 0x00D9).to_bytes(2, "big")
        elif cmd == 0x15:
            layer, cw = p[1], p[3]
            self.hid.encoders[(layer, cw)] = int.from_bytes(p[4:6], "big")
        self.resp = bytes(out)
        return 33

    def read(self, n, timeout):
        return self.resp


class MockHid:
    def __init__(self, paths=None):
        self.paths = [b"spacemouse0"] if paths is None else paths
        self.opened = []
        self.axes = [struct.pack("<HHHBBBBBBHH", 40, 512, 983, 8, 100, 25, 0, 0, 45, 4, 7) for _ in range(3)]
        self.state = bytearray([0, 0, 0, 140, 0, 128, 255, 96, 1, 128, 1, 32])
        self.keys = {}
        self.encoders = {}
        self.saved = 0
        self.reset_calls = 0
        self.preview_on = False

    def enumerate(self, vid=None, pid=None):
        return [
            {"path": p, "vendor_id": VID, "product_id": PID, "usage_page": 0xFF60, "usage": 0x61}
            for p in self.paths
        ]

    def device(self):
        return MockSmDevice(self)


class SpaceMouseTests(unittest.TestCase):
    def test_detection_and_protocol_roundtrip(self):
        hid = MockHid()
        self.assertTrue(is_spacemouse_connected(hid))
        self.assertFalse(is_spacemouse_connected(MockHid([])))
        self.assertFalse(is_spacemouse_connected(MockHid([b"a", b"b"])))

        client = SpaceMouseClient.connect(hid)
        try:
            ident = client.identify()
            self.assertEqual(ident.name, "SPACEMOUSE")
            self.assertEqual((ident.axes, ident.buttons, ident.leds), (3, 5, 3))

            live = client.get_live()
            self.assertEqual(live.raw, (512, 700, 300))
            self.assertEqual(live.pct, (0, 36, -42))
            self.assertEqual(live.button_mask, 0b00101)
            self.assertEqual(live.encoder_delta, 2)

            ax = AxisConfig(min_raw=10, center_raw=505, max_raw=1010, deadzone_pct=12, sensitivity_pct=140, accel_pct=50, invert=True, mode=5, digital_threshold_pct=55, keycode_neg=0x001A, keycode_pos=0x0016)
            client.set_axis(1, ax)
            got = client.get_axis(1)
            self.assertEqual(got.deadzone_pct, 12)
            self.assertEqual(got.sensitivity_pct, 140)
            self.assertTrue(got.invert)
            self.assertEqual(got.keycode_neg, 0x001A)

            self.assertEqual(client.calibrate_center(), (510, 515, 508))

            st = DeviceState(active_profile=2, nav_mode=1, oled_page=1, oled_contrast=200, oled_invert=True, rgb_hue=40, rgb_sat=255, rgb_val=120, rgb_effect=2, rgb_speed=150, rgb_reactive=True, rgb_reactive_hue=10)
            client.set_state(st)
            self.assertEqual(client.get_state().active_profile, 2)
            self.assertTrue(client.get_state().oled_invert)

            client.send_rgb_preview(True, [(255, 0, 0), (0, 255, 0), (0, 0, 255)])
            self.assertTrue(hid.preview_on)
            client.save_eeprom()
            self.assertEqual(hid.saved, 1)

            client.write_key(2, 3, 0x002B)
            self.assertEqual(client.read_key(2, 3), 0x002B)
            client.write_encoder(2, True, 0x00D9)
            self.assertEqual(client.read_encoder(2, True), 0x00D9)
        finally:
            client.close()

    def test_import_export_and_presets(self):
        snap = default_snapshot()
        snap.state.active_profile = 3
        snap.axes[0].deadzone_pct = 15
        snap.keys[3][0] = 0x011D
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "spacemouse.json"
            export_config_json(snap, p)
            loaded = import_config_json(p)
            self.assertEqual(loaded.state.active_profile, 3)
            self.assertEqual(loaded.axes[0].deadzone_pct, 15)
            self.assertEqual(loaded.keys[3][0], 0x011D)

            bad = Path(tmp) / "bad.json"
            bad.write_text('{"device":"Other"}', encoding="utf-8")
            with self.assertRaises(SpaceMouseError):
                import_config_json(bad)

        self.assertIn("Blockbench", APP_PROFILE_PRESETS)
        self.assertIn("Blender", APP_PROFILE_PRESETS)
        self.assertIn("CircuitCurios Studio", APP_PROFILE_PRESETS)
        self.assertEqual(SPACEMOUSE, "SpaceMouse")
        self.assertEqual(sm_short_label(0x7E00), "PROF+")
        self.assertIn("SM_PROF_NEXT", sm_format_code(0x7E00))


if __name__ == "__main__":
    unittest.main()
