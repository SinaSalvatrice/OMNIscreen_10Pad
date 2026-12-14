import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from direct_capture import ChordCapture,keyboard_action,parse_keyboard_action
from key_actions import project_actions
from model import new_project,validate,GESTURES
from pad_profile import profile_with_assignments,KEY,KEY_OFFSET,LAYER_SIZE

class DirectCaptureTests(unittest.TestCase):
    def chord(self,*codes):
        c=ChordCapture()
        for code in codes:self.assertIsNone(c.feed(True,code,code))
        self.assertIsNone(c.feed(True,codes[-1],codes[-1]))
        for code in reversed(codes[1:]):self.assertIsNone(c.feed(False,code,code))
        return c.feed(False,codes[0],codes[0])
    def test_letters_modifiers_shortcuts(self):
        for codes,name in [((20,),'Q'),((230,),'AltGr'),((224,6),'Kopieren'),((224,25),'Einfügen'),((227,224,79),'Desktop wechseln: rechts')]:
            self.assertEqual(self.chord(*codes),name)
    def test_custom_keys_encode_without_macro(self):
        for codes,expected in [((230,20),0x1414),((224,225,20),0x0314),((228,),228),((76,),76)]:
            p=new_project()
            action=self.chord(*codes)
            layer=p['layers'][1]
            layer.setdefault('key_modes',{})['K1']='Direkt'
            layer['actions']['K1'][GESTURES[0]]=action
            validate(p)
            self.assertEqual(project_actions(p['layers'])[action],expected)
            data=profile_with_assignments(p,encoder_push=True,momentary_layers=True)
            self.assertEqual(KEY.unpack_from(data,8+LAYER_SIZE+KEY_OFFSET)[2],expected)
    def test_cancel_invalid(self):
        c=ChordCapture();c.feed(True,224,224);c.reset()
        self.assertIsNone(c.feed(False,224,224))
        self.assertIsNone(parse_keyboard_action('Tastatur: bogus [0x5201]'))
        self.assertIsNone(parse_keyboard_action('Tastatur: bogus [0x0314]'))
