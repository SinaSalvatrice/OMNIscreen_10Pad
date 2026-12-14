"""Focused direct assignment, separate from macro recording."""
from key_actions import BUILTINS, RECORDED_LABELS, step_label

def keyboard_action(code):
    if not (4<=code<=0xA4 or 0xA8<=code<=0xBC or 224<=code<=231 or
            0x0100<=code<=0x1FFF and 4<=(code&255)<=0xA4):
        raise ValueError("Taste nicht als direkte Belegung unterstuetzt.")
    for name,value in BUILTINS.items():
        if value==code:return name
    label=RECORDED_LABELS.get(code) or step_label([1,code]).split(" – ",1)[-1]
    return f"Tastatur: {label} [0x{code:04X}]"

def parse_keyboard_action(action):
    if not isinstance(action,str) or not action.startswith("Tastatur: ") or not action.endswith("]"):return None
    try:
        code=int(action.rsplit("[0x",1)[1][:-1],16)
        return code if keyboard_action(code)==action else None
    except (ValueError,IndexError):return None

class ChordCapture:
    def __init__(self):self.reset()
    def reset(self):
        self.held={}
        self.codes=[]
    def feed(self,pressed,code,identity):
        if pressed:
            if identity not in self.held:
                self.held[identity]=code
                if code not in self.codes:self.codes.append(code)
            return None
        if identity not in self.held:return None
        del self.held[identity]
        if self.held:return None
        codes=self.codes
        self.reset()
        if len(codes)==1:return keyboard_action(codes[0])
        mods=[c for c in codes if 224<=c<=231]
        keys=[c for c in codes if c not in mods]
        if len(keys)!=1 or not mods:raise ValueError("Bitte eine Taste oder einen Shortcut druecken.")
        if 230 in mods and 224 in mods:mods.remove(224)
        if any(c>=228 for c in mods) and any(c<228 for c in mods):
            raise ValueError("Links/rechts gemischte Modifikatoren bitte als Makro aufnehmen.")
        mask=0
        for c in mods:mask|=1<<((c-224)%4)
        return keyboard_action((0x1000 if mods[0]>=228 else 0)|(mask<<8)|keys[0])
