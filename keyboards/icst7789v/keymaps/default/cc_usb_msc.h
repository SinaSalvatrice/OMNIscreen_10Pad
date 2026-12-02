// Exclusive USB MSC mode using the same ChibiOS RP2040 driver as normal QMK.
#pragma once

#include "usb_main.h"
#include "cc_usb_msc_bot.h"

#define CC_MSC_EP 1u
#define CC_MSC_PID (PRODUCT_ID ^ 0x8000u)

static const uint8_t cc_msc_device_desc[] = {
    18, USB_DESCRIPTOR_DEVICE, 0, 2, 0, 0, 0, MSC_PACKET,
    VENDOR_ID & 255, VENDOR_ID >> 8, CC_MSC_PID & 255, CC_MSC_PID >> 8,
    0x00, 0x01, 0, 2, 0, 1,
};
static const uint8_t cc_msc_config_desc[] = {
    9, USB_DESCRIPTOR_CONFIGURATION, 32, 0, 1, 1, 0, 0x80, 125,
    9, USB_DESCRIPTOR_INTERFACE, 0, 0, 2, 0x08, 0x06, 0x50, 0,
    7, USB_DESCRIPTOR_ENDPOINT, 0x80 | CC_MSC_EP, 2, MSC_PACKET, 0, 0,
    7, USB_DESCRIPTOR_ENDPOINT, CC_MSC_EP, 2, MSC_PACKET, 0, 0,
};
static const uint8_t cc_msc_languages[] = {4, USB_DESCRIPTOR_STRING, 0x09, 0x04};
static const uint8_t cc_msc_product[] = {
    22, USB_DESCRIPTOR_STRING, 'O',0,'m',0,'n',0,'i',0,'P',0,'a',0,'d',0,' ',0,'S',0,'D',0,
};

static USBInEndpointState cc_msc_bulk_in;
static USBOutEndpointState cc_msc_bulk_out;
static const USBEndpointConfig cc_msc_bulk = {
    .ep_mode = USB_EP_MODE_TYPE_BULK,
    .in_maxsize = MSC_PACKET,
    .out_maxsize = MSC_PACKET,
    .in_state = &cc_msc_bulk_in,
    .out_state = &cc_msc_bulk_out,
};

static volatile uint32_t cc_msc_usb_epoch;
static volatile bool cc_msc_restart_usb;
static uint32_t cc_msc_transaction_epoch;
static bool cc_msc_resume_in, cc_msc_resume_out;
static bool cc_msc_media_lost;

static const USBDescriptor *cc_msc_descriptor(USBDriver *driver, uint8_t type, uint8_t index, uint16_t lang) {
    (void)driver;
    (void)lang;
    static const USBDescriptor device = {sizeof(cc_msc_device_desc), cc_msc_device_desc};
    static const USBDescriptor config = {sizeof(cc_msc_config_desc), cc_msc_config_desc};
    static const USBDescriptor languages = {sizeof(cc_msc_languages), cc_msc_languages};
    static const USBDescriptor product = {sizeof(cc_msc_product), cc_msc_product};
    if (type == USB_DESCRIPTOR_DEVICE && !index) return &device;
    if (type == USB_DESCRIPTOR_CONFIGURATION && !index) return &config;
    if (type == USB_DESCRIPTOR_STRING && !index) return &languages;
    if (type == USB_DESCRIPTOR_STRING && index == 2) return &product;
    return NULL;
}

static void cc_msc_event(USBDriver *driver, usbevent_t event) {
    const uint16_t bulk = 1u << CC_MSC_EP;
    if (event == USB_EVENT_SUSPEND) {
        // ChibiOS clears the software flags at suspend. The RP2040's
        // endpoint buffers stay armed, so restore the flags before resume.
        cc_msc_resume_in = (driver->transmitting & bulk) != 0;
        cc_msc_resume_out = (driver->receiving & bulk) != 0;
    } else if (event == USB_EVENT_WAKEUP && driver->state == USB_ACTIVE) {
        if (cc_msc_resume_in) driver->transmitting |= bulk;
        if (cc_msc_resume_out) driver->receiving |= bulk;
    }
    if (event == USB_EVENT_CONFIGURED) {
        osalSysLockFromISR();
        usbInitEndpointI(driver, CC_MSC_EP, &cc_msc_bulk);
        osalSysUnlockFromISR();
    }
    switch (event) {
        case USB_EVENT_RESET:
        case USB_EVENT_UNCONFIGURED:
        case USB_EVENT_CONFIGURED:
            ++cc_msc_usb_epoch;
            break;
        default:
            break;
    }
}

