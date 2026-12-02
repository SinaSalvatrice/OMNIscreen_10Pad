"""Windows text snippets retain typographic characters using Alt+Numpad."""
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from key_actions import compile_entry, german_key, text_key_steps, KEYPAD_DIGITS
from model import new_project, save_project, load_project
from pad_profile import factory_profile, profile_with_assignments


def unpack(steps):
    return [struct.unpack_from("<BH", steps, pos) for pos in range(0, len(steps), 3)]


class TextSnippetTests(unittest.TestCase):
    def test_en_dash_is_exact_windows_alt_0150(self):
        steps = text_key_steps("–")
        self.assertEqual(steps[0], (2, 226))
        self.assertEqual(steps[-1], (3, 226))
        expected = [(2, 226)]
        for digit in "0150":
            key = KEYPAD_DIGITS[digit]
            expected.extend(((2, key), (3, key)))
        expected.append((3, 226))
        self.assertEqual(steps, expected)
        self.assertEqual(unpack(compile_entry({"kind": "text", "text": "–"})), expected)

    def test_common_typographic_characters_roundtrip(self):
        examples = {"–": "0150", "—": "0151", "„": "0132", "“": "0147",
                    "”": "0148", "’": "0146", "‘": "0145", "…": "0133",
                    "•": "0149", "©": "0169", "°": "0176", "é": "0233"}
        for char, alt_digits in examples.items():
            with self.subTest(char=char):
                sequence = text_key_steps(char)
                self.assertEqual(sequence[0], (2, 226))
                self.assertEqual(sequence[-1], (3, 226))
                self.assertEqual(
                    [step[1] for step in sequence if step[0] == 2][1:],
                    [KEYPAD_DIGITS[digit] for digit in alt_digits])
                self.assertEqual(len(unpack(compile_entry(
                    {"kind": "text", "text": char}))), 10)

    def test_german_layout_characters_still_direct(self):
        for char in "Hallo, Grüße!?! 123 äöüß":
            self.assertEqual(text_key_steps(char), [(1, german_key(char))])

    def test_not_silently_replace_other_unicode(self):
        with self.assertRaisesRegex(ValueError, "U\\+1F4CC"):
            compile_entry({"kind": "text", "text": "PIN 📌"})
        with self.assertRaisesRegex(ValueError, "U\\+2212"):
            compile_entry({"kind": "text", "text": "−"})

    def test_library_entry_saved_exact_and_usable_by_profile(self):
        project = new_project()
        entry = {"kind": "text", "id": "e" * 32, "name": "Titel",
                 "text": "Kunst – Handarbeit „Edition“ …"}
        project["library"].append(entry)
        project["layers"][1]["actions"]["K1"]["1×"] = "library:" + entry["id"]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "project.json"
            save_project(project, path)
            self.assertEqual(load_project(path)["library"][0]["text"], entry["text"])
        original = factory_profile()
        result = profile_with_assignments(project, original)
        self.assertEqual(len(result), len(original))
        self.assertNotEqual(result, original)

    def test_macro_length_limit_still_checked(self):
        with self.assertRaisesRegex(ValueError, "zu lang"):
            compile_entry({"kind": "text", "text": "–" * 39})

    def test_real_text_snippet_dialog_accepts_punctuation(self):
        import tkinter as tk
        from unittest.mock import patch
        from app import App
        from library_editor import LibraryEditor
        try:
            root = tk.Tk()
        except tk.TclError as err:
            self.skipTest(str(err))
        root.geometry("1240x820+4500+4500")
        app = None
        try:
            with tempfile.TemporaryDirectory() as folder:
                with patch("app.PROJECT_FILE", Path(folder) / "empty.json"):
                    app = App(root)
            saved = []
            editor = LibraryEditor(app, "text", saved.append)
            editor.name.insert(0, "Probe")
            text = "Handarbeit – besondere Edition „01“ …"
            editor.snippet.insert("1.0", text)
            editor.save()
            self.assertEqual(len(saved), 1)
            self.assertEqual(saved[0]["text"], text)
            self.assertFalse(editor.winfo_exists())
        finally:
            if app:
                app.dirty = False
                app.close()
            else:
                root.destroy()


if __name__ == "__main__":
    unittest.main()
