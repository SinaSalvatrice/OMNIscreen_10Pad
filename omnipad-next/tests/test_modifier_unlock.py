"""MEDIA/GAME modifier keys are editable, elsewhere still firmware-locked."""
import sys
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from model import GESTURES, new_project
from pad_profile import (KEY, KEY_OFFSET, LAYER_SIZE, fixed_key_code, locked_key,
                         key_display_state, factory_profile, profile_with_assignments)


class ModifierUnlockTests(unittest.TestCase):
    def test_all_button_bases_and_gestures_are_unlocked(self):
        for layer in range(10):
            for key in (*(f"K{i}" for i in range(1, 11)), "K0", "Encoder kurz"):
                self.assertEqual(fixed_key_code(layer, key), 0)
                for gesture in GESTURES:
                    self.assertFalse(locked_key(layer, key, gesture))

    def test_firmware_profile_writes_custom_keys_in_both_layers(self):
        project = new_project()
        # Even with old K5 game navigation stored, new actions can replace it.
        for layer in (7, 9):
            config = project["layers"][layer]
            config.setdefault("key_modes", {})["K5"] = "Direkt"
            for key, action in (("K5", "F1"), ("K9", "F2"), ("K10", "F3")):
                config["actions"][key]["1×"] = action
                if key != "K5":
                    config.setdefault("key_modes", {})[key] = "Direkt"
        original = factory_profile()
        result = profile_with_assignments(project, original,
                                          fixed_gestures=True, encoder_push=True)
        for layer in (7, 9):
            start = 8 + layer * LAYER_SIZE + KEY_OFFSET
            for index, code in ((4, 0x3A), (8, 0x3B), (9, 0x3C)):
                with self.subTest(layer=layer, key=index):
                    row = KEY.unpack_from(result, start + index * KEY.size)
                    self.assertEqual(row[0], 0)  # direct
                    self.assertEqual(row[2], code)
        # Another layer's K5 remains fixed.
        row = KEY.unpack_from(result, 8 + 1 * LAYER_SIZE + KEY_OFFSET + 4 * KEY.size)
        self.assertEqual(row[0], 1)
        self.assertEqual(row[2], 0xE1)

    def test_legacy_shift_tapdance_has_editable_preview(self):
        project = new_project()
        for layer in (7, 9):
            mode, rows = key_display_state(project, layer, "K5")
            self.assertEqual(mode, "Tap Dance")
            self.assertTrue(rows)
            config = project["layers"][layer]
            config["key_modes"]["K5"] = "Direkt"
            config["actions"]["K5"]["1×"] = "F4"
            mode, rows = key_display_state(project, layer, "K5")
            self.assertEqual(mode, "Direkt")
            self.assertEqual(rows[0][1], "F4")

    def test_gui_has_action_picker_for_each_unlocked_key(self):
        from app import App
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        root.geometry("1240x820+4500+4500")
        editor = None
        try:
            with tempfile.TemporaryDirectory() as work:
                with patch("app.PROJECT_FILE", Path(work) / "scratch.json"):
                    editor = App(root)
            for layer in (7, 9):
                editor.layer_choice.current(layer)
                editor.select_layer()
                editor.show("Belegung")
                for key in ("K5", "K9", "K10"):
                    editor.select_key(key)
                    self.assertTrue(hasattr(editor, "key_action"))
                    self.assertFalse(locked_key(layer, key))
        finally:
            if editor:
                editor.dirty = False
                editor.close()
            else:
                root.destroy()


if __name__ == "__main__":
    unittest.main()
