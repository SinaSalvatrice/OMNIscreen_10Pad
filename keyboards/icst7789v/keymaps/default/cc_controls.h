// QMK Tap Dance + dedicated K0 + dual-mode EC11 controls.
#pragma once
#include "host.h"
#include "usb_device_state.h"

static void cc_release_host_inputs(void);
#include "cc_editor_actions.h"
#include "cc_detect.h"
#include "cc_editor_protocol.h"
#include "cc_via_rgb.h"
#include "cc_editor_visuals.h"
#include "cc_omni_keymap.h"
#include "cc_msc_shortcut.h"
#include "cc_usb_msc.h"

static void cc_clear_eeprom(void) {
    eeprom_update_dword((uint32_t *)(uintptr_t)omp_slot_address(0), 0);
    eeprom_update_dword((uint32_t *)(uintptr_t)omp_slot_address(1), 0);
    eeconfig_init();
    soft_reset_keyboard();
}


// Firmware-owned controls: never trigger a destructive operation without a
// second, explicit press of the same physical key.
// Menu navigation takes precedence over normal QMK keys on every non-layer screen.
static bool cc_on_menu_screen(void) {
    return cc_internal_mode || cc_screen_selection == CC_SCREEN_LAYERS ||
           cc_matrix_test_view || cc_menu_view || cc_help_view || cc_color_view;
}
static uint8_t cc_internal_count(void) {
    return cc_internal_mode == 2 ? 5 : cc_internal_mode == 4 ? 3 : 9;
}
static void cc_internal_step(int8_t delta) {
    if (!cc_internal_mode || cc_internal_mode == 3) return;
    const int8_t count = (int8_t)cc_internal_count();
    int8_t next = (int8_t)cc_internal_selected + delta;
    if (delta == 5 || delta == -5) {
        if (cc_internal_mode != 1 || next < 0 || next >= count) return;
    } else {
        if (next < 0) next = count - 1;
        if (next >= count) next = 0;
    }
    cc_internal_selected = (uint8_t)next;
    cc_dirty = true;
}
static void cc_menu_back(void) {
    cc_internal_confirm = 255;
    if (cc_matrix_test_view) cc_matrix_test_exit();
    else if (cc_internal_mode == 2 || cc_internal_mode == 3 || cc_internal_mode == 4) {
        cc_internal_mode = 1;
        cc_internal_selected = 0;
    } else {
        cc_internal_mode = 0;
        cc_open_home();
    }
    cc_dirty = true;
}
static void cc_switch_source(bool use_app, uint8_t target_layer) {
    if (use_app && !cc_visual_profile_available) return;
    cc_release_host_inputs();
    cc_use_app_profile = use_app && !cc_firmware_override_active;
    omp_enabled = cc_firmware_override_active || (use_app && cc_visual_profile_available);
    cc_ui_config_save();
    if (target_layer >= omp_layer_count()) target_layer = omp_enabled ? omp_profile.default_layer : 1;
    cc_internal_mode = 0;
    cc_activate_layer(target_layer);
    cc_open_home();
}
static void cc_internal_press(uint8_t index) {
    if (!cc_internal_mode || index >= cc_internal_count()) return;
    cc_ui_activity();
    if (cc_internal_confirm != 255) {
        const uint8_t pending = cc_internal_confirm;
        cc_internal_confirm = 255;
        // K9 confirms the highlighted dangerous action, K5 cancels.
        if (index != pending) { cc_dirty = true; return; }
        if (pending == 5) { soft_reset_keyboard(); return; }
        if (pending == 6) { reset_keyboard(); return; }
        if (pending == 7) { cc_clear_eeprom(); return; }
        return;
    }
    cc_internal_selected = index;
    if (cc_internal_mode == 3) {
        cc_menu_back();
    } else if (cc_internal_mode == 4) {
        if (index == 0) cc_switch_source(false, UINT8_MAX);
        else if (index == 1) cc_switch_source(true, UINT8_MAX);
        else cc_menu_back();
    } else if (cc_internal_mode == 2) {
        switch (index) {
            case 0: cc_internal_mode = 0; cc_open_home(); break;
            case 1: cc_internal_mode = 0; cc_open_layer_list(); break;
            case 2: cc_internal_mode = 0; cc_matrix_test_enter(); break;
            case 3:
                cc_display_light_on = !cc_display_light_on;
                cc_display_backlight_apply(cc_backlight_awake);
                break;
            case 4: cc_menu_back(); break;
        }
    } else {
        switch (index) {
            case 0:
                cc_rgb_master_enabled = !cc_rgb_master_enabled;
                omp_light_reaction_mask = 0;
                cc_ui_config_save();
                break;
            case 1: cc_internal_mode = 2; cc_internal_selected = 0; break;
            case 2: cc_internal_mode = 4; cc_internal_selected = cc_use_app_profile ? 1 : 0; break;
            case 3: cc_internal_mode = 0; cc_matrix_test_enter(); break;
            case 4: cc_internal_mode = 3; break;
            case 5: case 6: case 7: cc_internal_confirm = index; break;
            case 8: cc_menu_back(); break;
        }
    }
    cc_dirty = true;
}
static bool cc_ui_menu_key(uint8_t index, bool pressed) {
    if (cc_matrix_test_view) return false; // tester sees raw physical keys
    if (!cc_internal_mode && cc_screen_selection != CC_SCREEN_LAYERS) return false;
    if (!pressed) return true;
    if (index == 4) { cc_menu_back(); return true; }  // K5 back
    if (cc_internal_mode) {
        if (index == 8) { // K9 confirms highlighted item
            cc_internal_press(cc_internal_selected);
            return true;
        }
        if (index == 2) cc_internal_step(-1);       // K3 up
        else if (index == 6) cc_internal_step(1);   // K7 down
        else if (index == 5) cc_internal_step(-5);  // K6 left column
        else if (index == 7) cc_internal_step(5);   // K8 right column
        return true;
    }
    if (index == 8) { cc_activate_layer(cc_preview); cc_open_home(); }
    else if (index == 2 || index == 5) cc_preview = (cc_preview + omp_layer_count() - 1) % omp_layer_count();
    else if (index == 6 || index == 7) cc_preview = (cc_preview + 1) % omp_layer_count();
    cc_dirty = true;
    return true;
}

