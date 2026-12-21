import unittest
from ninekey import (
    ENCODER_DEFAULT_CODE,
    ID_ENCODER_CCW,
    ID_ENCODER_CW,
    ID_ENCODER_PRESS,
    MACRO_BASE,
    ZoneLight,
    compile_qmk_macro,
    hex_to_qmk_hs,
    is_ninekey_connected,
    pack_macro_buffer,
    preview_rgb_slot,
    qmk_hs_to_hex,
    read_device_state,
    read_macro_slots,
    split_macro_buffer,
    transact,
    ViaError,
    write_encoder,
    write_keys,
    write_ninekey_layer,
    write_oled_page,
    write_rgb_slot,
)
from ninekey_view import ACTIONS, format_qmk_code, short_qmk_label

class Device:
    def __init__(self, backend): self.backend = backend
    def open_path(self, path): self.backend.opened.append(path)
    def close(self): pass
    def write(self, packet):
        self.backend.packets.append(packet)
        assert len(packet) == 33 and packet[0] == 0
        self.response = bytearray(packet[1:])
        c = packet[1]
        if c == 1: self.response[1:3] = bytes([0,self.backend.protocol])
        if c == 17: self.response[1] = self.backend.layers
        if c == 4:
            if self.backend.break_read: self.response[2] ^= 1
            self.response[4:6] = self.backend.keys.get(tuple(packet[2:5]), 0xABCD).to_bytes(2,'big')
        if c == 5 and not self.backend.ignore_write:
            self.backend.keys[tuple(packet[2:5])] = int.from_bytes(packet[5:7],'big')
        return 33
    def read(self, n, timeout): return self.response

class Hid:
    def __init__(self):
        self.protocol,self.layers,self.paths = 13,17,[b'once']
        self.keys,self.packets,self.opened = {},[],[]
        self.ignore_write = self.break_read = False
        self.firmware_version = 0x0000000C
        self.custom = {}
        self.saved = 0
        self.macro_count = 16
        self.macro_buffer = bytearray(512)
    def enumerate(self, vid=None, pid=None):
        if vid is not None or pid is not None:
            assert (vid,pid)==(0xFEED,0x9B01)
        return [{'path':p,'vendor_id':0xFEED,'product_id':0x9B01,'usage_page':0xFF60,'usage':0x61}
                for p in self.paths] + [{'path':b'keyboard','vendor_id':0xFEED,'product_id':0x9B01,'usage_page':1,'usage':6}]
    def device(self):
        parent = self
        class FullDevice(Device):
            def write(self, packet):
                super().write(packet)
                c = packet[1]
                if c == 2 and packet[2] == 4:
                    self.response[2:6] = parent.firmware_version.to_bytes(4, 'big')
                elif c == 7 and packet[2] == 1:
                    vid_id, slot = packet[3], packet[4]
                    if vid_id == 1:
                        parent.custom[(vid_id, 0)] = bytes(packet[4:7])
                    else:
                        parent.custom[(vid_id, slot)] = bytes(packet[5:8])
                elif c == 8 and packet[2] == 1:
                    vid_id, slot = packet[3], packet[4]
                    if vid_id == 1:
                        val = parent.custom.get((vid_id, 0), b'\x00\x00\x00')
                        self.response[3:3+len(val)] = val
                    else:
                        val = parent.custom.get((vid_id, slot), b'\x00\x00\x00')
                        if parent.firmware_version < 0x0000000C and vid_id in (15, 16, 17):
                            val = b'\x00\x00\x00'
                        self.response[3] = slot
                        self.response[4:4+len(val)] = val
                elif c == 9 and packet[2] == 1:
                    parent.saved += 1
                elif c == 0x0C:
                    self.response[1] = parent.macro_count
                elif c == 0x0D:
                    self.response[1:3] = len(parent.macro_buffer).to_bytes(2, 'big')
                elif c == 0x0E:
                    off = int.from_bytes(packet[2:4], 'big')
                    size = packet[4]
                    chunk = bytes(parent.macro_buffer[off:off + size])
                    self.response[4:4 + len(chunk)] = chunk
                elif c == 0x0F:
                    off = int.from_bytes(packet[2:4], 'big')
                    size = packet[4]
                    parent.macro_buffer[off:off + size] = packet[5:5 + size]
                return 33
        return FullDevice(self)

