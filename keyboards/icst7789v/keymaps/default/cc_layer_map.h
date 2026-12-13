// Compact, bounded Layer Map labels. Diagnostics retain their original font.
#pragma once

static const struct { char ch; uint8_t columns[3]; } cc_map_font[] = {
    {'0', {0x1F, 0x11, 0x1F}},
    {'1', {0x12, 0x1F, 0x10}},
    {'2', {0x19, 0x15, 0x12}},
    {'3', {0x11, 0x15, 0x0A}},
    {'4', {0x07, 0x04, 0x1F}},
    {'5', {0x17, 0x15, 0x09}},
    {'6', {0x1E, 0x15, 0x1D}},
    {'7', {0x01, 0x1D, 0x03}},
    {'8', {0x1F, 0x15, 0x1F}},
    {'9', {0x17, 0x15, 0x0F}},
    {'A', {0x1E, 0x05, 0x1E}},
    {'B', {0x1F, 0x15, 0x0A}},
    {'C', {0x0E, 0x11, 0x11}},
    {'D', {0x1F, 0x11, 0x0E}},
    {'E', {0x1F, 0x15, 0x11}},
    {'F', {0x1F, 0x05, 0x01}},
    {'G', {0x0E, 0x11, 0x1D}},
    {'H', {0x1F, 0x04, 0x1F}},
    {'I', {0x11, 0x1F, 0x11}},
    {'J', {0x08, 0x10, 0x0F}},
    {'K', {0x1F, 0x04, 0x1B}},
    {'L', {0x1F, 0x10, 0x10}},
    {'M', {0x1F, 0x06, 0x1F}},
    {'N', {0x1F, 0x0E, 0x1F}},
    {'O', {0x0E, 0x11, 0x0E}},
    {'P', {0x1F, 0x05, 0x02}},
    {'Q', {0x0E, 0x19, 0x1E}},
    {'R', {0x1F, 0x05, 0x1A}},
    {'S', {0x12, 0x15, 0x09}},
    {'T', {0x01, 0x1F, 0x01}},
    {'U', {0x1F, 0x10, 0x1F}},
    {'V', {0x0F, 0x10, 0x0F}},
    {'W', {0x1F, 0x0C, 0x1F}},
    {'X', {0x1B, 0x04, 0x1B}},
    {'Y', {0x03, 0x1C, 0x03}},
    {'Z', {0x19, 0x15, 0x13}},
    {'+', {0x04, 0x0E, 0x04}},
    {'-', {0x04, 0x04, 0x04}},
    {':', {0x00, 0x0A, 0x00}},
    {'/', {0x18, 0x04, 0x03}},
    {'.', {0x00, 0x10, 0x00}},
    {'<', {0x04, 0x0A, 0x11}},
    {'>', {0x11, 0x0A, 0x04}},
    {'~', {0x04, 0x02, 0x04}},
    {'_', {0x10, 0x10, 0x10}},
    {'*', {0x0A, 0x04, 0x0A}},
    {'=', {0x0A, 0x0A, 0x0A}},
    {'(', {0x00, 0x0E, 0x11}},
    {')', {0x11, 0x0E, 0x00}},
    {'[', {0x00, 0x1F, 0x11}},
    {']', {0x11, 0x1F, 0x00}},
    {'!', {0x00, 0x17, 0x00}},
    {'?', {0x01, 0x15, 0x02}},
    {'#', {0x1F, 0x0A, 0x1F}},
    {'\'', {0x00, 0x03, 0x00}},
    {',', {0x10, 0x08, 0x00}},
    {';', {0x10, 0x0A, 0x00}},
    {'|', {0x00, 0x1F, 0x00}},
    {'%', {0x19, 0x04, 0x13}},
    {'\\', {0x03, 0x04, 0x18}},
    {'@', {0x0F, 0x15, 0x17}},
    {'^', {0x02, 0x01, 0x02}},
    {' ', {0x00, 0x00, 0x00}},
};

