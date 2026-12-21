import struct
import unittest

from omnispace import (AXES, VID, PID, PAGE, USAGE, Axis, Binding, OmniSpaceClient,
                       OmniSpaceError, INFO, GET_AXIS, SET_AXIS, GET_BIND,
                       SET_BIND, LIVE, SAVE, is_omnispace_connected)


class MockHID:
    def __init__(self):
        self.opened = []
        self.closed = 0
        self.commands = []
        self.axes = [Axis(10, 512, 1000, 20, 100, 0, i, i+3) for i in range(3)]
        self.bindings = [Binding(1, i) for i in range(5)]
        self.name = b"OmniSpace"
        self.bad_echo = False
        self.devices = [
            dict(path=b"legacy", vendor_id=0x4F4D, product_id=0x5A01, usage_page=PAGE, usage=USAGE),
            dict(path=b"wrong-usage", vendor_id=VID, product_id=PID, usage_page=1, usage=4),
            dict(path=b"new-raw", vendor_id=VID, product_id=PID, usage_page=PAGE, usage=USAGE),
        ]

    def enumerate(self, vid, pid):
        assert (vid, pid) == (VID, PID)
        return self.devices

    def device(self):
        return MockReport(self)


class MockReport:
    def __init__(self, hid):
        self.hid = hid

    def open_path(self, path):
        self.hid.opened.append(path)

    def close(self):
        self.hid.closed += 1

    def write(self, data):
        assert len(data) == 33 and data[:4] == b"\0OS\1" and data[6] == 0
        cmd, seq, index = data[4], data[5], data[7]
        self.hid.commands.append(cmd)
        r = bytearray(b"OS\1" + bytes((cmd, (seq + int(self.hid.bad_echo)) % 256, 0))
                      + bytes(26))
        if cmd == INFO:
            r[6:16] = self.hid.name.ljust(10, b"\0")
            struct.pack_into("<BBBBHH", r, 16, 3, 3, 1, 6, 1023, 2047)
        elif cmd == LIVE:
            struct.pack_into("<3H3H3hBBHHBB", r, 6, 1, 2, 3, 4, 5, 6,
                             -2000, 10, 2047, 5, 1, 65535, 18, 0, 1)
        elif cmd == GET_AXIS:
            r[6] = index
            r[7:20] = self.hid.axes[index].pack(1023)
        elif cmd == SET_AXIS:
            self.hid.axes[index] = Axis(*AXES.unpack_from(data, 8))
        elif cmd == GET_BIND:
            r[6:9] = bytes((index,)) + self.hid.bindings[index].pack()
        elif cmd == SET_BIND:
            self.hid.bindings[index] = Binding(data[8], data[9])
        self.response = bytes(r)
        return len(data)

    def read(self, length, timeout):
        assert length == 32 and timeout > 0
        return self.response


class OmniSpaceTest(unittest.TestCase):
    def test_selects_only_new_hid_and_validates_actual_protocol(self):
        hid = MockHID()
        self.assertTrue(is_omnispace_connected(hid))
        self.assertEqual(hid.opened, [b"new-raw"])
        hid.name = b"Wrong"
        self.assertFalse(is_omnispace_connected(hid))
        self.assertEqual(hid.closed, 2)
        hid.name, hid.bad_echo = b"OmniSpace", True
        self.assertFalse(is_omnispace_connected(hid))
        hid.bad_echo = False
        hid.devices = hid.devices[:2]
        self.assertFalse(is_omnispace_connected(hid))
        self.assertEqual(hid.closed, 3)

    def test_telemetry_axes_bindings_and_explicit_save(self):
        hid = MockHID()
        axis = Axis(50, 500, 930, 30, 137, 1, 5, 255)
        with OmniSpaceClient.connect(hid) as c:
            live = c.live()
            self.assertEqual((live.raw, live.filtered, live.scaled), ((1, 2, 3), (4, 5, 6), (-2000, 10, 2047)))
            self.assertEqual((live.buttons, live.bank, live.cw, live.ccw), (5, 1, 65535, 18))
            c.set_axis(2, axis)
            c.set_binding(4, Binding(2, 0x4B))
            self.assertEqual(c.axis(2), axis)
            self.assertEqual(c.binding(4), Binding(2, 0x4B))
            self.assertNotIn(SAVE, hid.commands)
            c.request(SAVE)
        self.assertEqual(hid.commands[-1], SAVE)

    def test_invalid_values_do_not_reach_firmware(self):
        hid = MockHID()
        with OmniSpaceClient.connect(hid) as c:
            with self.assertRaises(ValueError):
                c.set_axis(0, Axis(10, 512, 1000, 503, 100, 0, 0, 3))
            with self.assertRaises(ValueError):
                c.set_binding(0, Binding(1, 16))
        self.assertEqual(hid.commands, [INFO])


if __name__ == "__main__":
    unittest.main()
