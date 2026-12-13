import copy
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import tkinter as tk
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from model import new_project,validate,GESTURES
from key_actions import NO_ACTION
from assignment_operations import clear_assignments,assignment_changes,undo_assignment_changes,INPUTS
from layer_operations import clear_layers,move_layer
from pad_profile import profile_with_assignments,KEY,KEY_OFFSET,LAYER_SIZE,SLIDER_OFFSET,U16,BUTTON_NAMES

def encoded(p,existing=None):return profile_with_assignments(p,existing,encoder_push=True,momentary_layers=True)
def record(data,index,key):return KEY.unpack_from(data,8+index*LAYER_SIZE+KEY_OFFSET+key*KEY.size)

class ClearOperationTests(unittest.TestCase):
    def test_single_key_clears_all_gestures_and_overrides_saved_device_record(self):
        for key in BUTTON_NAMES:
            p=new_project();layer=p['layers'][1]
            layer.setdefault('key_modes',{})[key]='Tap Dance'
            layer['actions'][key]={g:'Kopieren' for g in GESTURES};layer['key_terms']={key:650}
            saved=encoded(p);before=copy.deepcopy(layer)
            self.assertEqual(clear_assignments(p,1,[key]),1)
            after=encoded(p,saved);row=record(after,1,BUTTON_NAMES.index(key))
            self.assertEqual(row[0],0);self.assertEqual(row[2:7],(0,0,0,0,0))
            self.assertNotIn(key,layer['key_terms'])
            for other in BUTTON_NAMES:
                if other!=key:self.assertEqual(record(after,1,BUTTON_NAMES.index(other)),record(saved,1,BUTTON_NAMES.index(other)))
            self.assertEqual(layer['groups'],before['groups']);validate(p)
    def test_clearing_slider_direction_preserves_legacy_other_direction(self):
        p=new_project();layer=p['layers'][1];layer['actions']['Regler']={'1×':'Kopieren'}
        before=copy.deepcopy(layer);saved=encoded(p)
        clear_assignments(p,1,['Regler runter'])
        data=encoded(p,saved);offset=8+LAYER_SIZE+SLIDER_OFFSET+4
        self.assertEqual(U16.unpack_from(data,offset)[0],0)
        self.assertEqual(U16.unpack_from(data,offset+2)[0],0x0106)
        changes=assignment_changes(before,layer);undo_assignment_changes(layer,changes)
        self.assertEqual(layer,before)
    def test_multi_clear_preserves_layer_identity_library_and_lights(self):
        p=new_project();before=copy.deepcopy(p)
        clear_assignments(p,3,['K1','K9','Encoder kurz','Encoder rechts','Regler hoch','K0'])
        self.assertEqual(p['library'],before['library']);self.assertEqual(p['layers'][3]['groups'],before['layers'][3]['groups'])
        self.assertEqual(p['layers'][3]['id'],before['layers'][3]['id'])
        self.assertEqual(p['layers'][1],before['layers'][1])
        for key in ('K1','K9','Encoder kurz','Encoder rechts','Regler hoch','K0'):
            self.assertTrue(all(v==NO_ACTION for v in p['layers'][3]['actions'][key].values()))
    def test_invalid_key_or_layer_cannot_partially_clear(self):
        p=new_project();before=copy.deepcopy(p)
        for index,keys in ((1,['K1','Unknown']),(1,[]),(-1,['K1']),(100,['K1'])):
            with self.assertRaises(ValueError):clear_assignments(p,index,keys)
            self.assertEqual(p,before)
    def test_undo_preserves_later_changes_to_unrelated_key(self):
        p=new_project();layer=p['layers'][1];before=copy.deepcopy(layer)
        clear_assignments(p,1,['K1']);changes=assignment_changes(before,layer)
        layer['actions']['K2']={'1×':'Suchen'}
        undo_assignment_changes(layer,changes)
        self.assertEqual(layer['actions']['K1'],before['actions']['K1'])
        self.assertEqual(layer['actions']['K2'],{'1×':'Suchen'})
    def test_undo_conflict_does_not_restore_only_part_of_the_operation(self):
        p=new_project();layer=p['layers'][1];before=copy.deepcopy(layer)
        clear_assignments(p,1,['K1','K2']);changes=assignment_changes(before,layer)
        layer['actions']['K2']={'1×':'Suchen'};current=copy.deepcopy(layer)
        with self.assertRaisesRegex(ValueError,'bearbeitet'):undo_assignment_changes(layer,changes)
        self.assertEqual(layer,current)
    def test_undo_restores_missing_and_empty_settings_containers(self):
        p=new_project();layer=p['layers'][8];layer.pop('key_modes',None);layer['key_terms']={}
        before=copy.deepcopy(layer);clear_layers(p,[8]);changes=assignment_changes(before,layer)
        undo_assignment_changes(layer,changes);self.assertEqual(layer,before)