static void cc_map_text(uint16_t x, uint16_t y, const char *text, uint8_t length, uint16_t color) {
    for (uint8_t n = 0; n < length && text[n]; ++n) {
        char ch = text[n];
        if (ch >= 'a' && ch <= 'z') ch -= 'a' - 'A';
        for (uint8_t g = 0; g < ARRAY_SIZE(cc_map_font); ++g) {
            if (cc_map_font[g].ch != ch) continue;
            for (uint8_t col = 0; col < 3; ++col)
                for (uint8_t row = 0; row < 5; ++row)
                    if (cc_map_font[g].columns[col] & (1u << row))
                        lcd_fill(x + n * 4u + col, y + row, 1, 1, color);
            break;
        }
    }
}

static uint16_t cc_map_first_code(const omp_key_t *key) {
    const uint8_t count = key->mode == 0 ? 1 : key->mode == 2 ? 4 : 5;
    for (uint8_t slot = 0; slot < count; ++slot)
        if (key->codes[slot]) return key->codes[slot];
    return 0;
}

static void cc_map_copy(char *out, const char *text, uint8_t length) {
    uint8_t i = 0;
    for (; i < length && i < 31 && text[i]; ++i) out[i] = text[i];
    out[i] = 0;
}

// Prefer familiar short names. Unknown chords are still shown with all their
// modifiers (C=Ctrl, S=Shift, A=Alt, W=Win; R marks right-hand modifiers).
static const char *cc_map_shortcut(uint16_t code) {
    switch (code) {
        case 0x0106: return "COPY"; case 0x0119: return "PASTE";
        case 0x011B: return "CUT"; case 0x0104: return "ALL";
        case 0x0116: return "SAVE"; case 0x011C: return "UNDO";
        case 0x011D: return "REDO"; case 0x0109: return "FIND";
        case 0x0113: return "PRINT"; case 0x0A16: return "SNIP";
        case 0x0329: return "TASKMGR"; case 0x0950: return "DESK <";
        case 0x094F: return "DESK >"; case 0x0850: return "WIN <";
        case 0x084F: return "WIN >"; case 0x0117: return "NEW TAB";
        case 0x011A: return "TAB END"; case 0x0317: return "TAB BACK";
        case 0x042B: return "ALT TAB"; case 0x062B: return "A+S+TAB";
        case 0x012B: return "C+TAB"; case 0x032B: return "C+S+TAB";
        case 0x0808: return "EXPLORER"; case 0x0807: return "DESKTOP";
        case 0x0819: return "CLIPBRD";
        case 0x7E40: return "LAYERS"; case 0x7E41: return "CUSTOM";
        case 0x7E42: return "MATRIX"; case 0x7E43: return "SETTINGS";
        case 0x7E44: return "HOME"; case 0x7E45: return "ENC MODE";
        case 0x7E46: return "HELP"; case 0x7E47: return "COLORS";
        case 0x7E48: return "EEPROM"; case 0x7E49: return "-";
        case 0x7E4A: return "NAV VIEW"; case 0x7E4B: return "DETAILS";
        case 0x7E4C: return "SETTINGS"; case 0x7E4D: return "SD USB";
        case 0x7E4E: return "RELEASE"; case 0x7E4F: return "SELECT";
        case 0x7E50: return "LAST LYR";
        case 0x7820: return "RGB ON"; case 0x7823: return "HUE +";
        case 0x7824: return "HUE -"; case 0x7827: return "LIGHT +";
        case 0x7828: return "LIGHT -"; case 0x7829: return "SPEED +";
        default: return NULL;
    }
}