static void cc_msc_reset_complete(USBDriver *driver) {
    ++cc_msc_usb_epoch;
    // This RP2040 HAL has no API to abort a single queued endpoint. If
    // the host abandoned an armed transfer, reset the peripheral instead
    // of treating the next CBW as data from the abandoned command.
    if ((driver->receiving | driver->transmitting) & (1u << CC_MSC_EP))
        cc_msc_restart_usb = true;
}

static bool cc_msc_requests(USBDriver *driver) {
    const uint8_t *s = driver->setup;
    static uint8_t zero = 0;
    if (s[2] || s[3] || s[4] || s[5] || s[7]) return false;
    if ((s[0] == 0xA1 && s[1] == 0xFE && s[6] == 1) ||
        (s[0] == 0x81 && s[1] == USB_REQ_GET_INTERFACE && s[6] == 1)) {
        usbSetupTransfer(driver, &zero, 1, NULL);
        return true;
    }
    if (s[0] == 0x21 && s[1] == 0xFF && s[6] == 0) {
        usbSetupTransfer(driver, NULL, 0, cc_msc_reset_complete);
        return true;
    }
    return false;
}

static const USBConfig cc_msc_usb = {
    .event_cb = cc_msc_event,
    .get_descriptor_cb = cc_msc_descriptor,
    .requests_hook_cb = cc_msc_requests,
};

static bool cc_msc_usb_alive(void) {
    return cc_msc_usb_epoch == cc_msc_transaction_epoch && !cc_msc_restart_usb &&
           (USB_DRIVER.state == USB_ACTIVE || USB_DRIVER.state == USB_SUSPENDED);
}

static int cc_msc_xfer(bool in, uint8_t *buffer, uint16_t size) {
    while (true) {
        chSysLock();
        if (!cc_msc_usb_alive()) {
            chSysUnlock();
            return -1;
        }
        if (USB_DRIVER.state == USB_SUSPENDED) {
            chSysUnlock();
            chThdSleepMilliseconds(1);
            continue;
        }
        usbepstatus_t status = in ? usb_lld_get_status_in(&USB_DRIVER, CC_MSC_EP) :
                                   usb_lld_get_status_out(&USB_DRIVER, CC_MSC_EP);
        if (status == EP_STATUS_ACTIVE) {
            if (in) usbStartTransmitI(&USB_DRIVER, CC_MSC_EP, buffer, size);
            else usbStartReceiveI(&USB_DRIVER, CC_MSC_EP, buffer, size);
            chSysUnlock();
            break;
        }
        chSysUnlock();
        chThdSleepMilliseconds(1);
    }

    while (true) {
        chSysLock();
        if (!cc_msc_usb_alive()) {
            chSysUnlock();
            return -1;
        }
        bool busy = USB_DRIVER.state == USB_SUSPENDED ||
                    (in ? usbGetTransmitStatusI(&USB_DRIVER, CC_MSC_EP) :
                          usbGetReceiveStatusI(&USB_DRIVER, CC_MSC_EP));
        if (!busy) {
            int count = in ? size : (int)usbGetReceiveTransactionSizeX(&USB_DRIVER, CC_MSC_EP);
            chSysUnlock();
            return count;
        }
        chSysUnlock();
        chThdSleepMilliseconds(1);
    }
}

static void cc_msc_stall(bool in) {
    chSysLock();
    if (cc_msc_usb_alive() && USB_DRIVER.state == USB_ACTIVE) {
        if (in) usbStallTransmitI(&USB_DRIVER, CC_MSC_EP);
        else usbStallReceiveI(&USB_DRIVER, CC_MSC_EP);
    }
    chSysUnlock();
}

