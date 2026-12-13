"""All physical buttons are editable; GPIO button holds are real actions."""
import copy
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from key_actions import BUILTINS, MOMENTARY_LAYER, SYSTEM_ACTIONS
from model import GESTURES, load_project, migrate_layers, new_project, save_project, validate
from pad_profile import (BUTTON_NAMES, KEY, KEY_OFFSET, LAYER_SIZE, PROFILE_SIZE,
                         factory_profile, key_display_state, locked_key,
                         profile_with_assignments)
from protocol import UnsupportedFirmware

def encoded(project, existing=None):
    return profile_with_assignments(project, existing, encoder_push=True,
                                    momentary_layers=True)

class ControlUnlockTests(unittest.TestCase):
    def test_all_twelve_buttons_on_all_ten_layers_accept_custom_bases(self):
        project=new_project()
        for layer in project['layers']:
            for key in BUTTON_NAMES:
                layer.setdefault('key_modes',{})[key]='Direkt'
                layer['actions'][key]['1×']='F4'
        profile=encoded(validate(project))
        self.assertEqual(len(profile),PROFILE_SIZE)
        for layer in range(10):
            for index,key in enumerate(BUTTON_NAMES):
                with self.subTest(layer=layer,key=key):
                    row=KEY.unpack_from(profile,8+layer*LAYER_SIZE+KEY_OFFSET+index*KEY.size)
                    self.assertEqual(row[0],0)
                    self.assertEqual(row[2],BUILTINS['F4'])
                    self.assertFalse(locked_key(layer,key))
                    self.assertEqual(key_display_state(project,layer,key),('Direkt',[('1×','F4')]))

    def test_k0_encoder_tap_dance_cycle_and_momentary_roundtrip(self):
        for key in ('K0','Encoder kurz'):
            for mode in ('Direkt','Tap Dance','Durchschalten'):
                project=new_project()
                layer=project['layers'][1]
                layer.setdefault('key_modes',{})[key]=mode
                layer['actions'][key]={'1×':'F1','2×':'Layer: MEDIA',
                                       '3×':'System: Einstellungen','4×':'Keine Aktion',
                                       'Halten':'Momentary Layer: NAV'}
                if mode=='Direkt':
                    layer['actions'][key]['1×']='Momentary Layer: NAV'
                result=encoded(validate(project))
                row=KEY.unpack_from(result,8+LAYER_SIZE+KEY_OFFSET+BUTTON_NAMES.index(key)*KEY.size)
                self.assertEqual(row[0],('Direkt','Tap Dance','Durchschalten').index(mode))
                if mode=='Direkt': self.assertEqual(row[2],MOMENTARY_LAYER+2)
                if mode=='Tap Dance': self.assertEqual(row[6],MOMENTARY_LAYER+2)
                if mode=='Durchschalten': self.assertEqual(row[6],0)
                with tempfile.TemporaryDirectory() as work:
                    path=Path(work)/'project.json'
                    save_project(project,path)
                    self.assertEqual(load_project(path),project)

    def test_no_action_clears_former_reserved_slots(self):
        project=new_project()
        for layer in project['layers']:
            for key in BUTTON_NAMES:
                layer.setdefault('key_modes',{})[key]='Direkt'
                layer['actions'][key]={'1×':'Keine Aktion'}
        profile=encoded(project,factory_profile())
        for layer in range(10):
            for index in range(12):
                self.assertEqual(KEY.unpack_from(profile,8+layer*LAYER_SIZE+KEY_OFFSET+index*KEY.size)[2:7],(0,)*5)

    def test_old_auxiliary_alias_migrates_without_changing_assignments(self):
        project=new_project()
        original=copy.deepcopy(project)
        for layer in project['layers']:
            del layer['actions']['K0']
            layer['actions']['Zusatzbutton']={'1×':'F2'}
        migrated=validate(migrate_layers(project))
        for index,layer in enumerate(migrated['layers']):
            self.assertEqual(layer['actions']['K0'],{'1×':'F2'})
            self.assertEqual(layer['actions']['K1'],original['layers'][index]['actions']['K1'])
        row=KEY.unpack_from(encoded(migrated),8+LAYER_SIZE+KEY_OFFSET+11*KEY.size)
        self.assertEqual(row[2],BUILTINS['F2'])

    def test_encoder_has_no_factory_hold_layerlist(self):
        project=new_project()
        for layer in range(10):
            mode,rows=key_display_state(project,layer,'Encoder kurz')
            self.assertEqual(mode,'Direkt')
            self.assertNotIn(('Lang','Layerliste'),rows)
            row=KEY.unpack_from(factory_profile(),8+layer*LAYER_SIZE+KEY_OFFSET+10*KEY.size)
            self.assertEqual(row[6],0)
        self.assertIn('System: Layerliste',SYSTEM_ACTIONS)
        self.assertIn('System: SD-Massenspeicher',SYSTEM_ACTIONS)

    def test_old_firmware_is_rejected_before_profile_writes(self):
        from test_assignments import MockDevice
        for capability in (0,1,3):
            device=MockDevice()
            exchange=device.exchange
            requests=[]
            def reported(data,**kwargs):
                requests.append(bytes(data))
                reply=bytearray(exchange(data,**kwargs))
                if bytes(data)[:3]==b'\x08\0\x71': reply[17]=capability
                return bytes(reply)
            device.exchange=reported
            with self.assertRaisesRegex(UnsupportedFirmware,'frei belegbare'):
                device.upload_assignments(new_project())
            self.assertEqual(device.commits,0)
            self.assertFalse(any(request[0]==7 for request in requests))

    def test_migrates_only_empty_old_k0_record(self):
        project=new_project()
        old=factory_profile()
        offset=8+LAYER_SIZE+KEY_OFFSET+11*KEY.size
        old[offset:offset+KEY.size]=KEY.pack(0,180,0,0,0,0,0,b'K0')
        migrated=encoded(project,old)
        self.assertEqual(KEY.unpack_from(migrated,offset)[0],1)
        KEY.pack_into(old,offset,0,180,BUILTINS['F3'],0,0,0,0,b'CUSTOM')
        self.assertEqual(KEY.unpack_from(encoded(project,old),offset)[2],BUILTINS['F3'])

class ControlUnlockGuiTests(unittest.TestCase):
    def test_every_button_has_mode_and_action_picker_without_lock_rows(self):
        from app import App
        root=tk.Tk()
        editor=None
        try:
            with tempfile.TemporaryDirectory() as work:
                with patch('app.PROJECT_FILE',Path(work)/'scratch.json'):
                    editor=App(root)
                root.withdraw()
                def widgets(widget):
                    for child in widget.winfo_children():
                        yield child
                        yield from widgets(child)
                for layer in range(10):
                    editor.layer_choice.current(layer)
                    editor.select_layer()
                    editor.show('Belegung')
                    for key in BUTTON_NAMES:
                        editor.select_key(key)
                        combos=[w for w in widgets(editor.key_panel) if isinstance(w,ttk.Combobox)]
                        self.assertTrue(any('Durchschalten' in w['values'] for w in combos),(layer,key))
                        editor.change_key_mode('Direkt')
                        editor.key_action.set('F4')
                        editor.write_action()
                        self.assertEqual(editor.project['layers'][layer]['actions'][key]['1×'],'F4')
                        captions=[w.cget('text') for w in widgets(editor.key_panel) if isinstance(w,tk.Label)]
                        self.assertFalse(any('GESPERRT' in text for text in captions))
                validate(editor.project)
        finally:
            if editor:
                editor.dirty=False
                editor.close()
            else: root.destroy()

if __name__=='__main__': unittest.main()