static void cc_map_action(uint16_t code, const omp_key_t *key, char out[32]) {
    out[0] = 0;
    if (code >= 0x5200 && code <= 0x523F) {
        uint8_t layer = code & 31;
        out[0] = code >= 0x5220 ? '~' : '>';
        if (omp_enabled && layer < omp_profile.layer_count)
            cc_map_copy(out + 1, omp_profile.layers[layer].name, 15);
        else if (!omp_enabled && layer < CC_LAYER_COUNT)
            cc_map_copy(out + 1, cc_layers[layer].name, 15);
        else cc_map_copy(out + 1, "?", 1);
        return;
    }
    const char *name = cc_map_shortcut(code);
    if (name) { cc_map_copy(out, name, 31); return; }
    // Fetch the actual SD library name even for secondary tap/hold slots.
    if (omp_enabled && code >= 0x8000 && code != 0xFFFF &&
        cc_sd_name_lookup(code, omp_profile.sd_volume, out)) return;
    // OMP2 stores one label per key, belonging to its first nonempty action.
    // Reuse other keys' primary labels for additional library slots where possible.
    if (code == cc_map_first_code(key) && key->label[0]) {
        cc_map_copy(out, key->label, 11); return;
    }
    if ((code >= 0x7700 && code <= 0x770F) || (code >= 0x8000 && code != 0xFFFF)) {
        if (omp_enabled) {
            for (uint8_t l = 0; l < omp_profile.layer_count; ++l)
                for (uint8_t k = 0; k < OMP_KEYS; ++k) {
                    const omp_key_t *other = &omp_profile.layers[l].keys[k];
                    if (cc_map_first_code(other) == code && other->label[0]) {
                        cc_map_copy(out, other->label, 11); return;
                    }
                }
        }
        if (code >= 0x8000) cc_map_copy(out, "MAKRO", 5);
        else snprintf(out, 32, "MACRO%u", (unsigned)(code - 0x7700 + 1));
        return;
    }
    uint8_t basic = code & 255;
    uint8_t mods = code <= 0x1FFF ? code >> 8 : 0;
    uint8_t pos = 0;
    if (mods & 16) out[pos++] = 'R';
    const char mod_names[] = "CSAW";
    for (uint8_t bit = 0; bit < 4; ++bit)
        if (mods & (1u << bit)) { out[pos++] = mod_names[bit]; out[pos++] = '+'; }
    char base[12] = {0};
    if (basic >= 4 && basic <= 29) {
        base[0] = 'A' + basic - 4;
        if (base[0] == 'Y') base[0] = 'Z'; else if (base[0] == 'Z') base[0] = 'Y';
    } else if (basic >= 30 && basic <= 39) base[0] = "1234567890"[basic - 30];
    else if (basic >= 58 && basic <= 69) snprintf(base, sizeof(base), "F%u", basic - 57u);
    else if (basic >= 104 && basic <= 115) snprintf(base, sizeof(base), "F%u", basic - 91u);
    else {
        switch (basic) {
            case 0: name = "-"; break; case 1: name = "THRU"; break;
            case 40: name = "ENTER"; break; case 41: name = "ESC"; break;
            case 42: name = "BKSP"; break; case 43: name = "TAB"; break;
            case 44: name = "SPACE"; break; case 45: name = "SS"; break;
            case 46: name = "ACUTE"; break; case 47: name = "UE"; break;
            case 48: name = "+"; break; case 49: case 50: name = "#"; break;
            case 51: name = "OE"; break; case 52: name = "AE"; break;
            case 53: name = "^"; break; case 54: name = ","; break;
            case 55: name = "."; break; case 56: name = "-"; break;
            case 57: name = "CAPS"; break; case 70: name = "PRTSCR"; break;
            case 71: name = "SCROLL"; break; case 72: name = "PAUSE"; break;
            case 73: name = "INSERT"; break; case 74: name = "HOME"; break;
            case 75: name = "PGUP"; break; case 76: name = "DEL"; break;
            case 77: name = "END"; break; case 78: name = "PGDN"; break;
            case 79: name = "RIGHT"; break; case 80: name = "LEFT"; break;
            case 81: name = "DOWN"; break; case 82: name = "UP"; break;
            case 83: name = "NUMLOCK"; break; case 84: name = "KP /"; break;
            case 85: name = "KP *"; break; case 86: name = "KP -"; break;
            case 87: name = "KP +"; break; case 88: name = "KP ENTER"; break;
            case 99: name = "KP ,"; break; case 100: name = "<"; break;
            case 101: name = "MENU"; break;
            case 0xA8: name = "MUTE"; break; case 0xA9: name = "VOL +"; break;
            case 0xAA: name = "VOL -"; break; case 0xAB: name = "NEXT"; break;
            case 0xAC: name = "PREV"; break; case 0xAD: name = "STOP"; break;
            case 0xAE: name = "PLAY"; break; case 0xB2: name = "CALC"; break;
            case 0xB6: name = "WEB BACK"; break; case 0xB7: name = "WEB NEXT"; break;
            case 0xBB: name = "FAST FWD"; break; case 0xBC: name = "REWIND"; break;
            case 0xD1: name = "CLICK L"; break; case 0xD2: name = "CLICK R"; break;
            case 0xDA: name = "WHEEL UP"; break; case 0xDB: name = "WHEEL DN"; break;
            case 0xE0: name = "CTRL"; break; case 0xE1: name = "SHIFT"; break;
            case 0xE2: name = "ALT"; break; case 0xE3: name = "WIN"; break;
            case 0xE4: name = "RCTRL"; break; case 0xE5: name = "RSHIFT"; break;
            case 0xE6: name = "ALTGR"; break; case 0xE7: name = "RWIN"; break;
            default: name = NULL; break;
        }
        if (basic >= 89 && basic <= 98) snprintf(base, sizeof(base), "KP %c", "1234567890"[basic - 89]);
        else if (name) cc_map_copy(base, name, 11);
        else snprintf(base, sizeof(base), "%04X", code);
    }
    cc_map_copy(out + pos, base, 11);
}

