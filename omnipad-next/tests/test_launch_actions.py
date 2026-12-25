import copy
from contextlib import nullcontext
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import tkinter as tk
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from launch_actions import MODES,launcher_command,launcher_steps,launch_entry
from key_actions import BUILTINS,SHORTCUTS,compile_entry,text_key_steps
from model import new_project,validate,save_project,load_project
from pad_profile import profile_with_assignments,KEY,KEY_OFFSET,LAYER_SIZE,MACRO_POOL

def config(mode='url',target='https://photos.google.com/',program='chrome.exe',**extra):
    return {'version':1,'mode':mode,'target':target,'program':program,'wait_ms':800,**extra}

class ShortcutTests(unittest.TestCase):
    def test_requested_chords_and_calculator_encode_exactly(self):
        expected={'Desktop wechseln: links':0x0950,'Desktop wechseln: rechts':0x094F,
                  'Fenster wechseln':0x042B,'Tab wechseln':0x012B,'Tab wechseln: zurück':0x032B,
                  'Strg+Umschalt+D':0x0307,'Umschalt+S':0x0216,'Umschalt+R':0x0215,'Rechner':0xB2}
        for name,code in expected.items():
            self.assertEqual(SHORTCUTS[name],code)
            p=new_project();p['layers'][1]['actions']['K1']={'1×':name}
            p['layers'][1].setdefault('key_modes',{})['K1']='Direkt'
            data=profile_with_assignments(p,encoder_push=True,momentary_layers=True)
            self.assertEqual(KEY.unpack_from(data,8+LAYER_SIZE+KEY_OFFSET)[2],code)

