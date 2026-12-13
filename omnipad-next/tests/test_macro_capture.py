"""Physical overlapping keys, Shell shortcuts and recorder lifecycle."""
import os
from pathlib import Path
import sys
import tempfile
import tkinter as tk
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from key_actions import MacroCapture,compile_entry,step_label
from windows_key_capture import WindowsKeyCapture,physical_code

def key(native,pressed,vk,scan,extended=False,stamp=1000,foreground=42):
    return native.feed(0x100 if pressed else 0x101,vk,scan,int(extended),stamp,foreground)
def collect(native,capture=None):
    capture=capture or MacroCapture(clock=lambda:0)
    for pressed,code,identity,when in native.drain():
        if pressed is None:raise ValueError(code)
        capture.physical_event(pressed,code,identity,now=when)
    return capture
def active():
    native=WindowsKeyCapture(42);native.focused=True;return native
def actions(steps):return [step for step in steps if step[0]!=4]

class MacroCaptureTests(unittest.TestCase):
    def test_win_ctrl_arrows_all_down_and_up_events_are_retained(self):
        native=active()
        events=[(True,0x5B,0x5B,True),(True,0xA2,0x1D,False),
                (True,0x25,0x4B,True),(False,0x25,0x4B,True),
                (True,0x27,0x4D,True),(False,0x27,0x4D,True),
                (False,0xA2,0x1D,False),(False,0x5B,0x5B,True)]
        for i,event in enumerate(events):self.assertTrue(key(native,*event,stamp=1000+i*10))
        steps=collect(native).finish()
        self.assertEqual(actions(steps),[[2,227],[2,224],[2,80],[3,80],[2,79],[3,79],[3,224],[3,227]])
        self.assertEqual(len(compile_entry({'kind':'macro','steps':steps})),len(steps)*3)

    def test_system_key_messages_with_alt_are_captured(self):
        native=active()
        self.assertTrue(native.feed(0x104,0xA4,0x38,0x20,1000,42))
        self.assertTrue(native.feed(0x104,0x09,0x0F,0x20,1010,42))
        self.assertTrue(native.feed(0x105,0x09,0x0F,0xA0,1020,42))
        self.assertTrue(native.feed(0x105,0xA4,0x38,0x80,1030,42))
        self.assertEqual(actions(collect(native).finish()),[[2,226],[2,43],[3,43],[3,226]])

    def test_left_right_modifiers_have_independent_physical_identity(self):
        native=active()
        modifiers=[(0xA2,0x1D,False,224),(0xA3,0x1D,True,228),
                   (0xA0,0x2A,False,225),(0xA1,0x36,False,229),
                   (0xA4,0x38,False,226),(0xA5,0x38,True,230),
                   (0x5B,0x5B,True,227),(0x5C,0x5C,True,231)]
        for vk,scan,extended,code in modifiers:key(native,True,vk,scan,extended)
        for vk,scan,extended,code in reversed(modifiers):key(native,False,vk,scan,extended)
        self.assertEqual(actions(collect(native).finish()),
                         [[2,item[3]] for item in modifiers]+[[3,item[3]] for item in reversed(modifiers)])

    def test_auto_repeat_is_ignored_without_losing_other_held_keys(self):
        native=active()
        key(native,True,0x5B,0x5B,True)
        key(native,True,0x41,0x1E)
        for _ in range(50):key(native,True,0x41,0x1E)
        key(native,True,0x42,0x30);key(native,False,0x42,0x30)
        key(native,False,0x41,0x1E);key(native,False,0x5B,0x5B,True)
        self.assertEqual(actions(collect(native).finish()),[[2,227],[2,4],[2,5],[3,5],[3,4],[3,227]])

    def test_focus_and_foreground_scope_do_not_capture_or_block_other_apps(self):
        native=active()
        self.assertFalse(key(native,True,0x41,0x1E,foreground=99))
        native.focused=False
        self.assertFalse(key(native,True,0x41,0x1E))
        self.assertEqual(native.drain(),[])
        native.focused=True;self.assertTrue(key(native,True,0x41,0x1E))
        native.focused=False
        self.assertTrue(key(native,False,0x41,0x1E,foreground=99))
        self.assertFalse(key(native,True,0x42,0x30,foreground=99))
        self.assertEqual(actions(collect(native).finish()),[[2,4],[3,4]])

    def test_release_of_a_key_pressed_before_recording_is_not_blocked(self):
        native=active()
        self.assertFalse(key(native,False,0xA2,0x1D))
        self.assertEqual(native.drain(),[])

    def test_stop_releases_all_remaining_keys_and_deactivates_input_filter(self):
        native=active()
        for vk,scan,extended in ((0x5B,0x5B,True),(0xA2,0x1D,False),(0x25,0x4B,True)):
            key(native,True,vk,scan,extended)
        native.close()
        steps=collect(native).finish()
        self.assertEqual(actions(steps),[[2,227],[2,224],[2,80],[3,80],[3,224],[3,227]])
        self.assertFalse(key(native,True,0x42,0x30))
        compile_entry({'kind':'macro','steps':steps})

    def test_physical_mapping_is_not_affected_by_shift_ctrl_or_num_lock(self):
        self.assertEqual(physical_code(0x31,0x02),30)
        self.assertEqual(physical_code(0x59,0x15),28)  # Physical German Z position.
        self.assertEqual(physical_code(0x5A,0x2C),29)
        self.assertEqual(physical_code(0x2D,0x52,False),98)  # Numpad 0 with Num Lock off.
        self.assertEqual(physical_code(0x2D,0x52,True),73)
        self.assertEqual(physical_code(0x0D,0x1C,True),88)
        self.assertEqual(physical_code(0x0D,0x1C,False),40)
        self.assertEqual(physical_code(0xAF,0x30,True),0xA9)
        self.assertEqual(physical_code(0x7C,0x64),104)

    def test_pause_and_printscreen_pseudo_shift_are_handled(self):
        native=active()
        self.assertFalse(key(native,True,0xA0,0x2A,True))
        key(native,True,0x13,0x45)
        self.assertEqual(actions(collect(native).finish()),[[2,72],[3,72]])

    def test_unsupported_key_is_an_explicit_error_not_a_silent_missing_step(self):
        native=active();key(native,True,0xE8,0x7F)
        with self.assertRaisesRegex(ValueError,'nicht unterstützt'):collect(native)

    def test_windows_timestamp_wrap_preserves_inter_key_delay(self):
        native=active()
        key(native,True,0x41,0x1E,stamp=0xFFFFFFF0)
        key(native,False,0x41,0x1E,stamp=0x10)
        self.assertEqual(collect(native).finish(),[[2,4],[4,32],[3,4]])

    def test_large_batch_does_not_drop_arrows_while_win_ctrl_are_held(self):
        native=active();key(native,True,0x5B,0x5B,True,stamp=0);key(native,True,0xA2,0x1D,stamp=1)
        for i in range(200):
            key(native,True,0x25,0x4B,True,stamp=2+i*2)
            key(native,False,0x25,0x4B,True,stamp=3+i*2)
        key(native,False,0xA2,0x1D,stamp=403);key(native,False,0x5B,0x5B,True,stamp=404)
        steps=collect(native).finish()
        self.assertEqual(len(steps),404)
        self.assertEqual(sum(step==[2,80] for step in steps),200)
        self.assertEqual(sum(step==[3,80] for step in steps),200)
        compile_entry({'kind':'macro','storage':'sd','steps':steps})

    def test_fallback_tk_modifiers_with_same_vk_still_remain_distinct(self):
        capture=MacroCapture(clock=lambda:0)
        capture.event(True,'Shift_L',16);capture.event(True,'Shift_R',16)
        capture.event(False,'Shift_L',16);capture.event(False,'Shift_R',16)
        self.assertEqual(capture.finish(),[[2,225],[2,229],[3,225],[3,229]])
        self.assertIn('rechts',step_label([2,229]))

    def test_more_than_sixteen_held_keys_report_the_limit_and_keep_valid_releases(self):
        capture=MacroCapture(clock=lambda:0)
        for i in range(16):capture.physical_event(True,4+i,i)
        with self.assertRaisesRegex(ValueError,'Aufnahmelimit'):capture.physical_event(True,20,16)
        steps=capture.finish();self.assertEqual(len(steps),32)
        compile_entry({'kind':'macro','steps':steps})

    @unittest.skipUnless(os.name=='nt','Windows API only')
    def test_real_native_capture_install_and_stop_clean_up_the_worker(self):
        native=WindowsKeyCapture(0).install()  # No real window can match; captures nothing.
        try:
            self.assertTrue(native._hook);self.assertTrue(native._thread.is_alive())
        finally:native.close()
        self.assertFalse(native._hook);self.assertFalse(native._thread.is_alive())
        native.close()

