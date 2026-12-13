"""TEXT encoder: held mouse/Shift, unchanged arrows, safe ownership."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from key_actions import MOUSE, TEXT_SELECTION, TEXT_SELECTION_ACTION
from model import load_project, new_project, validate
from pad_profile import (KEY, KEY_OFFSET, LAYER_SIZE, ENCODER_OFFSET,
                         key_display_state, profile_with_assignments)
from protocol import UnsupportedFirmware

ROOT=Path(__file__).resolve().parents[2]

class TextSelectionTests(unittest.TestCase):
    def test_current_project_selects_text_with_normal_arrows(self):
        project=new_project();project['layers'][3].setdefault('key_modes',{})['Encoder kurz']='Direkt';project['layers'][3]['actions']['Encoder kurz']['1×']=TEXT_SELECTION_ACTION
        layer=project['layers'][3]
        self.assertEqual(layer['id'],'TEXT')
        self.assertEqual(layer['key_modes']['Encoder kurz'],'Direkt')
        self.assertEqual(layer['actions']['Encoder kurz']['1×'],TEXT_SELECTION_ACTION)
        self.assertEqual(key_display_state(project,3,'Encoder kurz'),
                         ('Direkt',[('1×',TEXT_SELECTION_ACTION)]))
        self.assertEqual(MOUSE[TEXT_SELECTION_ACTION],TEXT_SELECTION)

    def test_profile_changes_only_text_encoder_button(self):
        project=new_project()
        def encoded(existing=None):
            return profile_with_assignments(validate(project),existing,encoder_push=True,
                                            momentary_layers=True)
        before=encoded()
        layer=project['layers'][3]
        layer.setdefault('key_modes',{})['Encoder kurz']='Direkt'
        layer['actions']['Encoder kurz']['1×']=TEXT_SELECTION_ACTION
        after=encoded(before)
        offset=8+3*LAYER_SIZE+KEY_OFFSET+10*KEY.size
        self.assertEqual(KEY.unpack_from(after,offset)[0:3],(0,180,TEXT_SELECTION))
        self.assertEqual(after[:offset],before[:offset])
        self.assertEqual(after[offset+KEY.size:],before[offset+KEY.size:])
        import struct
        self.assertEqual(struct.unpack_from('<2H',after,8+3*LAYER_SIZE+ENCODER_OFFSET),(80,79))

    def test_new_action_negotiated_before_any_device_write(self):
        from test_assignments import MockDevice
        project=new_project()
        project['layers'][3].setdefault('key_modes',{})['Encoder kurz']='Direkt'
        project['layers'][3]['actions']['Encoder kurz']['1×']=TEXT_SELECTION_ACTION
        for capability in (7,15):
            device=MockDevice();exchange=device.exchange;requests=[]
            def reported(data,**kwargs):
                requests.append(bytes(data))
                reply=bytearray(exchange(data,**kwargs))
                if bytes(data)[:3]==b'\x08\0\x71': reply[17]=capability
                return bytes(reply)
            device.exchange=reported
            if capability==7:
                with self.assertRaisesRegex(UnsupportedFirmware,'Text markieren'):
                    device.upload_assignments(project)
                self.assertEqual(device.commits,0)
                self.assertFalse(any(request[0]==7 for request in requests))
            else:
                device.upload_assignments(project)
                offset=8+3*LAYER_SIZE+KEY_OFFSET+10*KEY.size
                self.assertEqual(KEY.unpack_from(device.profile,offset)[2],TEXT_SELECTION)

    def test_standalone_real_firmware_hold_turn_and_release(self):
        compiler=shutil.which('gcc') or shutil.which('clang')
        if not compiler and Path(r'C:\QMK_MSYS\mingw64\bin\gcc.exe').exists():
            compiler=r'C:\QMK_MSYS\mingw64\bin\gcc.exe'
        if not compiler: self.skipTest('Host C compiler unavailable')
        source=(ROOT/'keyboards/icst7789v/keymaps/default/cc_omni_keymap.h').read_text(encoding='utf-8')
        def function(name,kind):
            start=source.index('static '+kind+' '+name+'(')
            brace=source.index('{',start);end=brace+1;depth=1
            while depth:
                depth+=(source[end]=='{')-(source[end]=='}');end+=1
            return source[start:end]
        functions='\n'.join(function(name,kind) for name,kind in (
            ('cc_text_select_release','void'),('cc_user_layer_change','void'),
            ('cc_user_encoder_turn','bool'),('cc_user_encoder_push','bool')))
        with tempfile.TemporaryDirectory(prefix='omnipad-text-') as work:
            work=Path(work)
            (work/'text_functions.h').write_text(functions,encoding='utf-8')
            (work/'text_test.c').write_text(HARNESS,encoding='utf-8')
            exe=work/('test.exe' if os.name=='nt' else 'test')
            env=dict(os.environ)
            env['PATH']=str(Path(compiler).resolve().parent)+os.pathsep+env['PATH']
            subprocess.run([compiler,'-std=c11','-Wall','-Wextra','-Werror','-I',str(work),
                            str(work/'text_test.c'),'-o',str(exe)],check=True,env=env)
            result=subprocess.run([str(exe)],check=True,env=env,capture_output=True,text=True)
            self.assertIn('PASS',result.stdout)

HARNESS=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define CC_KEY_COUNT 10
#define CC_RGB_LAYER 6
#define CC_TEXT_LAYER 3
#define CC_NAV_LAYER 2
#define CC_MACRO_LAYER 5
#define OMP_ACTION_TEXT_SELECT 0x7E4F
#define KC_NO 0
#define KC_TRNS 1
#define KC_LALT 0xE2
#define KC_PGDN 78
#define KC_TAB 43
#define KC_RGHT 79
#define KC_LEFT 80
#define LGUI(c) ((c)|0x0800)
#define LCTL(c) ((c)|0x0100)
#define LSFT(c) ((c)|0x0200)
typedef struct {bool down,second,pending,held;uint8_t origin;uint16_t started,released,code;} cc_td_t;
static cc_td_t cc_td[CC_KEY_COUNT];
static bool omp_enabled,cc_visual_profile_available,cc_macro_recording,cc_dirty;
static bool cc_nav_alt_down,cc_enc_down,cc_enc_moved,cc_text_select_down,cc_text_select_held;
static uint8_t cc_active=3,cc_internal_mode,cc_internal_selected;
static uint16_t cc_nav_alt_at,last_tap;
static unsigned held,presses,releases,menu_clicks;
static void cc_ui_activity(void) {}
static void cc_rgb_preview_cancel(void) {}
static void cc_rgb_preview_begin(void) {}
static void cc_rgb_adjust_effect(bool c) {(void)c;}
static void cc_macro_action(uint8_t i) {(void)i;}
static void cc_internal_press(uint8_t i) {(void)i;++menu_clicks;}
static uint16_t timer_read(void) {return 100;}
static void register_code(uint8_t c) {(void)c;}
static void unregister_code(uint8_t c) {(void)c;}
static void unregister_code16(uint16_t c) {(void)c;}
static void tap_code16(uint16_t c) {last_tap=c;}
static void omp_emit(uint16_t c,bool p) {
    assert(c==OMP_ACTION_TEXT_SELECT);
    if (p) {++held;++presses;} else {assert(held);--held;++releases;}
}
#include "text_functions.h"
static void reset(void) {
    memset(cc_td,0,sizeof(cc_td));
    omp_enabled=false;cc_active=3;cc_internal_mode=0;
    cc_text_select_down=cc_text_select_held=cc_enc_down=cc_enc_moved=cc_nav_alt_down=false;
    held=presses=releases=menu_clicks=last_tap=0;
}
int main(void) {
    reset();assert(cc_user_encoder_push(true));
    assert(held==1 && cc_text_select_down && cc_text_select_held);
    assert(!cc_user_encoder_turn(true));assert(!cc_user_encoder_turn(false));
    assert(held==1 && !last_tap); // Normal rotation goes to the existing arrow map.
    assert(cc_user_encoder_push(false));assert(!held && presses==1 && releases==1);
    reset();cc_user_encoder_push(true);cc_user_encoder_push(true);
    assert(held==1 && presses==1);cc_user_encoder_push(false);assert(!held);
    reset();cc_user_encoder_push(true);cc_user_layer_change(3,2);cc_active=2;
    assert(!held && cc_text_select_down && !cc_text_select_held);
    cc_user_encoder_push(false);assert(!cc_text_select_down && releases==1);
    reset();cc_user_encoder_push(true);cc_user_layer_change(3,1);cc_internal_mode=1;
    cc_user_encoder_push(false);assert(!held && !menu_clicks && releases==1);
    reset();cc_user_encoder_push(true);cc_user_layer_change(3,1);omp_enabled=true;
    assert(cc_user_encoder_push(false));assert(!held && !cc_text_select_down);
    reset();omp_enabled=true;
    assert(!cc_user_encoder_push(true));assert(!held); // App assignment keeps priority.
    reset();cc_active=2;cc_user_encoder_push(true);assert(cc_enc_down && !held);
    assert(cc_user_encoder_turn(true));assert(last_tap==LGUI(LCTL(KC_RGHT)));
    cc_user_encoder_push(false);assert(!cc_enc_down && !held);
    reset();cc_user_encoder_push(true);cc_text_select_release();cc_text_select_release();
    assert(releases==1 && !held);cc_user_encoder_push(false);assert(releases==1);
    puts("Standalone TEXT encoder lifecycle: PASS");return 0;
}
'''

if __name__=='__main__': unittest.main()
