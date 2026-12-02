// One owner of the physical card. Called by the FatFs worker between jobs.
#pragma once

enum { CC_SD_MSC_IDLE, CC_SD_MSC_WAIT, CC_SD_MSC_ACTIVE, CC_SD_MSC_DENIED };
static uint8_t cc_sd_msc_state;

static bool cc_sd_msc_worker_idle(void) {
    chSysLock();
    uint8_t state = cc_sd_msc_state;
    bool rpc_pending = cc_sd_rpc.state == CC_SD_PENDING;
    chSysUnlock();

    if (state == CC_SD_MSC_ACTIVE) return true;
    if (state != CC_SD_MSC_WAIT) return false;

    bool ready = !rpc_pending && !cc_sd_file_open && !cc_sd_dir_open;
    if (ready) {
        // Drop FatFs metadata and any read-only macro handle. No volume
        // stays mounted while Windows has the writeable block device.
        cc_sd_unmount();
        ready = cc_sd_card() == FR_OK;
    }
    chSysLock();
    if (cc_sd_msc_state == CC_SD_MSC_WAIT)
        cc_sd_msc_state = ready ? CC_SD_MSC_ACTIVE : CC_SD_MSC_DENIED;
    state = cc_sd_msc_state;
    chSysUnlock();
    return state == CC_SD_MSC_ACTIVE;
}

static bool cc_sd_msc_acquire(void) {
    if (!cc_sd_worker_started) return false;

    chSysLock();
    cc_sd_msc_state = CC_SD_MSC_WAIT;
    chSysUnlock();
    uint32_t start = timer_read32();
    while (true) {
        bool timeout = timer_elapsed32(start) >= 2500u;
        chSysLock();
        uint8_t state = cc_sd_msc_state;
        if (state == CC_SD_MSC_DENIED || (state == CC_SD_MSC_WAIT && timeout)) {
            cc_sd_msc_state = CC_SD_MSC_IDLE;
            chSysUnlock();
            return false;
        }
        chSysUnlock();
        if (state == CC_SD_MSC_ACTIVE) return true;
        chThdSleepMilliseconds(1);
    }
}
