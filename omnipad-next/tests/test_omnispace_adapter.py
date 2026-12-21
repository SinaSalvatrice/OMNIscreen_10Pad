import struct
import unittest

from spacemouse import SpaceMouseClient, SpaceMouseError, is_spacemouse_connected


class MockOmniSpace:
    def __init__(self):
        self.usage = 0x61
        self.name = b"OmniSpace\0"
        self.mask = 0
        self.cw = 65535
        self.ccw = 40
        self.commands = []
        self.path = f"mock-omnispace-{id(self)}".encode()

    def enumerate(self, vid, pid):
        if (vid, pid) != (0xCAFE, 0x3A02):
            return []
        return [dict(path=self.path, vendor_id=vid, product_id=pid,
                     usage_page=0xFF60, usage=self.usage)]

    def device(self):
        return self

    def open_path(self, path):
        assert path == self.path

    def close(self):
        pass

    def write(self, packet):
        assert len(packet) == 33 and packet[:4] == b"\0OS\1"
        cmd, index = packet[4], packet[7]
        self.commands.append(cmd)
        payload = bytearray(26)
        if cmd == 1:
            payload[:10] = self.name
            struct.pack_into("<4BHH", payload, 10, 3, 3, 1, 6, 1023, 2047)
        elif cmd == 2:
            struct.pack_into("<3H3H3hBBHHBB", payload, 0, 512, 700, 300, 512, 700, 300,
                             0, 1023, -1023, self.mask, 1, self.cw, self.ccw, 0, 1)
        elif cmd == 3:
            struct.pack_into("<BHHHHHBBB", payload, 0, index, 30, 512, 990, 32, 110, 0, index, index + 3)
        elif cmd == 5:
            payload[:3] = bytes((index, 2, index + 4))
        else:
            raise AssertionError(f"Unexpected write command: {cmd}")
        self.reply = packet[1:6] + b"\0" + payload
        return 33

    def read(self, n, timeout):
        return b"\0" + self.reply


class OmniSpaceAdapterTests(unittest.TestCase):
    def test_existing_view_snapshot_and_all_physical_inputs(self):
        hid = MockOmniSpace()
        self.assertTrue(is_spacemouse_connected(hid))
        with_device = SpaceMouseClient.connect(hid)
        snapshot = with_device.read_snapshot()
        self.assertEqual((snapshot.identity.axes, snapshot.identity.buttons, snapshot.identity.encoders), (3, 3, 1))
        self.assertEqual(snapshot.keys[0], [5, 6, 0, 0, 4])
        self.assertEqual(snapshot.encoders[0], [8, 7])
        self.assertEqual(snapshot.axes[0].center_raw, 512)
        self.assertEqual(with_device.get_live().encoder_delta, 0)
        with_device.close()
        for raw_mask, ui_mask in ((1, 16), (2, 1), (4, 2), (7, 19), (0, 0)):
            hid.mask = raw_mask
            c = SpaceMouseClient.connect(hid)
            telemetry = c.get_live()
            self.assertEqual(telemetry.button_mask, ui_mask)
            self.assertEqual(telemetry.pct, (0, 50, -50))
            c.close()
        hid.cw = 0
        self.assertEqual(SpaceMouseClient.connect(hid).get_live().encoder_delta, 1)
        hid.ccw += 3
        self.assertEqual(SpaceMouseClient.connect(hid).get_live().encoder_delta, -3)
        self.assertLessEqual(set(hid.commands), {1, 2, 3, 5})

    def test_wrong_interface_or_firmware_rejected_and_no_configuration_writes(self):
        hid = MockOmniSpace()
        hid.usage = 0
        self.assertFalse(is_spacemouse_connected(hid))
        self.assertFalse(hid.commands)
        hid.usage = 0x61
        hid.name = b"WrongHID!\0"
        self.assertFalse(is_spacemouse_connected(hid))
        hid.name = b"OmniSpace\0"
        c = SpaceMouseClient.connect(hid)
        count = len(hid.commands)
        with self.assertRaises(SpaceMouseError):
            c.write_key(0, 0, 4)
        with self.assertRaises(SpaceMouseError):
            c.write_encoder(0, True, 4)
        with self.assertRaises(SpaceMouseError):
            c.save_eeprom()
        self.assertEqual(len(hid.commands), count)
        c.close()