class LauncherTests(unittest.TestCase):
    def test_chrome_and_default_browser_urls(self):
        self.assertEqual(launcher_command(config()),'"chrome.exe" "https://photos.google.com/"')
        self.assertEqual(launcher_command(config(program='')),'"https://photos.google.com/"')
    def test_gimp_template_opens_as_new_by_default_and_quotes_paths(self):
        cfg=config('gimp',r'C:\Vorlagen\Vorlage mit Ebenen.xcf',r'C:\Program Files\GIMP 3\bin\gimp-3.exe')
        self.assertEqual(launcher_command(cfg),'"'+cfg['program']+'" --as-new "'+cfg['target']+'"')
        cfg['as_new']=False;self.assertNotIn('--as-new',launcher_command(cfg))
    def test_app_arguments_preserve_user_quotes(self):
        cfg=config('app',r'C:\Program Files\Tool\tool.exe',arguments='--file "C:\work\image.xcf"')
        self.assertEqual(launcher_command(cfg),'"'+cfg['target']+'" '+cfg['arguments'])
    def test_python_and_cmd_scripts_and_commands_are_supported(self):
        self.assertEqual(launcher_command(config('app',r'C:\Scripts\my tool.py',arguments='--fast')),
                         'python "C:\\Scripts\\my tool.py" --fast')
        self.assertEqual(launcher_command(config('app',r'C:\Scripts\bg.pyw')),
                         'pythonw "C:\\Scripts\\bg.pyw"')
        self.assertEqual(launcher_command(config('app',r'C:\GitHub\OMNIscreen_10Pad\OmniPad_Next.cmd')),
                         '"C:\\GitHub\\OMNIscreen_10Pad\\OmniPad_Next.cmd"')
        self.assertEqual(launcher_command(config('app',r'C:\Scripts\build.bat',arguments='/q')),
                         '"C:\\Scripts\\build.bat" /q')
        self.assertEqual(launcher_command(config('app','cmd /k ipconfig')),'cmd /k ipconfig')
        self.assertEqual(launcher_command(config('app','python -m http.server',arguments='8000')),
                         'python -m http.server 8000')
        self.assertEqual(launcher_command(config('app','cmd /c "echo hallo"')),'cmd /c "echo hallo"')
        self.assertEqual(launcher_command(config('app',r'C:\Seiten\meine seite.html')),
                         '"C:\\Seiten\\meine seite.html"')
        self.assertEqual(launcher_command(config('app',r'C:\Seiten\index.htm')),
                         '"C:\\Seiten\\index.htm"')
        self.assertEqual(launcher_command(config('app','schtasks /run /tn "DellFnLockToggle"')),
                         'schtasks /run /tn "DellFnLockToggle"')
    def test_steps_open_run_wait_select_command_type_and_enter(self):
        cfg=config();steps=launcher_steps(cfg)
        expected=[[1,0x0815],[4,800],[1,0x0104],[4,80]]
        for char in launcher_command(cfg):expected.extend([list(step) for step in text_key_steps(char)])
        expected.append([1,40]);self.assertEqual(steps,expected)
        entry=launch_entry('a'*32,'Photos',cfg,'internal')
        self.assertEqual(len(compile_entry(entry)),len(steps)*3)
    def test_invalid_urls_controls_quotes_and_delays_rejected(self):
        for target in ('file:///secret','javascript:alert(1)','https://','https://google.com/a b','https://google.com/"x','https://google.com/\n'):
            with self.assertRaises(ValueError):launcher_command(config(target=target))
        for wait in (True,199,5001,'800'):
            with self.assertRaises(ValueError):launcher_command(config(wait_ms=wait))
        with self.assertRaises(ValueError):launcher_command(config('app','calc.exe',arguments='x\nenter'))
    def test_tampered_generated_steps_rejected(self):
        entry=launch_entry('a'*32,'Photos',config());entry['steps'][-1]=[1,41]
        with self.assertRaisesRegex(ValueError,'Makroschritten'):compile_entry(entry)
    def test_project_save_copy_and_firmware_export_preserve_launcher(self):
        from assignment_operations import copy_assignments,paste_assignments
        from firmware_override import prepare_override
        p=new_project();entry=launch_entry('a'*32,'Photos',config());p['library']=[entry]
        p['layers'][1]['actions']['K1']['1×']='library:'+entry['id']
        paste_assignments(p,3,['K2'],copy_assignments(p,1,['K1']))
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/'project.json';save_project(p,path);restored=load_project(path)
        self.assertEqual(restored['library'][0],entry)
        self.assertEqual(prepare_override(restored)['macros'],1)
        self.assertEqual(restored['layers'][3]['actions']['K2']['1×'],'library:'+entry['id'])
    def test_internal_profile_embeds_existing_macro_bytecode(self):
        p=new_project();entry=launch_entry('a'*32,'Photos',config(),storage='internal');p['library']=[entry]
        p['layers'][1]['actions']['K1']['1×']='library:'+entry['id']
        data=profile_with_assignments(p,encoder_push=True,momentary_layers=True)
        compiled=compile_entry(entry);self.assertEqual(data[MACRO_POOL:MACRO_POOL+len(compiled)],compiled)
    def test_sd_source_and_bytecode_roundtrip_without_new_wire_format(self):
        from sd_card import SdCard,SdError,HEADER,READ_OPEN,READ_SEEK,WRITE_MACRO
        entry=launch_entry('a'*32,'Photos',config());payload=compile_entry(entry)
        card=object.__new__(SdCard);card.cancel=None;card.file_session=lambda:nullcontext()
        card.check_cancel=lambda cancel:None
        files={};state={'path':None,'position':0}
        def at_path(command,path,volume):
            self.assertEqual(command,READ_OPEN)
            if path not in files:raise SdError(4)
            state.update(path=path,position=0);return struct.pack('<I',len(files[path]))
        def call(command,data):
            if command==WRITE_MACRO:
                action,volume=struct.unpack('<HI',data);state.update(path=card.macro_path(action),position=0)
            elif command==READ_SEEK:state['position']=struct.unpack('<I',data)[0]
            else:self.fail('Unexpected wire operation')
            return bytes(26)
        def write_stream(parts,cancel):files[state['path']]=b''.join(parts)
        def read_chunks(size,cancel=None):
            start=state['position'];state['position']+=size
            yield files[state['path']][start:start+size]
        card.at_path=at_path;card.call=call;card.write_stream=write_stream;card.read_chunks=read_chunks
        action=card.store_macro(payload,entry,1)
        restored=card.read_macro(card.macro_path(action),1)
        self.assertEqual(restored,entry);self.assertEqual(compile_entry(restored),payload)

