// Runtime actions. Every press keeps its original configuration until release.
#pragma once
#include "cc_firmware_override.h"
#include "action.h"
#include "cc_editor_modifiers.h"
#include "cc_editor_macro_codes.h"
#include "cc_editor_momentary.h"

typedef struct {
    bool down, holding, dance_mod, dance_chord;
    uint8_t taps, layer, origin_layer;
    uint16_t pressed_at, released_at, held_code;
    omp_key_t key;
} omp_key_state_t;

static omp_key_state_t omp_keys[OMP_KEYS];
static uint8_t omp_cycles[OMP_LAYERS][OMP_KEYS];
static uint16_t omp_down_mask;
static uint8_t omp_last_key = 255;
static uint8_t omp_last_gesture;
static uint8_t omp_last_layer = 255;
static int16_t omp_slider_reference = -1;
static bool omp_matrix_override;
static omp_zone_t omp_runtime_matrix;
static bool omp_native_lighting(uint16_t code, bool pressed);
static void omp_react(uint8_t zone);
static bool omp_device_action(uint16_t code, bool pressed);
static uint8_t omp_brightness_override[2] = {255, 255};
static uint16_t omp_macro_position, omp_macro_end, omp_macro_wait;
static uint16_t omp_macro_timer;
static bool omp_macro_running;
static uint16_t omp_macro_held[16];
static uint8_t omp_macro_held_count;
static uint16_t omp_macro_queue[8];
static uint8_t omp_macro_head, omp_macro_tail;
static bool omp_macro_sd;
static const uint8_t *omp_macro_firmware;
static uint32_t omp_macro_firmware_position, omp_macro_firmware_length;
static uint32_t omp_macro_sd_started;
static uint16_t omp_held_codes[32];
static uint8_t omp_held_refs[32];
static uint16_t omp_taps[32];
static uint8_t omp_tap_head, omp_tap_tail;
static uint16_t omp_tap_active, omp_tap_timer;
static int16_t omp_volume_current=-1,omp_volume_target=-1;
static bool omp_macro_deferred,omp_screenshot_down;
static uint8_t omp_deferred_step[3];
static uint16_t omp_screenshot_at;
static bool omp_screenshot_key(uint16_t code) {
    return code==22 || (IS_QK_MODS(code) && QK_MODS_GET_BASIC_KEYCODE(code)==22);
}
static bool omp_screenshot_mods(void) {
    return (omp_mod_refs[1] || omp_mod_refs[5]) && (omp_mod_refs[3] || omp_mod_refs[7]) &&
           !(omp_mod_refs[0] || omp_mod_refs[2] || omp_mod_refs[4] || omp_mod_refs[6]);
}
static uint16_t omp_tap_hold_ms(uint16_t code) {
    return code==0x0A16u || (omp_screenshot_key(code) && omp_screenshot_mods()) ? 40u : 8u;
}
static void omp_volume_update(int16_t value,int16_t reference,bool reverse) {
    int16_t target=((uint32_t)value*50u+511u)/1023u;
    if (omp_volume_current<0) {
        int16_t initial=((uint32_t)reference*50u+511u)/1023u;
        omp_volume_current=reverse ? 50-initial : initial;
    }
    omp_volume_target=reverse ? 50-target : target;
}

// A synchronous TFT draw can span several taps or extend a short HID pulse.
static bool omp_display_waits_for_input(void) {
    if (omp_tap_active || omp_tap_head != omp_tap_tail) return true;
    for (uint8_t index = 0; index < OMP_KEYS; ++index) {
        const omp_key_state_t *state = &omp_keys[index];
        if (state->key.mode == 1 && !state->holding && (state->down || state->taps)) return true;
    }
    return false;
}

