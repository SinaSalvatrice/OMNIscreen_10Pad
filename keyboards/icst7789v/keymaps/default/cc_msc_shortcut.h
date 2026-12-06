// The MSC gesture observes the debounced matrix independently of key actions.
#pragma once
#define CC_MSC_HOLD_MS 2000u

static bool cc_on_menu_screen(void);
static bool cc_msc_requested;
static bool cc_msc_k10_reserved;
static bool cc_msc_combo;
static bool cc_msc_combo_done;
static uint32_t cc_msc_combo_at;

static bool cc_msc_available(void) {
    // K10 can join K0 even if K0 alone already opened the system menu.
    return !omp_enabled && !cc_eeprom_confirm && !cc_matrix_test_view &&
           (!cc_on_menu_screen() || (cc_internal_mode == 1 && cc_internal_skip_k0_release));
}

static bool cc_msc_reserve_matrix_key(uint8_t row, uint8_t col, bool pressed) {
    if (omp_enabled) return false;
    if (row != cc_matrix_row[9] || col != cc_matrix_col[9]) return false;
    if (pressed && !gpio_read_pin(K0_SW) && gpio_read_pin(ENCODER_SW) && cc_msc_available())
        cc_msc_k10_reserved = true;
    if (!cc_msc_k10_reserved) return false;
    if (!pressed) cc_msc_k10_reserved = false;
    return true;
}

static bool cc_msc_shortcut(bool k0_down, bool encoder_down) {
    if (omp_enabled) return false;
    const bool k10_down = matrix_is_on(cc_matrix_row[9], cc_matrix_col[9]);
    if (!cc_msc_combo && (!k0_down || !k10_down || encoder_down || !cc_msc_available())) return false;
    if (!cc_msc_combo) {
        cc_msc_combo = true;
        cc_msc_combo_done = false;
        cc_msc_combo_at = timer_read32();
        cc_k0_tap_count = 0;
        cc_k0_held = true;
        cc_ui_activity();
        cc_dirty = true;
    }
    if (!k0_down || !k10_down || encoder_down) {
        if (!cc_msc_combo_done) {
            cc_display_backlight_apply(cc_backlight_awake);
            cc_dirty = true;
        }
        cc_msc_combo_done = true;
    }
    if (!cc_msc_combo_done && timer_elapsed32(cc_msc_combo_at) >= CC_MSC_HOLD_MS) {
        cc_msc_requested = true;
        cc_msc_combo_done = true;
    }
    if (!k0_down && !k10_down) {
        cc_msc_combo = false;
        cc_k0_held = false;
        cc_internal_skip_k0_release = false;
        cc_dirty = true;
    }
    return true;
}