static bool omp_device_action(uint16_t code, bool pressed) {
    if (code < OMP_ACTION_LAYERS || code > OMP_ACTION_RELEASE_INPUTS) return false;
    if (!pressed || cc_tester_active || code == OMP_ACTION_NONE) return true;
    // Only four protected screens are supported. Legacy app actions no longer
    // inject alternate screens over the physical-key navigation.
    switch (code) {
        case OMP_ACTION_MATRIX:
            cc_release_host_inputs();
            cc_matrix_test_toggle();
            break;
        case OMP_ACTION_LAYERS:
        case OMP_ACTION_NAVIGATION:
            cc_release_host_inputs();
            cc_open_layer_list();
            break;
        case OMP_ACTION_SETTINGS:
        case OMP_ACTION_MENU:
            cc_release_host_inputs();
            cc_internal_mode = 1;
            cc_internal_selected = 0;
            cc_internal_confirm = 255;
            cc_dirty = true;
            break;
        case OMP_ACTION_MASS_STORAGE:
            cc_release_host_inputs();
            cc_msc_requested = true;
            break;
        case OMP_ACTION_RELEASE_INPUTS:
            cc_release_host_inputs();
            break;
        case OMP_ACTION_EEPROM:
            cc_internal_mode = 1;
            cc_internal_selected = 7; // Confirm in Settings; never erase immediately.
            cc_dirty = true;
            break;
        default:
            cc_open_home();
            break;
    }
    omp_screen_invalid = true;
    return true;
}

static void cc_encoder_press_action(void) {
    if (cc_internal_mode) {
        cc_internal_press(cc_internal_selected);
        return;
    }
    if (cc_matrix_test_view) {
        ++cc_detect_encoder_pushes;
        if (!cc_tester_active) cc_matrix_test_exit();
        return;
    }
    if (cc_color_view || cc_help_view) {
        cc_color_view = false;
        cc_help_view = false;
        cc_dirty = true;
        return;
    }
    if (cc_menu_view) {
        switch (cc_menu_selection) {
            case 0: cc_switch_encoder(true); break;
            case 1: cc_switch_encoder(false); break;
            case 2: cc_open_home(); break;
            case 3: cc_matrix_test_enter(); break;
            case 4:
                cc_menu_view = false;
                cc_help_view = true;
                cc_dirty = true;
                break;
            case 5:
                cc_menu_view = false;
                cc_color_view = true;
                cc_dirty = true;
                break;
        }
        return;
    }
    if (cc_screen_selection == CC_SCREEN_LAYERS) {
        cc_activate_layer(cc_preview);
    } else if (omp_enabled) {
        omp_tap(omp_profile.layers[cc_active].keys[10].codes[0]);
    } else {
        uint16_t kc = cc_layers[cc_active].encoder_press;
        if (kc == MS_BTN1) cc_mouse_left_click();
        else if (kc != KC_NO) tap_code16(kc);
    }
}

#include "cc_fixed_gestures.h"

// Immediate fixed modifiers: physical K5=Shift, K9=Ctrl, K10=Alt.
// K9's double-tap is recognized on two clean short Ctrl presses without
// delaying Ctrl in combinations such as Ctrl+C or Ctrl+Shift+Z.
static uint16_t cc_fixed_base_down[ARRAY_SIZE(cc_light_keys)];
static bool cc_k9_down = false;
static bool cc_k9_chord = false;
static bool cc_k9_armed = false;
static bool cc_k9_second = false;
static uint16_t cc_k9_pressed_at = 0;
static uint16_t cc_k9_released_at = 0;

static bool cc_handle_fixed_modifier(uint8_t slot, bool pressed) {
    // When the App profile is active, MEDIA and GAME use their editable
    // K5/K9/K10 actions. A modifier pressed on another layer still releases.
    if (omp_enabled) return false; // App bindings own every key base.
    uint16_t code = pressed ? omp_fixed_base_code(cc_active, cc_light_keys[slot]) :
                              cc_fixed_base_down[slot];
    if (code == KC_NO) return false;
    if (pressed && cc_fixed_base_down[slot]) return true;
    cc_fixed_base_down[slot] = pressed ? code : KC_NO;
    if (code == KC_SPC) {
        if (pressed) register_code(KC_SPC);
        else unregister_code(KC_SPC);
        return true;
    }
    omp_mod_update(omp_mod_mask(code), pressed);
    // Only physical K9 may perform the protected Ctrl double tap.
    // GAME assigns Ctrl to K10 and must never jump to CCSTUDIO on two crouches.
    if (code != KC_LCTL || cc_light_keys[slot] != 8u) return true;

    if (pressed) {
        cc_k9_second = cc_k9_armed && timer_elapsed(cc_k9_released_at) <= CC_K9_DOUBLE_TAP_MS;
        cc_k9_armed = false;
        cc_k9_chord = false;
        cc_k9_down = true;
        cc_k9_pressed_at = timer_read();
    } else {
        cc_k9_down = false;
        const bool clean = !cc_k9_chord && timer_elapsed(cc_k9_pressed_at) <= CC_K9_DOUBLE_TAP_MS;
        if (clean && cc_k9_second) {
            cc_k9_armed = false;
            cc_activate_layer(0);
            cc_display_mode = false;
        } else {
            cc_k9_armed = clean;
            cc_k9_released_at = timer_read();
        }
        cc_k9_second = false;
    }
    return true;
}

