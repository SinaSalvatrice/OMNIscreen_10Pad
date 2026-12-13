// The SD worker owns FatFs. The QMK task exchanges small messages with it.
#pragma once

#define CC_SD_FIRST_ACTION 0x8000u
#define CC_SD_LAST_ACTION 0xFFFEu
#define CC_SD_PATH_MAX 1023u
#define CC_SD_CHUNK 26u
#define CC_SD_STAGE "/.omnipad-upload.tmp"
#define CC_SD_MACROS "/OMNIPAD"
#define CC_SD_MACRO_HEADER 40u

enum {
    CC_SD_INFO = 1, CC_SD_PATH_RESET, CC_SD_PATH_ADD, CC_SD_LIST_OPEN,
    CC_SD_LIST_NEXT, CC_SD_LIST_NAME, CC_SD_MKDIR, CC_SD_REMOVE, CC_SD_READ_OPEN,
    CC_SD_READ, CC_SD_WRITE_OPEN, CC_SD_WRITE, CC_SD_COMMIT, CC_SD_CLOSE,
    CC_SD_FORMAT, CC_SD_WRITE_MACRO, CC_SD_READ_SEEK
};
enum {
    CC_SD_NO_CARD = 240, CC_SD_WRONG_CARD, CC_SD_SHORT_WRITE, CC_SD_BAD_TRANSFER,
    CC_SD_END, CC_SD_BUSY = 253, CC_SD_QUEUED, CC_SD_NO_RESULT
};

static FATFS cc_sd_fs;
static FIL cc_sd_file, cc_sd_player;
static DIR cc_sd_dir;
static FILINFO cc_sd_entry;
static bool cc_sd_file_open, cc_sd_uploading, cc_sd_dir_open, cc_sd_player_open;
static uint32_t cc_sd_volume;
static uint32_t cc_sd_write_size, cc_sd_write_crc, cc_sd_admin_at, cc_sd_format_seed;
static uint16_t cc_sd_path_size, cc_sd_name_size;
static char cc_sd_path[CC_SD_PATH_MAX + 1u];
static char cc_sd_destination[CC_SD_PATH_MAX + 1u];
static uint8_t cc_sd_format_buffer[4096];

static struct {
    uint32_t epoch, volume, heartbeat;
    uint16_t action;
    uint8_t next, size;
    bool done, fault;
    uint8_t bytes[192];
} cc_sd_play;
static uint32_t cc_sd_worker_epoch, cc_sd_player_remaining;

static struct {
    uint8_t state, sequence, op, result;
    uint8_t request[27], reply[27];
} cc_sd_rpc;
enum { CC_SD_IDLE, CC_SD_PENDING, CC_SD_WORKING, CC_SD_FINISHED };
static bool cc_sd_worker_started;

DWORD get_fattime(void) {
    return cc_sd_format_seed ? cc_sd_format_seed : ((DWORD)(2026 - 1980) << 25) | (1ul << 21) | (1ul << 16);
}

static uint32_t cc_sd_get32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static void cc_sd_put32(uint8_t *p, uint32_t n) {
    for (uint8_t i = 0; i < 4; ++i) p[i] = n >> (8 * i);
}

static void cc_sd_macro_path(char *out, uint16_t action) {
    static const char hex[] = "0123456789ABCDEF";
    memcpy(out, CC_SD_MACROS "/", sizeof(CC_SD_MACROS));
    char *p = out + sizeof(CC_SD_MACROS);
    for (int8_t shift = 12; shift >= 0; shift -= 4) *p++ = hex[(action >> shift) & 15u];
    memcpy(p, ".OMP", 5);
}

static void cc_sd_play_fail(void) {
    chSysLock();
    if (cc_sd_play.epoch == cc_sd_worker_epoch) cc_sd_play.fault = true;
    chSysUnlock();
}

static void cc_sd_unmount(void) {
    f_mount(NULL, "", 0);
    cc_sd_volume = 0;
    if (cc_sd_player_open) cc_sd_play_fail();
    cc_sd_file_open = cc_sd_uploading = cc_sd_dir_open = cc_sd_player_open = false;
    cc_sd_name_size = 0;
    cc_sd_disk_forget();
}