class ClearMenuTests(unittest.TestCase):
    def setUp(self):
        from app import App
        self.root=tk.Tk();self.root.geometry('1000x680+4000+4000')
        with tempfile.TemporaryDirectory() as work:
            with patch('app.PROJECT_FILE',Path(work)/'empty.json'):self.app=App(self.root)
        self.root.after_cancel(self.app.animation_tick)
        self.root.geometry('1000x680+4000+4000')
        self.app.layer=1;self.app.project['active_layer']=1;self.app.show('Belegung');self.root.update()
    def tearDown(self):
        self.app.dirty=False;self.app.close()
    def popup(self,key):
        a=self.app
        event=SimpleNamespace(widget=a.key_buttons[key],x_root=4100,y_root=4100)
        with patch.object(tk.Menu,'tk_popup'):a.show_key_context_menu(event,key)
        return a.assignment_menu
    def command(self,menu,label):
        return next(i for i in range(menu.index('end')+1) if menu.type(i)=='command' and menu.entrycget(i,'label')==label)
    def test_clear_controls_fit_the_minimum_window(self):
        a=self.app
        self.assertTrue(a.undo_clear_button.winfo_viewable())
        self.assertGreater(a.key_scroll.canvas.winfo_height(),100)
        self.assertLessEqual(a.undo_clear_button.winfo_rootx()+a.undo_clear_button.winfo_width(),self.root.winfo_rootx()+self.root.winfo_width())

    def test_layer_choice_context_menu_clears_the_current_layer(self):
        a=self.app
        with patch.object(tk.Menu,'tk_popup'):
            a.show_layer_context_menu(SimpleNamespace(x_root=4100,y_root=4100))
        with patch('app.messagebox.askyesno',return_value=True):
            a.assignment_menu.invoke(self.command(a.assignment_menu,'Aktuellen Layer leeren'))
        self.assertTrue(all(v==NO_ACTION for slots in a.project['layers'][1]['actions'].values() for v in slots.values()))

    def test_right_click_single_clear_and_undo(self):
        a=self.app;before=copy.deepcopy(a.project)
        menu=self.popup('K5');menu.invoke(self.command(menu,'Taste leeren'))
        self.assertEqual(a.selected_keys,{'K5'});self.assertEqual(a.project['layers'][1]['key_modes']['K5'],'Direkt')
        self.assertTrue(all(v==NO_ACTION for v in a.project['layers'][1]['actions']['K5'].values()))
        self.assertEqual(a.selected_gesture,'1×')
        a.undo_clear();self.assertEqual(a.project,before)
    def test_right_click_selected_group_preserves_selection_and_can_clear_all(self):
        a=self.app;a.select_key('K1');a.select_key('K2',add=True)
        menu=self.popup('K1');self.assertEqual(a.selected_keys,{'K1','K2'})
        menu.invoke(self.command(menu,'Ausgewählte Tasten leeren'))
        for key in ('K1','K2'):self.assertEqual(a.project['layers'][1]['actions'][key]['1×'],NO_ACTION)
    def test_single_context_action_only_clears_clicked_member_of_group(self):
        a=self.app;a.select_key('K1');a.select_key('K2',add=True);before=copy.deepcopy(a.project['layers'][1]['actions']['K2'])
        menu=self.popup('K1');menu.invoke(self.command(menu,'Taste leeren'))
        self.assertEqual(a.project['layers'][1]['actions']['K1']['1×'],NO_ACTION)
        self.assertEqual(a.project['layers'][1]['actions']['K2'],before)
    def test_right_click_unselected_key_does_not_clear_previous_group(self):
        a=self.app;a.select_key('K1');a.select_key('K2',add=True);before=copy.deepcopy(a.project['layers'][1]['actions']['K1'])
        menu=self.popup('K3');menu.invoke(self.command(menu,'Taste leeren'))
        self.assertEqual(a.selected_keys,{'K3'});self.assertEqual(a.project['layers'][1]['actions']['K1'],before)
    def test_layer_clear_confirm_cancel_then_accept_and_undo(self):
        a=self.app;before=copy.deepcopy(a.project);menu=self.popup('K1')
        with patch('app.messagebox.askyesno',return_value=False):menu.invoke(self.command(menu,'Aktuellen Layer leeren'))
        self.assertEqual(a.project,before)
        with patch('app.messagebox.askyesno',return_value=True):a.clear_current_layer()
        data=encoded(a.project)
        self.assertTrue(all(not any(record(data,1,i)[2:7]) for i in range(12)))
        a.undo_clear();self.assertEqual(a.project,before)
    def test_undo_uses_stable_layer_identity_after_reordering(self):
        a=self.app;identity=a.project['layers'][1]['id'];before=copy.deepcopy(a.project['layers'][1])
        a.clear_selected_keys();move_layer(a.project,1,3);a.undo_clear()
        self.assertEqual(a.layer,3);self.assertEqual(a.project['layers'][3],before)
        self.assertEqual(a.project['layers'][3]['id'],identity)
    def test_undo_cannot_apply_to_a_different_project(self):
        a=self.app;a.clear_selected_keys();a.project=new_project();before=copy.deepcopy(a.project)
        a.undo_clear();self.assertEqual(a.project,before);self.assertFalse(a.available_clear_history())
    def test_undo_does_not_restore_a_reference_to_a_removed_library_entry(self):
        a=self.app;entry={'id':'a'*32,'name':'Text','kind':'text','text':'Hi','storage':'internal'}
        a.project['library']=[entry];a.project['layers'][1]['actions']['K1']['1×']='library:'+entry['id']
        a.clear_selected_keys();a.project['library']=[];before=copy.deepcopy(a.project)
        with patch('app.messagebox.showinfo') as info:a.undo_clear()
        info.assert_called_once();self.assertEqual(a.project,before);validate(a.project)

    def test_undo_does_not_restore_a_reference_to_a_deleted_layer(self):
        from layer_operations import delete_layer
        a=self.app;a.project['layers'][1]['actions']['K1']['1×']='Layer: GAME'
        a.clear_selected_keys();delete_layer(a.project,9);before=copy.deepcopy(a.project)
        with patch('app.messagebox.showinfo') as info:a.undo_clear()
        info.assert_called_once();self.assertEqual(a.project,before);validate(a.project)

    def test_layer_manager_context_keeps_multi_selection(self):
        from layer_manager import LayerManager
        manager=LayerManager(self.app)
        try:
            manager.table.selection_set('1','3')
            with patch.object(manager.table,'identify_row',return_value='3'),patch.object(tk.Menu,'tk_popup'):
                manager.context(SimpleNamespace(y=12,x_root=4100,y_root=4100))
            self.assertEqual(set(manager.table.selection()),{'1','3'})
            with patch('layer_manager.messagebox.askyesno',return_value=True):
                manager.context_menu.invoke(self.command(manager.context_menu,'Ausgewählte Layer leeren'))
            for i in (1,3):self.assertEqual(self.app.project['layers'][i]['actions']['K1']['1×'],NO_ACTION)
            manager.undo()
        finally:manager.destroy()

if __name__=='__main__':unittest.main()