void keyboard_post_init_user(void) {
    gpio_set_pin_input_high(ENCODER_SW);
    gpio_set_pin_input_high(K0_SW);
#ifdef RGBLIGHT_ENABLE
    cc_rgb_load(); // 30 matrix LEDs, followed by unchanged 43 Frame LEDs.
#endif
    omp_load();
    cc_visual_profile_available = omp_enabled;
    cc_ui_config_load();
    if (cc_firmware_override_active) cc_use_app_profile = false;
    else if (!cc_use_app_profile) omp_enabled = false;
    cc_active = omp_enabled ? omp_profile.default_layer : 1;
    cc_previous = cc_active; // No previous layer exists until a real change.
    cc_preview = cc_active;
    layer_move(cc_active);
    cc_display_mode = false;
    cc_home_view = false; // Active layer map at every startup.
    cc_screen_selection = CC_SCREEN_DETAILS;
    lcd_init(); // Known-good GPIO bootstrap then QMK HW SPI.
    cc_sd_start_worker();
    cc_display_backlight_init();
    cc_adxl_init(); // No I2C pin ownership unless enabled after matrix relocation.
    cc_dirty = true;
}

static bool cc_button_update(cc_button_t *button, pin_t pin) {
    const bool raw = gpio_read_pin(pin);
    if (raw != button->sample) {
        button->sample = raw;
        button->changed = timer_read();
    }
    if (button->sample == button->stable || timer_elapsed(button->changed) < CC_DEBOUNCE_MS) return false;
    button->stable = button->sample;
    return true;
}


static void cc_k0_update(bool changed) {
    if (changed) {
        cc_ui_activity();
        if (!cc_k0.stable) {
            cc_k0_pressed = timer_read();
            cc_k0_held = false;
        } else if (!cc_k0_held) {
            ++cc_k0_tap_count;
            cc_k0_released = timer_read();
            if (cc_k0_tap_count >= 3) {
                cc_k0_tap_count = 0;
                cc_release_host_inputs();
                cc_matrix_test_toggle();
            }
        }
    }
    if (!cc_k0.stable && !cc_k0_held &&
        timer_elapsed(cc_k0_pressed) >= CC_K0_HOLD_MS) {
        cc_k0_held = true;
        cc_k0_tap_count = 0;
        cc_release_host_inputs();
        if (cc_matrix_test_view) cc_matrix_test_exit();
        // K0 long-press opens the protected firmware system settings.
        // Do not change the active typing layer.
        cc_internal_mode = 1;
        cc_internal_selected = 0;
        cc_internal_confirm = 255;
        cc_internal_skip_k0_release = true;
        cc_dirty = true;
    }
    if (cc_k0.stable && cc_k0_tap_count &&
        timer_elapsed(cc_k0_released) >= CC_K0_TAPS_MS) {
        const uint8_t taps = cc_k0_tap_count;
        cc_k0_tap_count = 0;
        if (taps == 2) cc_open_home();
        else if (cc_matrix_test_view) cc_matrix_test_exit();
        // One tap does not change modes; the active map stays visible.
    }
}

// A GPIO button press retains ownership until release, even if its action
// opens a menu and releases all host inputs in the meantime.
static uint8_t cc_profile_aux_owned;
static bool cc_profile_button_event(uint8_t index, bool pressed) {
    const uint8_t mask = 1u << (index - 10u);
    if (!pressed && (cc_profile_aux_owned & mask)) {
        cc_profile_aux_owned &= ~mask;
        if (omp_keys[index].down) omp_key_event(index, false);
        return true;
    }
    if (!omp_enabled || cc_on_menu_screen()) return false;
    if (pressed) cc_profile_aux_owned |= mask;
    omp_key_event(index, pressed);
    return true;
}

static void cc_encoder_button_action(void) {
    const bool pressed = !cc_encoder_button.stable;
    if (!pressed && cc_text_select_down) {
        cc_user_encoder_push(false); // Release the original standalone TEXT owner.
        return;
    }
    if (cc_profile_button_event(10, pressed)) return;
    if (cc_internal_mode) {
        if (!pressed) cc_internal_press(cc_internal_selected);
        return;
    }
    if (cc_screen_selection == CC_SCREEN_LAYERS) {
        if (!pressed) cc_activate_layer(cc_preview);
        return;
    }
    // Standalone NAV/TEXT press+turn functions need the press immediately.
    if (cc_user_encoder_push(pressed)) return;
    if (!pressed) cc_encoder_press_action();
}

// Physical safety behavior precedes whatever VIA assigned at that matrix cell.
bool process_record_user(uint16_t keycode, keyrecord_t *record) {
    (void)keycode;
    const uint8_t row = record->event.key.row;
    const uint8_t col = record->event.key.col;
    if (cc_matrix_test_view) {
        cc_matrix_test_record(row, col, record->event.pressed);
        return false;
    }
    if (cc_k9_down && record->event.pressed && !(row == 2 && col == 1)) {
        cc_k9_chord = true;
    }
    for (uint8_t i = 0; i < CC_KEY_COUNT; ++i) {
        if (cc_matrix_row[i] == row && cc_matrix_col[i] == col) {
            if (record->event.pressed) cc_last_key = i;
            else if (cc_last_key == i) cc_last_key = 255;
            cc_dirty = true;
            break;
        }
    }
    return true; // QMK/VIA dynamic keymap, macros and lighting keys.
}

layer_state_t layer_state_set_user(layer_state_t state) {
    const uint8_t highest = get_highest_layer(state);
    if (highest < omp_layer_count() && cc_active != highest) {
        cc_user_layer_change(cc_active, highest);
        cc_previous = cc_active;
        cc_active = highest;
        cc_preview = highest;
        cc_home_view = false;
        cc_dirty = true;
    }
    omp_layer_changed();
    return state;
}

