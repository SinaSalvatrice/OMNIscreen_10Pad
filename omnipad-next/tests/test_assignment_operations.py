import copy
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from model import new_project,validate
from key_actions import NO_ACTION,DEFAULT_ACTION,LIBRARY_PREFIX
from assignment_operations import INPUTS,copy_assignments,paste_assignments
from layer_operations import clear_layers,delete_layer
from pad_profile import profile_with_assignments,KEY,KEY_OFFSET,LAYER_SIZE,action_offsets,U16
from firmware_override import prepare_override

def encoded(p):return profile_with_assignments(p,encoder_push=True,momentary_layers=True)
def record(data,index,key):return KEY.unpack_from(data,8+index*LAYER_SIZE+KEY_OFFSET+key*KEY.size)

class AssignmentOperationsTests(unittest.TestCase):
    def test_all_factory_bindings_can_be_copied(self):
        p=new_project();before=encoded(p)
        for i in range(len(p['layers'])):
            copied=copy_assignments(p,i,INPUTS)
            paste_assignments(p,i,INPUTS,copied)
        after=encoded(p)
        self.assertEqual([U16.unpack_from(before,o)[0] for o in action_offsets(before)],
                         [U16.unpack_from(after,o)[0] for o in action_offsets(after)])
    def test_factory_defaults_resolve_at_source_not_target(self):
        p=new_project();items=copy_assignments(p,1,['K1','K2'])
        paste_assignments(p,3,['K1','K2'],items)
        data=encoded(p);self.assertEqual(record(data,3,0)[2],41);self.assertEqual(record(data,3,1)[2],40)
    def test_single_copy_broadcasts(self):
        p=new_project();items=copy_assignments(p,1,['K1'])
        self.assertEqual(paste_assignments(p,7,['K2','K3','K4'],items),3)
        self.assertTrue(all(record(encoded(p),7,i)[2]==41 for i in (1,2,3)))
    def test_modes_hold_targets_and_timing_preserved(self):
        p=new_project();l=p['layers'][1];l.setdefault('key_modes',{})['K1']='Tap Dance'
        l['actions']['K1']={'1×':'Kopieren','2×':'Layer: GAME','Halten':'Momentary Layer: NAV'}
        l['key_terms']={'K1':640}
        items=copy_assignments(p,1,['K1']);paste_assignments(p,7,['K9'],items)
        self.assertEqual(record(encoded(p),1,0)[:7],record(encoded(p),7,8)[:7])
    def test_library_identity_preserved(self):
        p=new_project();p['library']=[{'id':'a'*32,'name':'Text','kind':'text','text':'Hi','storage':'internal'}]
        p['layers'][1]['actions']['K1']['1×']='library:'+'a'*32
        items=copy_assignments(p,1,['K1']);paste_assignments(p,3,['K4'],items)
        self.assertEqual(p['layers'][3]['actions']['K4']['1×'],'library:'+'a'*32)
    def test_stale_layer_rejected_without_partial_paste(self):
        p=new_project();p['layers'][1]['actions']['K1']['1×']='Layer: GAME'
        items=copy_assignments(p,1,['K1']);delete_layer(p,9);before=copy.deepcopy(p)
        with self.assertRaises(ValueError):paste_assignments(p,2,['K1','K2'],items)
        self.assertEqual(p,before)
    def test_wrong_count_and_nonbutton_hold_rejected(self):
        p=new_project();before=copy.deepcopy(p)
        with self.assertRaises(ValueError):paste_assignments(p,1,['K1'],copy_assignments(p,1,['K1','K2']))
        with self.assertRaises(ValueError):paste_assignments(p,1,['Encoder rechts'],copy_assignments(p,1,['K5']))
        self.assertEqual(p,before)
    def test_clear_selected_only_and_preserve_lighting_library(self):
        p=new_project();before=copy.deepcopy(p);clear_layers(p,[1,7]);data=encoded(p)
        for i in range(len(p['layers'])):
            if i not in (1,7):self.assertEqual(p['layers'][i],before['layers'][i]);continue
            self.assertEqual(p['layers'][i]['groups'],before['layers'][i]['groups'])
            self.assertTrue(all(record(data,i,k)[0]==0 and not any(record(data,i,k)[2:7]) for k in range(12)))
            for o in action_offsets(data):
                if 8+i*LAYER_SIZE<=o<8+(i+1)*LAYER_SIZE:self.assertEqual(U16.unpack_from(data,o)[0],0)
        self.assertEqual(p['library'],before['library']);validate(p)
    def test_modern_profiles_mark_explicit_structure(self):
        p=new_project();delete_layer(p,9);delete_layer(p,8)
        self.assertEqual(encoded(p)[4],8);self.assertEqual(encoded(p)[7],2)