class MacroRecorderGuiTests(unittest.TestCase):
    def run_editor(self,operation):
        from app import App
        from library_editor import LibraryEditor
        root=tk.Tk();app=None;editor=None
        try:
            with tempfile.TemporaryDirectory() as work:
                with patch('app.PROJECT_FILE',Path(work)/'scratch.json'):app=App(root)
                saved=[];editor=LibraryEditor(app,'macro',saved.append)
                root.withdraw()
                with patch('windows_key_capture.WindowsKeyCapture.install',lambda native:native):
                    editor.start()
                if editor.native_capture is None:self.skipTest('Windows recording backend required')
                editor.native_capture.focused=True
                operation(editor,saved)
        finally:
            if editor and editor.winfo_exists():editor.destroy()
            if app:app.dirty=False;app.close()
            else:root.destroy()

    def test_stopping_drains_pending_keys_before_synthesizing_releases_and_saves(self):
        def verify(editor,saved):
            native=editor.native_capture;window=native.window
            native.feed(0x100,0x5B,0x5B,1,1000,window)
            native.feed(0x100,0xA2,0x1D,0,1010,window)
            native.feed(0x100,0x25,0x4B,1,1020,window)
            editor.stop()
            self.assertIsNone(editor.native_capture);self.assertFalse(native.active)
            self.assertEqual(actions(editor.steps),[[2,227],[2,224],[2,80],[3,80],[3,224],[3,227]])
            editor.name.insert(0,'Desktop links');editor.save()
            self.assertEqual(saved[0]['steps'],editor.steps)
            compile_entry(saved[0])
        self.run_editor(verify)

    def test_live_held_status_clears_after_modifier_release(self):
        def verify(editor,saved):
            native=editor.native_capture;window=native.window
            native.feed(0x100,0xA0,0x2A,0,1000,window)
            editor.collect_capture(native)
            self.assertIn('Umschalt',editor.record_status.get())
            # A software-generated release cannot release the real owner.
            native.feed(0x101,0xA0,0x2A,0x90,1010,window)
            editor.collect_capture(native)
            self.assertIn('Umschalt',editor.record_status.get())
            native.feed(0x101,0xA0,0,0x80,1020,window)
            editor.collect_capture(native)
            self.assertIn('keine Taste',editor.record_status.get())
            self.assertEqual(editor.capture.pressed,{})
            editor.stop();self.assertEqual(actions(editor.steps),[[2,225],[3,225]])
        self.run_editor(verify)

    def test_injected_shift_does_not_appear_in_live_status_or_saved_steps(self):
        def verify(editor,saved):
            native=editor.native_capture;window=native.window
            native.feed(0x100,0xA0,0x2A,0x10,1000,window)
            native.feed(0x100,0x41,0x1E,0,1010,window)
            native.feed(0x101,0x41,0x1E,0x80,1020,window)
            editor.collect_capture(native)
            self.assertNotIn('Umschalt',editor.record_status.get())
            self.assertIn('keine Taste',editor.record_status.get())
            editor.stop();self.assertEqual(actions(editor.steps),[[2,4],[3,4]])
        self.run_editor(verify)

    def test_closing_the_editor_deactivates_capture_and_releases_keys(self):
        def verify(editor,saved):
            native=editor.native_capture
            native.feed(0x100,0x5B,0x5B,1,1000,native.window)
            editor.destroy()
            self.assertFalse(native.active);self.assertFalse(native.focused)
            self.assertEqual(editor.steps,[[2,227],[3,227]])
            self.assertEqual(saved,[])
        self.run_editor(verify)