static void cc_layer_key_tile(uint8_t i, uint8_t selected, const cc_layer_desc_t *desc, uint16_t accent) {
    const cc_key_shape_t *s = &cc_key_shapes[i];
    omp_key_t native = {0};
    const omp_key_t *key;
    if (omp_enabled) key = &omp_profile.layers[selected].keys[i];
    else { cc_map_native_key(i, selected, desc, &native); key = &native; }
    bool highlight = cc_last_key == i;
    lcd_fill(s->x, s->y, s->w, s->h, highlight ? 0x3A90 : 0x29E8);
    lcd_fill(s->x, s->y, s->w, 2, highlight ? accent : 0x426A);
    const uint8_t slots = key->mode == 0 ? 1 : key->mode == 2 ? 4 : 5;
    uint8_t rows = 0;
    for (uint8_t slot = 0; slot < slots; ++slot) if (key->codes[slot]) ++rows;
    if (!rows) { cc_map_text(s->x + 3, s->y + 6, "-", 1, C_WHITE); return; }
    const uint8_t pitch = (s->h - 8u) / rows;
    const uint8_t columns = (s->w - 10u) / 4u;
    const uint8_t max_lines = pitch / 6u;
    uint8_t row = 0;
    for (uint8_t slot = 0; slot < slots; ++slot) {
        if (!key->codes[slot]) continue;
        char text[32];
        cc_map_action(key->codes[slot], key, text);
        char tag[] = {slot == 4 ? 'H' : (char)('1' + slot), 0};
        uint16_t y = s->y + 5u + row++ * pitch;
        cc_map_text(s->x + 3, y, tag, 1, accent);
        uint8_t offset = 0;
        for (uint8_t line = 0; line < max_lines && text[offset]; ++line) {
            uint8_t length = MIN(strlen(text + offset), columns);
            char part[32];
            cc_map_copy(part, text + offset, length);
            if (line + 1 == max_lines && text[offset + length]) part[length - 1] = '+';
            cc_map_text(s->x + 8, y + line * 6u, part, length, C_WHITE);
            offset += length;
        }
    }
}
