// Additional gestures on protected keys. Modifiers go to the host immediately;
// standalone gesture actions are emitted after their modifier has been released.
#pragma once

static const uint8_t cc_light_keys[] = {4, 8, 9};

typedef struct {
    const omp_key_t *binding;
    uint16_t base, pressed_at, released_at;
    uint8_t layer, taps;
    bool down, chord;
} cc_fixed_gesture_t;

static cc_fixed_gesture_t cc_fixed[ARRAY_SIZE(cc_light_keys)];

// The physical K5 remains an immediate Shift. Two clean short taps select
// GAME (or return from GAME to DEFAULT) without relying on an App profile.
// QK_TO(9) is used only to keep the gesture detection window open; the
// standalone callback uses cc_activate_layer to update TFT and QMK together.
static const omp_key_t cc_game_shift_binding = {
    .mode = OMP_FIXED_DANCE, .term = 240,
    .codes = { KC_LSFT, 0x5209, 0, 0, 0 },
    .label = "SHIFT"
};

static const omp_key_t *cc_fixed_binding(uint8_t index) {
    if (omp_enabled && cc_active < omp_profile.layer_count) {
        const omp_key_t *key = &omp_profile.layers[cc_active].keys[index];
        // Unlocked layers only use fixed behavior for already-saved legacy
        // fixed-dance bindings. Any freshly edited binding goes via OMP.
        if (key->mode == OMP_FIXED_DANCE) return key;
        return NULL; // No fallback Shift gesture may override an App binding.
    }
    // Standalone firmware keeps its original Shift double-tap navigation.
    if (index == 4 && omp_fixed_base_code(cc_active, index) == KC_LSFT)
        return &cc_game_shift_binding;
    return NULL;
}

static void cc_fixed_cancel_except(uint8_t index) {
    for (uint8_t i = 0; i < ARRAY_SIZE(cc_fixed); ++i) {
        if (cc_light_keys[i] == index) continue;
        cc_fixed[i].taps = 0;
        if (cc_fixed[i].down) cc_fixed[i].chord = true;
    }
}

static void cc_fixed_release_all(void) {
    cc_fixed_cancel_except(UINT8_MAX);
    for (uint8_t i = 0; i < ARRAY_SIZE(cc_fixed); ++i) {
        cc_fixed_gesture_t *state = &cc_fixed[i];
        if (state->down && IS_MODIFIER_KEYCODE(state->base)) omp_mod_update(omp_mod_mask(state->base), false);
        state->base = KC_NO;
        // Swallow an eventual release even if the layer or profile has changed.
    }
}

static void cc_fixed_finish(cc_fixed_gesture_t *state) {
    uint8_t taps = state->taps;
    state->taps = 0;
    if (taps > 1 && state->binding == &cc_game_shift_binding) {
        const uint8_t target = state->layer == CC_GAME_LAYER ? 1u : CC_GAME_LAYER;
        // Never select GAME from an older App profile that cannot represent it.
        if (!omp_enabled || target < omp_profile.layer_count) cc_activate_layer(target);
    } else if (taps > 1) omp_tap(state->binding->codes[taps - 1]);
    else if (taps == 1 && state->base == KC_SPC) omp_tap(KC_SPC);
}

static bool cc_fixed_waiting(void) {
    for (uint8_t i = 0; i < ARRAY_SIZE(cc_fixed); ++i) {
        if (cc_fixed[i].taps && !cc_fixed[i].down) return true;
    }
    return false;
}

static void cc_fixed_tick(void) {
    for (uint8_t i = 0; i < ARRAY_SIZE(cc_fixed); ++i) {
        cc_fixed_gesture_t *state = &cc_fixed[i];
        if (!state->taps || state->down) continue;
        if ((!omp_enabled && state->binding != &cc_game_shift_binding) ||
            state->layer != cc_active || cc_on_menu_screen()) {
            state->taps = 0;
        } else if (timer_elapsed(state->released_at) >= state->binding->term) {
            cc_fixed_finish(state);
        }
    }
}

static void cc_fixed_press(uint8_t slot, const omp_key_t *binding) {
    cc_fixed_gesture_t *state = &cc_fixed[slot];
    const uint8_t index = cc_light_keys[slot];
    if (state->down) return;
    if (state->taps) {
        if (state->layer != cc_active) state->taps = 0;
        else if (timer_elapsed(state->released_at) >= state->binding->term) cc_fixed_finish(state);
    }
    state->binding = binding;
    state->base = omp_fixed_base_code(cc_active, index);
    state->layer = cc_active;
    state->pressed_at = timer_read();
    state->down = true;
    state->chord = !cc_k0.stable || !cc_encoder_button.stable;
    if (state->chord) state->taps = 0;
    for (uint8_t key = 0; key < CC_KEY_COUNT; ++key) {
        if (key != index && (matrix_get_row(cc_matrix_row[key]) & (1u << cc_matrix_col[key]))) {
            state->chord = true;
            state->taps = 0;
            break;
        }
    }
    if (IS_MODIFIER_KEYCODE(state->base)) omp_mod_update(omp_mod_mask(state->base), true);
}

static bool cc_fixed_release(uint8_t slot) {
    cc_fixed_gesture_t *state = &cc_fixed[slot];
    if (!state->down) return false;
    state->down = false;
    if (IS_MODIFIER_KEYCODE(state->base)) omp_mod_update(omp_mod_mask(state->base), false);
    if (state->chord || (!omp_enabled && state->binding != &cc_game_shift_binding) ||
        state->layer != cc_active || cc_on_menu_screen()) {
        state->taps = 0;
        return true;
    }
    const omp_key_t *binding = state->binding;
    if (timer_elapsed(state->pressed_at) >= binding->term) {
        state->taps = 0;
        uint16_t hold = binding->codes[4];
        if (hold > KC_TRNS) omp_tap(hold);
        else if (state->base == KC_SPC) omp_tap(KC_SPC);
        return true;
    }
    ++state->taps;
    state->released_at = timer_read();
    for (uint8_t next = state->taps; next < 4; ++next) {
        if (binding->codes[next] > KC_TRNS) return true;
    }
    cc_fixed_finish(state);
    return true;
}