class NumberRowRegressionTests(unittest.TestCase):
    def test_windows_legacy_tk_path_does_not_bake_shifted_symbols_into_digits(self):
        with patch('key_actions.os.name','nt'):
            capture=MacroCapture(clock=lambda:0)
            for vk,symbol in zip(range(0x31,0x3A),'!"§$%&/()'):
                capture.event(True,symbol,vk,symbol)
                capture.event(False,symbol,vk,symbol)
            capture.event(True,'equal',0x30,'=');capture.event(False,'equal',0x30,'=')
            steps=capture.finish()
        self.assertEqual(actions(steps),[step for code in range(30,40) for step in ([2,code],[3,code])])
        self.assertNotIn(57,[value for op,value in steps if op!=4])
        compile_entry({'kind':'macro','steps':steps})

    def test_explicit_shift_is_preserved_once_as_a_physical_modifier(self):
        with patch('key_actions.os.name','nt'):
            capture=MacroCapture(clock=lambda:0)
            capture.event(True,'Shift_L',0xA0)
            capture.event(True,'exclam',0x31,'!');capture.event(False,'exclam',0x31,'!')
            capture.event(False,'Shift_L',0xA0)
        self.assertEqual(actions(capture.finish()),[[2,225],[2,30],[3,30],[3,225]])

    def test_embedded_shift_is_shown_by_name_instead_of_hidden_hex(self):
        self.assertEqual(step_label([2,0x021E]),'Drücken · Umschalt + 1')


