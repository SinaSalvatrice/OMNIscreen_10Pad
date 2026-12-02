// SPI0 is shared with the display. Only the SD worker calls diskio.
#pragma once
#include "hal.h"
#include "fatfs/ff.h"
#include "fatfs/diskio.h"

#if SPI_USE_MUTUAL_EXCLUSION != TRUE
#    error "OmniPad SD and TFT require ChibiOS SPI bus arbitration"
#endif

static const SPIConfig cc_sd_init_spi = {
    .SSPCR0 = SPI_SSPCR0_FRF_MOTOROLA | SPI_SSPCR0_DSS_8BIT | (1u << 8),
    .SSPCPSR = 250u,
};
static const SPIConfig cc_sd_data_spi = {
    .SSPCR0 = SPI_SSPCR0_FRF_MOTOROLA | SPI_SSPCR0_DSS_8BIT,
    .SSPCPSR = ICST_SPI_DIVISOR,
};

static bool cc_sd_bus_available;
static bool cc_sd_high_capacity;
static DSTATUS cc_sd_disk_status = STA_NOINIT;
static LBA_t cc_sd_sectors;
static uint32_t cc_sd_cid;
static uint8_t cc_sd_bus_ops;

static uint8_t cc_sd_byte(uint8_t out) {
    // RP2040 ChibiOS implements the polled API as a stub. Reuse the
    // exchange primitive verified by the original SD reader.
    uint8_t in;
    spiExchange(&SPI_DRIVER, 1, &out, &in);
    return in;
}

static void cc_sd_bus_begin(bool slow) {
    if ((++cc_sd_bus_ops & 7u) == 0) chThdSleepMilliseconds(1);
    spiAcquireBus(&SPI_DRIVER);
    gpio_write_pin_high(LCD_CS);
    gpio_write_pin_high(CC_SD_CS_PIN);
    spiStart(&SPI_DRIVER, slow ? &cc_sd_init_spi : &cc_sd_data_spi);
}

static void cc_sd_bus_end(void) {
    gpio_write_pin_high(CC_SD_CS_PIN);
    (void)cc_sd_byte(0xFF);
    spiStop(&SPI_DRIVER);
    spiReleaseBus(&SPI_DRIVER);
}

static uint8_t cc_sd_command(uint8_t command, uint32_t argument, uint8_t crc) {
    gpio_write_pin_high(CC_SD_CS_PIN);
    (void)cc_sd_byte(0xFF);
    gpio_write_pin_low(CC_SD_CS_PIN);
    (void)cc_sd_byte(0xFF);
    (void)cc_sd_byte(0x40u | command);
    for (int8_t shift = 24; shift >= 0; shift -= 8) {
        (void)cc_sd_byte(argument >> shift);
    }
    (void)cc_sd_byte(crc);
    for (uint8_t attempt = 0; attempt < 16; ++attempt) {
        uint8_t response = cc_sd_byte(0xFF);
        if (!(response & 0x80u)) return response;
    }
    return 0xFF;
}

static uint8_t cc_sd_request(uint8_t cmd, uint32_t arg, uint8_t crc, uint8_t *reply, uint8_t count) {
    cc_sd_bus_begin(true);
    uint8_t result = cc_sd_command(cmd, arg, crc);
    if (result <= 1) {
        for (uint8_t i = 0; i < count; ++i) reply[i] = cc_sd_byte(0xFF);
    }
    cc_sd_bus_end();
    return result;
}

static uint16_t cc_sd_crc(const uint8_t *bytes, size_t size) {
    uint16_t crc = 0;
    while (size--) {
        crc ^= (uint16_t)*bytes++ << 8;
        for (uint8_t bit = 0; bit < 8; ++bit)
            crc = (crc << 1) ^ ((crc & 0x8000u) ? 0x1021u : 0u);
    }
    return crc;
}