static void omp_emit(uint16_t code, bool pressed) {
    if (code == OMP_ACTION_PREVIOUS_LAYER) {
        if (pressed && cc_previous < omp_profile.layer_count && cc_previous != cc_active) {
            omp_momentary_commit();
            layer_move(cc_previous);
        }
        return;
    }
    if (code == OMP_ACTION_TEXT_SELECT) {
        // Both components share the normal ownership/refcount mechanism.
        // Releasing this action must not release another held Shift/click.
        if (pressed) {
            omp_emit(KC_LSFT, true);
            omp_emit(MS_BTN1, true);
        } else {
            omp_emit(MS_BTN1, false);
            omp_emit(KC_LSFT, false);
        }
        return;
    }
    if (code <= KC_TRNS || omp_device_action(code, pressed) || omp_native_lighting(code, pressed)) return;
    uint8_t slot;
    for (slot = 0; slot < ARRAY_SIZE(omp_held_codes); ++slot) {
        if (omp_held_refs[slot] && omp_held_codes[slot] == code) break;
    }
    if (pressed) {
        if (slot < ARRAY_SIZE(omp_held_codes)) {
            ++omp_held_refs[slot];
            return;
        }
        for (slot = 0; slot < ARRAY_SIZE(omp_held_codes); ++slot) if (!omp_held_refs[slot]) break;
        if (slot == ARRAY_SIZE(omp_held_codes)) return;
        omp_held_codes[slot] = code;
        omp_held_refs[slot] = 1;
    } else {
        if (slot == ARRAY_SIZE(omp_held_codes) || --omp_held_refs[slot]) return;
    }
    // Shortcuts require strong modifiers: QMK clears weak modifiers whenever
    // another physical key event arrives. This used to turn Undo into plain Z.
    if (IS_QK_MODS(code)) {
        const uint8_t key = QK_MODS_GET_BASIC_KEYCODE(code);
        const uint8_t mods = omp_mod_mask(code);
        // Follow QMK/Windows chord ordering: modifiers first, then key;
        // release the key while its modifiers are still present.
        if (pressed) {
            omp_mod_update(mods,true);
            if (key!=KC_NO) register_code(key);
        } else {
            if (key!=KC_NO) unregister_code(key);
            omp_mod_update(mods,false);
        }
        return;
    }
    if (IS_MODIFIER_KEYCODE(code)) {
        omp_mod_update(omp_mod_mask(code), pressed);
        return;
    }

    // Layer actions should not depend on a synthetic QMK row/column event.
    // In particular the second Tap Dance slot can enter a layer directly.
    if (IS_QK_TO(code)) {
        if (pressed && QK_TO_GET_LAYER(code) < omp_profile.layer_count) {
            omp_momentary_commit();
            layer_move(QK_TO_GET_LAYER(code));
        }
        return;
    }
    if (IS_QK_MOMENTARY(code)) {
        omp_momentary_event(OMP_KEYS, QK_MOMENTARY_GET_LAYER(code), pressed);
        return;
    }
    if (IS_QK_TOGGLE_LAYER(code)) {
        if (pressed && QK_TOGGLE_LAYER_GET_LAYER(code) < omp_profile.layer_count)
            layer_invert(QK_TOGGLE_LAYER_GET_LAYER(code));
        return;
    }

    // Other QMK keycodes continue using the standard QMK action decoder.
    keyrecord_t record = {
        .event = {.key = {.row = 0, .col = 0}, .pressed = pressed, .time = timer_read(), .type = KEY_EVENT},
    };
    process_action(&record, action_for_keycode(code));
}

// Momentary actions belong to their physical key, rather than a shared
// keycode reference: a second held key may revisit an outer target layer.
static void omp_key_emit(uint8_t index, uint16_t code, bool pressed) {
    if (IS_QK_MOMENTARY(code))
        omp_momentary_event(index, QK_MOMENTARY_GET_LAYER(code), pressed);
    else omp_emit(code, pressed);
}

// A shortcut is a complete chord, not a held typing key. Keep bare
// modifiers, normal keys, mouse buttons and momentary layers holdable.
static bool omp_shortcut_code(uint16_t code) {
    return (IS_QK_MODS(code) && QK_MODS_GET_BASIC_KEYCODE(code) != KC_NO) ||
           code == 0x00B2u || code == 0x00B6u || code == 0x00B7u; // calculator, browser back/forward
}

static bool omp_macro_code(uint16_t code) {
    return (code >= QK_MACRO_0 && code <= QK_MACRO_15) ||
           (code >= CC_SD_FIRST_ACTION && code <= CC_SD_LAST_ACTION);
}

static void omp_macro_stop(void) {
    if (omp_macro_sd) cc_sd_play_cancel();
    omp_macro_sd = false;
    omp_macro_firmware = NULL;
    omp_macro_deferred=omp_screenshot_down=false;
    for (uint8_t i = 0; i < omp_macro_held_count; ++i) omp_emit(omp_macro_held[i], false);
    omp_macro_held_count = 0;
    omp_macro_running = false;
}

