"""Layer edits preserve destinations, saved projects and device-only records."""
import copy
from pathlib import Path
import struct
import sys
import tempfile
import tkinter as tk
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from key_actions import BUILTINS,NO_ACTION,MOMENTARY_LAYER
from model import load_project,new_project,save_project,validate
from layer_operations import add_layer,rename_layer,delete_layer,move_layer
from pad_profile import (KEY,KEY_OFFSET,LAYER_SIZE,SLIDER_OFFSET,MAX_LAYERS,
                         MACRO_TABLE,MACRO_POOL,PROFILE_SIZE,factory_profile,
                         key_display_state,profile_with_assignments)
from protocol import prepare_lighting

def encoded(p,existing=None):
    return profile_with_assignments(validate(p),existing,encoder_push=True,momentary_layers=True)
def row(data,layer,key=0):
    return KEY.unpack_from(data,8+layer*LAYER_SIZE+KEY_OFFSET+key*KEY.size)
def action(p,layer,key,value,mode='Direkt',gesture='1×'):
    target=p['layers'][layer]
    target.setdefault('key_modes',{})[key]=mode
    target['actions'][key][gesture]=value

class LayerManagementTests(unittest.TestCase):
    def test_rename_preserves_stable_target_and_updates_display(self):
        p=new_project();action(p,1,'K1','Momentary Layer: NAV')
        before=encoded(p)
        rename_layer(p,2,'Navigation')
        after=encoded(p,before)
        self.assertEqual(p['layers'][1]['actions']['K1']['1×'],'Momentary Layer: NAV')
        self.assertEqual(row(after,1)[2],MOMENTARY_LAYER+2)
        self.assertEqual(key_display_state(p,1,'K1')[1][0][1],'Momentary Layer: Navigation')
        self.assertEqual(after[8+2*LAYER_SIZE:8+2*LAYER_SIZE+16].split(b'\0')[0],b'NAVIGATION')

    def test_add_blank_layers_to_twelve_and_reject_overflow(self):
        p=new_project()
        for name in ('Focus','Editing'): add_layer(p,name)
        snapshot=copy.deepcopy(p)
        with self.assertRaisesRegex(ValueError,'12'):add_layer(p,'Overflow')
        self.assertEqual(p,snapshot)
        data=encoded(p)
        self.assertEqual(data[4],12);self.assertEqual(len(data),PROFILE_SIZE)
        for layer in (10,11):
            for key in range(12):self.assertEqual(row(data,layer,key)[2:7],(0,)*5)
        action(p,1,'K1','Momentary Layer: '+p['layers'][11]['id'])
        self.assertEqual(row(encoded(p),1)[2],MOMENTARY_LAYER+11)

    def test_duplicate_deep_copies_settings_and_preserves_destinations(self):
        p=new_project();action(p,3,'K1','Layer: NAV')
        source=copy.deepcopy(p['layers'][3]);index=add_layer(p,'Copy',3)
        self.assertNotEqual(p['layers'][index]['id'],source['id'])
        self.assertEqual(p['layers'][index]['actions'],source['actions'])
        self.assertEqual(p['layers'][index]['groups'],source['groups'])
        self.assertEqual(row(encoded(p),index)[2],0x5202)
        p['layers'][index]['groups']['matrix']['brightness']=1
        self.assertEqual(p['layers'][3],source)

    def test_delete_disables_only_removed_targets_and_shifts_other_codes(self):
        p=new_project();action(p,0,'K1','Layer: DEFAULT');action(p,0,'K2','Momentary Layer: TEXT')
        action(p,0,'K3','Layer: GAME');delete_layer(p,1)
        data=encoded(p)
        self.assertEqual(row(data,0)[2],0)
        self.assertEqual(row(data,0,1)[2],MOMENTARY_LAYER+2)
        self.assertEqual(row(data,0,2)[2],0x5208)
        self.assertEqual(p['layers'][0]['actions']['K1']['1×'],NO_ACTION)
        # An inherited factory destination follows NAV's identity as well.
        self.assertEqual(row(factory_profile(p),0,1)[3],0x5201)

    def test_deleted_factory_tail_does_not_reappear_on_reload(self):
        p=new_project();delete_layer(p,9)
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/'project.json';save_project(p,path);restored=load_project(path)
        self.assertEqual(restored,p);self.assertEqual(len(restored['layers']),9)

    def test_reorder_preserves_selected_and_start_layer_identity(self):
        p=new_project();p['active_layer']=3
        action(p,0,'K1','Layer: DEFAULT');move_layer(p,1,9)
        self.assertEqual(p['layers'][p['active_layer']]['id'],'TEXT')
        self.assertEqual(p['layers'][p['default_layer']]['id'],'DEFAULT')
        self.assertEqual(row(encoded(p),0)[2],0x5209)
        self.assertEqual(encoded(p)[5],9)

    def test_device_only_keys_calibration_macros_and_scoped_fields_follow_identity(self):
        p=new_project();existing=encoded(p)
        existing=bytearray(existing)
        key=8+3*LAYER_SIZE+KEY_OFFSET+7*KEY.size
        KEY.pack_into(existing,key,0,333,0x7700,0,0,0,0,b'CUSTOM')
        struct.pack_into('<2H',existing,8+3*LAYER_SIZE+SLIDER_OFFSET+8,123,900)
        existing[6]=1;struct.pack_into('<2H',existing,MACRO_TABLE,0,3)
        existing[MACRO_POOL:MACRO_POOL+3]=bytes((1,4,0))
        screen=8+MAX_LAYERS*LAYER_SIZE;existing[screen:screen+2]=bytes((1,3))
        for i,target in enumerate((3,0,255)):
            struct.pack_into('<4H6B2H20s',existing,screen+4+i*38,0,0,10,10,0,0,0,target,0,1,0xFFFF,0,b'field')
        delete_layer(p,0)
        result=encoded(p,existing)
        self.assertEqual(row(result,2,7)[1:3],(333,0x7700))
        self.assertEqual(struct.unpack_from('<2H',result,8+2*LAYER_SIZE+SLIDER_OFFSET+8),(123,900))
        self.assertEqual(result[MACRO_POOL:MACRO_POOL+3],bytes((1,4,0)))
        self.assertEqual(result[screen+1],2)
        self.assertEqual(result[screen+4+11],2)
        self.assertEqual(result[screen+4+38+11],255)

    def test_duplicate_can_preserve_device_only_source_calibration(self):
        p=new_project();existing=bytearray(encoded(p))
        struct.pack_into('<2H',existing,8+3*LAYER_SIZE+SLIDER_OFFSET+8,200,800)
        index=add_layer(p,'Text Copy',3)
        data=encoded(p,existing)
        self.assertEqual(struct.unpack_from('<2H',data,8+index*LAYER_SIZE+SLIDER_OFFSET+8),(200,800))

    def test_successful_upload_manifest_preserves_custom_layer_after_rename(self):
        p=new_project();i=add_layer(p,'Custom')
        existing=bytearray(encoded(p))
        struct.pack_into('<2H',existing,8+i*LAYER_SIZE+SLIDER_OFFSET+8,100,900)
        p['device_layers']=[{'id':l['id'],'name':l['name']} for l in p['layers']]
        rename_layer(p,i,'Renamed');move_layer(p,i,0)
        result=encoded(p,existing)
        self.assertEqual(struct.unpack_from('<2H',result,8+SLIDER_OFFSET+8),(100,900))

    def test_one_layer_profile_and_lighting_remain_valid(self):
        p=new_project()
        while len(p['layers'])>1:delete_layer(p,len(p['layers'])-1)
        data=encoded(p);self.assertEqual(data[4:6],bytes((1,0)))
        self.assertEqual(len(prepare_lighting(p).zones),54)
        with self.assertRaisesRegex(ValueError,'letzte'):delete_layer(p,0)
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/'project.json';save_project(p,path);self.assertEqual(load_project(path),p)

    def test_names_and_dangling_destinations_are_validated(self):
        for name in ('','   ','😀','1234567890123456','default'):
            p=new_project();snapshot=copy.deepcopy(p)
            with self.assertRaises(ValueError):add_layer(p,name)
            self.assertEqual(p,snapshot)
        p=new_project();action(p,1,'K1','Layer: MISSING')
        with self.assertRaises(ValueError):validate(p)

    def test_corrupt_layer_metadata_is_rejected_as_validation_error(self):
        for field,value in (("id",None),("name",None),("wire_names",[None])):
            p=new_project();p["layers"][0][field]=value
            with self.assertRaises(ValueError):validate(p)
        p=new_project();p["layers"][0]=None
        with self.assertRaises(ValueError):validate(p)
        for manifest in (None,[None],[{"id":"X","name":None}],
                         [{"id":"X","name":"A"},{"id":"X","name":"B"}]):
            p=new_project();p["device_layers"]=manifest
            with self.assertRaises(ValueError):validate(p)

    def test_device_upload_accepts_twelve_layer_profile(self):
        from test_assignments import MockDevice
        p=new_project();add_layer(p,'One');add_layer(p,'Two')
        p['active_layer']=11;action(p,11,'K1','Layer: DEFAULT')
        device=MockDevice();device.upload_assignments(p)
        self.assertEqual(device.profile[4],12);self.assertEqual(device.layer,11)
        self.assertEqual(row(device.profile,11)[2],0x5201)

    def test_task_manager_is_a_selectable_shortcut(self):
        self.assertEqual(BUILTINS['Task-Manager'],0x0329)