enum { CC_LIGHT_K5 = 1u, CC_LIGHT_K9 = 2u, CC_LIGHT_K10 = 4u };
static uint8_t cc_light_pending, cc_light_suppressed;
static bool cc_light_push_active, cc_light_turn_release;

static bool cc_light_action(bool push, bool clockwise) {
    if (omp_enabled) return false; // No reserved chords in the App profile.
    uint8_t keys = 0;
    for (uint8_t i = 0; i < ARRAY_SIZE(cc_light_keys); ++i) {
        const uint8_t key = cc_light_keys[i];
        if (matrix_get_row(cc_matrix_row[key]) & (1u << cc_matrix_col[key])) keys |= 1u << i;
    }
    if (!(keys & CC_LIGHT_K9) || !(keys & (CC_LIGHT_K5 | CC_LIGHT_K10))) return false;
    cc_fixed_cancel_except(UINT8_MAX);
    cc_light_suppressed |= cc_light_pending & keys;
    cc_light_pending &= ~keys;
    cc_k9_chord = true;
    cc_k9_armed = false;
    cc_k9_second = false;
    if (keys == (CC_LIGHT_K5 | CC_LIGHT_K9)) {
        if (push) cc_display_light_on = !cc_display_light_on;
        else cc_display_level = cc_adjust_level(cc_display_level, clockwise);
        cc_ui_activity();
        cc_display_backlight_apply(true);
    } else if (keys == (CC_LIGHT_K9 | CC_LIGHT_K10)) {
        if (push) cc_rgb_master_enabled = !cc_rgb_master_enabled;
        else cc_led_level = cc_adjust_level(cc_led_level, clockwise);
        rgblight_driver.flush();
        cc_main_dirty = cc_frame_dirty = true;
        cc_dirty = true;
    }
    return true;
}

static bool cc_light_encoder_push(void) {
    if (cc_encoder_button.stable) {
        const bool consumed = cc_light_push_active;
        cc_light_push_active = false;
        return consumed;
    }
    cc_light_push_active = cc_k0.stable && cc_light_action(true, false);
    return cc_light_push_active;
}

// Reset both OmniPad's reference counts and QMK's reports on USB transitions.
#define CC_USB_SETTLE_MS 180u
static bool cc_usb_input_ready;
static uint32_t cc_usb_configured_at;
static matrix_row_t cc_usb_ignored[MATRIX_ROWS];
static bool cc_usb_ignore_k0, cc_usb_ignore_push;
static bool cc_panic_latched, cc_panic_feedback;
static uint32_t cc_panic_at;

static void cc_release_host_inputs(void) {
    cc_text_select_release();
    omp_release_all();
    memset(omp_held_refs, 0, sizeof(omp_held_refs));
    memset(cc_fixed_base_down, 0, sizeof(cc_fixed_base_down));
    memset(cc_td, 0, sizeof(cc_td));
    cc_k9_down = cc_k9_armed = cc_k9_second = false;
    cc_nav_alt_down = cc_enc_down = cc_enc_moved = false;
    cc_light_suppressed |= cc_light_pending;
    cc_light_pending = 0;
#ifndef NO_ACTION_ONESHOT
    clear_oneshot_mods();
    clear_oneshot_locked_mods();
#endif
    clear_keyboard();
    if (usb_device_state_get_configure_state() == USB_DEVICE_STATE_CONFIGURED) {
        report_keyboard_t neutral = {0};
        host_keyboard_send(&neutral);
#ifdef NKRO_ENABLE
        if (host_can_send_nkro()) {
            report_nkro_t neutral_nkro = {0};
            host_nkro_send(&neutral_nkro);
        }
#endif
    }
}

// Physical K5 + K9 + K10: independent of layer, profile and gesture bindings.
static bool cc_panic_tick(void) {
    if (omp_enabled) return false; // K5+K9+K10 remain ordinary user keys.
    bool all = true, any = false;
    for (uint8_t i = 0; i < ARRAY_SIZE(cc_light_keys); ++i) {
        const uint8_t key = cc_light_keys[i];
        const bool down = matrix_is_on(cc_matrix_row[key], cc_matrix_col[key]);
        all &= down;
        any |= down;
    }
    if (!cc_panic_latched && all) {
        cc_panic_latched = true;
        cc_panic_feedback = true;
        cc_release_host_inputs();
        cc_text_select_down = false;
        memset(cc_fixed, 0, sizeof(cc_fixed));
        cc_light_suppressed = 0;
        cc_light_push_active = cc_light_turn_release = false;
        cc_msc_requested = cc_msc_k10_reserved = cc_msc_combo = false;
        cc_k0_tap_count = 0;
        cc_macro_recording = false;
        cc_macro_playing = false;
        cc_slider_valid = false;
        cc_last_key = 255;
        for (uint8_t row = 0; row < MATRIX_ROWS; ++row)
            cc_usb_ignored[row] = matrix_get_row(row);
        cc_msc_screen("TASTEN GELOEST", "ALLE TASTEN FREIGEGEBEN", "K5 + K9 + K10 LOSLASSEN");
        cc_panic_at = timer_read32();
        cc_dirty = true;
    }
    if (!cc_panic_latched) return false;
    if (!any) {
        cc_panic_latched = false;
        cc_usb_ignore_k0 = !cc_k0.stable || !gpio_read_pin(K0_SW);
        cc_usb_ignore_push = !cc_encoder_button.stable || !gpio_read_pin(ENCODER_SW);
        cc_k0_held = cc_usb_ignore_k0;
        cc_slider_valid = false;
        cc_panic_at = timer_read32();
    }
    return true;
}