static void omp_start_macro(uint16_t code) {
    const uint8_t *firmware_data = NULL;
    uint32_t firmware_length = 0;
    const bool firmware = cc_fw_macro(code, &firmware_data, &firmware_length);
    bool sd = !firmware && code >= CC_SD_FIRST_ACTION;
    uint16_t index = code - QK_MACRO_0;
    if (!firmware && (sd ? !omp_profile.sd_volume : index >= omp_profile.snippet_count)) return;
    if (omp_macro_running) {
        uint8_t next = (omp_macro_tail + 1u) % ARRAY_SIZE(omp_macro_queue);
        if (next != omp_macro_head) {
            omp_macro_queue[omp_macro_tail] = code;
            omp_macro_tail = next;
        }
        return;
    }
    omp_macro_sd = sd;
    omp_macro_firmware = firmware_data;
    omp_macro_firmware_length = firmware_length;
    omp_macro_firmware_position = 0;
    if (firmware) {
        // Bytecode remains in RP2040 flash, with no EEPROM pool or SD limit.
    } else if (sd) {
        omp_macro_sd_started = timer_read32();
        cc_sd_play_start(code, omp_profile.sd_volume);
    } else {
        const omp_macro_t *macro = &omp_profile.snippets[index];
        omp_macro_position = macro->start;
        omp_macro_end = macro->start + macro->length;
    }
    omp_macro_timer = timer_read();
    omp_macro_wait = 0;
    omp_macro_running = true;
}

static void omp_tap(uint16_t code) {
    if (code <= KC_TRNS) return;
    if (omp_macro_code(code)) {
        omp_start_macro(code);
        return;
    }
    uint8_t next = (omp_tap_tail + 1u) % ARRAY_SIZE(omp_taps);
    if (next == omp_tap_head) return;
    omp_taps[omp_tap_tail] = code;
    omp_tap_tail = next;
}

static void cc_fixed_release_all(void);

static void omp_release_all(void) {
    cc_fixed_release_all();
    omp_volume_current=omp_volume_target=-1;
    for (uint8_t i = 0; i < OMP_KEYS; ++i) {
        if (omp_keys[i].holding || omp_keys[i].dance_mod) omp_key_emit(i, omp_keys[i].held_code, false);
        memset(&omp_keys[i], 0, sizeof(omp_keys[i]));
    }
    omp_macro_stop();
    omp_macro_head = omp_macro_tail = 0;
    if (omp_tap_active) omp_emit(omp_tap_active, false);
    omp_tap_active = 0;
    omp_tap_head = omp_tap_tail = 0;
    omp_momentary_release_all();
    omp_down_mask = 0;
    omp_mod_release_all();
}

static void omp_finish_dance(uint8_t index) {
    omp_key_state_t *state = &omp_keys[index];
    if (!state->taps) return;
    uint8_t gesture = state->taps > 4 ? 3 : state->taps - 1;
    // A modifier in the first slot was already sent on physical press/release.
    if (gesture || !IS_MODIFIER_KEYCODE(state->key.codes[0])) omp_tap(state->key.codes[gesture]);
    omp_last_key = index;
    omp_last_gesture = gesture + 1;
    state->taps = 0;
    cc_dirty = true;
}

// A second physical key interrupts a modifier's tap dance: the modifier
// must reach the host before that key, not after the tapping timeout.
static void omp_prepare_chord(uint8_t index) {
    for (uint8_t i = 0; i < OMP_KEYS; ++i) {
        omp_key_state_t *s = &omp_keys[i];
        if (i == index || !s->down || s->key.mode != 1) continue;
        if (s->dance_mod) {
            s->dance_chord = true;
            s->taps = 0;
        } else if (!s->holding && IS_MODIFIER_KEYCODE(s->key.codes[4])) {
            s->holding = true;
            s->held_code = s->key.codes[4];
            s->taps = 0;
            omp_key_emit(i, s->held_code, true);
        }
    }
}

static bool omp_any_modifier(void) {
    for (uint8_t i = 0; i < ARRAY_SIZE(omp_mod_refs); ++i)
        if (omp_mod_refs[i]) return true;
    return false;
}