class Tests(unittest.TestCase):
    def test_exact_address_and_big_endian_nondestructive_write(self):
        h=Hid()
        h.keys[(16,0,0)]=1
        self.assertEqual(transact(16,hid=h).codes,(1,)+(0xABCD,)*8)
        self.assertFalse(any(p[1]==5 for p in h.packets))
        s=transact(16,hid=h,change=(b'once',8,0xABCD,0x0106))
        self.assertEqual(s.codes[8],0x0106)
        self.assertEqual([p[:7] for p in h.packets if p[1]==5],[bytes([0,5,16,2,2,1,6])])
        self.assertEqual(h.opened,[b'once',b'once'])
        self.assertEqual(ACTIONS['Kopieren'], 0x0106)
    def test_refuses_missing_multiple_swapped_wrong_firmware(self):
        for paths in ([],[b'a',b'b'],[b'swapped']):
            h=Hid(); h.paths=paths
            with self.assertRaises(ViaError): transact(0,hid=h,change=(b'once',0,0xABCD,1))
            self.assertFalse(h.packets)
        h=Hid(); h.layers=16
        with self.assertRaises(ViaError): transact(0,hid=h,change=(b'once',0,0xABCD,1))
        self.assertEqual([p[1] for p in h.packets],[1,17])
    def test_refuses_stale_key_and_bad_echo(self):
        for bad in [False,True]:
            h=Hid(); h.break_read=bad
            with self.assertRaises(ViaError): transact(0,hid=h,change=(b'once',0,0,1))
            self.assertFalse(any(p[1]==5 for p in h.packets))
    def test_verifies_persistence(self):
        h=Hid(); h.protocol=12; h.ignore_write=True
        with self.assertRaisesRegex(ViaError,'nicht bestätigt'): transact(0,hid=h,change=(b'once',0,0xABCD,1))
    def test_noop_does_not_write(self):
        h=Hid()
        transact(0,hid=h,change=(b'once',0,0xABCD,0xABCD))
        self.assertFalse(any(p[1]==5 for p in h.packets))