static bool cc_sd_same_card(void) {
    return cc_sd_cid && cc_sd_read_cid() == cc_sd_cid;
}

static uint8_t cc_sd_card(void) {
    if (cc_sd_same_card()) return FR_OK;
    cc_sd_unmount();
    DSTATUS status = disk_initialize(0);
    if (status & STA_NODISK) return CC_SD_NO_CARD;
    return status ? FR_NOT_READY : FR_OK;
}

static uint8_t cc_sd_mount(void) {
    uint8_t result = cc_sd_card();
    if (result || cc_sd_volume) return result;
    result = f_mount(&cc_sd_fs, "", 1);
    if (result) return result;
    uint8_t boot[512];
    if (disk_read(0, boot, cc_sd_fs.volbase, 1) != RES_OK) return FR_DISK_ERR;
    uint32_t serial = cc_sd_get32(&boot[cc_sd_fs.fs_type == FS_FAT32 ? 67 : 39]);
    cc_sd_volume = (cc_sd_cid ^ serial) * 16777619u;
    if (!cc_sd_volume) cc_sd_volume = 1;
    return FR_OK;
}

static bool cc_sd_path_valid(void) {
    if (cc_sd_path[0] != '/') return false;
    if (cc_sd_path_size == 1) return true;
    for (const char *part = cc_sd_path + 1, *p = part; ; ++p) {
        unsigned char c = *p;
        if (!c || c == '/') {
            if (p == part || p[-1] == '.' || p[-1] == ' ') return false;
            if (!c) return true;
            part = p + 1;
        } else if (c < 32u || strchr(":\\*?\"<>|", c)) {
            return false;
        }
    }
}

static bool cc_sd_same_prefix(const char *path, const char *prefix) {
    while (*prefix) {
        char c = *path++;
        if (c >= 'a' && c <= 'z') c -= 'a' - 'A';
        if (c != *prefix++) return false;
    }
    return !*path || *path == '/';
}

static bool cc_sd_protected(void) {
    return cc_sd_path_size == 1 || cc_sd_same_prefix(cc_sd_path, CC_SD_MACROS) ||
           cc_sd_same_prefix(cc_sd_path, "/.OMNIPAD-UPLOAD.TMP");
}

static uint8_t cc_sd_finish_admin(void) {
    uint8_t result = FR_OK;
    if (cc_sd_file_open || cc_sd_dir_open) {
        if (!cc_sd_same_card()) {
            cc_sd_unmount();
            return CC_SD_WRONG_CARD;
        }
    }
    if (cc_sd_file_open) {
        result = f_close(&cc_sd_file);
        cc_sd_file_open = false;
        if (!result && cc_sd_uploading) result = f_unlink(CC_SD_STAGE);
        cc_sd_uploading = false;
    }
    if (cc_sd_dir_open) {
        uint8_t closed = f_closedir(&cc_sd_dir);
        if (!result) result = closed;
        cc_sd_dir_open = false;
    }
    cc_sd_name_size = 0;
    return result;
}

static uint8_t cc_sd_begin_write(const char *path) {
    uint8_t result = f_stat(path, &cc_sd_entry);
    if (!result) return FR_EXIST;
    if (result != FR_NO_FILE) return result;
    memcpy(cc_sd_destination, path, strlen(path) + 1u);
    result = f_open(&cc_sd_file, CC_SD_STAGE, FA_CREATE_ALWAYS | FA_WRITE);
    if (!result) {
        cc_sd_file_open = cc_sd_uploading = true;
        cc_sd_write_size = 0;
        cc_sd_write_crc = ~0u;
    }
    return result;
}