void notify_usb_device_state_change_user(struct usb_device_state state) {
    static usb_configure_state_t previous;
    if (state.configure_state == previous) return;
    previous = state.configure_state;
    cc_usb_input_ready = false;
    cc_panic_latched = cc_panic_feedback = false;
    cc_usb_configured_at = timer_read32();
}

static bool cc_usb_input_tick(void) {
    if (cc_usb_input_ready) return true;
    if (usb_device_state_get_configure_state() != USB_DEVICE_STATE_CONFIGURED ||
        timer_elapsed32(cc_usb_configured_at) < CC_USB_SETTLE_MS) return false;
    cc_release_host_inputs();
    cc_text_select_down = false;
    memset(cc_fixed, 0, sizeof(cc_fixed));
    cc_light_suppressed = 0;
    cc_light_push_active = cc_light_turn_release = false;
    cc_msc_requested = cc_msc_k10_reserved = cc_msc_combo = false;
    for (uint8_t row = 0; row < MATRIX_ROWS; ++row) cc_usb_ignored[row] = matrix_get_row(row);
    cc_usb_ignore_k0 = !cc_k0.stable || !gpio_read_pin(K0_SW);
    cc_usb_ignore_push = !cc_encoder_button.stable || !gpio_read_pin(ENCODER_SW);
    cc_k0_tap_count = 0;
    cc_k0_held = cc_usb_ignore_k0;
    cc_slider_valid = false;
    cc_usb_input_ready = true;
    return true;
}

void matrix_scan_user(void) {
    static bool combo_latched;
    bool k0_changed = cc_button_update(&cc_k0, K0_SW);
    bool encoder_changed = cc_button_update(&cc_encoder_button, ENCODER_SW);
    if (!cc_usb_input_tick()) return;
    if (cc_panic_tick()) { combo_latched = false; return; }
    if (cc_usb_ignore_k0 || cc_usb_ignore_push) {
        if (cc_k0.stable && gpio_read_pin(K0_SW)) {
            if (cc_usb_ignore_k0) k0_changed = false;
            cc_usb_ignore_k0 = false;
        }
        if (cc_encoder_button.stable && gpio_read_pin(ENCODER_SW)) {
            if (cc_usb_ignore_push) encoder_changed = false;
            cc_usb_ignore_push = false;
        }
        if (cc_usb_ignore_k0 || cc_usb_ignore_push) return;
    }
    const matrix_row_t k10_mask = (matrix_row_t)1u << cc_matrix_col[9];
    if (!(cc_usb_ignored[cc_matrix_row[9]] & k10_mask) &&
        cc_msc_shortcut(!cc_k0.stable, !cc_encoder_button.stable)) return;
    const bool lighting_push = encoder_changed && cc_light_encoder_push();
    if ((k0_changed && !cc_k0.stable) || (encoder_changed && !cc_encoder_button.stable))
        cc_fixed_cancel_except(UINT8_MAX);
    if (k0_changed) {
        cc_tester_record(CC_SIGNAL_K0, 0, !cc_k0.stable);
        if (!cc_k0.stable) {
            cc_live_presses |= 1u << 11;
            cc_next_trigger(CC_NEXT_K0);
            omp_react(OMP_ZONE_K0);
        }
    }
    if (encoder_changed) {
        cc_tester_record(CC_SIGNAL_ENCODER_PUSH, 0, !cc_encoder_button.stable);
        if (!cc_encoder_button.stable) {
            cc_live_presses |= 1u << 10;
            if (!lighting_push) {
                cc_next_trigger(CC_NEXT_ENCODER_PUSH);
                omp_react(OMP_ZONE_ENCODER);
            }
        }
    }
    if (omp_enabled) {
        if (k0_changed && !cc_profile_button_event(11, !cc_k0.stable) && cc_k0.stable) {
            if (cc_internal_mode) cc_menu_back();
            else if (cc_matrix_test_view) cc_matrix_test_exit();
            else cc_open_home();
        }
        if (encoder_changed) cc_encoder_button_action();
        return;
    }
    if (!cc_k0.stable && !cc_encoder_button.stable && !cc_light_push_active) {
        if (!combo_latched) {
            combo_latched = true;
            cc_release_host_inputs();
            cc_k0_tap_count = 0; cc_k0_held = true;
            cc_internal_mode = 1;
            cc_internal_selected = 0;
            cc_internal_confirm = 255;
            cc_menu_view = cc_color_view = cc_help_view = false;
            cc_ui_activity();
            cc_dirty = true;
        }
        return;
    }
    if (combo_latched) {
        if (cc_k0.stable && cc_encoder_button.stable) combo_latched = false;
        return;
    }
    if (cc_internal_mode) {
        if (k0_changed && cc_k0.stable) {
            if (cc_internal_skip_k0_release) {
                cc_internal_skip_k0_release = false;
            } else {
                cc_menu_back();
            }
        }
        if (encoder_changed) cc_user_encoder_push(!cc_encoder_button.stable);
        return;
    }
    if (cc_eeprom_confirm) {
        if (k0_changed && cc_k0.stable) {cc_eeprom_confirm = false; cc_dirty = true;}
        if (encoder_changed && !cc_encoder_button.stable && cc_eeprom_confirm_visible)
            cc_clear_eeprom();
        return;
    }
    cc_k0_update(k0_changed);
    if (encoder_changed && !lighting_push) cc_encoder_button_action();
}

