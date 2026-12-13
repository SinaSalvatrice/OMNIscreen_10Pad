import copy
from pathlib import Path
import struct,sys,tempfile,tkinter as tk,unittest
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from model import new_project,validate,save_project,load_project
from slider_settings import calibration
from pad_profile import factory_profile,profile_with_assignments,LAYER_SIZE,SLIDER_OFFSET
from protocol import LiveInputs,Usb,UnsupportedFirmware

def encoded(p,existing=None):return profile_with_assignments(p,existing,encoder_push=True,momentary_layers=True)
def live(raw,active=True,valid=True):return LiveInputs(0,0,1,0,True,raw,50,valid,1,active)

class CalibrationTests(unittest.TestCase):
    def test_both_physical_directions(self):
        self.assertEqual(calibration(900,100),{'minimum':100,'maximum':900,'reverse':False})
        self.assertEqual(calibration(100,900),{'minimum':100,'maximum':900,'reverse':True})
    def test_close_or_invalid_points_rejected(self):
        for bottom,top in ((100,120),(-1,900),(0,1024),(True,900)):
            with self.assertRaises(ValueError):calibration(bottom,top)
    def test_calibration_applies_to_every_layer_without_changing_assignments(self):
        p=new_project();before=copy.deepcopy(p['layers']);p['slider_calibration']=calibration(900,100)
        data=encoded(p)
        for i in range(len(p['layers'])):
            start=8+i*LAYER_SIZE+SLIDER_OFFSET
            self.assertEqual(data[start+1],0);self.assertEqual(struct.unpack_from('<HH',data,start+8),(100,900))
        self.assertEqual(p['layers'],before)
    def test_existing_device_calibration_is_preserved_without_explicit_setting(self):
        p=new_project();data=bytearray(encoded(p));offset=8+SLIDER_OFFSET+8
        struct.pack_into('<HH',data,offset,111,911)
        self.assertEqual(struct.unpack_from('<HH',encoded(p,data),offset),(111,911))
    def test_explicit_calibration_overrides_existing_and_survives_save(self):
        p=new_project();p['slider_calibration']=calibration(200,850)
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/'project.json';save_project(p,path);restored=load_project(path)
        self.assertEqual(restored['slider_calibration'],p['slider_calibration'])
        self.assertEqual(struct.unpack_from('<HH',encoded(restored,encoded(new_project())),8+SLIDER_OFFSET+8),(200,850))
    def test_invalid_loaded_calibration_rejected(self):
        p=new_project();p['slider_calibration']={'minimum':500,'maximum':500,'reverse':False}
        with self.assertRaises(ValueError):validate(p)

class CalibrationProtocolTests(unittest.TestCase):
    def test_extended_telemetry_and_capture_lease_request(self):
        pad=object.__new__(Usb);reply=bytearray(32);reply[3:7]=b'NL01'
        struct.pack_into('<HHBBB',reply,7,0,0,1,0,1);reply[14:18]=b'SL02'
        struct.pack_into('<H',reply,18,870);reply[20:24]=bytes((9,1,1,1))
        pad.exchange=Mock(return_value=reply);value=pad.read_live_inputs(calibrating=True)
        self.assertEqual(value.slider_raw,870);self.assertEqual(value.slider_percent,9)
        self.assertTrue(value.slider_calibrating);self.assertTrue(value.slider_valid)
        self.assertEqual(bytes(pad.exchange.call_args.args[0])[3:8],b'SL02\x01')
    def test_legacy_telemetry_keeps_compatible_defaults(self):
        pad=object.__new__(Usb);reply=bytearray(32);reply[3:7]=b'NL01';reply[13]=1
        pad.exchange=Mock(return_value=reply);value=pad.read_live_inputs()
        self.assertIsNone(value.slider_raw);self.assertFalse(value.slider_valid)
    def device(self):
        pad=object.__new__(Usb);reply=bytearray(32);reply[3:7]=b'OMP2';reply[17]=15;reply[20]=2;reply[21]=3
        struct.pack_into('<HI',reply,9,6128,0);pad.exchange=Mock(return_value=reply);return pad
    def test_old_firmware_rejects_calibration_before_any_write(self):
        p=new_project();p['slider_calibration']=calibration(900,100);pad=self.device()
        with self.assertRaisesRegex(UnsupportedFirmware,'Reglerkalibrierung'):pad.upload_assignments(p)
        self.assertEqual(pad.exchange.call_count,1)
    def test_old_firmware_rejects_new_screenshot_assignment_before_write(self):
        p=new_project();p['layers'][1]['actions']['K1']['1×']='Screenshot';pad=self.device()
        with self.assertRaisesRegex(UnsupportedFirmware,'Screenshot'):pad.upload_assignments(p)
        self.assertEqual(pad.exchange.call_count,1)

