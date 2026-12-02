// USB Mass Storage class, Bulk-Only Transport with a single removable disk.
// Transport calls are synchronous in the main thread; the USB ISR never accesses SD.
#pragma once

#include <stdbool.h>
#include <stdint.h>
#include <string.h>

enum { MSC_BLOCK = 512, MSC_PACKET = 64 };
enum { MSC_OK, MSC_FAILED, MSC_PHASE_ERROR };
enum { MSC_NONE, MSC_IN, MSC_OUT };
enum { MSC_NOT_READY = 2, MSC_MEDIUM_ERROR = 3, MSC_ILLEGAL_REQUEST = 5 };

static struct {
    uint32_t sectors;
    uint8_t sense, asc, ascq;
    bool prevent_eject;
    bool eject_after_status;
    bool recovery;
} cc_msc;

static uint8_t cc_msc_block[MSC_BLOCK];

// Platform adapter. A negative transfer result means the USB session changed.
static int cc_msc_xfer(bool in, uint8_t *buffer, uint16_t size);
static void cc_msc_stall(bool in);
static bool cc_msc_media_ready(void);
static bool cc_msc_read(uint32_t lba, uint8_t *buffer);
static bool cc_msc_write(uint32_t lba, const uint8_t *buffer);
static bool cc_msc_sync(void);

static uint16_t cc_msc_be16(const uint8_t *p) {
    return (uint16_t)p[0] << 8 | p[1];
}

static uint32_t cc_msc_be32(const uint8_t *p) {
    return (uint32_t)cc_msc_be16(p) << 16 | cc_msc_be16(p + 2);
}

