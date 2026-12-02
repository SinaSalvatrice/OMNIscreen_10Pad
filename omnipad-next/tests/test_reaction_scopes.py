"""Zonenreaktion vs Gesamtreaktion: app preview, persistence, and firmware flags."""
import copy
import json
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from model import (REACTION_SCOPES, ZONE_LEDS, new_project,
                   save_project, load_project, validate)
from protocol import zone_record, prepare_lighting
from renderer import Pulse, render


class ScopeTests(unittest.TestCase):
    def configured(self):
        p = new_project()
        light = p["layers"][1]["groups"]["matrix"]
        light.update(animation="Wellenlauf", color_a="#FF0000", color_b="#0000FF",
                     brightness=100, speed=5)
        light["reactive"].update(enabled=True, duration=700,
                                 triggers=["Tastendruck", "Encoder drehen"],
                                 palette="Zwei Farben")
        # Frame in idle-reactive mode must remain dark on a keyboard trigger.
        p["layers"][1]["groups"]["frame"]["reactive"].update(
            enabled=True, triggers=["Layerwechsel"])
        return p, light

    def test_zonenreaktion_only_physical_trigger_group(self):
        p, light = self.configured()
        self.assertEqual(light["reactive"]["scope"], "Zonenreaktion")
        event = Pulse("Tastendruck", 1.0, 1)
        result = render(p, 1, 1.2, [event])
        active = {i for i, rgb in enumerate(result) if any(rgb)}
        self.assertEqual(active, set(ZONE_LEDS["keys"]))
        self.assertEqual(len(active), 16)

    def test_gesamtreaktion_hits_all_30_with_same_speed_and_duration(self):
        p, light = self.configured()
        light["reactive"]["scope"] = "Gesamtreaktion"
        event = Pulse("Tastendruck", 1.0, 1)
        led = render(p, 1, 1.2, [event])
        self.assertEqual({i for i, rgb in enumerate(led) if any(rgb)},
                         set(ZONE_LEDS["matrix"]))
        self.assertFalse(any(map(any, render(p, 1, 1.71, [event])[:30])))
        slow = render(p, 1, 1.2, [event])
        light["speed"] = 90
        fast = render(p, 1, 1.2, [event])
        self.assertNotEqual(slow[:30], fast[:30])
        self.assertEqual(slow[30:], fast[30:])

    def test_frame_reacts_fully_in_both_scope_modes(self):
        p, light = self.configured()
        matrix = p["layers"][1]["groups"]["matrix"]
        matrix["reactive"].update(enabled=True, triggers=["Encoder drehen"])
        frame = p["layers"][1]["groups"]["frame"]
        frame["reactive"].update(enabled=True, duration=800,
                                 triggers=["Tastendruck"])
        for scope in REACTION_SCOPES:
            frame["reactive"]["scope"] = scope
            response = render(p, 1, 1.2, [Pulse("Tastendruck", 1.0, 1)])
            self.assertEqual({i for i, rgb in enumerate(response) if any(rgb)},
                             set(ZONE_LEDS["frame"]))

    def test_flag_three_and_trigger_filter_match_scope(self):
        p, light = self.configured()
        z = light["reactive"]
        z["scope"] = "Zonenreaktion"
        sub = zone_record(light, z, zone="keys")
        encoder = zone_record(light, z, zone="encoder")
        self.assertFalse(sub[3] & 8)
        self.assertEqual(sub[8] & 3, 1)     # keyboard only
        self.assertEqual(encoder[8] & 3, 2) # encoder rotation only
        z["scope"] = "Gesamtreaktion"
        overall = zone_record(light, z, zone="keys")
        self.assertTrue(overall[3] & 8)
        self.assertEqual(overall[8] & 3, 3)
        payload = prepare_lighting(p)
        self.assertTrue(payload.zones[(1, 0)][3] & 8)
        self.assertTrue(payload.zones[(1, 1)][3] & 8)

    def test_existing_project_without_scope_stays_zonal(self):
        p, light = self.configured()
        for layer in p["layers"]:
            for group in ("matrix", "frame"):
                layer["groups"][group]["reactive"].pop("scope", None)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "older.json"
            save_project(p, path)
            project = load_project(path)
        self.assertEqual(project["layers"][1]["groups"]["matrix"]["reactive"]["scope"],
                         "Zonenreaktion")
        self.assertEqual(project["layers"][1]["groups"]["frame"]["reactive"]["scope"],
                         "Gesamtreaktion")
        self.assertEqual(validate(project), project)

    def test_ui_shared_speed_and_scope_selection_persist(self):
        from app import App
        try:
            root = tk.Tk()
        except tk.TclError as err:
            self.skipTest(str(err))
        root.geometry("1240x820+4500+4500")
        editor = None
        try:
            with tempfile.TemporaryDirectory() as tmp:
                with patch("app.PROJECT_FILE", Path(tmp) / "new.json"):
                    editor = App(root)
            root.update_idletasks()
            self.assertEqual(editor.reaction_vars["scope"].get(), "Zonenreaktion")
            editor.reaction_vars["scope"].set("Gesamtreaktion")
            editor.light_vars["speed"].set(7)
            matrix = editor.project["layers"][1]["groups"]["matrix"]
            self.assertEqual(matrix["reactive"]["scope"], "Gesamtreaktion")
            self.assertEqual(matrix["speed"], 7)
            editor.zone_option.current(1)
            editor.change_zone()
            self.assertEqual(editor.reaction_vars["scope"].get(), "Gesamtreaktion")
            editor.reaction_vars["scope"].set("Zonenreaktion")
            self.assertEqual(editor.project["layers"][1]["groups"]["frame"]["reactive"]["scope"],
                             "Zonenreaktion")
            editor.zone_option.current(0)
            editor.change_zone()
            self.assertEqual(editor.reaction_vars["scope"].get(), "Gesamtreaktion")
        finally:
            if editor is not None:
                editor.dirty = False
                editor.close()
            else:
                root.destroy()


if __name__ == "__main__":
    unittest.main()
