// Host regression tests include the actual firmware action engine.
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "quantum.h"
#define OMP_KEYS 12
#define OMP_LAYERS 12
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define KC_NO 0
#define KC_LALT 0xE2
#define KC_TRNS 1
#define KC_VOLU 0xA9
#define KC_VOLD 0xAA
#define QK_MACRO_0 0x7700
#define QK_MACRO_15 0x770F
#define CC_SD_FIRST_ACTION 0x8000
#define CC_SD_LAST_ACTION 0xFFFE
#define OMP_ZONE_DISPLAY 4
#define OMP_ACTION_MENU 0x7E43
#define RGBLIGHT_LIMIT_VAL 64
#define KEY_EVENT 0
#define QK_MODS_GET_BASIC_KEYCODE(c) ((c)&255)
#define IS_QK_TO(c) ((c)>=0x5200 && (c)<=0x521F)
#define IS_QK_MOMENTARY(c) ((c)>=0x5220 && (c)<=0x523F)
#define IS_QK_TOGGLE_LAYER(c) ((c)>=0x5260 && (c)<=0x527F)
#define QK_TO_GET_LAYER(c) ((c)&31)
#define QK_MOMENTARY_GET_LAYER(c) ((c)&31)
#define QK_TOGGLE_LAYER_GET_LAYER(c) ((c)&31)
typedef uint32_t layer_state_t;
typedef struct { uint8_t mode; uint16_t term, codes[5]; char label[12]; } omp_key_t;
typedef struct { uint8_t mode, reverse, deadband, step; uint16_t low, high, minimum, maximum; } omp_slider_t;
typedef struct { uint16_t start, length; } omp_macro_t;
typedef struct { int unused; } omp_zone_t;
typedef struct { struct { struct {int row,col;} key; bool pressed; uint16_t time; int type; } event; } keyrecord_t;
static struct {
    uint8_t layer_count, snippet_count;
    uint32_t sd_volume;
    struct { omp_key_t keys[OMP_KEYS]; omp_slider_t slider; } layers[OMP_LAYERS];
    omp_macro_t snippets[16]; uint8_t macro_pool[1152];
} omp_profile;
static bool omp_enabled=true, cc_home_view, cc_dirty;
static uint8_t cc_active;
static uint16_t now;
static layer_state_t layer_state, default_layer_state=2;
static uint8_t host_mods;
static unsigned host_down[256];
static uint16_t timer_read(void) {return now;}
static uint16_t timer_elapsed(uint16_t at) {return now-at;}
static uint32_t timer_read32(void) {return now;}
static uint32_t timer_elapsed32(uint32_t at) {return now-at;}
void add_mods(uint8_t m) {host_mods|=m;}
void del_mods(uint8_t m) {host_mods&=~m;}
void send_keyboard_report(void) {}
static void register_code(uint8_t c) {++host_down[c];}
static void unregister_code(uint8_t c) {assert(host_down[c]); --host_down[c];}
#define register_code16 register_code
#define unregister_code16 unregister_code
static void process_action(keyrecord_t *r, uint16_t code) {
    if (r->event.pressed) register_code(code); else unregister_code(code);
}
static uint16_t action_for_keycode(uint16_t c) {return c;}
static void layer_state_set(layer_state_t s) {
    layer_state=s; cc_active=0;
    while (s>>1) {s>>=1; ++cc_active;}
}
static void layer_move(uint8_t l) {layer_state_set(1u<<l);}
static void layer_invert(uint8_t l) {layer_state_set(layer_state^(1u<<l));}
static void cc_sd_play_cancel(void) {}
static void cc_sd_play_start(uint16_t c, uint32_t v) {(void)c;(void)v;}
static uint32_t cc_sd_play_alive_at(void) {return now;}
static int8_t cc_sd_play_next(uint8_t *s) {(void)s;return 0;}
#include "cc_editor_actions.h"
static bool omp_native_lighting(uint16_t c, bool p) {(void)c;(void)p;return false;}
static bool omp_device_action(uint16_t c, bool p) {(void)c;(void)p;return false;}
static void omp_react(uint8_t z) {(void)z;}
static void cc_fixed_release_all(void) {}

