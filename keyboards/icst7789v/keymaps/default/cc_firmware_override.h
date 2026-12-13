// ROM bindings are independent of saved OMP2 profiles and SD cards.
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include "cc_firmware_profile_override.h"
static bool cc_firmware_override_active;
static const uint8_t *cc_fw_profile(void) {
#if CC_FW_OVERRIDE_ENABLED
    return cc_fw_profile_bytes;
#else
    return NULL;
#endif
}
static bool cc_fw_macro(uint16_t code, const uint8_t **data, uint32_t *length) {
#if CC_FW_OVERRIDE_ENABLED && CC_FW_MACRO_COUNT > 0
    if (!cc_firmware_override_active || code < 0x8000u ||
        (uint32_t)(code - 0x8000u) >= CC_FW_MACRO_COUNT) return false;
    const uint32_t *entry = cc_fw_macros[code - 0x8000u];
    *data = cc_fw_macro_bytes + entry[0];
    *length = entry[1];
    return true;
#else
    (void)code; (void)data; (void)length;
    return false;
#endif
}
