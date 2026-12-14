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
#define KC_LSFT 0xE1
#define KC_SPC 0x2C
#define KC_TRNS 1
#define KC_VOLU 0xA9
#define KC_VOLD 0xAA
#define QK_MACRO_0 0x7700
#define QK_MACRO_15 0x770F
#define CC_SD_FIRST_ACTION 0x8000
#define CC_SD_LAST_ACTION 0xFFFE
#define OMP_ZONE_DISPLAY 4
#define OMP_ACTION_MENU 0x7E43
#define OMP_ACTION_TEXT_SELECT 0x7E4F
#define OMP_ACTION_PREVIOUS_LAYER 0x7E50
#define MS_BTN1 0xD1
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
    struct { omp_key_t keys[OMP_KEYS]; omp_slider_t slider; uint16_t encoders[2]; } layers[OMP_LAYERS];
    omp_macro_t snippets[16]; uint8_t macro_pool[1152];
} omp_profile;
static bool omp_enabled=true, cc_home_view, cc_dirty;
static bool test_menu;
static bool cc_slider_calibrating,cc_visual_profile_available;
static uint32_t cc_slider_calibration_seen;
static bool cc_slider_calibration_active(void);
static uint8_t key_seen_layer[256];
static uint8_t cc_internal_mode;
static uint8_t cc_previous;
static uint8_t cc_active;
static uint16_t now;
static layer_state_t layer_state, default_layer_state=2;
static uint8_t host_mods;
static unsigned host_down[256];
static unsigned volume_up_events,volume_down_events;
static struct {uint8_t mods;bool s;uint16_t at;} reports[2048];
static unsigned report_count;
static uint16_t timer_read(void) {return now;}
static uint16_t timer_elapsed(uint16_t at) {return now-at;}
static uint32_t timer_read32(void) {return now;}
static uint32_t timer_elapsed32(uint32_t at) {return now-at;}
void add_mods(uint8_t m) {host_mods|=m;}
void del_mods(uint8_t m) {host_mods&=~m;}
void send_keyboard_report(void) {
    assert(report_count<ARRAY_SIZE(reports));
    reports[report_count].mods=host_mods;reports[report_count].s=host_down[22]>0;reports[report_count].at=now;++report_count;
}
static void register_code(uint8_t c) {++host_down[c];key_seen_layer[c]=cc_active;
    if(c==KC_VOLU)++volume_up_events;
    if(c==KC_VOLD)++volume_down_events;
    send_keyboard_report();}
static void unregister_code(uint8_t c) {assert(host_down[c]); --host_down[c];send_keyboard_report();}
#define register_code16 register_code
#define unregister_code16 unregister_code
static void tap_code16(uint16_t c) {register_code(c);unregister_code(c);}
static void process_action(keyrecord_t *r, uint16_t code) {
    if (r->event.pressed) register_code(code); else unregister_code(code);
}
static uint16_t action_for_keycode(uint16_t c) {return c;}
static void layer_state_set(layer_state_t s) {
    layer_state=s; cc_active=0;
    while (s>>1) {s>>=1; ++cc_active;}
}
static void layer_move(uint8_t l) {if(l!=cc_active)cc_previous=cc_active;layer_state_set(1u<<l);}
static void layer_invert(uint8_t l) {layer_state_set(layer_state^(1u<<l));}
static const uint8_t *fake_sd_data;
static unsigned fake_sd_size,fake_sd_position;
static void cc_sd_play_cancel(void) {fake_sd_data=NULL;}
static void cc_sd_play_start(uint16_t c, uint32_t v) {(void)c;(void)v;fake_sd_position=0;}
static uint32_t cc_sd_play_alive_at(void) {return now;}
static int8_t cc_sd_play_next(uint8_t *s) {if(!fake_sd_data)return 0;if(fake_sd_position>=fake_sd_size)return -1;memcpy(s,fake_sd_data+fake_sd_position,3);fake_sd_position+=3;return 1;}
#include "cc_editor_actions.h"
static bool omp_native_lighting(uint16_t c, bool p) {(void)c;(void)p;return false;}
static bool omp_device_action(uint16_t c, bool p) {
    if (c!=OMP_ACTION_MENU) return false;
    if (p) {omp_release_all();test_menu=true;cc_internal_mode=1;}
    return true;
}
static void omp_react(uint8_t z) {(void)z;}
static void cc_fixed_release_all(void) {}