static bool cc_encoder_rotate(bool clockwise) {
    cc_fixed_cancel_except(UINT8_MAX);
    cc_light_turn_release = cc_k0.stable && cc_light_action(false, clockwise);
    if (cc_light_turn_release) return false;
    if (cc_matrix_test_view) {
        cc_tester_record(CC_SIGNAL_ENCODER_TURN, clockwise, 0);
        if (clockwise) ++cc_detect_clockwise;
        else ++cc_detect_counterclockwise;
        return false; // Never emit encoder host actions during diagnosis.
    }
    // Menus own the encoder exclusively, even with an app profile loaded.
    if (!cc_internal_mode && cc_screen_selection != CC_SCREEN_LAYERS && !cc_menu_view)
        { cc_next_trigger(CC_NEXT_ENCODER_TURN); omp_react(OMP_ZONE_ENCODER); }
    if (cc_internal_mode) {
        cc_internal_step(clockwise ? 1 : -1);
    } else if (cc_menu_view) {
        cc_menu_selection = (cc_menu_selection + (clockwise ? 1 : 5)) % 6;
        cc_dirty = true;
    } else if (cc_screen_selection == CC_SCREEN_LAYERS) {
        if (cc_help_view || cc_color_view) return false;
        cc_preview = (cc_preview + (clockwise ? 1 : omp_layer_count() - 1)) %
                     omp_layer_count();
        cc_home_view = false;
        cc_dirty = true;
    } else if (cc_user_encoder_turn(clockwise)) {
        return false;
    } else if (omp_enabled) {
        omp_tap(omp_profile.layers[cc_active].encoders[clockwise ? 1 : 0]);
        return false;
    } else {
        // Factory encoder never executes stale VIA-EEPROM mappings.
        uint16_t code = clockwise ? cc_layers[cc_active].encoder_cw : cc_layers[cc_active].encoder_ccw;
        if (code != KC_NO && code != KC_TRNS) tap_code16(code);
        return false;
    }
    return false;
}

static bool cc_matrix_key_event(uint8_t row, uint8_t col, bool pressed) {
    if (pressed) cc_ui_activity();
    if (cc_k9_down && pressed && !(row == 2 && col == 1))
        cc_k9_chord = true;
    if (cc_nav_alt_down && pressed) {
        unregister_code(KC_LALT);
        cc_nav_alt_down = false;
    }
    if (cc_matrix_test_view && !cc_internal_mode) {
        cc_matrix_test_record(row, col, pressed);
        return false;
    }
    for (uint8_t i = 0; i < CC_KEY_COUNT; ++i) {
        if (cc_matrix_row[i] != row || cc_matrix_col[i] != col) continue;
        // Display feedback follows physical edges, including the early
        // owner-release path below. No later key event is needed to clear it.
        if (pressed) cc_last_key = i;
        else if (cc_last_key == i) cc_last_key = 255;
        if (!cc_home_view) cc_dirty = true;
        // Release the binding captured on key-down, even if its momentary
        // target has a fixed modifier or a system screen now owns the input.
        if (!pressed && omp_enabled && omp_keys[i].down) {
            omp_key_event(i, false);
            return false;
        }
        if (cc_ui_menu_key(i, pressed)) return false;
        if (pressed) {
            cc_next_trigger(CC_NEXT_KEY);
            omp_react(OMP_ZONE_KEYS);
        }
        if (cc_special_key(i, pressed)) return false;
        if (pressed && !cc_on_menu_screen()) {
            const omp_key_t *binding = cc_fixed_binding(i);
            if (binding) {
                if (i == 8) cc_k9_armed = false;
                for (uint8_t slot = 0; slot < ARRAY_SIZE(cc_light_keys); ++slot) {
                    if (cc_light_keys[slot] != i) continue;
                    cc_fixed_press(slot, binding);
                    return false;
                }
            }
        }
        // Pending light-chord keys can replay a press and its release here.
        for (uint8_t slot = 0; slot < ARRAY_SIZE(cc_light_keys); ++slot) {
            if (cc_light_keys[slot] == i && cc_handle_fixed_modifier(slot, pressed)) return false;
        }
        if (omp_enabled) {
            // Exactly one gesture engine can own an event. The former
            // ordering sent K1-K8 through cc_td_event and silently
            // bypassed saved OmniPad Tap Dance / multi-slot actions.
            omp_key_event(i, pressed);
            return false;
        }
        if (cc_td_event(i, pressed)) return false;
        // All other keys also use the factory map, never stale VIA EEPROM.
        if (!omp_enabled) {
            const uint16_t factory_code = cc_layers[cc_active].taps[i];
            if (factory_code != KC_NO && factory_code != KC_TRNS) {
                if (omp_shortcut_code(factory_code)) {
                    if (pressed) tap_code16(factory_code);
                } else if (pressed) register_code16(factory_code);
                else unregister_code16(factory_code);
            }
            return false;
        }
        break;
    }
    return true;
}

static bool cc_light_immediate_modifier(uint8_t key) {
    if (cc_on_menu_screen()) return false;
    if (omp_enabled) return true; // All configured holds start on physical press.
    // MEDIA/GAME override the legacy fixed base at these positions.
    if (omp_enabled && (cc_active == 7u || cc_active == CC_GAME_LAYER ||
                        !omp_fixed_base_code(cc_active, key))) {
        const omp_key_t *binding = &omp_profile.layers[cc_active].keys[key];
        if ((binding->mode == 0 && IS_QK_MOMENTARY(binding->codes[0])) ||
            (binding->mode == 1 && IS_QK_MOMENTARY(binding->codes[4]))) return true;
    }
    if (cc_active == CC_MACRO_LAYER || cc_active == CC_RGB_LAYER) return false;
    if (cc_fixed_binding(key)) return true;
    if (key == 4) return true; // K5 keeps its normal, immediate Shift behavior.
    if (key == 8) return cc_active != CC_TEXT_LAYER && cc_active != 4;
    return cc_active != CC_TEXT_LAYER && (cc_active != 4 || omp_enabled);
}

