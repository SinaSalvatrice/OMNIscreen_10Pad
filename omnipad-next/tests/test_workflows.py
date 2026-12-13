import copy
from contextlib import nullcontext
import io,json,struct
from pathlib import Path
import sys,tempfile,tkinter as tk,unittest
from types import SimpleNamespace
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from key_actions import compile_entry,project_actions,PREVIOUS_LAYER,PREVIOUS_LAYER_ACTION
from workflow import workflow_entry,workflow_steps,resolve_entry,move_block
from launch_actions import launch_entry
from model import new_project,validate,save_project,load_project
from layer_operations import move_layer,delete_layer
from firmware_override import prepare_override

def action(name,operation='tap',repeat=1):return {'type':'action','action':name,'operation':operation,'repeat':repeat}
def entry(blocks,p=None):
    p=p or new_project();return workflow_entry('a'*32,'Ablauf',blocks,action_codes=project_actions(p['layers']))
def decoded(e):return list(struct.iter_unpack('<BH',compile_entry(e)))

class WorkflowCompileTests(unittest.TestCase):
    def test_mix_shortcuts_text_open_and_pauses_in_order(self):
        launch=launch_entry('b'*32,'Photos',{'version':1,'mode':'url','target':'https://photos.google.com/','program':'chrome.exe','wait_ms':800})
        text={'id':'c'*32,'name':'Text','kind':'text','text':'Hi','storage':'internal'}
        blocks=[action('Kopieren'),{'type':'entry','entry':text},{'type':'pause','ms':2000},{'type':'entry','entry':launch},action('Zur letzten Layer')]
        e=entry(blocks);steps=decoded(e)
        self.assertEqual(steps[0],(1,0x0106));self.assertIn((4,2000),steps)
        self.assertEqual(steps[-1],(5,PREVIOUS_LAYER));self.assertIn((1,0x0815),steps)
    def test_repeat_and_move_are_deterministic(self):
        blocks=[action('Kopieren',repeat=2),{'type':'pause','ms':123}]
        move_block(blocks,1,0)
        self.assertEqual(decoded(entry(blocks)),[(4,123),(1,0x0106),(1,0x0106)])
    def test_balanced_real_modifiers_and_extended_holds(self):
        blocks=[action('Umschalt','down'),action('A'),action('Umschalt','up'),
                action('Momentary Layer: NAV','down'),action('B'),action('Momentary Layer: NAV','up')]
        self.assertEqual(decoded(entry(blocks)),[(2,225),(1,4),(3,225),(6,0x5222),(1,5),(7,0x5222)])
    def test_unbalanced_or_overlapping_momentary_holds_are_rejected(self):
        for blocks in ([action('Umschalt','down')],[action('Momentary Layer: NAV')],
                       [action('Momentary Layer: NAV','down'),action('Momentary Layer: TEXT','down')],
                       [action('Layer: NAV','down')],[action('Umschalt','up')]):
            with self.assertRaises(ValueError):entry(blocks)
    def test_stopping_system_action_must_be_last(self):
        with self.assertRaisesRegex(ValueError,'letzten Schritt'):entry([action('System: Einstellungen'),action('A')])
        self.assertEqual(decoded(entry([action('A'),action('System: Einstellungen')]))[-1],(5,0x7E43))
    def test_snapshot_is_independent_of_original_library_entry(self):
        source={'id':'b'*32,'name':'Text','kind':'text','text':'A','storage':'internal'}
        e=entry([{'type':'entry','entry':source}]);before=compile_entry(e);source['text']='B'
        self.assertEqual(compile_entry(e),before)
    def test_nested_workflow_and_invalid_limits(self):
        child=entry([action('Kopieren')]);self.assertEqual(decoded(entry([{'type':'entry','entry':child}])),[(1,0x0106)])
        for blocks in ([],[{'type':'pause','ms':0}],[action('A',repeat=101)],[{'type':'entry','entry':{'kind':'text'}}]):
            with self.assertRaises(ValueError):entry(blocks)
        nested=child
        for i in range(10):nested={'kind':'macro','steps':[],'storage':'sd','workflow':{'version':1,'blocks':[{'type':'entry','entry':nested}]}}
        with self.assertRaisesRegex(ValueError,'verschachtelt|Ebenen'):compile_entry(nested)
    def test_reordering_layers_updates_embedded_wire_codes_and_persists(self):
        p=new_project();e=entry([action('Layer: NAV'),action('Zur letzten Layer')],p);p['library']=[e]
        move_layer(p,2,4);wire=p['library'][0]
        self.assertEqual(decoded(wire)[0],(5,0x5204))
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/'project.json';save_project(p,path);restored=load_project(path)
        self.assertEqual(compile_entry(restored['library'][0]),compile_entry(wire))
    def test_deleted_layer_reference_becomes_safe_no_op_even_in_nested_steps(self):
        p=new_project();child=entry([action('Layer: GAME')],p)
        p['library']=[entry([{'type':'entry','entry':child}],p)]
        delete_layer(p,9);validate(p)
        self.assertEqual(decoded(p['library'][0]),[(4,1)])
    def test_extended_workflow_can_be_embedded_in_firmware_override(self):
        p=new_project();e=entry([action('Layer: NAV'),action('A'),action('Zur letzten Layer')],p)
        p['library']=[e];p['layers'][1]['actions']['K1']['1×']='library:'+e['id']
        self.assertEqual(prepare_override(p)['macros'],1)
    def test_sd_source_roundtrip_retains_resolved_workflow(self):
        from hashlib import sha256
        from sd_card import SdCard,HEADER,READ_SEEK
        p=new_project();p['library']=[entry([action('Layer: NAV'),action('A')],p)];move_layer(p,2,4)
        e=p['library'][0];data=compile_entry(e);source=json.dumps(e).encode();digest=sha256(data+source).digest()
        payload=HEADER.pack(b'OMS1',digest,len(data))+data+source;stream=io.BytesIO(payload)
        card=object.__new__(SdCard);card.file_session=lambda:nullcontext()
        card.at_path=lambda *_:struct.pack('<I',len(payload))
        def chunks(size,cancel=None):yield stream.read(size)
        def call(command,request):self.assertEqual(command,READ_SEEK);stream.seek(struct.unpack('<I',request)[0])
        card.read_chunks=chunks;card.call=call
        restored=card.read_macro('/test.OMP',1)
        self.assertEqual(restored,e);self.assertEqual(decoded(restored)[0],(5,0x5204))

