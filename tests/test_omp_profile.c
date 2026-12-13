// Boot and EEPROM tests include the production profile loader and validator.
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define KC_NO 0
#define KC_LSFT 225
#define KC_LCTL 224
#define KC_LALT 226
#define KC_SPC 44
#define KC_ENT 40
#define KC_MPLY 174
#define KC_MPRV 172
#define KC_MNXT 171
#define KC_VOLU 169
#define KC_VOLD 170
#define MS_WHLU 218
#define MS_WHLD 219
#define QK_TO 0x5200
#define CC_KEY_COUNT 10
#define CC_LAYER_COUNT 10
#define LCD_W 320
#define LCD_H 240
#define RGBLIGHT_LIMIT_VAL 64
static const struct {uint16_t accent_rgb565,taps[10];const char *labels[10];} cc_layers[10] = {
    [7]={.labels={"1","2","3","4","5","6","7","8","9","10"}},
    [8]={.labels={"1","2","3","4","5","6","7","8","9","10"}}
};
static uint8_t eeprom_bytes[16384];
static unsigned reads,writes;
void eeprom_read_block(void *out,const void *in,size_t n) {
    assert((uintptr_t)in+n<=sizeof(eeprom_bytes));memcpy(out,eeprom_bytes+(uintptr_t)in,n);++reads;
}
void eeprom_update_block(const void *in,void *out,size_t n) {
    assert((uintptr_t)out+n<=sizeof(eeprom_bytes));memcpy(eeprom_bytes+(uintptr_t)out,in,n);++writes;
}
void eeprom_update_dword(uint32_t *out,uint32_t value) {eeprom_update_block(&value,out,sizeof(value));}
#include "cc_editor_types.h"
int main(int argc,char **argv) {
    assert(argc==2);FILE *file=fopen(argv[1],"rb");assert(file);
    omp_profile_t fixture;assert(fread(&fixture,1,sizeof(fixture),file)==sizeof(fixture));fclose(file);
    assert(omp_profile_valid(&fixture));
#if CC_FW_OVERRIDE_ENABLED
    omp_load();
    assert(cc_firmware_override_active && omp_enabled && omp_layer_count()==7);
    assert(!reads && !writes); // Compiled boot never overwrites/depends on saved EEPROM.
    assert(!memcmp(&omp_profile,cc_fw_profile(),sizeof(omp_profile)));
    puts("OmniPad profile boot: PASS (ROM override, 7 layers, no EEPROM access)");
#else
    for (uint8_t count=1;count<=12;++count) {
        memset(eeprom_bytes,0,sizeof(eeprom_bytes));omp_generation=0;omp_active_slot=0;
        omp_incoming=fixture;omp_incoming.layer_count=count;omp_incoming.default_layer=0;
        omp_incoming.reserved=2;assert(omp_store());
        memset(&omp_profile,0,sizeof(omp_profile));omp_load();
        assert(omp_enabled && !cc_firmware_override_active);
        assert(omp_profile.layer_count==count && omp_profile.reserved==2);
    }
    // Genuine legacy seven-layer profiles still receive their old migration.
    memset(eeprom_bytes,0,sizeof(eeprom_bytes));omp_generation=0;omp_active_slot=0;
    omp_incoming=fixture;omp_incoming.layer_count=7;omp_incoming.reserved=0;
    assert(omp_store());omp_load();assert(omp_profile.layer_count==9);
    puts("OmniPad profile boot: PASS (12 profile sizes, legacy migration retained)");
#endif
    return 0;
}