static bool cc_route_matrix_key(uint8_t row, uint8_t col, bool pressed) {
    if (cc_msc_reserve_matrix_key(row, col, pressed)) return false;
    for (uint8_t i = 0; i < CC_KEY_COUNT; ++i) {
        if (cc_matrix_row[i] == row && cc_matrix_col[i] == col && pressed) {
            cc_live_presses |= 1u << i;
            cc_fixed_cancel_except(i);
            break;
        }
    }
    for (uint8_t i = 0; i < ARRAY_SIZE(cc_light_keys); ++i) {
        const uint8_t key = cc_light_keys[i];
        if (cc_matrix_row[key] != row || cc_matrix_col[key] != col) continue;
        const uint8_t mask = 1u << i;
        if (!pressed && cc_fixed_release(i)) {
            cc_last_key = 255;
            cc_dirty = true;
            return false;
        }
        if (!pressed && cc_handle_fixed_modifier(i, false)) {
            cc_last_key = 255;
            cc_dirty = true;
            return false;
        }
        if (!pressed && (cc_light_suppressed & mask)) {
            cc_light_suppressed &= ~mask;
            return false;
        }
        if (!pressed && (cc_light_pending & mask)) {
            cc_light_pending &= ~mask;
            const bool text_key = cc_active == CC_TEXT_LAYER &&
                                  (key == 8 || (key == 9 && !omp_enabled)) &&
                                  !cc_on_menu_screen();
            cc_matrix_key_event(row, col, true);
            if (text_key) wait_ms(8);
            cc_matrix_key_event(row, col, false);
            return false;
        }
        // Delay alternate actions such as Space, macro recording and screenshots
        // until release, so holding the chord cannot run them by accident.
        if (pressed && !cc_matrix_test_view && !cc_light_immediate_modifier(key)) {
            cc_light_pending |= mask;
            return false;
        }
        return cc_matrix_key_event(row, col, pressed);
    }
    if (pressed && cc_light_pending) {
        for (uint8_t i = 0; i < ARRAY_SIZE(cc_light_keys); ++i) {
            const uint8_t key = cc_light_keys[i];
            if (cc_light_pending & (1u << i))
                cc_matrix_key_event(cc_matrix_row[key], cc_matrix_col[key], true);
        }
        cc_light_pending = 0;
    }
    return cc_matrix_key_event(row, col, pressed);
}

// Encoder-map events must reach the protected controls before any host actions.
bool pre_process_record_user(uint16_t keycode, keyrecord_t *record) {
    (void)keycode;
    if (!cc_usb_input_ready && (IS_KEYEVENT(record->event) || IS_ENCODEREVENT(record->event))) return false;
    if (IS_KEYEVENT(record->event)) {
        uint8_t row = record->event.key.row, col = record->event.key.col;
        matrix_row_t mask = (matrix_row_t)1u << col;
        if (cc_panic_latched) {
            if (record->event.pressed) cc_usb_ignored[row] |= mask;
            else cc_usb_ignored[row] &= ~mask;
            return false;
        }
        if (cc_usb_ignored[row] & mask) {
            if (!record->event.pressed) cc_usb_ignored[row] &= ~mask;
            return false;
        }
        return cc_route_matrix_key(row, col, record->event.pressed);
    }
    if (!IS_ENCODEREVENT(record->event)) return true;
    if (cc_panic_latched) return false;
    if (!record->event.pressed) {
        if (cc_light_turn_release) {
            cc_light_turn_release = false;
            return false;
        }
        if (cc_internal_mode || cc_active == CC_NAV_LAYER ||
            cc_active == CC_TEXT_LAYER || cc_active == CC_RGB_LAYER ||
            cc_active == CC_MACRO_LAYER) return false;
        return !omp_enabled && !cc_matrix_test_view && !cc_display_mode && !cc_menu_view;
    }
    return cc_encoder_rotate(record->event.key.row == KEYLOC_ENCODER_CW);
}

// CC Studio analog slider (GP28): relative Ctrl+Numpad+/− zoom.
// Movement is quantized around the last position, never jumps at startup.
static int16_t cc_zoom_reference = -1;
static uint8_t cc_zoom_layer = 255;
static void cc_zoom_slider_update(int16_t sample) {
    if (sample < 0) return;
    if (cc_zoom_layer != cc_active) { cc_zoom_layer = cc_active; cc_zoom_reference = -1; }
    if (cc_zoom_reference < 0) { cc_zoom_reference = sample; return; }
    if (cc_active==CC_MEDIA_LAYER) {
        omp_volume_update(sample,cc_zoom_reference,false);
        cc_zoom_reference=sample;return;
    }
    // 64 ADC units plus upstream 2.5% noise filter; cap burst at 3 steps.
    for (uint8_t steps = 0; steps < 3; ++steps) {
        const int16_t delta = sample - cc_zoom_reference;
        if (delta < 64 && delta > -64) break;
        const bool upward = delta > 0;
        cc_zoom_reference += upward ? 64 : -64;
        switch (cc_active) {
            case 0: case 1: case 2: case 4:
                tap_code16(upward ? LCTL(KC_PPLS) : LCTL(KC_PMNS));
                break;
            case 3:
                tap_code16(upward ? MS_WHLU : MS_WHLD);
                break;
            case CC_MEDIA_LAYER:
                tap_code16(upward ? KC_VOLU : KC_VOLD);
                break;
            case CC_RGB_LAYER:
                cc_rgb_key(upward ? 6 : 5);
                break;
            default: break;
        }
    }
}