static uint32_t cc_msc_le32(const uint8_t *p) {
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static void cc_msc_store32(uint8_t *p, uint32_t n, bool be) {
    for (uint8_t i = 0; i < 4; ++i) p[be ? 3 - i : i] = n >> (i * 8);
}

static uint8_t cc_msc_fail(uint8_t sense, uint8_t asc, uint8_t ascq) {
    cc_msc.sense = sense;
    cc_msc.asc = asc;
    cc_msc.ascq = ascq;
    return MSC_FAILED;
}

typedef struct {
    uint32_t size, lba;
    uint8_t dir, status;
    bool blocks, needs_media, sync, eject, change_prevent, prevent;
} cc_msc_command_t;

static cc_msc_command_t cc_msc_decode(const uint8_t *cdb, uint8_t cdb_size) {
    cc_msc_command_t cmd = {0};
    uint8_t min_size = 6;
    if ((cdb[0] >> 5) == 1 || (cdb[0] >> 5) == 2) min_size = 10;
    if ((cdb[0] >> 5) == 4) min_size = 16;
    if ((cdb[0] >> 5) == 5) min_size = 12;
    if (cdb_size < min_size) {
        cmd.status = cc_msc_fail(MSC_ILLEGAL_REQUEST, 0x24, 0);
        return cmd;
    }
    memset(cc_msc_block, 0, 64);
    switch (cdb[0]) {
        case 0x00: // TEST UNIT READY
            cmd.needs_media = true;
            break;
        case 0x03: // REQUEST SENSE
            cc_msc_block[0] = 0x70;
            cc_msc_block[2] = cc_msc.sense;
            cc_msc_block[7] = 10;
            cc_msc_block[12] = cc_msc.asc;
            cc_msc_block[13] = cc_msc.ascq;
            cmd.size = cdb[4] < 18 ? cdb[4] : 18;
            break;
        case 0x12: { // INQUIRY
            uint16_t allocation = cc_msc_be16(cdb + 3);
            if (!(cdb[1] & 1) && !cdb[2]) {
                cc_msc_block[1] = 0x80; // Removable media
                cc_msc_block[2] = 0x04;
                cc_msc_block[3] = 2;
                cc_msc_block[4] = 31;
                memcpy(cc_msc_block + 8, "CCURIOS OmniPad SD Card  1.00", 28);
                cmd.size = allocation < 36 ? allocation : 36;
            } else if ((cdb[1] & 1) && cdb[2] == 0) {
                cc_msc_block[3] = 1; // Supported VPD pages: page zero only
                cmd.size = allocation < 5 ? allocation : 5;
            } else {
                cmd.status = cc_msc_fail(MSC_ILLEGAL_REQUEST, 0x24, 0);
            }
            break;
        }
        case 0x1A: case 0x5A: { // MODE SENSE (6/10), write-through caching page
            bool large = cdb[0] == 0x5A;
            uint8_t header = large ? 8 : 4;
            uint16_t allocation = large ? cc_msc_be16(cdb + 7) : cdb[4];
            uint8_t page = cdb[2] & 0x3F;
            if (page == 0x08 || page == 0x3F) {
                cc_msc_block[header] = 8;
                cc_msc_block[header + 1] = 18;
                cmd.size = header + 20;
            } else if (page == 0) {
                cmd.size = header;
            } else {
                cmd.status = cc_msc_fail(MSC_ILLEGAL_REQUEST, 0x24, 0);
                break;
            }
            cc_msc_block[large ? 1 : 0] = cmd.size - (large ? 2 : 1);
            if (cmd.size > allocation) cmd.size = allocation;
            break;
        }
        case 0x1B: // START STOP UNIT
            if ((cdb[4] & 3) == 2) {
                if (cc_msc.prevent_eject) cmd.status = cc_msc_fail(MSC_ILLEGAL_REQUEST, 0x53, 2);
                else cmd.sync = cmd.eject = true;
            }
            break;
        case 0x1E: // PREVENT ALLOW MEDIUM REMOVAL
            cmd.change_prevent = true;
            cmd.prevent = (cdb[4] & 1) != 0;
            break;
        case 0x23: { // READ FORMAT CAPACITIES
            cc_msc_block[3] = 8;
            cc_msc_store32(cc_msc_block + 4, cc_msc.sectors, true);
            cc_msc_block[8] = 2; // Formatted media, 512 bytes per block
            cc_msc_block[10] = 2;
            uint16_t allocation = cc_msc_be16(cdb + 7);
            cmd.size = allocation < 12 ? allocation : 12;
            cmd.needs_media = true;
            break;
        }
        case 0x25: // READ CAPACITY (10)
            cc_msc_store32(cc_msc_block, cc_msc.sectors - 1, true);
            cc_msc_store32(cc_msc_block + 4, MSC_BLOCK, true);
            cmd.size = 8;
            cmd.needs_media = true;
            break;
        case 0x9E: { // READ CAPACITY (16)
            if ((cdb[1] & 0x1F) != 0x10) {
                cmd.status = cc_msc_fail(MSC_ILLEGAL_REQUEST, 0x24, 0);
                break;
            }
            cc_msc_store32(cc_msc_block + 4, cc_msc.sectors - 1, true);
            cc_msc_store32(cc_msc_block + 8, MSC_BLOCK, true);
            uint32_t allocation = cc_msc_be32(cdb + 10);
            cmd.size = allocation < 32 ? allocation : 32;
            cmd.needs_media = true;
            break;
        }
        case 0x28: case 0x2A: case 0xA8: case 0xAA: case 0x88: case 0x8A: { // READ/WRITE
            bool wide = min_size == 16;
            cmd.lba = cc_msc_be32(cdb + (wide ? 6 : 2));
            uint32_t count = min_size == 10 ? cc_msc_be16(cdb + 7) :
                             cc_msc_be32(cdb + (wide ? 10 : 6));
            cmd.needs_media = true;
            if (!count) break;
            if ((wide && cc_msc_be32(cdb + 2)) || cmd.lba >= cc_msc.sectors ||
                count > cc_msc.sectors - cmd.lba || count > UINT32_MAX / MSC_BLOCK) {
                cmd.status = cc_msc_fail(MSC_ILLEGAL_REQUEST, 0x21, 0);
                break;
            }
            cmd.size = count * MSC_BLOCK;
            cmd.blocks = true;
            cmd.dir = (cdb[0] & 2) ? MSC_OUT : MSC_IN;
            break;
        }
        case 0x2F: // VERIFY (10), without host comparison data
            cmd.needs_media = true;
            if (cdb[1] & 6) cmd.status = cc_msc_fail(MSC_ILLEGAL_REQUEST, 0x24, 0);
            break;
        case 0x35: case 0x91: // SYNCHRONIZE CACHE (10/16)
            cmd.sync = true;
            break;
        default:
            cmd.status = cc_msc_fail(MSC_ILLEGAL_REQUEST, 0x20, 0);
            break;
    }
    if (cmd.size && !cmd.dir) cmd.dir = MSC_IN;
    return cmd;
}

// Return true only after a successful eject CSW has been delivered.
static bool cc_msc_bot_command(const uint8_t *cbw, int size) {
    if (size != 31 || cc_msc_le32(cbw) != 0x43425355 ||
        (cbw[12] & 0x7F) || cbw[13] || !cbw[14] || cbw[14] > 16) {
        cc_msc_stall(true);
        cc_msc_stall(false);
        cc_msc.recovery = true;
        return false;
    }
    uint32_t host_size = cc_msc_le32(cbw + 8);
    uint8_t host_dir = host_size ? (cbw[12] & 0x80 ? MSC_IN : MSC_OUT) : MSC_NONE;
    cc_msc_command_t cmd = cc_msc_decode(cbw + 15, cbw[14]);
    uint32_t done = 0;
    uint8_t status = cmd.status;
    cc_msc.eject_after_status = false;

    if (cmd.dir && host_dir != cmd.dir) {
        if (host_dir) cc_msc_stall(host_dir == MSC_IN);
        status = MSC_PHASE_ERROR;
    } else if (cmd.dir == MSC_OUT && host_size < cmd.size) {
        // Reject short writes before changing any sector.
        cc_msc_stall(false);
        status = MSC_PHASE_ERROR;
    } else {
        if (!status && cmd.needs_media && !cc_msc_media_ready())
            status = cc_msc_fail(MSC_NOT_READY, 0x3A, 0);
        if (!status && cmd.sync && !cc_msc_sync())
            status = cc_msc_fail(MSC_MEDIUM_ERROR, 0x0C, 0);
        if (!status && cmd.change_prevent) cc_msc.prevent_eject = cmd.prevent;
        if (!status && cmd.eject && host_dir == MSC_NONE) cc_msc.eject_after_status = true;

        uint32_t transfer = cmd.size < host_size ? cmd.size : host_size;
        while (!status && done < transfer) {
            uint16_t n = transfer - done > MSC_BLOCK ? MSC_BLOCK : transfer - done;
            uint32_t lba = cmd.lba + done / MSC_BLOCK;
            if (host_dir == MSC_IN && cmd.blocks && !cc_msc_read(lba, cc_msc_block)) {
                status = cc_msc_fail(MSC_MEDIUM_ERROR, 0x11, 0);
                break;
            }
            int count = cc_msc_xfer(host_dir == MSC_IN, cc_msc_block, n);
            if (count < 0) return false;
            if (count != n) {
                status = MSC_PHASE_ERROR;
                break;
            }
            if (host_dir == MSC_OUT && !cc_msc_write(lba, cc_msc_block)) {
                status = cc_msc_fail(MSC_MEDIUM_ERROR, 0x0C, 0);
                break;
            }
            done += n;
        }
        if (host_dir == MSC_IN && done < host_size && done % MSC_PACKET == 0) {
            // Short data stage before the CSW, including the no-data/error cases.
            if (cc_msc_xfer(true, cc_msc_block, 0) < 0) return false;
        } else if (host_dir == MSC_OUT && done < host_size) {
            cc_msc_stall(false);
        }
        if (cmd.dir == MSC_IN && cmd.size > host_size) status = MSC_PHASE_ERROR;
    }

    uint8_t trailer[13] = {'U', 'S', 'B', 'S'};
    memcpy(trailer + 4, cbw + 4, 4);
    cc_msc_store32(trailer + 8, host_size - done, false);
    trailer[12] = status;
    if (cc_msc_xfer(true, trailer, sizeof(trailer)) != sizeof(trailer)) return false;
    if (status == MSC_PHASE_ERROR) cc_msc.recovery = true;
    if (!status && cbw[15] == 0x03) cc_msc.sense = cc_msc.asc = cc_msc.ascq = 0;
    return cc_msc.eject_after_status;
}