static bool cc_msc_media_ready(void) {
    if (!cc_msc_media_lost && (disk_status(0) || !cc_sd_same_card())) {
        cc_msc_media_lost = true;
        // The exported device stays empty until reboot if the card changes.
        cc_sd_disk_forget();
    }
    return !cc_msc_media_lost;
}

static bool cc_msc_read(uint32_t lba, uint8_t *buffer) {
    return !cc_msc_media_lost && disk_read(0, buffer, lba, 1) == RES_OK;
}

static bool cc_msc_write(uint32_t lba, const uint8_t *buffer) {
    return cc_msc_usb_alive() && cc_msc_media_ready() && disk_write(0, buffer, lba, 1) == RES_OK;
}

static bool cc_msc_sync(void) {
    return cc_msc_media_ready() && disk_ioctl(0, CTRL_SYNC, NULL) == RES_OK;
}

static void cc_msc_connect(void) {
    usbDisconnectBus(&USB_DRIVER);
    usbStop(&USB_DRIVER);
    wait_ms(180);
    cc_msc_restart_usb = false;
    ++cc_msc_usb_epoch;
    usbStart(&USB_DRIVER, &cc_msc_usb);
    usbConnectBus(&USB_DRIVER);
}

static void cc_msc_screen(const char *title, const char *status, const char *hint) {
    const uint16_t accent = C_CYAN;
    // Keep this mode/status visible even if the keymap backlight was off.
    pwmEnableChannel(&PWMD3, 1, 490);
    lcd_fill(0, 0, LCD_W, LCD_H, C_BLACK);
    lcd_fill(16, 24, 288, 3, accent);
    cc_draw_text(16, 48, title, 2, accent);
    lcd_fill(16, 89, 288, 86, 0x1926);
    cc_draw_text(26, 108, status, 1, C_WHITE);
    cc_draw_text(26, 141, hint, 1, C_WHITE);
}

static void cc_msc_run(void) {
    cc_release_host_inputs();
    cc_msc_screen("MASSENSPEICHER", "SD-KARTE WIRD FREIGEGEBEN", "BITTE WARTEN");
    // Don't expose the card while FatFs still owns an open transfer.
    if (!cc_sd_msc_acquire()) {
        cc_msc_screen("MASSENSPEICHER", "SD NICHT BEREIT", "KARTE PRUEFEN / APP-TRANSFER BEENDEN");
        wait_ms(1700);
        cc_display_backlight_apply(cc_backlight_awake);
        cc_dirty = true;
        cc_last_draw = timer_read() - 35u;
        return;
    }

    wait_ms(25);
    cc_msc = (typeof(cc_msc)){0};
    cc_msc.sectors = cc_sd_sectors;
    cc_msc_media_lost = false;
    cc_msc_screen("MASSENSPEICHER", "SD-KARTE ALS USB-LAUFWERK", "ZUM BEENDEN IN WINDOWS AUSWERFEN");
    cc_msc_connect();
    uint8_t wrapper[MSC_PACKET];
    while (true) {
        if (cc_msc_restart_usb && USB_DRIVER.state != USB_SUSPENDED) cc_msc_connect();
        if (USB_DRIVER.state == USB_ACTIVE &&
            (!cc_msc.recovery || cc_msc_transaction_epoch != cc_msc_usb_epoch)) {
            cc_msc.recovery = false;
            cc_msc_transaction_epoch = cc_msc_usb_epoch;
            int got = cc_msc_xfer(false, wrapper, sizeof(wrapper));
            if (got >= 0 && cc_msc_bot_command(wrapper, got)) break;
        } else {
            chThdSleepMilliseconds(5);
        }
    }

    // The terminal SCSI command already synced the disk; its CSW arrived.
    wait_ms(150);
    usbDisconnectBus(&USB_DRIVER);
    usbStop(&USB_DRIVER);
    wait_ms(180);
    soft_reset_keyboard();
}