void housekeeping_task_user(void) {
    if (!cc_usb_input_ready || cc_panic_latched) return;
    if (cc_panic_feedback && timer_elapsed32(cc_panic_at) >= 1200u) {
        cc_panic_feedback = false;
        cc_display_backlight_apply(cc_backlight_awake);
        cc_dirty = true;
    }
    if (cc_msc_requested) {
        cc_msc_requested = false;
        cc_msc_run();
    }
    static uint8_t previous_layer = UINT8_MAX;
    if (previous_layer != cc_active) {
        if (previous_layer != UINT8_MAX) cc_next_trigger(CC_NEXT_LAYER);
        previous_layer = cc_active;
    }
    cc_td_tick();
    cc_nav_alt_tick();
    cc_ui_timeout_tick();
    if (cc_eeprom_confirm && timer_elapsed(cc_eeprom_confirm_at) >= 15000u) {
        cc_eeprom_confirm = false;
        cc_dirty = true;
    }
    if (cc_matrix_test_view) {
        cc_tester_sample_matrix();
        cc_adxl_poll(); // Slow bounded I2C reads; never in the normal key path.
        if (cc_adxl.changed) cc_dirty = true;
#if CC_PCF8575_MATRIX
        const bool online = cc_pcf8575_online();
        if (online != cc_pcf_last_online) {
            cc_pcf_last_online = online;
            if (online) cc_tester_record(CC_SIGNAL_PCF, 0, 0);
            cc_matrix_full_redraw = true;
            cc_dirty = true;
        }
#endif
    }
#ifdef RGBLIGHT_ENABLE
    static bool qmk_suspended;
    static bool master_was_on = true;
    if (omp_preview_active && (cc_matrix_test_view || timer_elapsed(omp_preview_at) >= OMP_LED_PREVIEW_MS))
        omp_preview_active = false;
    const bool live_preview = cc_live_preview_enabled();
    const bool own_leds = live_preview || omp_preview_active || cc_visual_profile_available ||
        cc_next_active();
    if (own_leds || !cc_rgb_master_enabled) {
        rgblight_timer_disable();
        qmk_suspended = true;
    } else if (qmk_suspended) {
        rgblight_timer_enable();
        rgblight_sethsv_noeeprom(rgblight_get_hue(), rgblight_get_sat(), rgblight_get_val());
        cc_main_dirty = cc_frame_dirty = true;
        qmk_suspended = false;
    }
    if (!cc_rgb_master_enabled) {
        if (master_was_on) {
            rgblight_driver.set_color_all(0, 0, 0);
            rgblight_driver.flush();
        }
    } else if (!cc_tester_preview_leds()) {
        if (live_preview) cc_live_draw();
        else if (own_leds) omp_lighting_tick(omp_preview_active);
        else cc_rgb_tick();
    }
    master_was_on = cc_rgb_master_enabled;
#endif
    cc_fixed_tick();
    omp_actions_tick();
    if (cc_matrix_test_view && omp_enabled && omp_down_mask) omp_release_all();
    if (timer_elapsed(cc_slider_last_sample) >= 35) {
        static uint16_t samples[3];
        static uint8_t sample_count = 0, sample_index = 0;
        static uint8_t slider_layer = UINT8_MAX;
        cc_slider_last_sample = timer_read();
        const int16_t sample = analogReadPin(SLIDER_ADC_PIN);
        if (sample >= 0) {
            samples[sample_index] = (uint16_t)sample;
            sample_index = (sample_index + 1u) % 3u;
            if (sample_count < 3u) ++sample_count;
            if (sample_count == 3u) {
                const uint16_t median = omp_slider_median(samples[0], samples[1], samples[2]);
                cc_slider_adc = median;
                const uint16_t previous_raw = cc_slider_raw;
                const uint16_t previous_pct = cc_slider_pct;
                const bool same_layer = slider_layer == cc_active;
                const bool was_valid = cc_slider_valid;
                cc_slider_raw = was_valid && same_layer ? omp_slider_filter_adc(median, previous_raw) :
                               omp_slider_filter_adc(median, median);
                const uint16_t value = omp_slider_value(cc_slider_raw);
                cc_slider_pct = ((uint32_t)value * 100u + 511u) / 1023u;
                if (was_valid && same_layer && cc_slider_raw != previous_raw && cc_slider_pct != previous_pct) {
                    cc_next_trigger(CC_NEXT_SLIDER);
                    omp_react(OMP_ZONE_SLIDER);
                }
                cc_slider_valid = true;
                slider_layer = cc_active;
                if (cc_matrix_test_view || cc_custom_screen_selected()) {
                    if (cc_slider_pct != previous_pct) cc_dirty = true;
                }
                if (cc_slider_calibration_active()) {
                    omp_volume_current=omp_volume_target=-1;
                    omp_slider_reference=value;cc_zoom_reference=value;
                } else if (!cc_matrix_test_view && !cc_menu_view) {
                    if (!was_valid || !same_layer) {
                        omp_slider_reference = value;
                        cc_zoom_reference = value;
                        cc_zoom_layer = cc_active;
                    } else if (omp_enabled) omp_slider_update(value);
                    else cc_zoom_slider_update(value);
                }
            }
        } else {
            cc_slider_valid = false;
            sample_count = sample_index = 0;
        }
    }
    if (cc_tester_output && (!cc_matrix_test_view || timer_elapsed(cc_tester_output_at) >= 1800)) {
        cc_tester_output = 0;
        cc_matrix_full_redraw = true;
        cc_dirty = true;
    }
    if (!cc_matrix_test_view) cc_tester_active = false;
    cc_tester_sample();
    static uint32_t names_drawn;
    uint32_t names_ready = cc_sd_name_generation();
    if (names_ready != names_drawn) { names_drawn = names_ready; cc_dirty = true; }
    if (!cc_panic_feedback && cc_dirty && timer_elapsed(cc_last_draw) >= 35 && !omp_display_waits_for_input() && !cc_fixed_waiting()) {
        if (cc_msc_combo && !cc_msc_combo_done) {
            cc_msc_screen("MASSENSPEICHER", "K0 + K10 WEITER HALTEN", "SD-KARTE WIRD FREIGEGEBEN");
            cc_dirty = false;
            cc_last_draw = timer_read();
        } else cc_redraw();
    }
}