// Test the production physical routing with system/standalone services stubbed.
#define CC_KEY_COUNT 10
#define CC_MACRO_LAYER 5
#define CC_RGB_LAYER 6
#define CC_GAME_LAYER 9
#define CC_TEXT_LAYER 3
#define CC_NAV_LAYER 2
#define CC_SCREEN_LAYERS 1
#define OMP_FIXED_DANCE 3
#define CC_K9_DOUBLE_TAP_MS 240
static const uint8_t cc_light_keys[]={4,8,9};
static const uint8_t cc_matrix_row[]={0,0,0,0,1,1,1,1,2,2};
static const uint8_t cc_matrix_col[]={0,1,2,3,0,1,2,3,0,1};
static uint8_t cc_light_suppressed,cc_light_pending,cc_last_key;
static uint16_t cc_live_presses;
static bool cc_k9_down,cc_k9_chord,cc_k9_armed,cc_nav_alt_down,cc_k9_second;
static uint16_t cc_k9_pressed_at,cc_k9_released_at;
static uint16_t cc_fixed_base_down[3];
static bool cc_matrix_test_view,cc_display_mode;
static uint8_t cc_profile_aux_owned,cc_screen_selection,cc_preview,cc_menu_selection;
static uint8_t cc_internal_selected;
static bool cc_light_turn_release,cc_menu_view,cc_help_view,cc_color_view;
static unsigned cc_detect_clockwise,cc_detect_counterclockwise;
static struct {bool stable;} cc_encoder_button={true},cc_k0={true};
static unsigned encoder_clicks,menu_clicks,standalone_turns;
static bool standalone_encoder_down, cc_text_select_down;
static void cc_activate_layer(uint8_t l) {layer_move(l);}
static void cc_internal_press(uint8_t i) {(void)i;++menu_clicks;}
static void cc_internal_step(int8_t d) {(void)d;}
static bool cc_user_encoder_push(bool p) {
    if (omp_enabled) return false;
    standalone_encoder_down=p;return true;
}
static bool cc_user_encoder_turn(bool clockwise) {
    (void)clockwise;
    if (omp_enabled) return false;
    if (standalone_encoder_down) ++standalone_turns;
    return true;
}
static void cc_encoder_press_action(void) {++encoder_clicks;}
static uint8_t omp_layer_count(void) {return omp_profile.layer_count;}
static bool cc_light_action(bool p,bool c) {(void)p;(void)c;return false;}
static const omp_key_t cc_game_shift_binding={.mode=3,.term=240,.codes={0xE1,0x5209}};
static void cc_ui_activity(void) {}
static bool cc_on_menu_screen(void) {return test_menu;}
static bool cc_ui_menu_key(uint8_t i,bool p) {(void)i;(void)p;return test_menu;}
static bool cc_special_key(uint8_t i,bool p) {(void)i;(void)p;return false;}
static bool cc_td_event(uint8_t i,bool p) {(void)i;(void)p;assert(!omp_enabled);return false;}
static bool cc_msc_reserve_matrix_key(uint8_t r,uint8_t c,bool p) {(void)r;(void)c;(void)p;return false;}
static void cc_next_trigger(uint8_t trigger) {(void)trigger;}
#define CC_NEXT_KEY 1
#define OMP_ZONE_KEYS 0
#define CC_NEXT_ENCODER_TURN 2
#define OMP_ZONE_ENCODER 2
#define CC_SIGNAL_ENCODER_TURN 2
static void cc_tester_record(uint8_t t,bool c,int v) {(void)t;(void)c;(void)v;}
static void cc_matrix_test_record(uint8_t r,uint8_t c,bool p) {(void)r;(void)c;(void)p;}
static void cc_fixed_press(uint8_t s,const omp_key_t *k) {(void)s;(void)k;}
static bool cc_fixed_release(uint8_t s) {(void)s;return false;}
static void cc_fixed_cancel_except(uint8_t i) {(void)i;}
static uint16_t omp_fixed_base_code(uint8_t l,uint8_t i) {
    if (l==5 || l==6 || l==8) return 0;
    return i==4 ? 0xE1 : i==8 && l!=4 ? (l==3 || l==9 ? 0x2C : 0xE0) :
           i==9 && l!=3 ? (l==9 ? 0xE0 : 0xE2) : 0;
}
static void wait_ms(unsigned ms) {(void)ms;}
static struct {uint16_t taps[10],encoder_cw,encoder_ccw;} cc_layers[10];
static bool cc_matrix_key_event(uint8_t row,uint8_t col,bool pressed);
// Generated verbatim from cc_controls.h by scripts/test_momentary_runtime.py.
#include "cc_controls_momentary_test.h"

