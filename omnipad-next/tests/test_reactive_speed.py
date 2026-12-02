"""A single animation speed applies to normal and reactive OmniPad modes."""
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from model import new_project
from renderer import Pulse, render


class ReactiveSpeedTests(unittest.TestCase):
    def test_speed_changes_reactive_animation_but_not_reaction_expiry(self):
        p = new_project()
        light = p["layers"][1]["groups"]["matrix"]
        light.update(animation="Wellenlauf", color_a="#FF0000",
                     color_b="#0000FF", brightness=100, speed=0)
        light["reactive"].update(enabled=True, triggers=["Tastendruck"],
                                 duration=450, palette="Zwei Farben")
        event = Pulse("Tastendruck", 1.0, 1)
        slow = render(p, 1, 1.15, [event])
        light["speed"] = 100
        fast = render(p, 1, 1.15, [event])
        self.assertNotEqual(slow[:30], fast[:30],
                            "Reactive speed must follow the animation slider.")
        self.assertEqual(slow[30:], fast[30:],
                         "Matrix speed must not change Frame output.")
        self.assertFalse(any(map(any, render(p, 1, 1.46, [event])[:30])),
                         "The reaction duration must still be independent of speed.")

    def test_reactive_speed_zero_is_not_forced_to_one_cycle_per_duration(self):
        from renderer import base_color
        p = new_project()
        light = p["layers"][1]["groups"]["matrix"]
        light.update(animation="Wellenlauf", color_a="#FF0000",
                     color_b="#0000FF", brightness=100, speed=0)
        # For a 400 ms reaction, the old clamp accelerated the effect
        # to a 400 ms full cycle regardless of speed 0.
        start = base_color(light, 0, 16, 0., palette="Zwei Farben", duration=.4)
        near = base_color(light, 0, 16, .1, palette="Zwei Farben", duration=.4)
        delta = sum(abs(a-b) for a,b in zip(start, near))
        self.assertLess(delta, 15, "Minimum speed should be very slow even reactively.")

    def test_one_shared_speed_variable_controls_both_tabs(self):
        from app import App
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        root.geometry("1240x820+4500+4500")
        editor = None
        try:
            with tempfile.TemporaryDirectory() as folder:
                with patch("app.PROJECT_FILE", Path(folder) / "blank.json"):
                    editor = App(root)
            root.update_idletasks()
            def all_widgets(widget):
                yield widget
                for child in widget.winfo_children():
                    yield from all_widgets(child)
            var = str(editor.light_vars["speed"])
            scales = [w for w in all_widgets(editor.content)
                      if isinstance(w, tk.Scale) and str(w.cget("variable")) == var]
            self.assertEqual(len(scales), 2, "Animation and reaction tab must expose the same speed.")
            scales[0].set(8)
            self.assertEqual(scales[1].get(), 8)
            self.assertEqual(editor.project["layers"][1]["groups"]["matrix"]["speed"], 8)
            scales[1].set(90)
            self.assertEqual(scales[0].get(), 90)
            self.assertEqual(editor.project["layers"][1]["groups"]["matrix"]["speed"], 90)
            editor.zone_option.current(1)
            editor.change_zone()
            self.assertNotEqual(editor.light_vars["speed"].get(), 90,
                                "Frame speed should remain independent.")
        finally:
            if editor is not None:
                editor.dirty = False
                editor.close()
            else:
                root.destroy()

    def test_firmware_uses_speed_even_with_reaction_duration(self):
        source = (ROOT.parent / "keyboards/icst7789v/keymaps/default/"
                  "cc_lighting_next.h").read_text(encoding="utf-8")
        self.assertIn("const uint32_t rate = 83u + speed * speed * 5917u / 65025u;", source)
        self.assertNotIn("if (duration && period > duration) period = duration;", source)


if __name__ == "__main__":
    unittest.main()