static uint8_t cc_sd_command_run(uint8_t op, const uint8_t *request, uint8_t *reply) {
    FRESULT result;
    UINT count;
    cc_sd_admin_at = timer_read32();
    switch (op) {
        case CC_SD_PATH_RESET:
            cc_sd_path[0] = 0;
            cc_sd_path_size = 0;
            return FR_OK;
        case CC_SD_PATH_ADD:
            count = request[0];
            if (!count || count > CC_SD_CHUNK || cc_sd_path_size + count > CC_SD_PATH_MAX ||
                memchr(request + 1, 0, count)) return FR_INVALID_NAME;
            memcpy(cc_sd_path + cc_sd_path_size, request + 1, count);
            cc_sd_path_size += count;
            cc_sd_path[cc_sd_path_size] = 0;
            return FR_OK;
        case CC_SD_INFO: {
            uint8_t status = cc_sd_mount();
            cc_sd_put32(reply + 1, cc_sd_cid);
            cc_sd_put32(reply + 5, cc_sd_sectors);
            if (status == FR_NO_FILESYSTEM) return FR_OK;
            if (status) return status;
            DWORD clusters;
            FATFS *fs;
            result = f_getfree("", &clusters, &fs);
            if (result) return result;
            reply[0] = fs->fs_type;
            cc_sd_put32(reply + 5, (fs->n_fatent - 2u) * fs->csize);
            cc_sd_put32(reply + 9, clusters * fs->csize);
            cc_sd_put32(reply + 13, cc_sd_volume);
            return FR_OK;
        }
        case CC_SD_FORMAT: {
            if (cc_sd_file_open || cc_sd_dir_open) return CC_SD_BUSY;
            uint32_t target = cc_sd_get32(request);
            if (!target || cc_sd_card() || cc_sd_cid != target) return CC_SD_WRONG_CARD;
            cc_sd_unmount();
            if (disk_initialize(0) || cc_sd_cid != target) return CC_SD_WRONG_CARD;
            const MKFS_PARM format = {.fmt = FM_FAT32, .n_fat = 2};
            cc_sd_format_seed = target ^ timer_read32() ^ cc_sd_get32(request + 4);
            result = f_mkfs("", &format, cc_sd_format_buffer, sizeof(cc_sd_format_buffer));
            cc_sd_format_seed = 0;
            if (result) return result;
            return cc_sd_mount();
        }
        case CC_SD_CLOSE:
            return cc_sd_finish_admin();
        case CC_SD_LIST_NEXT:
        case CC_SD_LIST_NAME:
            if (!cc_sd_dir_open) return FR_INVALID_OBJECT;
            if (op == CC_SD_LIST_NAME) {
                uint16_t offset = request[0] | ((uint16_t)request[1] << 8);
                if (offset >= cc_sd_name_size) return FR_INVALID_PARAMETER;
                count = MIN(CC_SD_CHUNK, cc_sd_name_size - offset);
                reply[0] = count;
                memcpy(reply + 1, cc_sd_entry.fname + offset, count);
                return FR_OK;
            }
            if (!cc_sd_same_card()) {
                cc_sd_unmount();
                return CC_SD_WRONG_CARD;
            }
            do {
                result = f_readdir(&cc_sd_dir, &cc_sd_entry);
                if (result) return result;
                if (!*cc_sd_entry.fname) return CC_SD_END;
            } while (cc_sd_same_prefix(cc_sd_entry.fname, ".OMNIPAD-UPLOAD.TMP"));
            cc_sd_name_size = strlen(cc_sd_entry.fname);
            reply[0] = cc_sd_entry.fattrib;
            cc_sd_put32(reply + 1, cc_sd_entry.fsize);
            reply[5] = cc_sd_name_size;
            reply[6] = cc_sd_name_size >> 8;
            count = MIN(20u, cc_sd_name_size);
            memcpy(reply + 7, cc_sd_entry.fname, count);
            return FR_OK;
        case CC_SD_READ_SEEK:
            if (!cc_sd_file_open || cc_sd_uploading || cc_sd_get32(request) > f_size(&cc_sd_file))
                return FR_INVALID_PARAMETER;
            return f_lseek(&cc_sd_file, cc_sd_get32(request));
        case CC_SD_READ:
        case CC_SD_WRITE:
        case CC_SD_COMMIT:
            if (!cc_sd_file_open || (op == CC_SD_READ) == cc_sd_uploading) return FR_INVALID_OBJECT;
            if (op == CC_SD_READ) {
                result = f_read(&cc_sd_file, reply + 1, CC_SD_CHUNK, &count);
                reply[0] = count;
                return result;
            }
            if (op == CC_SD_WRITE) {
                uint8_t length = request[0];
                if (!length || length > CC_SD_CHUNK || UINT32_MAX - cc_sd_write_size < length)
                    return FR_INVALID_PARAMETER;
                result = f_write(&cc_sd_file, request + 1, length, &count);
                if (result) return result;
                if (count != length) return CC_SD_SHORT_WRITE;
                for (uint8_t i = 0; i < length; ++i) {
                    cc_sd_write_crc ^= request[1 + i];
                    for (uint8_t bit = 0; bit < 8; ++bit)
                        cc_sd_write_crc = (cc_sd_write_crc >> 1) ^ ((cc_sd_write_crc & 1) ? 0xEDB88320u : 0);
                }
                cc_sd_write_size += length;
                return FR_OK;
            }
            if (cc_sd_write_size != cc_sd_get32(request) || ~cc_sd_write_crc != cc_sd_get32(request + 4))
                return CC_SD_BAD_TRANSFER;
            if (!cc_sd_same_card()) {
                cc_sd_unmount();
                return CC_SD_WRONG_CARD;
            }
            result = f_close(&cc_sd_file);
            if (result) return result;
            cc_sd_file_open = cc_sd_uploading = false;
            return f_rename(CC_SD_STAGE, cc_sd_destination);
        default: break;
    }

    if (cc_sd_file_open || cc_sd_dir_open) return CC_SD_BUSY;
    if (op != CC_SD_WRITE_MACRO && !cc_sd_path_valid()) return FR_INVALID_NAME;
    uint8_t status = cc_sd_mount();
    if (status) return status;
    if (op == CC_SD_WRITE_MACRO) {
        uint16_t action = request[0] | ((uint16_t)request[1] << 8);
        if (action < CC_SD_FIRST_ACTION || action > CC_SD_LAST_ACTION) return FR_INVALID_PARAMETER;
        if (cc_sd_get32(request + 2) != cc_sd_volume) return CC_SD_WRONG_CARD;
        result = f_mkdir(CC_SD_MACROS);
        if (result != FR_OK && result != FR_EXIST) return result;
        char path[sizeof(CC_SD_MACROS) + 9];
        cc_sd_macro_path(path, action);
        return cc_sd_begin_write(path);
    }
    if (cc_sd_get32(request) != cc_sd_volume) return CC_SD_WRONG_CARD;
    if (cc_sd_same_prefix(cc_sd_path, "/.OMNIPAD-UPLOAD.TMP")) return FR_DENIED;
    switch (op) {
        case CC_SD_LIST_OPEN:
            result = f_opendir(&cc_sd_dir, cc_sd_path);
            cc_sd_dir_open = !result;
            return result;
        case CC_SD_READ_OPEN:
            result = f_open(&cc_sd_file, cc_sd_path, FA_READ);
            cc_sd_file_open = !result;
            if (!result) cc_sd_put32(reply, f_size(&cc_sd_file));
            return result;
        case CC_SD_MKDIR:
            return cc_sd_protected() ? FR_DENIED : f_mkdir(cc_sd_path);
        case CC_SD_REMOVE:
            return cc_sd_protected() ? FR_DENIED : f_unlink(cc_sd_path);
        case CC_SD_WRITE_OPEN:
            return cc_sd_protected() ? FR_DENIED : cc_sd_begin_write(cc_sd_path);
        default: return FR_INVALID_PARAMETER;
    }
}