static void reset(uint8_t layer) {
    omp_release_all();
    memset(&omp_profile,0,sizeof(omp_profile));
    memset(omp_held_refs,0,sizeof(omp_held_refs));
    memset(host_down,0,sizeof(host_down));report_count=0;volume_up_events=volume_down_events=0;cc_slider_calibrating=cc_visual_profile_available=false;
    omp_profile.layer_count=10;
    omp_enabled=true; now=100; layer_move(layer);cc_previous=layer;memset(key_seen_layer,255,sizeof(key_seen_layer));
    test_menu=false; cc_light_suppressed=cc_light_pending=0;cc_last_key=255;
    cc_internal_mode=0;cc_profile_aux_owned=0;cc_screen_selection=0;
    cc_menu_view=cc_matrix_test_view=false;cc_k0.stable=cc_encoder_button.stable=true;
    encoder_clicks=menu_clicks=standalone_turns=0;
}
static void bind(uint8_t layer, uint8_t key, uint16_t code) {
    omp_profile.layers[layer].keys[key]=(omp_key_t){.mode=0,.term=180,.codes={code}};
}
static void down(uint8_t key) {assert(omp_key_event(key,true));}
static void up(uint8_t key) {assert(omp_key_event(key,false));}
static void play_until_done(void) {
    for(unsigned ticks=0;ticks<5000 && (omp_macro_running || omp_tap_active || omp_tap_head!=omp_tap_tail);++ticks) {
        now+=9;omp_actions_tick();
    }
    assert(!omp_macro_running && !omp_tap_active && omp_tap_head==omp_tap_tail);
}
static void internal_sequence(const uint8_t *data,unsigned length) {
    memcpy(omp_profile.macro_pool,data,length);omp_profile.snippet_count=1;
    omp_profile.snippets[0]=(omp_macro_t){0,length};omp_start_macro(QK_MACRO_0);
}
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
    // Selector is entered with a momentary K10; a permanent selection must
    // survive release of K10 as well as release of the selection key.
    for (uint8_t mode=0;mode<2;++mode) for (uint8_t order=0;order<2;++order) {
        reset(1);
        omp_profile.layers[1].keys[9]=(omp_key_t){.mode=1,.term=180,.codes={0,0,0,0,0x5227}};
        omp_profile.layers[7].keys[0]=(omp_key_t){.mode=mode,.term=180,.codes={0x5203}};
        down(9);now+=180;omp_actions_tick();assert(cc_active==7);
        down(0);
        if(mode) {up(0);now+=180;omp_actions_tick();}
        assert(cc_active==3 && !omp_momentary_count);
        if(!mode && order) up(0);
        up(9);
        if(!mode && !order) up(0);
        now+=1000;omp_actions_tick();assert(cc_active==3 && !omp_momentary_count);
        ++scenarios;
    }
    // A permanent switch during nested momentary navigation cancels every
    // old restoration; a new momentary key still restores the committed layer.
    reset(1);bind(1,9,0x5227);bind(7,1,0x5222);bind(2,0,0x5203);
    down(9);down(1);down(0);assert(cc_active==3 && !omp_momentary_count);
    bind(3,4,0x5225);down(4);assert(cc_active==5);
    up(9);up(1);up(0);assert(cc_active==5);
    up(4);assert(cc_active==3 && !omp_momentary_count);++scenarios;
    // A selector released before the single-tap timeout still commits the
    // captured selection (instead of reading the restored layer binding).
    reset(1);bind(1,9,0x5227);
    omp_profile.layers[7].keys[0]=(omp_key_t){.mode=1,.term=180,.codes={0x5203}};
    down(9);down(0);up(0);up(9);assert(cc_active==1);
    now+=180;omp_actions_tick();assert(cc_active==3 && !omp_momentary_count);++scenarios;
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
    // Every former fixed modifier base now reaches the App binding.
    for (uint8_t from=0; from<10; ++from) for (uint8_t key=0; key<10; ++key) {
        reset(from);bind(from,key,4+key);
        cc_route_matrix_key(cc_matrix_row[key],cc_matrix_col[key],true);
        assert(host_down[4+key]==1);
        cc_route_matrix_key(cc_matrix_row[key],cc_matrix_col[key],false);
        assert(host_down[4+key]==0 && cc_active==from);++scenarios;
    }
    // GPIO buttons have physical down/up ownership for every source/target.
    for (uint8_t index=10; index<12; ++index)
    for (uint8_t from=0; from<10; ++from) for (uint8_t to=0; to<10; ++to) {
        reset(from);bind(from,index,0x5220+to);
        if (index==10) {cc_encoder_button.stable=false;cc_encoder_button_action();}
        else assert(cc_profile_button_event(11,true));
        assert(cc_active==to && omp_keys[index].down);
        now+=5000;omp_actions_tick();assert(cc_active==to && !test_menu);
        if (index==10) {cc_encoder_button.stable=true;cc_encoder_button_action();}
        else assert(cc_profile_button_event(11,false));
        assert(cc_active==from && !omp_keys[index].down && !encoder_clicks);++scenarios;
    }
    // Hold encoder -> target layer -> turn target encoder actions -> release.
    reset(9);bind(9,10,0x5222);omp_profile.layers[2].encoders[1]=7;
    cc_encoder_button.stable=false;cc_encoder_button_action();assert(cc_active==2);
    now+=1000;cc_encoder_rotate(true);omp_actions_tick();assert(host_down[7]==1);
    now+=9;omp_actions_tick();assert(host_down[7]==0);
    cc_encoder_button.stable=true;cc_encoder_button_action();
    assert(cc_active==9 && !encoder_clicks && !menu_clicks);++scenarios;
    // A real Tap Dance hold also survives turn events without a layer list.
    reset(9);omp_profile.layers[9].keys[10]=(omp_key_t){.mode=1,.term=180,.codes={4,0,0,0,0x5222}};
    cc_encoder_button.stable=false;cc_encoder_button_action();now+=180;omp_actions_tick();
    assert(cc_active==2);cc_encoder_rotate(true);
    cc_encoder_button.stable=true;cc_encoder_button_action();
    assert(cc_active==9 && !encoder_clicks && !omp_keys[10].taps);++scenarios;
    // K0 and PUSH may be held together without the old Settings shortcut.
    reset(9);bind(9,11,0x5227);bind(7,10,0x5222);
    assert(cc_profile_button_event(11,true));
    cc_encoder_button.stable=false;cc_encoder_button_action();assert(cc_active==2);
    assert(cc_profile_button_event(11,false));assert(cc_active==2);
    cc_encoder_button.stable=true;cc_encoder_button_action();assert(cc_active==9);++scenarios;
    // Opening Settings on press clears host state, but release must not select
    // a menu item automatically; the original GPIO owner consumes the release.
    reset(9);bind(9,10,OMP_ACTION_MENU);
    cc_encoder_button.stable=false;cc_encoder_button_action();assert(test_menu);
    cc_encoder_button.stable=true;cc_encoder_button_action();
    assert(!menu_clicks && !encoder_clicks && !cc_profile_aux_owned);++scenarios;
    // Standalone press+turn receives the initial press immediately as well.
    reset(2);omp_enabled=false;
    cc_encoder_button.stable=false;cc_encoder_button_action();assert(standalone_encoder_down);
    now+=5000;cc_encoder_rotate(true);assert(standalone_turns==1);
    cc_encoder_button.stable=true;cc_encoder_button_action();
    assert(!standalone_encoder_down && !encoder_clicks);++scenarios;
    // TEXT selection is held from encoder-down through normal arrow turns.
    reset(3);bind(3,10,OMP_ACTION_TEXT_SELECT);omp_profile.layers[3].encoders[1]=79;
    cc_encoder_button.stable=false;cc_encoder_button_action();
    assert(host_mods==2 && host_down[MS_BTN1]==1);
    now+=1000;cc_encoder_rotate(true);omp_actions_tick();
    assert(host_down[79]==1 && host_mods==2 && host_down[MS_BTN1]==1);
    now+=9;omp_actions_tick();assert(host_down[79]==0 && host_mods==2);
    cc_encoder_button.stable=true;cc_encoder_button_action();
    assert(!host_mods && !host_down[MS_BTN1] && !encoder_clicks);++scenarios;
    // Sharing Shift or the mouse with another key must retain that owner.
    reset(3);omp_emit(KC_LSFT,true);omp_emit(MS_BTN1,true);
    omp_emit(OMP_ACTION_TEXT_SELECT,true);omp_emit(OMP_ACTION_TEXT_SELECT,false);
    assert(host_mods==2 && host_down[MS_BTN1]==1);
    omp_emit(KC_LSFT,false);omp_emit(MS_BTN1,false);
    assert(!host_mods && !host_down[MS_BTN1]);++scenarios;
    // USB/menu/source cleanup releases both components, without a late click.
    reset(3);bind(3,10,OMP_ACTION_TEXT_SELECT);
    cc_encoder_button.stable=false;cc_encoder_button_action();omp_release_all();
    assert(!host_mods && !host_down[MS_BTN1]);
    cc_encoder_button.stable=true;cc_encoder_button_action();
    assert(!host_mods && !host_down[MS_BTN1] && !encoder_clicks);++scenarios;
    // Unpressed rotation keeps the normal cursor action and no selection mods.
    reset(3);omp_profile.layers[3].encoders[0]=80;
    now+=1000;cc_encoder_rotate(false);omp_actions_tick();
    assert(host_down[80]==1 && !host_mods && !host_down[MS_BTN1]);
    now+=9;omp_actions_tick();assert(host_down[80]==0);++scenarios;
    // Every supported dynamic profile size, including a twelfth target.
    for (uint8_t count=1;count<=OMP_LAYERS;++count) {
        reset(0);omp_profile.layer_count=count;bind(0,10,0x5220+count-1);
        cc_encoder_button.stable=false;cc_encoder_button_action();
        assert(cc_active==count-1);
        cc_encoder_button.stable=true;cc_encoder_button_action();
        assert(cc_active==0 && !omp_momentary_count);++scenarios;
    }
    // Recorder payloads replay Win+Ctrl+Left/Right with both modifiers
    // still down when the arrow is sent, and release every component.
    for (uint8_t arrow=79;arrow<=80;++arrow) {
        reset(1);
        const uint8_t data[]={2,0xE3,0,2,0xE0,0,2,arrow,0,3,arrow,0,3,0xE0,0,3,0xE3,0};
        memcpy(omp_profile.macro_pool,data,sizeof(data));
        omp_profile.snippet_count=1;
        omp_profile.snippets[0]=(omp_macro_t){0,sizeof(data)};
        omp_start_macro(QK_MACRO_0);
        now+=9;omp_actions_tick();assert(host_mods==8);
        now+=9;omp_actions_tick();assert(host_mods==9);
        now+=9;omp_actions_tick();assert(host_mods==9 && host_down[arrow]==1);
        now+=9;omp_actions_tick();assert(host_mods==9 && host_down[arrow]==0);
        now+=9;omp_actions_tick();assert(host_mods==8);
        now+=9;omp_actions_tick();assert(host_mods==0);
        now+=9;omp_actions_tick();assert(!omp_macro_running && !omp_macro_held_count);++scenarios;
    }