static bool cc_sd_read_block(uint8_t cmd, uint32_t arg, uint8_t *buffer, size_t size) {
    cc_sd_bus_begin(false);
    if (!cc_sd_command(cmd, arg, 0x01)) {
        uint32_t started = timer_read32();
        uint8_t token;
        do {
            token = cc_sd_byte(0xFF);
        } while (token == 0xFF && timer_elapsed32(started) < 100u);
        if (token == 0xFE) {
            spiReceive(&SPI_DRIVER, size, buffer);
            uint16_t crc = (uint16_t)cc_sd_byte(0xFF) << 8;
            crc |= cc_sd_byte(0xFF);
            cc_sd_bus_end();
            return crc == cc_sd_crc(buffer, size);
        }
    }
    cc_sd_bus_end();
    return false;
}

static uint32_t cc_sd_read_cid(void) {
    uint8_t cid[16];
    if (!cc_sd_read_block(10, 0, cid, sizeof(cid))) return 0;
    uint32_t hash = 2166136261u;
    for (uint8_t i = 0; i < sizeof(cid); ++i) hash = (hash ^ cid[i]) * 16777619u;
    return hash ? hash : 1;
}

static void cc_sd_disk_forget(void) {
    cc_sd_disk_status = STA_NOINIT;
    cc_sd_sectors = 0;
    cc_sd_cid = 0;
}

DSTATUS disk_initialize(BYTE drive) {
    if (drive || !cc_sd_bus_available) return STA_NOINIT;
    if (!cc_sd_disk_status) return 0;
    cc_sd_disk_forget();
    cc_sd_bus_begin(true);
    for (uint8_t i = 0; i < 10; ++i) (void)cc_sd_byte(0xFF);
    cc_sd_bus_end();
    uint8_t r = 0xFF;
    for (uint8_t i = 0; i < 5 && r != 1; ++i) r = cc_sd_request(0, 0, 0x95, NULL, 0);
    if (r != 1) return STA_NOINIT | STA_NODISK;

    uint8_t reply[4];
    r = cc_sd_request(8, 0x1AA, 0x87, reply, sizeof(reply));
    bool v2 = r == 1;
    if (v2 ? ((reply[2] & 15u) != 1u || reply[3] != 0xAA) : r != 5) return STA_NOINIT;

    uint32_t started = timer_read32();
    do {
        if (cc_sd_request(55, 0, 0x01, NULL, 0) > 1) return STA_NOINIT;
        r = cc_sd_request(41, v2 ? 0x40000000u : 0, 0x01, NULL, 0);
        if (!r) break;
        if (r != 1) return STA_NOINIT;
        chThdSleepMilliseconds(5);
    } while (timer_elapsed32(started) < 1000u);
    if (r || cc_sd_request(58, 0, 0x01, reply, sizeof(reply)) || !(reply[0] & 0x80u))
        return STA_NOINIT;

    cc_sd_high_capacity = (reply[0] & 0x40u) != 0;
    if (!cc_sd_high_capacity && cc_sd_request(16, 512, 0x01, NULL, 0)) return STA_NOINIT;
    uint8_t csd[16];
    if (!cc_sd_read_block(9, 0, csd, sizeof(csd))) return STA_NOINIT;
    uint64_t capacity;
    switch (csd[0] >> 6) {
        case 0: {
            uint32_t size = ((uint32_t)(csd[6] & 3u) << 10) | ((uint32_t)csd[7] << 2) | (csd[8] >> 6);
            uint8_t mult = ((csd[9] & 3u) << 1) | (csd[10] >> 7);
            capacity = ((uint64_t)(size + 1) << (mult + 2 + (csd[5] & 15u))) / 512u;
            break;
        }
        case 1: {
            uint32_t size = ((uint32_t)(csd[7] & 63u) << 16) | ((uint32_t)csd[8] << 8) | csd[9];
            capacity = (uint64_t)(size + 1) * 1024u;
            break;
        }
        default: return STA_NOINIT;
    }
    uint32_t identity = cc_sd_read_cid();
    if (capacity == 0 || capacity > UINT32_MAX || !identity) return STA_NOINIT;
    cc_sd_sectors = (LBA_t)capacity;
    cc_sd_cid = identity;
    return cc_sd_disk_status = 0;
}