// Test the production physical routing with system/standalone services stubbed.
#define CC_KEY_COUNT 10
#define CC_MACRO_LAYER 5
#define CC_RGB_LAYER 6
#define CC_GAME_LAYER 9
#define CC_TEXT_LAYER 3
static const uint8_t cc_light_keys[]={4,8,9};
static const uint8_t cc_matrix_row[]={0,0,0,0,1,1,1,1,2,2};
static const uint8_t cc_matrix_col[]={0,1,2,3,0,1,2,3,0,1};
static uint8_t cc_light_suppressed,cc_light_pending,cc_last_key;
static uint16_t cc_live_presses;
static bool cc_k9_down,cc_k9_chord,cc_k9_armed,cc_nav_alt_down;
static bool cc_matrix_test_view,test_menu;
static uint8_t cc_internal_mode;
static void cc_ui_activity(void) {}
static bool cc_on_menu_screen(void) {return test_menu;}
static bool cc_ui_menu_key(uint8_t i,bool p) {(void)i;(void)p;return test_menu;}
static bool cc_special_key(uint8_t i,bool p) {(void)i;(void)p;return false;}
static bool cc_td_event(uint8_t i,bool p) {(void)i;(void)p;assert(!omp_enabled);return false;}
static bool cc_msc_reserve_matrix_key(uint8_t r,uint8_t c,bool p) {(void)r;(void)c;(void)p;return false;}
static void cc_next_trigger(uint8_t trigger) {(void)trigger;}
#define CC_NEXT_KEY 1
#define OMP_ZONE_KEYS 0
static void cc_matrix_test_record(uint8_t r,uint8_t c,bool p) {(void)r;(void)c;(void)p;}
static void cc_fixed_press(uint8_t s,const omp_key_t *k) {(void)s;(void)k;}
static bool cc_fixed_release(uint8_t s) {(void)s;return false;}
static void cc_fixed_cancel_except(uint8_t i) {(void)i;}
static uint16_t omp_fixed_base_code(uint8_t l,uint8_t i) {
    if (l==5 || l==6 || l==8) return 0;
    return i==4 ? 0xE1 : i==8 && l!=4 ? (l==3 || l==9 ? 0x2C : 0xE0) :
           i==9 && l!=3 ? (l==9 ? 0xE0 : 0xE2) : 0;
}
static const omp_key_t *cc_fixed_binding(uint8_t i) {
    if (cc_active==7 || cc_active==9 || !omp_fixed_base_code(cc_active,i)) return NULL;
    return &omp_profile.layers[cc_active].keys[i];
}
static bool cc_handle_fixed_modifier(uint8_t s,bool pressed) {
    if (!pressed || cc_active==7 || cc_active==9) return false;
    return omp_fixed_base_code(cc_active,cc_light_keys[s])!=0;
}
static void wait_ms(unsigned ms) {(void)ms;}
static struct {uint16_t taps[10];} cc_layers[10];
static bool cc_matrix_key_event(uint8_t row,uint8_t col,bool pressed);
// Generated verbatim from cc_controls.h by scripts/test_momentary_runtime.py.
#include "cc_controls_momentary_test.h"