#if CC_FW_OVERRIDE_ENABLED
    // Execute ROM macro bytes without an SD volume or internal snippet slot.
    reset(1);cc_firmware_override_active=true;
    omp_profile.sd_volume=0;omp_profile.snippet_count=0;
    omp_start_macro(0x8000);assert(omp_macro_running && !omp_macro_sd);
    omp_actions_tick();assert(host_mods==8);
    now+=9;omp_actions_tick();assert(host_mods==9);
    now+=9;omp_actions_tick();assert(host_down[80]==1);
    now+=9;omp_actions_tick();assert(host_down[80]==0 && host_mods==9);
    now+=9;omp_actions_tick();assert(host_mods==8);
    now+=9;omp_actions_tick();assert(host_mods==0);
    now+=9;omp_actions_tick();assert(!omp_macro_running && !omp_macro_firmware);++scenarios;
    // Cleanup must release held ROM modifiers and cancel queued playback.
    omp_start_macro(0x8000);omp_actions_tick();assert(host_mods==8);
    omp_start_macro(0x8000);omp_release_all();
    assert(!host_mods && !omp_macro_running && omp_macro_head==omp_macro_tail);++scenarios;
    cc_firmware_override_active=false;
#endif
    // Physical release must clear the tile before the profile owner exits.
    // Test direct, Tap Dance (including delayed macro dispatch) and cycle.
    for (uint8_t mode=0;mode<3;++mode) for (uint8_t key=0;key<10;++key) {
        reset(1);bind(1,key,30);omp_profile.layers[1].keys[key].mode=mode;
        if (mode==1) omp_profile.layers[1].keys[key].codes[0]=QK_MACRO_0;
        cc_matrix_key_event(cc_matrix_row[key],cc_matrix_col[key],true);
        assert(cc_last_key==key);
        cc_dirty=false;
        cc_matrix_key_event(cc_matrix_row[key],cc_matrix_col[key],false);
        assert(cc_last_key==255 && cc_dirty && !omp_keys[key].down);
        now+=1000;omp_actions_tick();assert(cc_last_key==255);++scenarios;
    }
    // Releasing an older held key must not clear a different held key's tile.
    reset(1);bind(1,0,30);bind(1,1,31);
    cc_matrix_key_event(0,0,true);cc_matrix_key_event(0,1,true);
    cc_matrix_key_event(0,0,false);assert(cc_last_key==1);
    cc_matrix_key_event(0,1,false);assert(cc_last_key==255);++scenarios;
    // A real held modifier through a long idle period still releases normally.
    reset(1);bind(1,4,KC_LSFT);
    cc_matrix_key_event(1,0,true);assert(host_mods==2 && cc_last_key==4);
    now+=5000;omp_actions_tick();assert(host_mods==2 && cc_last_key==4);
    cc_matrix_key_event(1,0,false);assert(!host_mods && cc_last_key==255);++scenarios;
    // Direct and long-press shortcuts are pulses, never Windows auto-repeat.
    // Keep the physical key down for five seconds and then press it again.
    for (uint8_t mode=0;mode<2;++mode) {
        reset(1);
        omp_profile.layers[1].keys[0]=(omp_key_t){.mode=mode,.term=180,
            .codes={mode ? 4 : 0x0119,0,0,0,mode ? 0x0119 : 0}};
        for (unsigned press=0;press<2;++press) {
            unsigned before=report_count;
            down(0); now+=180;omp_actions_tick();
            assert(host_mods==1 && host_down[25]==1);
            now+=9;omp_actions_tick();
            assert(!host_mods && !host_down[25] && report_count==before+4);
            for(unsigned tick=0;tick<500;++tick) {now+=10;omp_actions_tick();}
            assert(report_count==before+4);
            up(0);now+=200;omp_actions_tick();
            assert(report_count==before+4 && !omp_keys[0].taps);
        }
        ++scenarios;
    }
    // Ordinary navigation and typing keys still hold until release.
    for(uint8_t code=79;code<=82;++code) {
        reset(1);bind(1,0,code);down(0);
        now+=5000;omp_actions_tick();assert(host_down[code]==1);
        up(0);assert(!host_down[code]);++scenarios;
    }
    // Real two-key chords: AltGr (right Alt) + Q must reach the host
    // concurrently, including first-slot and hold-slot tap dances.
    for (uint8_t modifier=0;modifier<3;++modifier)
    for (uint8_t typing=0;typing<2;++typing)
    for (uint8_t order=0;order<2;++order) {
        reset(1);
        if (!modifier) bind(1,4,230);
        else omp_profile.layers[1].keys[4]=(omp_key_t){.mode=1,.term=180,
            .codes={modifier==1 ? 230 : 0,0,0,0,modifier==2 ? 230 : 0}};
        omp_profile.layers[1].keys[0]=(omp_key_t){.mode=typing,.term=180,.codes={20}};
        down(4);now+=5;down(0);
        assert(host_mods==64 && host_down[20]==1);
        if(order) {up(4);up(0);} else {up(0);up(4);}
        now+=200;omp_actions_tick();
        assert(!host_mods && !host_down[20] && !omp_tap_active && omp_tap_head==omp_tap_tail);
        ++scenarios;
    }
    // A standalone modifier in Tap Dance can still use a second gesture;
    // a real chord must not accidentally execute that gesture or hold action.
    reset(1);omp_profile.layers[1].keys[4]=(omp_key_t){.mode=1,.term=180,.codes={230,5,0,0,0x5227}};
    bind(1,0,20);down(4);down(0);now+=200;omp_actions_tick();
    assert(host_mods==64 && host_down[20] && cc_active==1);
    up(0);up(4);assert(!host_mods);++scenarios;
    down(4);up(4);now+=20;down(4);up(4);now+=180;omp_actions_tick();
    assert(host_down[5]==1 && !host_mods);now+=9;omp_actions_tick();assert(!host_down[5]);++scenarios;
    down(4);now+=180;omp_actions_tick();assert(cc_active==7 && !host_mods);
    up(4);assert(cc_active==1);++scenarios;
    // Requested direct shortcuts: the chord must be sent atomically and
    // every modifier released, including both Ctrl+Win desktop directions.
    const struct {uint16_t code;uint8_t mods,basic;} shortcuts[]={
        {0x0950,9,80},{0x094F,9,79},{0x042B,4,43},{0x012B,1,43},
        {0x032B,3,43},{0x0307,3,7},{0x0216,2,22},{0x0215,2,21},{0x00B2,0,178},
    };
    for (unsigned i=0;i<ARRAY_SIZE(shortcuts);++i) {
        reset(1);omp_emit(shortcuts[i].code,true);
        assert(host_mods==shortcuts[i].mods && host_down[shortcuts[i].basic]==1);
        omp_emit(shortcuts[i].code,false);
        assert(!host_mods && !host_down[shortcuts[i].basic]);++scenarios;
    }
    // Previous layer is inert before any transition, toggles on down only,
    // and rejects a stale target outside the current profile.
    reset(1);omp_emit(OMP_ACTION_PREVIOUS_LAYER,true);assert(cc_active==1);++scenarios;
    layer_move(7);bind(7,0,OMP_ACTION_PREVIOUS_LAYER);
    cc_matrix_key_event(0,0,true);assert(cc_active==1 && cc_previous==7);
    cc_matrix_key_event(0,0,false);assert(cc_active==1);++scenarios;
    omp_emit(OMP_ACTION_PREVIOUS_LAYER,true);assert(cc_active==7);
    omp_emit(OMP_ACTION_PREVIOUS_LAYER,false);assert(cc_active==7);++scenarios;
    cc_previous=99;omp_emit(OMP_ACTION_PREVIOUS_LAYER,true);assert(cc_active==7);++scenarios;
    // A real internal sequence changes layers between the generated keys.
    const uint8_t flow[]={5,2,0x52,1,4,0,5,0x50,0x7E,1,5,0};
    reset(1);internal_sequence(flow,sizeof(flow));play_until_done();
    assert(key_seen_layer[4]==2 && key_seen_layer[5]==1 && cc_active==1);++scenarios;
    // The identical bytecode also executes from the SD stream.
    reset(1);omp_profile.sd_volume=1;fake_sd_data=flow;fake_sd_size=sizeof(flow);
    omp_start_macro(0x8000);play_until_done();
    assert(key_seen_layer[4]==2 && key_seen_layer[5]==1 && cc_active==1);++scenarios;
    // Extended held actions release on completion AND on cancellation.
    const uint8_t momentary[]={6,0x22,0x52,4,100,0,1,4,0,7,0x22,0x52};
    reset(1);internal_sequence(momentary,sizeof(momentary));play_until_done();
    assert(key_seen_layer[4]==2 && cc_active==1 && !omp_momentary_count);++scenarios;
    reset(1);bind(1,4,0x5227);down(4);
    internal_sequence(momentary,sizeof(momentary));now+=9;omp_actions_tick();assert(cc_active==2);
    omp_macro_stop();assert(cc_active==7);up(4);assert(cc_active==1 && !omp_momentary_count);++scenarios;
    const uint8_t selection[]={6,0x4F,0x7E,4,100,0,7,0x4F,0x7E};
    reset(1);internal_sequence(selection,sizeof(selection));now+=9;omp_actions_tick();
    assert(host_mods==2 && host_down[MS_BTN1]);omp_macro_stop();
    assert(!host_mods && !host_down[MS_BTN1]);++scenarios;
    reset(1);internal_sequence(selection,sizeof(selection));play_until_done();
    assert(!host_mods && !host_down[MS_BTN1]);++scenarios;
    // Invalid extended steps stop playback and release previous modifiers.
    const uint8_t invalid[]={2,225,0,5,0xFF,0x7F};
    reset(1);internal_sequence(invalid,sizeof(invalid));play_until_done();assert(!host_mods);++scenarios;
    // Existing protected menu behavior still stops the flow and clears input.
    const uint8_t menu[]={2,225,0,5,0x43,0x7E,1,4,0};
    reset(1);internal_sequence(menu,sizeof(menu));play_until_done();
    assert(test_menu && !host_mods && key_seen_layer[4]==255);++scenarios;
