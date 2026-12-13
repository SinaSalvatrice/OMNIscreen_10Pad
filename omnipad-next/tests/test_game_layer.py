"""The tenth GAME layer and immediate-Shift/double-tap transition."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from model import GESTURES, LAYER_DATA, LAYER_IDS, new_project, migrate_layers, validate
from pad_profile import (KEY, KEY_OFFSET, LAYER_SIZE, TO_LAYER, factory_profile,
                         factory_key, fixed_key_code, fixed_double,
                         key_display_state, profile_with_assignments)
from protocol import MATRIX_LAYERS, prepare_lighting


class GameLayerTests(unittest.TestCase):
    def test_tenth_layer_mapping_follows_physical_wasd_geometry(self):
        self.assertEqual(len(LAYER_IDS), 10)
        self.assertEqual(LAYER_IDS[-1], "GAME")
        spec = LAYER_DATA["layers"][9]
        self.assertEqual(
            [x["tap"] for x in spec["keys"]],
            ["KC_R", "KC_Q", "KC_W", "KC_E", "KC_LSFT",
             "KC_A", "KC_S", "KC_D", "KC_SPC", "KC_LCTL"])
        self.assertEqual(spec["encoder"],
                         {"ccw": "MS_WHLU", "cw": "MS_WHLD", "press": "KC_F"})
        self.assertEqual([x["x"] for x in LAYER_DATA["physical_keys"][2:3]], [2])
        self.assertEqual([LAYER_DATA["physical_keys"][i]["x"] for i in (5, 6, 7)],
                         [1, 2, 3])

    def test_immediate_shift_and_layer_target_encoded_in_factory(self):
        project = new_project()
        game_gesture = GESTURES[1]
        for layer in (0, 1, 2, 3, 4, 7):
            self.assertEqual(project["layers"][layer]["actions"]["K5"][game_gesture],
                             "Layer: GAME")
            self.assertEqual(project["layers"][layer]["key_modes"]["K5"], "Tap Dance")
            self.assertEqual(fixed_double(0xE1, layer, "K5"), TO_LAYER + 9)
        self.assertEqual(project["layers"][9]["actions"]["K5"][game_gesture],
                         "Layer: DEFAULT")
        self.assertEqual(fixed_double(0xE1, 9, "K5"), TO_LAYER + 1)
        self.assertEqual(fixed_key_code(9, "K5"), 0)  # GAME K5 is now editable
        self.assertEqual(fixed_key_code(9, "K9"), 0)  # GAME K9 is editable
        self.assertEqual(fixed_key_code(9, "K10"), 0)  # GAME K10 is editable
        self.assertEqual(fixed_double(0xE0, 9, "K10"), 0)
        self.assertEqual(fixed_double(0xE0, 1, "K9"), TO_LAYER)
        self.assertEqual(KEY.unpack(factory_key(1, 4, LAYER_DATA["layers"][1]))[:4],
                         (1, 240, 0xE1, TO_LAYER + 9))
        self.assertEqual(KEY.unpack(factory_key(9, 4, LAYER_DATA["layers"][9]))[:4],
                         (1, 240, 0xE1, TO_LAYER + 1))

    def test_profile_has_tenth_layer_and_preserves_old_assignments(self):
        project = new_project()
        profile = factory_profile()
        self.assertEqual(profile[4], 10)
        index = 9
        game = 8 + index * LAYER_SIZE
        self.assertEqual(KEY.unpack_from(profile, game + KEY_OFFSET + 8 * KEY.size)[2], 44)
        self.assertEqual(KEY.unpack_from(profile, game + KEY_OFFSET + 9 * KEY.size)[2], 224)
        # Simulate the nine-layer profile from earlier app versions. Keep an
        # unrelated user keybinding while adding only the missing GAME record.
        profile[4] = 9
        existing = bytearray(profile)
        k1 = 8 + 1 * LAYER_SIZE + KEY_OFFSET
        KEY.pack_into(existing, k1, 0, 180, 0x0C, 0, 0, 0, 0, b"MYKEY")
        updated = profile_with_assignments(project, bytes(existing),
                                           encoder_push=True, fixed_gestures=True)
        self.assertEqual(updated[4], 10)
        self.assertEqual(KEY.unpack_from(updated, k1)[2], 0x0C)
        self.assertEqual(KEY.unpack_from(updated, game + KEY_OFFSET + 4 * KEY.size)[3],
                         TO_LAYER + 1)

    def test_migrate_old_project_preserves_user_settings(self):
        project = new_project()
        project["layers"][1]["actions"]["K1"]["1\u00d7"] = "D"
        project["layers"][2]["actions"]["K5"][GESTURES[1]] = "Layer: NAV"
        project["layers"][2]["key_modes"]["K5"] = "Tap Dance"
        project["layers"].pop()
        project.pop("layer_schema",None)  # Simulate the legacy, fixed-layer project.
        for i, layer in enumerate(project["layers"]):
            if i not in (5, 6, 8) and i != 2:
                layer.get("key_modes", {}).pop("K5", None)
                layer["actions"]["K5"][GESTURES[1]] = "Unbelegt"
        migrated = migrate_layers(project)
        self.assertEqual(len(migrated["layers"]), 10)
        self.assertEqual(migrated["layers"][1]["actions"]["K1"][GESTURES[0]], "D")
        self.assertEqual(migrated["layers"][2]["actions"]["K5"][GESTURES[1]], "Layer: NAV")
        self.assertEqual(migrated["layers"][1]["actions"]["K5"][GESTURES[1]], "Layer: GAME")
        self.assertEqual(migrated["layers"][9]["actions"]["K5"][GESTURES[1]], "Layer: DEFAULT")
        self.assertIs(validate(migrated), migrated)

    def test_led_storage_keeps_prior_profiles_and_no_overwrite(self):
        payload = prepare_lighting(new_project())
        self.assertEqual(len(payload.zones), MATRIX_LAYERS * 6)
        self.assertEqual(MATRIX_LAYERS, 9)
        self.assertTrue(all(0 <= row <= 10 for row, zone in payload.zones))

    def test_firmware_shift_fallback_has_chord_guard(self):
        base = Path(__file__).resolve().parents[2] / "keyboards/icst7789v/keymaps/default"
        code = (base / "cc_fixed_gestures.h").read_text(encoding="utf-8")
        self.assertIn("cc_game_shift_binding", code)
        self.assertIn("state->chord", code)
        self.assertIn("cc_activate_layer(target)", code)
        controls = (base / "cc_controls.h").read_text(encoding="utf-8")
        self.assertIn("cc_light_keys[slot] != 8u", controls)
        self.assertIn("CC_GAME_LAYER", (base / "cc_omni_keymap.h").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
