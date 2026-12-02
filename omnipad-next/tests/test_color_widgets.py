"""Visible LED color controls: actual color surfaces, editable hex, A/B mix."""
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class ColorWidgetTests(unittest.TestCase):
    def test_swatch_hex_gradient_and_layer_zone_changes(self):
        from app import App
        try:
            root = tk.Tk()
        except tk.TclError as err:
            self.skipTest(str(err))
        root.geometry("1240x820+4500+4500")
        editor = None
        try:
            with tempfile.TemporaryDirectory() as directory:
                with patch("app.PROJECT_FILE", Path(directory) / "fresh.json"):
                    editor = App(root)
            root.update()
            self.assertEqual(set(editor.color_swatches), {"color_a", "color_b"})
            self.assertGreaterEqual(editor.color_swatches["color_a"].winfo_height(), 35)
            self.assertGreaterEqual(editor.color_swatches["color_b"].winfo_height(), 35)
            self.assertEqual(editor.color_swatches["color_a"].cget("bg"), "#55A69D")
            self.assertEqual(editor.color_hex_vars["color_a"].get(), "#55A69D")

            # Typing a complete code updates the real project and the colored square.
            editor.light_vars["color_a_mode"].set("Regenbogen")
            editor.color_hex_vars["color_a"].set("#aa0000")
            self.assertEqual(editor.light_vars["color_a_mode"].get(), "Fest")
            self.assertEqual(editor.project["layers"][1]["groups"]["matrix"]["color_a"], "#AA0000")
            self.assertEqual(editor.color_swatches["color_a"].cget("bg"), "#AA0000")
            editor.color_hex_vars["color_b"].set("#0000ff")
            self.assertEqual(editor.color_swatches["color_b"].cget("bg"), "#0000FF")

            # A partially typed code is never persisted as an invalid color.
            editor.color_hex_vars["color_a"].set("#F")
            self.assertEqual(editor.project["layers"][1]["groups"]["matrix"]["color_a"], "#AA0000")
            editor.commit_hex_color("color_a")
            self.assertEqual(editor.color_hex_vars["color_a"].get(), "#AA0000")

            # Actual A-to-B mixture uses per-channel brightness.
            editor.light_vars["color_a_brightness"].set(0)
            editor.light_vars["color_b_brightness"].set(100)
            root.update()
            canvas = editor.color_mix_canvas
            rectangles = canvas.find_all()
            self.assertGreaterEqual(len(rectangles), 16)
            left = canvas.itemcget(rectangles[0], "fill").upper()
            right = canvas.itemcget(rectangles[-1], "fill").upper()
            self.assertNotEqual(left, right)
            self.assertTrue(left.startswith("#00"))
            self.assertTrue(right.endswith("FF") or right.endswith("FC"))

            # Both the large color tile and the small picker open the same dialog.
            with patch("app.colorchooser.askcolor", return_value=((18, 52, 86), "#123456")):
                editor.color_swatches["color_a"].invoke()
            self.assertEqual(editor.light_vars["color_a"].get(), "#123456")
            self.assertEqual(editor.light_vars["color_a_mode"].get(), "Fest")
            self.assertEqual(editor.color_hex_vars["color_a"].get(), "#123456")

            # A zone change updates both color fields and never changes Matrix.
            editor.zone_option.current(1)
            editor.change_zone()
            self.assertEqual(editor.color_swatches["color_a"].cget("bg"), "#C28B60")
            self.assertEqual(editor.color_hex_vars["color_b"].get(), "#624C80")
            self.assertEqual(editor.project["layers"][1]["groups"]["matrix"]["color_a"], "#123456")

            # A layer change rebuilds the UI without stale color values.
            editor.layer_choice.current(2)
            editor.select_layer()
            root.update()
            self.assertEqual(editor.color_swatches["color_a"].cget("bg"), "#C28B60")
            self.assertTrue(editor.color_mix_canvas.find_all())
        finally:
            if editor:
                editor.dirty = False
                editor.close()
            else:
                root.destroy()


if __name__ == "__main__":
    unittest.main()