static void cc_sd_play_start(uint16_t action, uint32_t volume) {
    chSysLock();
    ++cc_sd_play.epoch;
    cc_sd_play.volume = volume;
    cc_sd_play.action = action;
    cc_sd_play.next = cc_sd_play.size = 0;
    cc_sd_play.done = false;
    cc_sd_play.heartbeat = 0;
    cc_sd_play.fault = !cc_sd_worker_started || !volume;
    chSysUnlock();
    // Only the worker updates heartbeat after opening or checking the card.
}

// Relative time in milliseconds is taken outside the system lock.
static uint32_t cc_sd_play_alive_at(void) {
    chSysLock();
    uint32_t value = cc_sd_play.fault ? UINT32_MAX : cc_sd_play.heartbeat;
    chSysUnlock();
    return value;
}

static void cc_sd_play_cancel(void) {
    chSysLock();
    if (cc_sd_play.action) {
        ++cc_sd_play.epoch;
        cc_sd_play.action = 0;
    }
    chSysUnlock();
}

static int8_t cc_sd_play_next(uint8_t *step) {
    int8_t result = 0;
    chSysLock();
    if (cc_sd_play.fault) {
        result = -2;
    } else if (cc_sd_play.next < cc_sd_play.size) {
        memcpy(step, cc_sd_play.bytes + cc_sd_play.next, 3);
        cc_sd_play.next += 3;
        result = 1;
    } else if (cc_sd_play.done) {
        result = -1;
    }
    chSysUnlock();
    return result;
}