class WorkflowCapabilityTests(unittest.TestCase):
    def device(self,features=0):
        from protocol import Usb
        pad=object.__new__(Usb);info=bytearray(32);info[3:7]=b'OMP2';info[17]=15;info[20]=2;info[21]=features
        struct.pack_into('<HI',info,9,6128,0);pad.exchange=Mock(return_value=info);return pad
    def test_previous_layer_action_checks_firmware_before_writing(self):
        from protocol import UnsupportedFirmware
        p=new_project();p['layers'][1]['actions']['K1']['1×']=PREVIOUS_LAYER_ACTION;pad=self.device()
        with self.assertRaisesRegex(UnsupportedFirmware,'letzten Layer'):pad.upload_assignments(p)
        self.assertEqual(pad.exchange.call_count,1)
    def test_extended_macro_checks_firmware_before_writing(self):
        from protocol import UnsupportedFirmware
        p=new_project();e=entry([action('Layer: NAV')],p);p['library']=[e];p['layers'][1]['actions']['K1']['1×']='library:'+e['id'];pad=self.device(1)
        with self.assertRaisesRegex(UnsupportedFirmware,'erweiterten Makro'):pad.upload_assignments(p)
        self.assertEqual(pad.exchange.call_count,1)

class WorkflowGuiTests(unittest.TestCase):
    def setUp(self):
        from app import App
        from workflow_editor import WorkflowEditor
        self.root=tk.Tk()
        with tempfile.TemporaryDirectory() as work:
            with patch('app.PROJECT_FILE',Path(work)/'empty.json'):self.app=App(self.root)
        self.root.after_cancel(self.app.animation_tick);self.root.geometry('1000x680+4000+4000')
        self.saved=[];self.editor=WorkflowEditor(self.app,self.saved.append);self.editor.geometry('1080x680+4000+4000');self.root.update()
    def tearDown(self):
        if self.editor.winfo_exists():self.editor.destroy()
        self.app.dirty=False;self.app.close()
    def test_save_button_and_editable_strip_remain_accessible_at_minimum_size(self):
        e=self.editor;e.geometry('900x600+4000+4000');self.root.update()
        self.assertTrue(e.save_button.winfo_viewable())
        self.assertLessEqual(e.save_button.winfo_rooty()+e.save_button.winfo_height(),e.winfo_rooty()+e.winfo_height())
        self.assertGreater(e.strip.winfo_height(),80)
        self.assertGreater(e.details_scroll.canvas.winfo_height(),40)

    def test_palette_drag_adds_a_step_and_card_drag_reorders(self):
        e=self.editor
        iid=next(i for i,b in e.palette.items() if b.get('action')=='Kopieren')
        with patch.object(e.source,'identify_row',return_value=iid):e.source_press(SimpleNamespace(y=10))
        e.drag_release(SimpleNamespace(x_root=e.strip.winfo_rootx()+20,y_root=e.strip.winfo_rooty()+20))
        self.assertEqual(e.blocks[0]['action'],'Kopieren')
        e.insert_block(action('Einfügen'));e.card_press(SimpleNamespace(x=10))
        e.drag_release(SimpleNamespace(x_root=e.strip.winfo_rootx()+e.CARD*2+10,y_root=e.strip.winfo_rooty()+20))
        self.assertEqual([b['action'] for b in e.blocks],['Einfügen','Kopieren'])
    def test_snapshot_open_step_is_editable_without_modifying_library(self):
        from launch_editor import LaunchEditor
        launch=launch_entry('b'*32,'Photos',{'version':1,'mode':'url','target':'https://photos.google.com/','program':'chrome.exe','wait_ms':800})
        self.app.project['library']=[launch];self.editor.insert_block({'type':'entry','entry':launch});self.editor.edit_block()
        child=next(w for w in self.root.winfo_children() if isinstance(w,LaunchEditor))
        child.target.set('https://example.com/');child.save()
        self.assertEqual(self.editor.blocks[0]['entry']['launcher']['target'],'https://example.com/')
        self.assertEqual(self.app.project['library'][0]['launcher']['target'],'https://photos.google.com/')
    def test_repeat_duplicate_remove_and_undo(self):
        e=self.editor;e.insert_block(action('Kopieren'));e.repeat.set('3');e.apply_repeat();e.duplicate()
        self.assertEqual(len(e.blocks),2);e.remove();e.undo();self.assertEqual(len(e.blocks),2)
        e.save();self.assertEqual(decoded(self.saved[0]),[(1,0x0106)]*6)
    def test_direct_open_edit_creates_and_assigns_specific_url(self):
        from launch_editor import LaunchEditor
        self.editor.destroy();a=self.app;a.show('Belegung');a.select_key('K1');a.edit_assigned_entry(kind='launch')
        child=next(w for w in self.root.winfo_children() if isinstance(w,LaunchEditor));child.use_preset('Google Fotos in Chrome');child.target.set('https://example.com/');child.save()
        e=a.project['library'][0]
        self.assertEqual(a.project['layers'][a.layer]['actions']['K1']['1×'],'library:'+e['id'])
        a.edit_assigned_entry(entry=e,duplicate=True)
        child=next(w for w in self.root.winfo_children() if isinstance(w,LaunchEditor));child.target.set('https://photos.google.com/');child.save()
        self.assertEqual(len(a.project['library']),2);self.assertEqual(a.project['library'][0]['launcher']['target'],'https://example.com/')
    def test_main_picker_lists_previous_layer_and_saved_workflow(self):
        e=entry([action('Kopieren')]);self.editor.destroy();a=self.app;a.store_library_entry(e);a.show('Belegung')
        self.assertIn(PREVIOUS_LAYER_ACTION,a.action_options)
        self.assertIn('1. Ablauf',a.action_options)

if __name__=='__main__':unittest.main()