#if CC_FW_OVERRIDE_ENABLED
    reset(1);cc_firmware_override_active=true;
    omp_start_macro(0x8001);play_until_done();assert(key_seen_layer[4]==2 && cc_active==1);++scenarios;
    cc_firmware_override_active=false;
#endif
    // Screenshot chord reports must arrive in Windows in physical order.
    reset(1);omp_emit(0x0A16,true);omp_emit(0x0A16,false);
    assert(report_count==4);
    assert(reports[0].mods==10 && !reports[0].s);
    assert(reports[1].mods==10 && reports[1].s);
    assert(reports[2].mods==10 && !reports[2].s);
    assert(!reports[3].mods && !reports[3].s);++scenarios;
    // Both predefined and recorded screenshot macros retain a visible pulse.
    const uint8_t screenshot_tap[]={1,0x16,0x0A};
    const uint8_t screenshot_recorded[]={2,227,0,2,225,0,2,22,0,3,22,0,3,225,0,3,227,0};
    const uint8_t screenshot_compound[]={2,227,0,2,22,2,3,22,2,3,227,0};
    const uint8_t screenshot_full_chord[]={2,22,10,3,22,10};
    const uint8_t *screenshot_variants[]={screenshot_tap,screenshot_recorded,screenshot_compound,screenshot_full_chord};
    const unsigned screenshot_sizes[]={sizeof(screenshot_tap),sizeof(screenshot_recorded),sizeof(screenshot_compound),sizeof(screenshot_full_chord)};
    for(unsigned variant=0;variant<4;++variant) {
        reset(1);internal_sequence(screenshot_variants[variant],screenshot_sizes[variant]);play_until_done();
        uint16_t pressed_at=0,released_at=0;
        for(unsigned i=0;i<report_count;++i) {
            if(reports[i].s && reports[i].mods==10 && !pressed_at)pressed_at=reports[i].at;
            if(pressed_at && !reports[i].s && reports[i].at>pressed_at && !released_at)released_at=reports[i].at;
        }
        assert(pressed_at && released_at && (uint16_t)(released_at-pressed_at)>=40 && !host_mods && !host_down[22]);++scenarios;
    }
    const uint8_t screenshot_cancel[]={2,22,10,4,0xF4,1};
    reset(1);internal_sequence(screenshot_cancel,sizeof(screenshot_cancel));now+=9;omp_actions_tick();
    assert(host_mods==10 && host_down[22]);omp_macro_stop();
    assert(!host_mods && !host_down[22] && !omp_macro_deferred && !omp_screenshot_down);++scenarios;
    // Calibration normalizes either physical orientation to both endpoints.
    reset(1);omp_profile.layers[1].slider.minimum=100;omp_profile.layers[1].slider.maximum=900;
    assert(omp_slider_value(900)==0 && omp_slider_value(100)==1023);
    assert(omp_slider_value(500)==512);++scenarios;
    omp_profile.layers[1].slider.reverse=1;
    assert(omp_slider_value(100)==0 && omp_slider_value(900)==1023);++scenarios;
    omp_enabled=false;cc_visual_profile_available=true;
    omp_profile.layers[0].slider.minimum=100;omp_profile.layers[0].slider.maximum=900;
    assert(omp_slider_value(900)==0 && omp_slider_value(100)==1023);++scenarios;
    // Full slider travel produces fifty volume steps instead of sixteen.
    reset(1);omp_profile.layers[1].slider=(omp_slider_t){.mode=1,.step=64,.low=KC_VOLD,.high=KC_VOLU,.maximum=1023};
    omp_slider_reference=0;omp_slider_update(1023);
    for(unsigned ticks=0;ticks<500;++ticks) {now+=9;omp_actions_tick();}
    assert(volume_up_events==50 && !volume_down_events && !host_down[KC_VOLU]);++scenarios;
    omp_slider_update(0);
    for(unsigned ticks=0;ticks<500;++ticks) {now+=9;omp_actions_tick();}
    assert(volume_down_events==50 && !host_down[KC_VOLD]);++scenarios;
    // Changing direction coalesces the current target, not a long tap queue.
    reset(1);omp_slider_reference=0;omp_profile.layers[1].slider=(omp_slider_t){.mode=5,.maximum=1023};
    omp_slider_update(1023);now+=9;omp_actions_tick();omp_slider_update(0);
    for(unsigned ticks=0;ticks<500;++ticks) {now+=9;omp_actions_tick();}
    assert(volume_up_events<=1 && volume_down_events<=1);++scenarios;
    // Calibration pauses all new slider output; other keys remain available.
    reset(1);cc_slider_calibrating=true;cc_slider_calibration_seen=now;omp_slider_reference=0;
    omp_profile.layers[1].slider=(omp_slider_t){.mode=1,.low=KC_VOLD,.high=KC_VOLU,.maximum=1023};
    omp_slider_update(1023);for(unsigned i=0;i<20;++i){now+=9;omp_actions_tick();}
    assert(!volume_up_events && !volume_down_events);++scenarios;
    // Closing/crashing the client cannot leave slider actions paused forever.
    now+=1600;assert(!cc_slider_calibration_active());omp_slider_update(0);
    for(unsigned i=0;i<500;++i){now+=9;omp_actions_tick();}
    assert(volume_down_events==50);++scenarios;
    printf("OmniPad momentary runtime: PASS (%u scenarios)\n", scenarios);
    return 0;
}