static bool omp_key_event(uint8_t index, bool pressed) {
    if (!omp_enabled || index >= OMP_KEYS) return false;
    omp_key_state_t *state = &omp_keys[index];
    if (pressed) {
        if (state->down) return true;
        omp_prepare_chord(index);
        if (state->taps && (state->origin_layer != cc_active ||
            timer_elapsed(state->released_at) >= state->key.term)) omp_finish_dance(index);
        if (!state->taps) {
            state->origin_layer = cc_active;
            state->layer = cc_active;
            state->key = omp_profile.layers[cc_active].keys[index];
            if (state->key.mode == 0 && state->key.codes[0] == KC_TRNS) {
                layer_state_t active = layer_state | default_layer_state | 1u;
                for (int8_t lower = cc_active - 1; lower >= 0; --lower) {
                    if ((active & ((layer_state_t)1u << lower)) && lower < omp_profile.layer_count) {
                        state->key = omp_profile.layers[lower].keys[index];
                        state->layer = lower;
                        if (state->key.mode || state->key.codes[0] != KC_TRNS) break;
                    }
                }
            }
        }
        state->down = true;
        state->dance_mod = state->dance_chord = false;
        state->pressed_at = timer_read();
        omp_down_mask |= 1u << index;
        omp_last_key = index;
        omp_last_gesture = 0;
        if (!cc_home_view) cc_dirty = true;
        if (state->key.mode == 0) {
            uint16_t code = state->key.codes[0];
            if (omp_macro_code(code) || omp_shortcut_code(code)) omp_tap(code);
            else {
                state->holding = true;
                state->held_code = code;
                omp_key_emit(index, code, true);
            }
        } else if (state->key.mode == 1) {
            const uint16_t code = state->key.codes[0];
            if (IS_MODIFIER_KEYCODE(code)) {
                state->dance_mod = true;
                state->dance_chord = (omp_down_mask & ~(1u << index)) != 0;
                if (state->dance_chord) state->taps = 0;
                state->held_code = code;
                omp_key_emit(index, code, true);
            } else if (code > KC_TRNS && code <= 0xA4u && omp_any_modifier()) {
                // In a physical chord, a normal typing key must not wait
                // until after its modifier has been released.
                state->holding = true;
                state->held_code = code;
                state->taps = 0;
                omp_key_emit(index, code, true);
            }
        } else if (state->key.mode == 2) {
            uint8_t *next = &omp_cycles[state->layer][index];
            for (uint8_t attempt = 0; attempt < 4; ++attempt) {
                uint8_t position = *next;
                *next = (*next + 1u) % 4u;
                if (state->key.codes[position] > KC_TRNS) {
                    omp_tap(state->key.codes[position]);
                    omp_last_gesture = position + 1;
                    break;
                }
            }
        }
    } else {
        if (!state->down) return true;
        state->down = false;
        omp_down_mask &= ~(1u << index);
        if (state->holding) {
            omp_key_emit(index, state->held_code, false);
            state->holding = false;
            state->taps = 0;
        } else if (state->key.mode == 1) {
            if (state->dance_mod) {
                omp_key_emit(index, state->held_code, false);
                state->dance_mod = false;
                if (state->dance_chord) {
                    state->taps = 0;
                    if (!cc_home_view) cc_dirty = true;
                    return true;
                }
            }
            state->released_at = timer_read();
            ++state->taps;
            if (state->taps >= 4) omp_finish_dance(index);
        }
        if (!cc_home_view) cc_dirty = true;
    }
    return true;
}