class ShellTests(unittest.TestCase):
    def test_hot_switch_keeps_existing_project_and_serializes_omni_disconnect(self):
        from app import App, NINE, OMNI
        from types import SimpleNamespace
        events=[]
        desktop=SimpleNamespace(
            device_kind=OMNI, firmware_future=None, usb_busy=False,
            nine=SimpleNamespace(future=None,load=lambda:events.append('nine-load'),snapshot=object()),
            stop_direct_capture=lambda:events.append('stop-capture'),
            usb_future=object(), usb_refresh=False, project=object(),
            usb_worker=SimpleNamespace(submit=lambda fn:events.append(('submit',fn))),
            usb=SimpleNamespace(close=lambda:None), build_page=lambda:events.append('rebuild'),
        )
        original_project=desktop.project
        App.switch_device(desktop, NINE)
        self.assertEqual(desktop.device_kind, NINE)
        self.assertEqual(desktop.view, 'Ger\u00e4t')
        self.assertEqual(events, ['stop-capture', ('submit',desktop.usb.close),'nine-load','rebuild'])
        self.assertIsNone(desktop.usb_future)
        App.switch_device(desktop,OMNI)
        self.assertEqual(desktop.device_kind,OMNI)
        self.assertTrue(desktop.usb_refresh)
        self.assertIs(desktop.project,original_project)

    def test_custom_rgb_oled_encoder_roundtrip_and_version_guard(self):
        h = Hid()
        h.custom[(1, 0)] = bytes([2, 0, 0])
        h.custom[(15, 1)] = bytes([0x00, 0xA9, 0])
        h.custom[(16, 1)] = bytes([0x00, 0xAA, 0])
        h.custom[(17, 1)] = bytes([0x00, 0x01, 0])
        h.custom[(3, 1)] = bytes([176, 240, 0])
        h.custom[(4, 1)] = bytes([112, 0, 0])
        h.custom[(5, 1)] = bytes([5, 0, 0])
        h.custom[(6, 1)] = bytes([104, 0, 0])

        snap, custom = read_device_state(1, hid=h)
        self.assertEqual(snap.path, b'once')
        self.assertTrue(custom.encoder_supported)
        self.assertEqual(custom.oled_view, 2)
        self.assertEqual(custom.rgb_slot, 1)
        self.assertEqual(custom.encoder_codes, (0x00A9, 0x00AA, ENCODER_DEFAULT_CODE))
        self.assertEqual(custom.zones['key'], ZoneLight(176, 240, 112, 5, 104))

        # Live RGB preview writes to RAM without triggering EEPROM save
        saved_before = h.saved
        preview_rgb_slot(1, {'key': ZoneLight(42, 200, 90, 2, 120)}, expected_path=b'once', hid=h)
        self.assertEqual(h.saved, saved_before)
        self.assertEqual(h.custom[(3, 1)], bytes([42, 200, 0]))

        # Write encoder & verify persistence
        actual = write_encoder(1, ID_ENCODER_CW, 0x00AA, 0x0106, expected_path=b'once', hid=h)
        self.assertEqual(actual, 0x0106)
        self.assertGreaterEqual(h.saved, 1)

        # Older firmware (< 12) rejects encoder USB write cleanly
        h.firmware_version = 0x0000000B
        with self.assertRaisesRegex(ViaError, 'UF2'):
            write_encoder(1, ID_ENCODER_PRESS, 1, 0x0028, hid=h)

        # Write RGB zone & OLED view
        h.firmware_version = 0x0000000C
        written = write_rgb_slot(
            1,
            {
                'key': ZoneLight(64, 200, 150, 2, 120),
                'gap': ZoneLight(90, 180, 60, 4, 90),
                'frame': ZoneLight(200, 255, 180, 8, 140),
            },
            hid=h,
        )
        self.assertEqual(written['frame'], ZoneLight(200, 255, 180, 8, 140))
        self.assertEqual(write_oled_page(3, hid=h), 3)

        # Batch key write
        snap2 = write_keys(0, [(0, 0xABCD, 0x7E00), (1, 0xABCD, 0x5701)], hid=h)
        self.assertEqual(snap2.codes[:2], (0x7E00, 0x5701))
        self.assertTrue(is_ninekey_connected(hid=h))

    def test_custom_keycode_labels_and_hsv_conversion(self):
        self.assertIn('SEL_BASE', format_qmk_code(0x7E00))
        self.assertIn('TXT_ACT', format_qmk_code(0x7E40))
        self.assertIn('TD_SEL_WIN_MARK', format_qmk_code(0x5701))
        self.assertEqual(short_qmk_label(0x0001, encoder=True), 'Standard')
        self.assertEqual(format_qmk_code(0x0106), 'Kopieren')
        hue, sat = hex_to_qmk_hs('#FF0000')
        self.assertEqual(sat, 255)
        self.assertEqual(qmk_hs_to_hex(hue, sat), '#FF0000')

    def test_qmk_macro_compilation_buffer_and_layer_assign(self):
        # German text snippet including Umlaut & AltGr (@) + non-zero bytes only
        text_entry = {'id': 't1', 'name': 'Mail', 'kind': 'text', 'text': 'Hi@ä'}
        compiled = compile_qmk_macro(text_entry)
        self.assertNotIn(0, compiled)
        # Shift(0xE1) down for 'H' and RAlt(0xE6) for '@'
        self.assertIn(bytes((1, 2, 0xE1)), compiled)
        self.assertIn(bytes((1, 2, 0xE6)), compiled)

        # Recorded macro with held key + delay
        macro_entry = {
            'id': 'm1',
            'name': 'CopyWait',
            'kind': 'macro',
            'steps': [[2, 224], [1, 6], [4, 25], [3, 224]],
        }
        macro_bytes = compile_qmk_macro(macro_entry)
        self.assertIn(b'\x01\x0425|', macro_bytes)

        # OmniPad-only op (>= 5) is rejected cleanly
        omni_only = {
            'id': 'w1',
            'name': 'DisplayOnly',
            'kind': 'macro',
            'steps': [[5, 0x7E42]],
        }
        with self.assertRaisesRegex(ValueError, 'OmniPad'):
            compile_qmk_macro(omni_only)

        # VIA macro buffer pack/split roundtrip & USB assignment to key + encoder
        packed = pack_macro_buffer([compiled, macro_bytes] + [b''] * 14, 16, 512)
        self.assertEqual(len(packed), 512)
        self.assertEqual(packed[-1], 0)
        unpacked = split_macro_buffer(packed, 16)
        self.assertEqual(unpacked[0], compiled)
        self.assertEqual(unpacked[1], macro_bytes)

        h = Hid()
        codes = [MACRO_BASE + 0] + [0] * 8
        enc = [MACRO_BASE + 1, ENCODER_DEFAULT_CODE, 0x0028]
        snap, actual_enc = write_ninekey_layer(
            0, codes, enc, {0: compiled, 1: macro_bytes}, expected_path=b'once', hid=h
        )
        self.assertEqual(snap.codes[0], MACRO_BASE)
        self.assertEqual(actual_enc, (MACRO_BASE + 1, ENCODER_DEFAULT_CODE, 0x0028))
        buf_size, slots = read_macro_slots(hid=h)
        self.assertEqual(buf_size, 512)
        self.assertEqual(slots[0], compiled)
        self.assertEqual(slots[1], macro_bytes)

    def test_ninekey_unified_omnipad_ui_and_library(self):
        import tempfile
        import tkinter as tk
        from pathlib import Path
        from unittest.mock import patch
        from app import App, NINE, OMNI
        from model import validate

        try:
            root = tk.Tk()
        except tk.TclError as err:
            self.skipTest(str(err))
        root.geometry("1240x820+4300+4300")
        editor = None
        try:
            with tempfile.TemporaryDirectory() as tmp:
                with patch("app.PROJECT_FILE", Path(tmp) / "fresh.json"):
                    editor = App(root)
            editor.usb_worker.shutdown(wait=False)

            class FakeWorker:
                def submit(self, fn, *args, **kwargs):
                    class DoneFuture:
                        def done(self):
                            return True
                        def result(self):
                            return fn(*args, **kwargs)
                    return DoneFuture()
                def shutdown(self, wait=False):
                    pass

            editor.usb_worker = FakeWorker()
            h = Hid()
            h.custom[(1, 0)] = bytes([1, 0, 0])
            h.custom[(15, 0)] = bytes([0x00, 0x01, 0])
            h.custom[(16, 0)] = bytes([0x00, 0xA9, 0])
            h.custom[(17, 0)] = bytes([0x00, 0x28, 0])

            with patch("ninekey.interface", side_effect=lambda hid=None: b'once'), \
                 patch("ninekey._open_client", side_effect=lambda hid=None, expected_path=None: (b'once', h.device())):
                editor.switch_device(NINE)
                editor.nine.poll()
                root.update()
                self.assertEqual(editor.device_kind, NINE)
                self.assertEqual(str(editor.nav_buttons["LEDs"].cget("state")), "normal")
                self.assertEqual(str(editor.nav_buttons["Display"].cget("state")), "normal")
                self.assertEqual(str(editor.nav_buttons["Snippets & Makros"].cget("state")), "normal")
                self.assertEqual(str(editor.nav_buttons["SD-Karte"].cget("state")), "disabled")
                self.assertEqual(len(editor.layer_choice["values"]), 17)

                # Unified Snippets & Makros page stores in shared project library
                editor.show("Snippets & Makros")
                root.update()
                snip_id = "a" * 32
                snippet = {'id': snip_id, 'name': 'Signatur', 'kind': 'text', 'text': 'Hallo!', 'storage': 'sd'}
                self.assertTrue(editor.store_library_entry(snippet))
                self.assertTrue(editor.library_list.exists(snip_id))

                # Unified Belegung page exposes 3x3 + 3 encoder buttons & library entries
                editor.show("Belegung")
                root.update()
                self.assertEqual(len(editor.key_buttons), 12)
                self.assertIn("1. Signatur", editor.action_options)
                editor.select_key("K1")
                editor.apply_assignment_action(f"library:{snip_id}")
                editor.select_key("Encoder links")
                editor.apply_assignment_action(f"library:{snip_id}")
                self.assertEqual(editor.nine.slot_for_entry(snip_id), 0)
                self.assertIn("Signatur", editor.key_buttons["K1"].cget("text"))

                # Save keymap & VIA macro payload to device
                editor.nine.save_keys_to_pad()
                editor.nine.poll()
                root.update()
                _size, slots = read_macro_slots(hid=h)
                self.assertEqual(slots[0], compile_qmk_macro(snippet))
                self.assertEqual(h.keys[(0, 0, 0)], MACRO_BASE)
                self.assertEqual(h.custom[(15, 0)][:2], MACRO_BASE.to_bytes(2, 'big'))

                # Project still passes OmniPad validation cleanly with ninekey state
                validate(editor.project)

                # Unified LEDs page renders 65 LEDs & 3 zones with identical OmniPad controls
                editor.show("LEDs")
                root.update()
                self.assertEqual(len(editor.render_items), 65)
                self.assertEqual(len(editor.zone_option["values"]), 3)
                editor.light_vars["color_a"].set("#FF0000")
                editor.light_vars["brightness"].set(80)
                editor.nine.save_leds_to_pad(all_slots=False)
                editor.nine.poll()
                self.assertGreater(h.saved, 0)

                # Unified Display page shows 9-Key OLED start page and saves over VIA
                editor.show("Display")
                root.update()
                self.assertEqual(editor.nine.oled_view(), 1)
                editor.nine.save_oled_to_pad(2)
                editor.nine.poll()
                self.assertEqual(h.custom[(1, 0)][0], 2)

                # Manual switch disables auto-switching and returns cleanly to OmniPad
                editor.switch_device(OMNI, manual=True)
                self.assertFalse(editor.auto_device)
        finally:
            if editor:
                editor.dirty = False
                editor.close()
            else:
                root.destroy()