class FirmwareOverrideTests(unittest.TestCase):
    def test_prepare_is_deterministic_and_does_not_mutate_project(self):
        p=new_project();before=copy.deepcopy(p);a=prepare_override(p);b=prepare_override(p)
        self.assertEqual(a['header'],b['header']);self.assertEqual(p,before)
        self.assertIn('#define CC_FW_OVERRIDE_ENABLED 1',a['header']);self.assertEqual(a['layers'],10)
    def test_sd_macro_is_embedded_without_sd_or_eeprom_capacity_limit(self):
        p=new_project();p['library']=[{'id':'b'*32,'kind':'text','name':'Long','text':'abc'*500,'storage':'sd'}]
        p['layers'][1]['actions']['K1']['1×']='library:'+'b'*32
        result=prepare_override(p)
        self.assertEqual(result['macros'],1);self.assertGreater(result['bytes'],6128+1152)
        self.assertIn('{0u,4500u}',result['header'])
    def test_only_referenced_library_entries_embedded(self):
        p=new_project();p['library']=[{'id':'c'*32,'kind':'text','name':'Unused','text':'c'*32,'storage':'sd'}]
        self.assertEqual(prepare_override(p)['macros'],0)

class FirmwareProtocolTests(unittest.TestCase):
    def test_fixed_firmware_rejects_upload_before_any_write(self):
        from protocol import Usb,UnsupportedFirmware
        from unittest.mock import Mock
        pad=object.__new__(Usb);info=bytearray(32);info[3:7]=b'OMP2';info[19]=1
        struct.pack_into('<HI',info,9,6128,0);pad.exchange=Mock(return_value=info)
        with self.assertRaisesRegex(UnsupportedFirmware,'Override'):pad.upload_assignments(new_project())
        self.assertEqual(pad.exchange.call_count,1)
    def test_legacy_firmware_rejects_ambiguous_layer_counts_before_writing(self):
        from protocol import Usb,UnsupportedFirmware
        from unittest.mock import Mock
        pad=object.__new__(Usb);info=bytearray(32);info[3:7]=b'OMP2'
        struct.pack_into('<HI',info,9,6128,0);pad.exchange=Mock(return_value=info)
        p=new_project();delete_layer(p,9);delete_layer(p,8)
        with self.assertRaisesRegex(UnsupportedFirmware,'sieben oder acht'):pad.upload_assignments(p)
        self.assertEqual(pad.exchange.call_count,1)

