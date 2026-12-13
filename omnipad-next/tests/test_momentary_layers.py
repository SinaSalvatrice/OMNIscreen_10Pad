"""Momentary editing, persistence, profile safety and upload negotiation."""
import copy
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from key_actions import MOMENTARY_LAYER, momentary_allowed
from model import load_project, new_project, save_project
from pad_profile import (KEY, KEY_OFFSET, LAYER_SIZE,
                         factory_profile, key_display_state, locked_key,
                         profile_with_assignments)


def assign(project, layer, key, target, mode="Direkt", gesture="1×"):
    config = project["layers"][layer]
    config.setdefault("key_modes", {})[key] = mode
    config["actions"][key][gesture] = "Momentary Layer: " + project["layers"][target]["id"]


def compile_profile(project, existing=None, **options):
    return profile_with_assignments(project, existing, encoder_push=True,
                                    fixed_gestures=True, momentary_layers=True, **options)


class MomentaryTests(unittest.TestCase):
    def test_all_ten_targets_encode_and_survive_save_reload(self):
        project = new_project()
        for layer in range(10):
            assign(project, layer, "K1", 9 - layer)
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "project.json"
            save_project(project, path)
            restored = load_project(path)
            profile = compile_profile(restored)
        for layer in range(10):
            mode, rows = key_display_state(restored, layer, "K1")
            self.assertEqual(mode, "Direkt")
            self.assertEqual(rows[0][1], "Momentary Layer: " + project["layers"][9-layer]["id"])
            row = KEY.unpack_from(profile, 8 + layer * LAYER_SIZE + KEY_OFFSET)
            self.assertEqual(row[0], 0)
            self.assertEqual(row[2], MOMENTARY_LAYER + 9-layer)
            self.assertEqual(row[-1].rstrip(b"\0").decode(), "MO " + project["layers"][9-layer]["id"])

    def test_media_game_all_three_keys_and_all_targets(self):
        for layer in (7, 9):
            for key in ("K5", "K9", "K10"):
                for target in range(10):
                    with self.subTest(layer=layer, key=key, target=target):
                        project = new_project()
                        assign(project, layer, key, target)
                        result = compile_profile(project)
                        offset = 8 + layer * LAYER_SIZE + KEY_OFFSET + (int(key[1:])-1)*KEY.size
                        self.assertEqual(KEY.unpack_from(result, offset)[2], MOMENTARY_LAYER+target)
                        self.assertFalse(locked_key(layer, key))

    def test_hold_keeps_tap_actions_and_only_changes_one_key(self):
        project = new_project()
        baseline = compile_profile(project)
        assign(project, 9, "K3", 1, "Tap Dance", "Halten")
        project["layers"][9]["actions"]["K3"]["1×"] = "R"
        project["layers"][9]["actions"]["K3"]["2×"] = "Layer: NAV"
        result = compile_profile(project, baseline)
        offset = 8 + 9 * LAYER_SIZE + KEY_OFFSET + 2 * KEY.size
        row = KEY.unpack_from(result, offset)
        self.assertEqual(row[0], 1)
        self.assertEqual(row[2:4], (21, 0x5202))
        self.assertEqual(row[6], MOMENTARY_LAYER+1)
        self.assertEqual(result[:offset], baseline[:offset])
        self.assertEqual(result[offset+KEY.size:], baseline[offset+KEY.size:])

    def test_current_project_and_library_are_preserved(self):
        project = load_project(Path(__file__).resolve().parents[1]/"data/projekt.json")
        before = copy.deepcopy(project)
        class Card:
            def volume(self):
                return 123456
            def store_macro(self, data, entry, volume):
                return 0x8000 + next(i for i, item in enumerate(project["library"])
                                     if item["id"] == entry["id"])
        card = Card()
        baseline = compile_profile(project, sd_enabled=True, card=card)
        source=min(7,len(project["layers"])-1)
        target=min(9,len(project["layers"])-1)
        assign(project, source, "K9", target)
        result = compile_profile(project, baseline, sd_enabled=True, card=card)
        offset = 8 + source * LAYER_SIZE + KEY_OFFSET + 8 * KEY.size
        self.assertEqual(result[:offset], baseline[:offset])
        self.assertEqual(result[offset+KEY.size:], baseline[offset+KEY.size:])
        self.assertEqual(project["library"], before["library"])
        self.assertEqual(len(project["layers"]), len(before["layers"]))

    def test_old_firmware_rejected_before_profile_write(self):
        project = new_project()
        assign(project, 7, "K9", 2)
        with self.assertRaisesRegex(ValueError, "aktuelle Firmware"):
            profile_with_assignments(project, fixed_gestures=True)
        from test_assignments import MockDevice
        for capability in (5, 7):
            device = MockDevice()
            device.profile = bytes(factory_profile())
            exchange = device.exchange
            def reported(payload, timeout=600):
                reply = exchange(payload, timeout=timeout)
                if bytes(payload)[:3] == b"\x08\x00\x71":
                    reply = bytearray(reply)
                    reply[17] = capability
                return reply
            device.exchange = reported
            if capability == 5:
                original = bytes(device.profile)
                with self.assertRaisesRegex(ValueError, "aktuelle Firmware"):
                    device.upload_assignments(project)
                self.assertEqual(bytes(device.profile), original)
                self.assertEqual(device.commits, 0)
            else:
                device.upload_assignments(project)
                offset = 8+7*LAYER_SIZE+KEY_OFFSET+8*KEY.size
                self.assertEqual(KEY.unpack_from(device.profile, offset)[2], MOMENTARY_LAYER+2)

    def test_synthetic_taps_cannot_claim_momentary(self):
        for mode, gesture in (("Tap Dance", "1×"), ("Durchschalten", "1×")):
            project = new_project()
            assign(project, 7, "K9", 2, mode, gesture)
            with self.assertRaisesRegex(ValueError, "nur auf Tasten"):
                compile_profile(project)
        for name in ("Encoder links", "Regler hoch"):
            project = new_project()
            project["layers"][7]["actions"][name] = {"1×": "Momentary Layer: NAV"}
            with self.assertRaises(ValueError):
                compile_profile(project)
        project = new_project()
        project["layers"][1]["actions"]["K5"]["Halten"] = "Momentary Layer: NAV"
        self.assertEqual(KEY.unpack_from(compile_profile(project),
                         8+LAYER_SIZE+KEY_OFFSET+4*KEY.size)[6], MOMENTARY_LAYER+2)

    def test_protected_controls_and_legacy_layer_actions(self):
        project = new_project()
        baseline = compile_profile(project)
        assign(project, 1, "K5", 2)
        result = compile_profile(project)
        offset = 8 + LAYER_SIZE + KEY_OFFSET + 4*KEY.size
        self.assertEqual(KEY.unpack_from(result, offset)[2], MOMENTARY_LAYER+2)
        k0 = 8 + LAYER_SIZE + KEY_OFFSET + 11*KEY.size
        self.assertEqual(result[k0:k0+KEY.size], baseline[k0:k0+KEY.size])
        self.assertTrue(momentary_allowed("K0", "Direkt", "1×"))
        self.assertFalse(momentary_allowed("K5", "Direkt", "1×", fixed=True))
        self.assertTrue(momentary_allowed("K5", "Direkt", "1×"))
        project["layers"][7]["actions"]["K1"]["1×"] = "Layer: GAME"
        project["layers"][7]["key_modes"]["K1"] = "Direkt"
        result = compile_profile(project)
        self.assertEqual(KEY.unpack_from(result, 8+7*LAYER_SIZE+KEY_OFFSET)[2], 0x5209)


