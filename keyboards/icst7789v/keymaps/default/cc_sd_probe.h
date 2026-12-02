// Read-only SD SPI diagnostic. The normal TFT, keymap and EEPROM are unchanged.
#pragma once
#include "hal.h"
#include <string.h>

enum {
    CC_SD_OK = 1, CC_SD_BUS_UNAVAILABLE, CC_SD_NO_RESPONSE, CC_SD_CMD8,
    CC_SD_INIT_TIMEOUT, CC_SD_OCR, CC_SD_BLOCK_LENGTH, CC_SD_READ_COMMAND,
    CC_SD_READ_TOKEN, CC_SD_READ_CRC
};

// Direct ChibiOS transaction while QMK's TFT SPI transaction is inactive.
// At 125/133 MHz: 250 * (1+1) gives 250/266 kHz, below the SD init limit.
static const SPIConfig cc_sd_spi_config = {
    .SSPCR0 = SPI_SSPCR0_FRF_MOTOROLA | SPI_SSPCR0_DSS_8BIT | (1u << 8),
    .SSPCPSR = 250u,
};

static uint8_t cc_sd_byte(uint8_t out) {
    uint8_t in;
    spiExchange(&SPI_DRIVER, 1, &out, &in);
    return in;
}

static void cc_sd_deselect(void) {
    gpio_write_pin_high(CC_SD_CS_PIN);
    (void)cc_sd_byte(0xFF);
}

static uint8_t cc_sd_command(uint8_t cmd, uint32_t arg, uint8_t crc) {
    cc_sd_deselect();
    gpio_write_pin_low(CC_SD_CS_PIN);
    (void)cc_sd_byte(0xFF);
    (void)cc_sd_byte(0x40u | cmd);
    for (int8_t shift = 24; shift >= 0; shift -= 8) {
        (void)cc_sd_byte((uint8_t)(arg >> shift));
    }
    (void)cc_sd_byte(crc);
    for (uint8_t i = 0; i < 16; ++i) {
        uint8_t r = cc_sd_byte(0xFF);
        if (!(r & 0x80u)) return r;
    }
    return 0xFF;
}

static uint16_t cc_sd_crc16(uint16_t crc, uint8_t b) {
    crc ^= (uint16_t)b << 8;
    for (uint8_t i = 0; i < 8; ++i)
        crc = (crc & 0x8000u) ? (uint16_t)((crc << 1) ^ 0x1021u) : (uint16_t)(crc << 1);
    return crc;
}

static void cc_sd_probe(uint8_t *out) {
    // Response: status, last R1, card type (1 SDSC, 2 SDHC/SDXC),
    // sector signature 55AA flag, sector CRC16 (LE), OCR (BE).
    memset(out, 0, 10);
    out[0] = CC_SD_BUS_UNAVAILABLE;
#if ICST_USE_HW_SPI
    if (!lcd_hw_active || !panel_ready) return;
    gpio_write_pin_high(LCD_CS);
    gpio_write_pin_high(CC_SD_CS_PIN);
    spiStart(&SPI_DRIVER, &cc_sd_spi_config);
    for (uint8_t i = 0; i < 10; ++i) (void)cc_sd_byte(0xFF);

    uint8_t r = 0xFF;
    for (uint8_t i = 0; i < 5 && r != 1; ++i)
        r = cc_sd_command(0, 0, 0x95);
    out[1] = r;
    out[0] = CC_SD_NO_RESPONSE;
    if (r != 1) goto done;

    out[0] = CC_SD_CMD8;
    r = cc_sd_command(8, 0x1AA, 0x87);
    out[1] = r;
    bool v2 = r == 1;
    if (v2) {
        uint8_t reply[4];
        for (uint8_t i = 0; i < 4; ++i) reply[i] = cc_sd_byte(0xFF);
        if ((reply[2] & 0x0F) != 1 || reply[3] != 0xAA) goto done;
    } else if (r != 5) goto done; // SD v1: illegal CMD8, still idle.

    out[0] = CC_SD_INIT_TIMEOUT;
    uint32_t started = timer_read32();
    do {
        r = cc_sd_command(55, 0, 0x01);
        if (r > 1) { out[1] = r; goto done; }
        r = cc_sd_command(41, v2 ? 0x40000000u : 0, 0x01);
        out[1] = r;
        if (r == 0) break;
        if (r != 1) goto done;
        wait_ms(5);
    } while (timer_elapsed32(started) < 1000u);
    if (r != 0) goto done;

    out[0] = CC_SD_OCR;
    r = cc_sd_command(58, 0, 0x01);
    out[1] = r;
    if (r != 0) goto done;
    for (uint8_t i = 0; i < 4; ++i) out[6+i] = cc_sd_byte(0xFF);
    if (!(out[6] & 0x80u)) goto done;
    out[2] = (out[6] & 0x40u) ? 2 : 1;
    if (out[2] == 1) {
        out[0] = CC_SD_BLOCK_LENGTH;
        r = cc_sd_command(16, 512, 0x01);
        out[1] = r;
        if (r != 0) goto done;
    }

    out[0] = CC_SD_READ_COMMAND;
    r = cc_sd_command(17, 0, 0x01);
    out[1] = r;
    if (r != 0) goto done;
    out[0] = CC_SD_READ_TOKEN;
    started = timer_read32();
    do {
        r = cc_sd_byte(0xFF);
        if (r != 0xFF) break;
    } while (timer_elapsed32(started) < 300u);
    if (r != 0xFE) goto done;

    uint16_t crc = 0;
    uint8_t sig0 = 0, sig1 = 0;
    for (uint16_t i = 0; i < 512; ++i) {
        uint8_t b = cc_sd_byte(0xFF);
        crc = cc_sd_crc16(crc, b);
        if (i == 510) sig0 = b;
        if (i == 511) sig1 = b;
    }
    uint16_t received = (uint16_t)cc_sd_byte(0xFF) << 8;
    received |= cc_sd_byte(0xFF);
    out[3] = sig0 == 0x55 && sig1 == 0xAA;
    out[4] = (uint8_t)crc;
    out[5] = (uint8_t)(crc >> 8);
    out[0] = crc == received ? CC_SD_OK : CC_SD_READ_CRC;

done:
    cc_sd_deselect();
    spiStop(&SPI_DRIVER);
#endif
}

// Dedicated VIA custom GET command; no writes to the card or internal flash.
static bool cc_sd_probe_command(uint8_t *data, uint8_t length) {
    if (length != 32 || data[0] != id_custom_get_value || data[1] != 0 ||
        data[2] != 0x6F) return false;
    memset(&data[3], 0, 29);
    memcpy(&data[3], "SD01", 4);
    cc_sd_probe(&data[7]);
    return true;
}