class FirmwareBuildTests(unittest.TestCase):
    def test_build_failure_restores_previous_override(self):
        import tempfile
        from types import SimpleNamespace
        from firmware_override import build_override,HEADER
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);header=root/HEADER;header.parent.mkdir(parents=True);header.write_bytes(b'previous')
            with patch('firmware_override.subprocess.run',return_value=SimpleNamespace(returncode=1,stdout=b'failed')):
                with self.assertRaisesRegex(ValueError,'fehlgeschlagen'):build_override(root,prepare_override(new_project()))
            self.assertEqual(header.read_bytes(),b'previous')
            self.assertEqual(len(list((root/'omnipad-next/data/backups/firmware_override').glob('*/project.json'))),1)
    def test_confirmed_build_backs_up_header_and_does_not_flash(self):
        import tempfile
        from types import SimpleNamespace
        from firmware_override import build_override,HEADER,DISABLED
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);header=root/HEADER;header.parent.mkdir(parents=True);header.write_bytes(b'previous')
            with patch('firmware_override.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout=b'OK')) as run:
                backup=build_override(root,None)
            self.assertEqual(header.read_text(encoding='utf-8'),DISABLED)
            self.assertEqual((backup/'previous.h').read_bytes(),b'previous')
            self.assertEqual(run.call_count,1)
            self.assertEqual(run.call_args.args[0][-1],str(root/'build_uf2.bat'))

class AssignmentGuiTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        from app import App
        self.root=tk.Tk();self.root.geometry('1000x680+4000+4000')
        self.editor=App(self.root)
        self.root.after_cancel(self.editor.animation_tick)
        self.editor.project=new_project();self.editor.layer=1
        self.editor.show('Belegung');self.root.update()
    def tearDown(self):
        self.editor.firmware_future=None;self.editor.dirty=False;self.editor.close()
    def test_selection_carries_to_target_layer_and_pastes(self):
        e=self.editor;e.select_key('K1');e.select_key('K2',add=True)
        e.copy_selected();e.layer_choice.current(3);e.select_layer()
        self.assertEqual(e.selected_keys,{'K1','K2'})
        e.paste_selected();data=encoded(e.project)
        self.assertEqual(record(data,3,0)[2],41);self.assertEqual(record(data,3,1)[2],40)
    def test_live_feedback_clears_on_release_even_with_a_latched_press(self):
        from app import CARD,KEY_FLASH
        from device import DeviceInfo
        from protocol import LiveInputs
        e=self.editor
        e.update_live_inputs(DeviceInfo('Verbunden',inputs=LiveInputs(2,2,1,0,True)),1)
        e.update_key_highlights(1);self.assertEqual(e.key_buttons['K2'].cget('bg'),KEY_FLASH)
        # A latched press is history; only held=0 controls the fill on release.
        e.update_live_inputs(DeviceInfo('Verbunden',inputs=LiveInputs(0,2,1,0,True)),1.01)
        e.update_key_highlights(1.01);self.assertEqual(e.key_buttons['K2'].cget('bg'),CARD)
        e.update_key_highlights(500);self.assertEqual(e.key_buttons['K2'].cget('bg'),CARD)

    def test_shift_range_and_control_click_toggle(self):
        from types import SimpleNamespace
        e=self.editor;e.select_key('K2');e.select_key('K5',extend=True)
        self.assertEqual(e.selected_keys,{'K2','K3','K4','K5'})
        e.key_selection_event(SimpleNamespace(state=4,widget=e.key_buttons['K3']),'K3')
        self.assertNotIn('K3',e.selected_keys);self.assertIn(e.selected_key,e.selected_keys)
    def test_layer_bulk_clear_can_be_undone(self):
        from layer_manager import LayerManager
        e=self.editor;manager=LayerManager(e);manager.table.selection_set('1','7');before=copy.deepcopy(e.project)
        with patch('layer_manager.messagebox.askyesno',return_value=True):manager.clear_selected()
        self.assertEqual(e.project['layers'][1]['actions']['K1']['1×'],NO_ACTION)
        self.assertEqual(e.project['layers'][7]['actions']['K1']['1×'],NO_ACTION)
        manager.undo();self.assertEqual(e.project,before);manager.destroy()
    def test_cancelled_override_does_not_start_build(self):
        e=self.editor
        with patch('app.messagebox.askyesno',return_value=False),patch.object(e.firmware_worker,'submit') as submit:
            e.create_firmware_override();e.create_firmware_override(remove=True)
        submit.assert_not_called();self.assertIsNone(e.firmware_future)
    def test_override_buttons_are_reachable_in_device_scroll(self):
        from app import ScrollFrame
        e=self.editor;e.show('Gerät');self.root.update()
        scroll=next(w for w in e.content.winfo_children() if isinstance(w,ScrollFrame))
        scroll.canvas.yview_moveto(1);self.root.update()
        self.assertGreater(scroll.canvas.winfo_height(),100)
        self.assertGreaterEqual(scroll.canvas.yview()[1],0.99)

if __name__=='__main__':unittest.main()