class PhantomModifierRegressionTests(unittest.TestCase):
    def test_injected_shift_does_not_enter_or_stick_in_an_ordinary_recording(self):
        for flag in (0x10,0x02,0x12):
            native=active()
            self.assertFalse(native.feed(0x100,0xA0,0x2A,flag,1000,42))
            key(native,True,0x41,0x1E,stamp=1010)
            key(native,False,0x41,0x1E,stamp=1020)
            capture=collect(native)
            self.assertEqual(capture.pressed,{})
            self.assertEqual(actions(capture.finish()),[[2,4],[3,4]])

    def test_injected_key_up_does_not_release_a_real_held_shift(self):
        native=active();key(native,True,0xA0,0x2A)
        self.assertFalse(native.feed(0x101,0xA0,0x2A,0x90,1010,42))
        capture=collect(native)
        self.assertEqual(list(capture.pressed.values()),[225])
        key(native,False,0xA0,0x2A,stamp=1020)
        collect(native,capture)
        self.assertEqual(actions(capture.finish()),[[2,225],[3,225]])

    def test_unicode_packet_and_driver_pseudo_keys_are_not_physical_shift(self):
        native=active()
        for vk in (0,0xFF,0xE5,0xE7):
            self.assertFalse(native.feed(0x100,vk,0x2A,0,1000,42))
            self.assertFalse(native.feed(0x101,vk,0x2A,0x80,1010,42))
        self.assertEqual(collect(native).finish(),[])

    def test_shift_scan_code_with_a_non_shift_virtual_key_is_not_a_modifier(self):
        native=active()
        self.assertFalse(key(native,True,0x41,0x2A))
        key(native,True,0x41,0x1E);key(native,False,0x41,0x1E)
        self.assertEqual(actions(collect(native).finish()),[[2,4],[3,4]])

    def test_side_specific_modifier_release_with_missing_scan_matches_its_press(self):
        for vk,scan,extended,code in ((0xA0,0x2A,False,225),(0xA1,0x36,False,229),
                                     (0xA2,0x1D,False,224),(0xA3,0x1D,True,228),
                                     (0xA4,0x38,False,226),(0xA5,0x38,True,230)):
            native=active();key(native,True,vk,scan,extended)
            key(native,False,vk,0,stamp=1050)
            capture=collect(native)
            self.assertEqual(capture.pressed,{})
            self.assertEqual(actions(capture.finish()),[[2,code],[3,code]])

    def test_generic_and_side_specific_shift_messages_pair(self):
        native=active();key(native,True,0x10,0x2A)
        key(native,False,0xA0,0)
        self.assertEqual(actions(collect(native).finish()),[[2,225],[3,225]])

    def test_unambiguous_generic_release_resolves_an_owned_right_modifier(self):
        for vk,generic,scan,extended,code in ((0xA1,0x10,0x36,False,229),
                                             (0xA3,0x11,0x1D,True,228),
                                             (0xA5,0x12,0x38,True,230)):
            native=active();key(native,True,vk,scan,extended)
            key(native,False,generic,0)
            capture=collect(native)
            self.assertEqual(capture.pressed,{})
            self.assertEqual(actions(capture.finish()),[[2,code],[3,code]])

    def test_long_real_shift_hold_is_preserved_without_a_timeout(self):
        native=active();key(native,True,0xA0,0x2A,stamp=1000)
        key(native,True,0x41,0x1E,stamp=21000);key(native,False,0x41,0x1E,stamp=21100)
        capture=collect(native)
        self.assertEqual(list(capture.pressed.values()),[225])
        key(native,False,0xA0,0x2A,stamp=41000);collect(native,capture)
        self.assertEqual(actions(capture.finish()),[[2,225],[2,4],[3,4],[3,225]])

    def test_extended_and_e1_pseudo_shift_variants_are_ignored(self):
        native=active()
        for scan,flags in ((0x2A,1),(0x36,1),(0x22A,0),(0x236,0)):
            self.assertFalse(native.feed(0x100,0xA0,scan,flags,1000,42))
            self.assertFalse(native.feed(0x101,0xA0,scan,flags|0x80,1010,42))
        self.assertEqual(collect(native).finish(),[])

    def test_injected_shift_between_real_left_and_right_modifiers_does_not_affect_owners(self):
        native=active();key(native,True,0xA0,0x2A);key(native,True,0xA1,0x36)
        native.feed(0x101,0xA0,0x2A,0x90,1010,42)
        key(native,False,0xA1,0);key(native,False,0xA0,0)
        capture=collect(native);self.assertEqual(capture.pressed,{})
        self.assertEqual(actions(capture.finish()),[[2,225],[2,229],[3,229],[3,225]])


class AmbiguousModifierReleaseTests(unittest.TestCase):
    def test_ambiguous_release_reports_error_instead_of_silently_holding_shift(self):
        native=active();key(native,True,0xA0,0x2A);key(native,True,0xA1,0x36)
        key(native,False,0x10,0)
        capture=MacroCapture(clock=lambda:0)
        with self.assertRaisesRegex(ValueError,'eindeutig'):collect(native,capture)
        steps=capture.finish()
        self.assertEqual(actions(steps),[[2,225],[2,229],[3,229],[3,225]])
        compile_entry({'kind':'macro','steps':steps})

if __name__=='__main__':unittest.main()