class MomentaryGuiTests(unittest.TestCase):
    def test_select_edit_replace_and_reload_in_real_editor(self):
        from app import App
        root = tk.Tk()
        root.geometry("1240x820+4500+4500")
        editor = None
        try:
            with tempfile.TemporaryDirectory() as work:
                path = Path(work)/"scratch.json"
                with patch("app.PROJECT_FILE", path):
                    editor = App(root)
                def combos():
                    def walk(widget):
                        for child in widget.winfo_children():
                            yield child
                            yield from walk(child)
                    return [w for w in walk(editor.key_panel) if isinstance(w, ttk.Combobox)]
                for layer in (7, 9):
                    editor.layer_choice.current(layer)
                    editor.select_layer()
                    editor.show("Belegung")
                    for key in ("K5", "K9", "K10"):
                        editor.select_key(key)
                        editor.change_key_mode("Direkt")
                        category = next(w for w in combos() if "Momentary Layer" in w["values"])
                        category.set("Momentary Layer")
                        category.event_generate("<<ComboboxSelected>>")
                        root.update()
                        picker = next(w for w in combos() if "Momentary Layer: NAV" in w["values"])
                        for target in ("NAV", "DEFAULT"):
                            editor.key_action.set("Momentary Layer: "+target)
                            editor.write_action()
                            self.assertEqual(editor.project["layers"][layer]["actions"][key]["1×"],
                                             "Momentary Layer: "+target)
                            self.assertIn("MO " + target, editor.key_caption(key))
                save_project(editor.project, path)
                restored = load_project(path)
                self.assertEqual(key_display_state(restored, 9, "K10")[1][0][1], "Momentary Layer: DEFAULT")
                editor.key_action.set("F4")
                editor.write_action()
                self.assertEqual(editor.project["layers"][9]["actions"]["K10"]["1×"], "F4")
                editor.select_key("Encoder kurz")
                self.assertTrue(any("Momentary Layer" in w["values"] for w in combos()))
                editor.layer_choice.current(1)
                editor.select_layer()
                editor.select_key("K5")
                editor.change_key_mode("Tap Dance")
                editor.select_gesture("Halten")
                self.assertTrue(any("Momentary Layer" in w["values"] for w in combos()))
        finally:
            if editor:
                editor.dirty = False
                editor.close()
            else:
                root.destroy()


if __name__ == "__main__":
    unittest.main()