DSTATUS disk_status(BYTE drive) {
    return drive ? STA_NOINIT : cc_sd_disk_status;
}

static bool cc_sd_wait_ready(void) {
    uint32_t started = timer_read32();
    do {
        cc_sd_bus_begin(false);
        gpio_write_pin_low(CC_SD_CS_PIN);
        (void)cc_sd_byte(0xFF);
        uint8_t response = cc_sd_byte(0xFF);
        cc_sd_bus_end();
        if (response == 0xFF) return true;
        chThdSleepMilliseconds(1);
    } while (timer_elapsed32(started) < 750u);
    return false;
}

DRESULT disk_read(BYTE drive, BYTE *buffer, LBA_t sector, UINT count) {
    if (drive || !count) return RES_PARERR;
    if (cc_sd_disk_status) return RES_NOTRDY;
    if (sector >= cc_sd_sectors || count > cc_sd_sectors - sector) return RES_PARERR;
    while (count--) {
        if (!cc_sd_read_block(17, cc_sd_high_capacity ? sector : sector * 512u, buffer, 512)) {
            cc_sd_disk_forget();
            return RES_ERROR;
        }
        ++sector;
        buffer += 512;
    }
    return RES_OK;
}

DRESULT disk_write(BYTE drive, const BYTE *buffer, LBA_t sector, UINT count) {
    if (drive || !count) return RES_PARERR;
    if (cc_sd_disk_status) return RES_NOTRDY;
    if (sector >= cc_sd_sectors || count > cc_sd_sectors - sector) return RES_PARERR;
    while (count--) {
        uint16_t crc = cc_sd_crc(buffer, 512);
        cc_sd_bus_begin(false);
        bool accepted = false;
        if (!cc_sd_command(24, cc_sd_high_capacity ? sector : sector * 512u, 0x01)) {
            (void)cc_sd_byte(0xFF);
            (void)cc_sd_byte(0xFE);
            spiSend(&SPI_DRIVER, 512, buffer);
            (void)cc_sd_byte(crc >> 8);
            (void)cc_sd_byte(crc);
            for (uint8_t i = 0; i < 16; ++i) {
                uint8_t response = cc_sd_byte(0xFF);
                if (response != 0xFF) {
                    accepted = (response & 0x1Fu) == 0x05u;
                    break;
                }
            }
            // Give the card the start clocks for its internal program cycle.
            (void)cc_sd_byte(0xFF);
        }
        cc_sd_bus_end();
        if (!accepted || !cc_sd_wait_ready()) {
            cc_sd_disk_forget();
            return RES_ERROR;
        }
        cc_sd_bus_begin(false);
        uint8_t r1 = cc_sd_command(13, 0, 0x01);
        uint8_t r2 = cc_sd_byte(0xFF);
        cc_sd_bus_end();
        if (r1 || r2) {
            cc_sd_disk_forget();
            return RES_ERROR;
        }
        ++sector;
        buffer += 512;
    }
    return RES_OK;
}

DRESULT disk_ioctl(BYTE drive, BYTE command, void *buffer) {
    if (drive) return RES_PARERR;
    if (cc_sd_disk_status) return RES_NOTRDY;
    switch (command) {
        case CTRL_SYNC: return cc_sd_wait_ready() ? RES_OK : RES_ERROR;
        case GET_SECTOR_COUNT: *(LBA_t *)buffer = cc_sd_sectors; return RES_OK;
        case GET_SECTOR_SIZE: *(WORD *)buffer = 512; return RES_OK;
        case GET_BLOCK_SIZE: *(DWORD *)buffer = 1; return RES_OK;
        default: return RES_PARERR;
    }
}