static void cc_sd_player_io(void) {
    chSysLock();
    uint32_t epoch = cc_sd_play.epoch, volume = cc_sd_play.volume;
    uint16_t action = cc_sd_play.action;
    bool read_more = cc_sd_play.next == cc_sd_play.size && !cc_sd_play.done;
    bool failed = cc_sd_play.fault;
    uint32_t heartbeat = cc_sd_play.heartbeat;
    chSysUnlock();

    if (cc_sd_worker_epoch != epoch) {
        if (cc_sd_player_open) f_close(&cc_sd_player);
        cc_sd_player_open = false;
        cc_sd_worker_epoch = epoch;
        if (!action || failed) return;
        char path[sizeof(CC_SD_MACROS) + 9];
        cc_sd_macro_path(path, action);
        if (cc_sd_mount() || volume != cc_sd_volume || f_open(&cc_sd_player, path, FA_READ)) {
            cc_sd_play_fail();
            return;
        }
        cc_sd_player_open = true;
        uint8_t header[CC_SD_MACRO_HEADER];
        UINT got;
        FSIZE_t size = f_size(&cc_sd_player);
        if (size <= sizeof(header) || f_read(&cc_sd_player, header, sizeof(header), &got) ||
            got != sizeof(header) || memcmp(header, "OMS1", 4) ||
            !(cc_sd_player_remaining = cc_sd_get32(header + 36)) ||
            cc_sd_player_remaining % 3 || cc_sd_player_remaining > size - sizeof(header)) {
            f_close(&cc_sd_player);
            cc_sd_player_open = false;
            cc_sd_play_fail();
            return;
        }
        heartbeat = 0;
    }
    if (!cc_sd_player_open) return;
    if (!heartbeat || timer_elapsed32(heartbeat) >= 200u) {
        if (!cc_sd_same_card()) {
            cc_sd_unmount();
            return;
        }
        heartbeat = timer_read32();
    }
    uint8_t block[sizeof(cc_sd_play.bytes)];
    UINT got = 0;
    bool end = false;
    if (read_more) {
        UINT wanted = MIN(sizeof(block), cc_sd_player_remaining);
        if (f_read(&cc_sd_player, block, wanted, &got) || got != wanted) {
            if (cc_sd_disk_status) cc_sd_unmount();
            else {
                f_close(&cc_sd_player);
                cc_sd_player_open = false;
                cc_sd_play_fail();
            }
            return;
        }
        cc_sd_player_remaining -= got;
        end = !cc_sd_player_remaining;
    }
    chSysLock();
    if (cc_sd_play.epoch == epoch) {
        cc_sd_play.heartbeat = heartbeat;
        if (read_more) {
            memcpy(cc_sd_play.bytes, block, got);
            cc_sd_play.next = 0;
            cc_sd_play.size = got;
            cc_sd_play.done = end;
        }
    }
    chSysUnlock();
}

