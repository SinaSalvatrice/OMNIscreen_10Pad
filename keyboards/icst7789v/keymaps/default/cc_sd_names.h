// Name requests never perform SD I/O in QMK's input/display task. FatFs stays
// owned by its existing worker, including while Windows owns the card via MSC.
#pragma once
#include "cc_sd_name_parser.h"
#define CC_SD_NAME_SLOTS 64u
static struct {
    uint32_t volume, attempted;
    uint16_t action;
    uint8_t state; // 0 empty, 1 queued, 2 reading, 3 ready, 4 unavailable
    char name[32];
} cc_sd_names[CC_SD_NAME_SLOTS];
static uint8_t cc_sd_name_next;
static uint32_t cc_sd_name_revision;

static uint32_t cc_sd_name_generation(void) {
    chSysLock(); uint32_t result = cc_sd_name_revision; chSysUnlock(); return result;
}

static bool cc_sd_name_lookup(uint16_t action, uint32_t volume, char out[32]) {
    if (!cc_sd_worker_started || !volume) return false;
    uint32_t now = timer_read32();
    bool found = false;
    chSysLock();
    for (uint8_t i = 0; i < CC_SD_NAME_SLOTS; ++i) {
        if (cc_sd_names[i].state && cc_sd_names[i].action == action && cc_sd_names[i].volume == volume) {
            if (cc_sd_names[i].state == 3) { memcpy(out, cc_sd_names[i].name, 32); found = true; }
            else if (cc_sd_names[i].state == 4 && now - cc_sd_names[i].attempted >= 2000u) cc_sd_names[i].state = 1;
            chSysUnlock(); return found;
        }
    }
    for (uint8_t n = 0; n < CC_SD_NAME_SLOTS; ++n) {
        uint8_t i = (cc_sd_name_next + n) % CC_SD_NAME_SLOTS;
        if (cc_sd_names[i].state == 1 || cc_sd_names[i].state == 2) continue;
        cc_sd_names[i].action = action; cc_sd_names[i].volume = volume; cc_sd_names[i].state = 1;
        cc_sd_name_next = (i + 1u) % CC_SD_NAME_SLOTS;
        break;
    }
    chSysUnlock();
    return false;
}

static bool cc_sd_name_read(uint16_t action, uint32_t volume, char out[32]) {
    if (cc_sd_mount() || cc_sd_volume != volume) return false;
    char path[sizeof(CC_SD_MACROS) + 9]; cc_sd_macro_path(path, action);
    FIL file;
    if (f_open(&file, path, FA_READ)) return false;
    uint8_t header[CC_SD_MACRO_HEADER], block[256]; UINT got;
    bool result = false;
    FSIZE_t size = f_size(&file);
    if (size <= sizeof(header) || f_read(&file, header, sizeof(header), &got) || got != sizeof(header) || memcmp(header,"OMS1",4)) goto done;
    uint32_t code_size = cc_sd_get32(header + 36);
    if (!code_size || code_size % 3 || code_size >= size - sizeof(header) || f_lseek(&file, sizeof(header) + code_size)) goto done;
    cc_sd_name_parser_t parser = {0};
    // Names precede steps/workflow in the app's sorted source JSON. Bound
    // malformed files and exceptionally large launcher configurations.
    for (uint16_t scanned = 0; scanned < 16384 && !parser.found && !parser.bad; scanned += sizeof(block)) {
        if (f_read(&file, block, sizeof(block), &got) || !got) break;
        for (UINT i = 0; i < got && !parser.found && !parser.bad; ++i) cc_sd_name_feed(&parser, block[i]);
        if (!parser.found) chThdSleepMilliseconds(1);
    }
    if (parser.found && !parser.bad) { memcpy(out, parser.name, 32); result = true; }
done:
    f_close(&file);
    return result;
}

static void cc_sd_names_worker_io(void) {
    // Playback and a user's ongoing file transfer always take priority.
    if (cc_sd_player_open || cc_sd_file_open || cc_sd_dir_open) return;
    uint8_t index = CC_SD_NAME_SLOTS; uint16_t action = 0; uint32_t volume = 0;
    chSysLock();
    for (uint8_t i = 0; i < CC_SD_NAME_SLOTS; ++i) if (cc_sd_names[i].state == 1) {
        index = i; action = cc_sd_names[i].action; volume = cc_sd_names[i].volume; cc_sd_names[i].state = 2; break;
    }
    chSysUnlock();
    if (index == CC_SD_NAME_SLOTS) return;
    char name[32] = {0}; bool ok = cc_sd_name_read(action, volume, name);
    uint32_t now = timer_read32();
    chSysLock();
    if (cc_sd_names[index].state == 2 && cc_sd_names[index].action == action && cc_sd_names[index].volume == volume) {
        memcpy(cc_sd_names[index].name, name, 32); cc_sd_names[index].attempted = now;
        cc_sd_names[index].state = ok ? 3 : 4; ++cc_sd_name_revision;
    }
    chSysUnlock();
}