static void omp_actions_tick(void) {
    if (!omp_enabled) return;
    for (uint8_t index = 0; index < OMP_KEYS; ++index) {
        omp_key_state_t *s = &omp_keys[index];
        if (s->key.mode != 1) continue;
        uint16_t hold_term = index == 11 && s->key.codes[4] == OMP_ACTION_MENU ? 2000u : s->key.term;
        if (s->down && !s->holding && !s->dance_chord && timer_elapsed(s->pressed_at) >= hold_term &&
            s->key.codes[4] > KC_TRNS) {
            if (s->dance_mod) {
                omp_key_emit(index, s->held_code, false);
                s->dance_mod = false;
            }
            s->holding = true;
            s->held_code = s->key.codes[4];
            s->taps = 0;
            if (omp_macro_code(s->held_code) || omp_shortcut_code(s->held_code)) {
                omp_tap(s->held_code);
                s->held_code = KC_NO;
            } else omp_key_emit(index, s->held_code, true);
            omp_last_gesture = 5;
            cc_dirty = true;
        } else if (!s->down && s->taps && timer_elapsed(s->released_at) >= s->key.term) {
            omp_finish_dance(index);
        }
    }
    if (omp_macro_running && omp_macro_sd) {
        const uint32_t seen = cc_sd_play_alive_at();
        if (seen == UINT32_MAX || timer_elapsed32(seen ? seen : omp_macro_sd_started) > 1600u)
            omp_macro_stop();
    }
    if (omp_tap_active) {
        if (timer_elapsed(omp_tap_timer) < omp_tap_hold_ms(omp_tap_active)) return;
        omp_emit(omp_tap_active, false);
        omp_tap_active = 0;
        omp_tap_timer = timer_read();
        return;
    }
    if (timer_elapsed(omp_tap_timer) < 8) return;
    if (omp_tap_head != omp_tap_tail) {
        omp_tap_active = omp_taps[omp_tap_head];
        omp_tap_head = (omp_tap_head + 1u) % ARRAY_SIZE(omp_taps);
        omp_emit(omp_tap_active, true);
        omp_tap_timer = timer_read();
        return;
    }
    if (!omp_macro_running && omp_macro_head != omp_macro_tail) {
        uint16_t next = omp_macro_queue[omp_macro_head];
        omp_macro_head = (omp_macro_head + 1u) % ARRAY_SIZE(omp_macro_queue);
        omp_start_macro(next);
    }
    if (!omp_macro_running && omp_volume_current>=0 && omp_volume_target>=0 && omp_volume_current!=omp_volume_target) {
        if (cc_slider_calibration_active()) {omp_volume_current=omp_volume_target=-1;return;}
        const bool up=omp_volume_target>omp_volume_current;
        omp_tap(up ? KC_VOLU : KC_VOLD);omp_volume_current+=up ? 1 : -1;
        return;
    }
    if (!omp_macro_running || timer_elapsed(omp_macro_timer) < omp_macro_wait) return;
    uint8_t step[3];
    if (omp_macro_deferred) {memcpy(step,omp_deferred_step,3);omp_macro_deferred=false;}
    else if (omp_macro_firmware) {
        if (omp_macro_firmware_position + sizeof(step) > omp_macro_firmware_length) {
            omp_macro_stop();
            return;
        }
        memcpy(step, omp_macro_firmware + omp_macro_firmware_position, sizeof(step));
        omp_macro_firmware_position += sizeof(step);
    } else if (omp_macro_sd) {
        int8_t available = cc_sd_play_next(step);
        if (available < 0) omp_macro_stop();
        if (available <= 0) return;
    } else {
        if (omp_macro_position >= omp_macro_end) {
            omp_macro_stop();
            return;
        }
        memcpy(step, &omp_profile.macro_pool[omp_macro_position], sizeof(step));
        omp_macro_position += sizeof(step);
    }
    uint16_t code = step[1] | ((uint16_t)step[2] << 8);
    if (step[0]==3 && omp_screenshot_down && (omp_screenshot_key(code) || code==225 || code==229 || code==227 || code==231) && timer_elapsed(omp_screenshot_at)<40u) {
        memcpy(omp_deferred_step,step,3);omp_macro_deferred=true;
        omp_macro_timer=timer_read();omp_macro_wait=40u-timer_elapsed(omp_screenshot_at);return;
    }
    {
        bool valid = omp_macro_step_valid(step[0],code);
        bool held = false;
        for (uint8_t i = 0; i < omp_macro_held_count; ++i) {
            held |= omp_macro_held[i] == code;
            if (step[0]==6 && IS_QK_MOMENTARY(code) && IS_QK_MOMENTARY(omp_macro_held[i])) valid=false;
        }
        if (!valid || ((step[0] == 2 || step[0] == 6) && (held || omp_macro_held_count == ARRAY_SIZE(omp_macro_held))) ||
            ((step[0] == 3 || step[0] == 7) && !held)) {
            omp_macro_stop();
            return;
        }
    }
    omp_macro_timer = timer_read();
    omp_macro_wait = 8;
    switch (step[0]) {
        case 1: case 5: omp_tap(code); break;
        case 2: case 6:
            if (omp_macro_held_count < ARRAY_SIZE(omp_macro_held)) {
                omp_macro_held[omp_macro_held_count++] = code;
                omp_emit(code, true);
                if (omp_screenshot_key(code) && omp_screenshot_mods()) {omp_screenshot_down=true;omp_screenshot_at=timer_read();}
            }
            break;
        case 3: case 7:
            for (uint8_t i = 0; i < omp_macro_held_count; ++i) {
                if (omp_macro_held[i] == code) {
                    omp_emit(code, false);
                    if (omp_screenshot_key(code)) omp_screenshot_down=false;
                    omp_macro_held[i] = omp_macro_held[--omp_macro_held_count];
                    break;
                }
            }
            break;
        case 4: omp_macro_wait = code; break;
    }
}