#include "cc_sd_names.h"
#include "cc_sd_msc_lease.h"

static THD_WORKING_AREA(cc_sd_stack, 6144);
static THD_FUNCTION(cc_sd_worker, unused) {
    (void)unused;
    while (true) {
        if (cc_sd_msc_worker_idle()) {
            chThdSleepMilliseconds(1);
            continue;
        }
        cc_sd_player_io();
        uint8_t op = 0, request[27], reply[27] = {0};
        chSysLock();
        if (cc_sd_rpc.state == CC_SD_PENDING) {
            op = cc_sd_rpc.op;
            memcpy(request, cc_sd_rpc.request, sizeof(request));
            cc_sd_rpc.state = CC_SD_WORKING;
        }
        chSysUnlock();
        if (op) {
            uint8_t result = cc_sd_command_run(op, request, reply);
            if (cc_sd_disk_status && cc_sd_volume) cc_sd_unmount();
            chSysLock();
            memcpy(cc_sd_rpc.reply, reply, sizeof(reply));
            cc_sd_rpc.result = result;
            cc_sd_rpc.state = CC_SD_FINISHED;
            chSysUnlock();
        } else {
            cc_sd_names_worker_io();
            if ((cc_sd_file_open || cc_sd_dir_open) && timer_elapsed32(cc_sd_admin_at) > 15000u)
                (void)cc_sd_finish_admin();
            chThdSleepMilliseconds(1);
        }
    }
}

static void cc_sd_start_worker(void) {
#if ICST_USE_HW_SPI
    cc_sd_bus_available = lcd_hw_active && panel_ready;
#endif
    if (cc_sd_bus_available) {
        cc_sd_worker_started = chThdCreateStatic(cc_sd_stack, sizeof(cc_sd_stack),
                                                chThdGetPriorityX() + 1, cc_sd_worker, NULL) != NULL;
    }
}

static bool cc_sd_hid_command(uint8_t *data, uint8_t length) {
    if (length != 32 || data[1] != 0 || data[2] != 0x6F) return false;
    uint8_t op = data[3], sequence = data[4];
    if (data[0] == id_custom_get_value && !op) {
        memset(data + 3, 0, 29);
        memcpy(data + 3, "SDF1", 4);
        data[7] = cc_sd_worker_started;
        return true;
    }
    if (data[0] == id_custom_set_value && op && op <= CC_SD_READ_SEEK && sequence) {
        chSysLock();
        if (!cc_sd_worker_started) {
            data[3] = FR_NOT_READY;
        } else if (cc_sd_rpc.state == CC_SD_PENDING || cc_sd_rpc.state == CC_SD_WORKING) {
            data[3] = CC_SD_BUSY;
        } else {
            cc_sd_rpc.sequence = sequence;
            cc_sd_rpc.op = op;
            memcpy(cc_sd_rpc.request, data + 5, sizeof(cc_sd_rpc.request));
            cc_sd_rpc.state = CC_SD_PENDING;
            data[3] = CC_SD_QUEUED;
        }
        chSysUnlock();
        return true;
    }
    if (data[0] == id_custom_get_value && op == 1 && sequence) {
        memset(data + 5, 0, 27);
        chSysLock();
        if (cc_sd_rpc.sequence != sequence || cc_sd_rpc.state == CC_SD_IDLE) {
            data[3] = CC_SD_NO_RESULT;
        } else if (cc_sd_rpc.state == CC_SD_FINISHED) {
            data[3] = cc_sd_rpc.result;
            memcpy(data + 5, cc_sd_rpc.reply, sizeof(cc_sd_rpc.reply));
        } else {
            data[3] = CC_SD_QUEUED;
        }
        chSysUnlock();
        return true;
    }
    data[0] = id_unhandled;
    return true;
}
