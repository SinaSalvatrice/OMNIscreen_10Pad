// Streaming reader for the root "name" in existing OMS1 source JSON.
// Only display text is extracted. No macro or command is executed here.
#pragma once

typedef struct {
    char name[32], key[5];
    uint32_t unicode, utf8;
    uint8_t depth, key_length, length, hex_left, utf8_left, role;
    bool string, escape, key_expected, value_expected, name_key, found, bad;
} cc_sd_name_parser_t;

static void cc_sd_name_character(cc_sd_name_parser_t *p, uint32_t ch) {
    if (p->role == 1) {
        if (p->key_length < 4) p->key[p->key_length] = ch < 128 ? (char)ch : '?';
        if (p->key_length < 255) ++p->key_length;
        return;
    }
    if (p->role != 2) return;
    const char *replacement = NULL;
    if (ch == 0xC4 || ch == 0xE4) replacement = "AE";
    else if (ch == 0xD6 || ch == 0xF6) replacement = "OE";
    else if (ch == 0xDC || ch == 0xFC) replacement = "UE";
    else if (ch == 0xDF || ch == 0x1E9E) replacement = "SS";
    if (replacement) {
        for (uint8_t i = 0; replacement[i] && p->length < 31; ++i) p->name[p->length++] = replacement[i];
    } else if (p->length < 31) {
        if (ch >= 'a' && ch <= 'z') ch -= 'a' - 'A';
        p->name[p->length++] = ch < 32 ? ' ' : ch < 127 ? (char)ch : '?';
    }
    p->name[p->length] = 0;
}

static void cc_sd_name_feed(cc_sd_name_parser_t *p, uint8_t ch) {
    if (p->found || p->bad) return;
    if (p->string) {
        if (p->hex_left) {
            uint8_t digit = ch >= '0' && ch <= '9' ? ch-'0' : ch >= 'a' && ch <= 'f' ? ch-'a'+10 : ch >= 'A' && ch <= 'F' ? ch-'A'+10 : 255;
            if (digit == 255) { p->bad = true; return; }
            p->unicode = (p->unicode << 4) | digit;
            if (!--p->hex_left) cc_sd_name_character(p, p->unicode);
        } else if (p->escape) {
            p->escape = false;
            if (ch == 'u') { p->hex_left = 4; p->unicode = 0; }
            else if (ch == '"' || ch == '\\' || ch == '/') cc_sd_name_character(p, ch);
            else if (ch == 'b' || ch == 'f' || ch == 'n' || ch == 'r' || ch == 't') cc_sd_name_character(p, ' ');
            else p->bad = true;
        } else if (p->utf8_left) {
            if ((ch & 0xC0) != 0x80) { p->bad = true; return; }
            p->utf8 = (p->utf8 << 6) | (ch & 63);
            if (!--p->utf8_left) cc_sd_name_character(p, p->utf8);
        } else if (ch == '\\') p->escape = true;
        else if (ch == '"') {
            p->string = false;
            if (p->role == 1) { p->name_key = p->key_length == 4 && !memcmp(p->key, "name", 4); p->key_expected = false; }
            else if (p->role == 2) p->found = p->length != 0;
            p->role = 0;
        } else if (ch < 32) p->bad = true;
        else if (ch < 128) cc_sd_name_character(p, ch);
        else if (ch >= 0xC2 && ch <= 0xF4) {
            p->utf8_left = ch < 0xE0 ? 1 : ch < 0xF0 ? 2 : 3;
            p->utf8 = ch & (p->utf8_left == 1 ? 31 : p->utf8_left == 2 ? 15 : 7);
        } else p->bad = true;
        return;
    }
    if (ch == '"') {
        p->string = true;
        p->role = p->depth == 1 && p->key_expected ? 1 : p->depth == 1 && p->value_expected && p->name_key ? 2 : 0;
        if (p->role == 1) { p->key_length = 0; memset(p->key, 0, sizeof(p->key)); }
    } else if (ch == '{' || ch == '[') {
        if (p->depth >= 32) { p->bad = true; return; }
        if (++p->depth == 1) p->key_expected = ch == '{';
    } else if (ch == '}' || ch == ']') {
        if (p->depth) --p->depth; else p->bad = true;
    } else if (p->depth == 1 && ch == ':') p->value_expected = true;
    else if (p->depth == 1 && ch == ',') { p->key_expected = true; p->value_expected = p->name_key = false; }
}