static void omp_layer_changed(void) {
    if (omp_last_layer == cc_active) return;
    omp_last_layer = cc_active;
    omp_volume_current=omp_volume_target=-1;
    omp_slider_reference = -1;
    omp_matrix_override = false;
    omp_brightness_override[0] = omp_brightness_override[1] = 255;
    omp_react(OMP_ZONE_DISPLAY);
    // Pending multi-taps keep the actions captured on their original layer.
}

// Median of three consecutive samples rejects isolated ADC spikes.
static uint16_t omp_slider_median(uint16_t a, uint16_t b, uint16_t c) {
    if (a > b) { uint16_t tmp = a; a = b; b = tmp; }
    if (b > c) { uint16_t tmp = b; b = c; c = tmp; }
    return a > b ? a : b;
}

static uint16_t omp_slider_filter_adc(uint16_t sample, uint16_t previous) {
    const omp_slider_t *slider = omp_enabled ? &omp_profile.layers[cc_active].slider :
        cc_visual_profile_available && omp_profile.layer_count ? &omp_profile.layers[0].slider : NULL;
    const uint16_t minimum = slider ? slider->minimum : 0;
    const uint16_t maximum = slider ? slider->maximum : 1023;
    // 2.5% of calibrated travel (26 counts at full range), at least 4.
    uint16_t band = (maximum - minimum + 39u) / 40u;
    if (band < 4u) band = 4u;
    const uint16_t edge = band / 4u;
    if (sample <= minimum + edge) sample = minimum;
    if (sample >= maximum - edge) sample = maximum;
    const uint16_t delta = sample > previous ? sample - previous : previous - sample;
    if (delta >= band ||
        (sample == minimum && previous > minimum + edge) ||
        (sample == maximum && previous < maximum - edge)) return sample;
    return previous;
}

// A larger logical value follows the physically corrected orientation.
// The existing reverse field is an optional override, including old profiles.
static uint16_t omp_slider_value(uint16_t raw) {
    const omp_slider_t *slider = omp_enabled ? &omp_profile.layers[cc_active].slider :
        cc_visual_profile_available && omp_profile.layer_count ? &omp_profile.layers[0].slider : NULL;
    uint16_t minimum = slider ? slider->minimum : 0;
    uint16_t maximum = slider ? slider->maximum : 1023;
    if (raw < minimum) raw = minimum;
    if (raw > maximum) raw = maximum;
    uint16_t value = (uint32_t)(raw - minimum) * 1023u / (maximum - minimum);
    return slider && slider->reverse ? value : 1023u - value;
}

static void omp_slider_update(int16_t value) {
    const omp_slider_t *slider = &omp_profile.layers[cc_active].slider;
    if (omp_slider_reference < 0) {
        omp_slider_reference = value;
        return;
    }
    if (cc_slider_calibration_active()) {omp_volume_current=omp_volume_target=-1;omp_slider_reference=value;return;}
    const bool volume_forward=slider->low==KC_VOLD && slider->high==KC_VOLU;
    const bool volume_reverse=slider->low==KC_VOLU && slider->high==KC_VOLD;
    if (slider->mode==5 || (slider->mode==1 && (volume_forward || volume_reverse))) {
        omp_volume_update(value,omp_slider_reference,volume_reverse);
        omp_slider_reference=value;return;
    }
    int16_t delta = value - omp_slider_reference;
    const uint8_t deadband = slider->deadband < 26u ? 26u : slider->deadband;
    if (!delta || (delta > -(int16_t)deadband && delta < deadband)) return;
    if (slider->mode >= 2 && slider->mode <= 4) {
        uint8_t brightness = ((uint32_t)value * RGBLIGHT_LIMIT_VAL + 511u) / 1023u;
        if (slider->mode != 3) omp_brightness_override[0] = brightness;
        if (slider->mode != 2) omp_brightness_override[1] = brightness;
        omp_slider_reference = value;
    } else if (slider->mode == 1 && (delta >= slider->step || delta <= -(int16_t)slider->step)) {
        omp_tap(delta > 0 ? slider->high : slider->low);
        omp_slider_reference += delta > 0 ? slider->step : -(int16_t)slider->step;
    }
}