class LaunchGuiTests(unittest.TestCase):
    def setUp(self):
        from app import App
        from launch_editor import LaunchEditor
        self.root=tk.Tk();self.root.geometry('1000x680+4000+4000')
        with tempfile.TemporaryDirectory() as tmp:
            with patch('app.PROJECT_FILE',Path(tmp)/'empty.json'):self.app=App(self.root)
        self.root.after_cancel(self.app.animation_tick)
        self.saved=[];self.editor=LaunchEditor(self.app,self.saved.append)
    def tearDown(self):
        if self.editor.winfo_exists():self.editor.destroy()
        self.app.dirty=False;self.app.close()
    def test_save_button_fits_the_launch_dialog(self):
        from tkinter import ttk
        e=self.editor;e.use_preset('Google Fotos in Chrome');e.geometry('660x570+4000+4000');self.root.update()
        def all_widgets(widget):
            for child in widget.winfo_children():
                yield child;yield from all_widgets(child)
        button=next(w for w in all_widgets(e) if isinstance(w,ttk.Button) and w.cget('text')=='Übernehmen')
        self.assertTrue(button.winfo_viewable())
        self.assertLessEqual(button.winfo_rooty()+button.winfo_height(),e.winfo_rooty()+e.winfo_height())

    def test_google_photos_preset_can_be_saved_and_reopened(self):
        from launch_editor import LaunchEditor
        e=self.editor;e.use_preset('Google Fotos in Chrome');e.save()
        entry=self.saved[0];self.assertEqual(entry['launcher']['program'],'chrome.exe')
        self.editor=LaunchEditor(self.app,self.saved.append,entry)
        self.assertEqual(self.editor.target.get(),'https://photos.google.com/')
        self.assertEqual(self.editor.preview.get(),'"chrome.exe" "https://photos.google.com/"')
    def test_gimp_preset_and_switching_modes_do_not_use_the_browser_as_gimp(self):
        e=self.editor;e.use_preset('Google Fotos in Chrome')
        e.mode.set(MODES['gimp']);e.refresh_mode();self.assertNotEqual(e.program.get(),'chrome.exe')
        e.target.set(r'C:\Vorlagen\Start.xcf');e.save()
        self.assertTrue(self.saved[0]['launcher']['as_new']);self.assertIn('--as-new',launcher_command(self.saved[0]['launcher']))
    def test_standard_browser_does_not_reuse_gimp_executable(self):
        e=self.editor;e.use_preset('GIMP-Vorlage')
        e.mode.set(MODES['url']);e.browser.set('Standardbrowser');e.target.set('https://photos.google.com/');e.refresh_mode()
        self.assertEqual(launcher_command(e.config()),'"https://photos.google.com/"')
    def test_explicit_browser_requires_a_program_instead_of_silently_using_default(self):
        e=self.editor;e.use_preset('Google Fotos in Chrome');e.program.set('')
        with self.assertRaisesRegex(ValueError,'Browserprogramm'):e.config()

    def test_open_action_appears_in_key_picker_and_remains_editable(self):
        from launch_editor import LaunchEditor
        e=self.editor;e.use_preset('Google Fotos in Chrome');e.save();entry=self.saved[0]
        a=self.app;a.show('Snippets & Makros');a.store_library_entry(entry)
        self.assertEqual(a.library_list.item(entry['id'],'values')[0],'Öffnen-Aktion')
        a.show('Belegung');self.assertIn('1. Google Fotos in Chrome',a.action_options)
        a.show('Snippets & Makros');a.library_list.selection_set(entry['id']);a.edit_library_entry()
        opened=next(w for w in self.root.winfo_children() if isinstance(w,LaunchEditor))
        self.editor=opened;self.assertEqual(opened.identifier,entry['id'])

if __name__=='__main__':unittest.main()