class CalibrationGuiTests(unittest.TestCase):
    def setUp(self):
        from app import App
        self.root=tk.Tk()
        with tempfile.TemporaryDirectory() as work:
            with patch('app.PROJECT_FILE',Path(work)/'empty.json'):self.app=App(self.root)
        self.root.after_cancel(self.app.animation_tick);self.root.geometry('1000x680+4000+4000')
        self.app.calibrate_slider();self.dialog=self.app.slider_dialog
        self.dialog.geometry('570x360+4000+4000');self.root.update()
    def tearDown(self):
        if self.dialog.winfo_exists():self.dialog.destroy()
        self.app.dirty=False;self.app.close()
    def test_apply_control_is_visible_at_minimum_size(self):
        e=self.dialog;e.geometry('530x340+4000+4000');self.root.update()
        self.assertTrue(e.apply_button.winfo_viewable())
        self.assertLessEqual(e.apply_button.winfo_rooty()+e.apply_button.winfo_height(),e.winfo_rooty()+e.winfo_height())

    def test_capture_requires_firmware_acknowledgment_and_both_endpoints(self):
        e=self.dialog;self.assertTrue(self.app.usb.calibrating)
        e.observe(live(900,active=False));e.capture('bottom');self.assertEqual(e.points,{})
        e.observe(live(900));e.capture('bottom')
        for _ in range(7):e.observe(live(100))
        e.capture('top');e.apply()
        self.assertEqual(self.app.project['slider_calibration'],calibration(900,100))
        self.assertFalse(self.app.usb.calibrating);self.assertIsNone(self.app.slider_dialog)
    def test_cancel_does_not_change_project(self):
        before=copy.deepcopy(self.app.project);self.dialog.observe(live(900));self.dialog.capture('bottom');self.dialog.destroy()
        self.assertEqual(self.app.project,before);self.assertFalse(self.app.usb.calibrating)
    def test_noisy_endpoint_is_not_accepted(self):
        e=self.dialog;e.observe(live(900));e.observe(live(800))
        with patch('slider_calibration.messagebox.showinfo') as info:e.capture('bottom')
        info.assert_called_once();self.assertEqual(e.points,{})
    def test_disconnect_disables_capture_and_apply(self):
        e=self.dialog;e.observe(live(900));e.capture('bottom');e.observe(None)
        self.assertFalse(e.ready);self.assertEqual(str(e.apply_button['state']),'disabled')
    def test_full_range_binding_changes_only_current_slider_actions(self):
        self.dialog.destroy();a=self.app;a.show('Belegung');a.select_key('Regler runter')
        before=copy.deepcopy(a.project['layers'][a.layer]);a.slider_volume_binding()
        target=a.project['layers'][a.layer]
        self.assertEqual(target['actions']['Regler runter'],{'1×':'Leiser'})
        self.assertEqual(target['actions']['Regler hoch'],{'1×':'Lauter'})
        self.assertEqual(target['actions']['K1'],before['actions']['K1']);self.assertEqual(target['groups'],before['groups'])

if __name__=='__main__':unittest.main()