static void reset(uint8_t layer) {
    omp_release_all();
    memset(&omp_profile,0,sizeof(omp_profile));
    memset(omp_held_refs,0,sizeof(omp_held_refs));
    memset(host_down,0,sizeof(host_down));
    omp_profile.layer_count=10;
    omp_enabled=true; now=100; layer_move(layer);
    test_menu=false; cc_light_suppressed=cc_light_pending=0;
}
static void bind(uint8_t layer, uint8_t key, uint16_t code) {
    omp_profile.layers[layer].keys[key]=(omp_key_t){.mode=0,.term=180,.codes={code}};
}
static void down(uint8_t key) {assert(omp_key_event(key,true));}
static void up(uint8_t key) {assert(omp_key_event(key,false));}
int main(void) {
    unsigned scenarios=0;
    // Every source/target pair, including lower targets, same-layer and zero.
    for (uint8_t from=0; from<10; ++from) for (uint8_t to=0; to<10; ++to) {
        reset(from); bind(from,0,0x5220+to);
        down(0); assert(cc_active==to);
        up(0); assert(cc_active==from && layer_state==(1u<<from));
        assert(!omp_momentary_count); ++scenarios;
    }
    // Nested holds and both release orders.
    for (unsigned order=0; order<2; ++order) {
        reset(9); bind(9,4,0x5227); bind(7,8,0x5222);
        down(4); down(8); assert(cc_active==2);
        if (order) {up(4); assert(cc_active==2); up(8);}
        else {up(8); assert(cc_active==7); up(4);}
        assert(cc_active==9 && !omp_momentary_count); ++scenarios;
    }
    // Two physical keys holding the same target use the real ref counts.
    reset(7); bind(7,4,0x5222); bind(2,8,0x5222);
    down(4); down(8); up(4); assert(cc_active==2);
    up(8); assert(cc_active==7 && !omp_momentary_count); ++scenarios;
    // A third key can revisit an outer target; each release has its own owner.
    for (unsigned order=0; order<3; ++order) {
        reset(9); bind(9,4,0x5227); bind(7,8,0x5222); bind(2,9,0x5227);
        down(4); down(8); down(9); assert(cc_active==7);
        if (order==0) {up(9); assert(cc_active==2); up(8); assert(cc_active==7); up(4);}
        if (order==1) {up(4); assert(cc_active==7); up(9); assert(cc_active==2); up(8);}
        if (order==2) {up(8); assert(cc_active==7); up(4); assert(cc_active==7); up(9);}
        assert(cc_active==9 && !omp_momentary_count); ++scenarios;
    }
    // Restore the complete prior state, including pre-existing active layers.
    reset(7); layer_state_set((1u<<7)|(1u<<3)|2u); bind(7,0,0x5221);
    down(0); assert(layer_state==2u); up(0);
    assert(layer_state==((1u<<7)|(1u<<3)|2u) && default_layer_state==2u); ++scenarios;
    // A held normal key keeps its original release even after MO is released.
    reset(7); bind(7,4,0x5222); bind(2,0,4); bind(7,0,5);
    down(4); down(0); assert(host_down[4]==1);
    up(4); assert(cc_active==7 && host_down[4]==1);
    up(0); assert(host_down[4]==0 && host_down[5]==0); ++scenarios;
    // Tap Dance hold starts after the term, stays active, ends on release.
    reset(9);
    omp_profile.layers[9].keys[9]=(omp_key_t){.mode=1,.term=180,.codes={4,0x5207,0,0,0x5221}};
    down(9); now+=179; omp_actions_tick(); assert(cc_active==9);
    ++now; omp_actions_tick(); assert(cc_active==1);
    up(9); assert(cc_active==9 && !omp_keys[9].taps && !host_down[4]); ++scenarios;
    // Legacy TO/TG still retain their press-only behavior.
    reset(7); omp_emit(0x5202,true); omp_emit(0x5202,false);
    assert(cc_active==2); omp_emit(0x5267,true); omp_emit(0x5267,false);
    assert(cc_active==7); ++scenarios;
    // Global cleanup (USB/menu/source switch) unwinds overlapping holds.
    reset(9); bind(9,4,0x5227); bind(7,8,0x5222);
    down(4); down(8); omp_release_all();
    assert(cc_active==9 && !omp_momentary_count && !omp_down_mask);
    assert(!omp_keys[4].down && !omp_keys[8].down); ++scenarios;
    // Invalid firmware target cannot change layers or leave a pending restore.
    reset(7); omp_emit(0x523F,true); omp_emit(0x523F,false);
    assert(cc_active==7 && !omp_momentary_count); ++scenarios;
    // Physical MEDIA/GAME K5/K9/K10 press/release, including lower targets
    // that normally protect the same key as a fixed modifier.
    const uint8_t sources[]={5,6,7,8,9};
    for (unsigned s=0; s<ARRAY_SIZE(sources); ++s)
    for (unsigned k=0; k<ARRAY_SIZE(cc_light_keys); ++k)
    for (uint8_t to=0; to<10; ++to) {
        const uint8_t from=sources[s],key=cc_light_keys[k];
        reset(from); bind(from,key,0x5220+to);
        cc_route_matrix_key(cc_matrix_row[key],cc_matrix_col[key],true);
        assert(cc_active==to && omp_keys[key].down && !cc_light_pending);
        cc_route_matrix_key(cc_matrix_row[key],cc_matrix_col[key],false);
        assert(cc_active==from && !omp_keys[key].down && !omp_momentary_count); ++scenarios;
    }
    // An intervening system screen must not swallow a captured key release.
    reset(7); bind(7,4,0x5221);
    cc_route_matrix_key(cc_matrix_row[4],cc_matrix_col[4],true);
    test_menu=true;
    cc_route_matrix_key(cc_matrix_row[4],cc_matrix_col[4],false);
    assert(cc_active==7 && !omp_keys[4].down && !omp_momentary_count); ++scenarios;
    printf("OmniPad momentary runtime: PASS (%u scenarios)\n", scenarios);
    return 0;
}