class LayerManagementGuiTests(unittest.TestCase):
    def test_add_rename_duplicate_delete_undo_and_save_in_real_editor(self):
        from app import App
        from layer_manager import LayerManager
        root=tk.Tk();editor=None;manager=None
        try:
            with tempfile.TemporaryDirectory() as work:
                path=Path(work)/'project.json'
                with patch('app.PROJECT_FILE',path):editor=App(root)
                root.withdraw();editor.show('Belegung');manager=LayerManager(editor)
                with patch('layer_manager.simpledialog.askstring',return_value='Focus'):manager.add()
                identity=editor.project['layers'][10]['id']
                self.assertEqual(editor.layer,10)
                self.assertEqual(editor.action_options['Momentary Layer: Focus'],'Momentary Layer: '+identity)
                editor.key_action.set('Momentary Layer: DEFAULT');editor.write_action()
                with patch('layer_manager.simpledialog.askstring',return_value='Renamed'):manager.rename()
                self.assertIn('10 · Renamed',editor.layer_choice['values'])
                self.assertEqual(editor.action_options['Layer: Renamed'],'Layer: '+identity)
                with patch('layer_manager.simpledialog.askstring',return_value='Copy'):manager.duplicate()
                self.assertEqual(len(editor.project['layers']),12)
                manager.table.selection_set('1')
                with patch('layer_manager.messagebox.askyesno',return_value=True):manager.delete()
                self.assertEqual(len(editor.project['layers']),11)
                self.assertEqual(editor.project['layers'][-1]['actions']['K1']['1×'],NO_ACTION)
                manager.undo();self.assertEqual(len(editor.project['layers']),12)
                self.assertEqual(editor.project['layers'][-1]['actions']['K1']['1×'],'Momentary Layer: DEFAULT')
                manager.move(-1);self.assertEqual(editor.project['layers'][10]['name'],'Copy')
                manager.start();self.assertEqual(editor.project['default_layer'],10)
                editor.save();self.assertEqual(load_project(path),editor.project)
                editor.usb_busy=True
                with patch('layer_manager.messagebox.showinfo') as notice:
                    with patch('layer_manager.simpledialog.askstring',return_value='Blocked'):manager.add()
                    notice.assert_called_once()
                self.assertEqual(len(editor.project['layers']),12)
                editor.usb_busy=False
        finally:
            if manager and manager.winfo_exists():manager.destroy()
            if editor:editor.dirty=False;editor.close()
            else:root.destroy()

if __name__=='__main__':unittest.main()
