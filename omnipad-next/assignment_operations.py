"""Copy semantic assignments, resolving factory defaults at the source layer."""
from copy import deepcopy
from key_actions import DEFAULT_ACTION,LEGACY_EMPTY,NO_ACTION,KEY_MODES,project_actions,momentary_allowed
from model import GESTURES,validate
from pad_profile import (factory_profile,KEY,KEY_OFFSET,LAYER_SIZE,ENCODER_OFFSET,
                         SLIDER_OFFSET,U16,BUTTON_NAMES,ROTATION_ACTIONS,SLIDER_ACTIONS,inferred_mode)

INPUTS=(*BUTTON_NAMES[:10],*ROTATION_ACTIONS,'Encoder kurz',*SLIDER_ACTIONS,'K0')

def copy_assignments(project,index,keys):
    layer=project['layers'][index];base=factory_profile(project);start=8+index*LAYER_SIZE
    reverse={code:action for action,code in project_actions(project['layers']).items() if code is not None}
    def resolve(value,default):
        if value not in (None,DEFAULT_ACTION,LEGACY_EMPTY): return value
        if default not in reverse: raise ValueError(f'Werkbelegung {default:#06x} kann nicht kopiert werden.')
        return reverse[default]
    result=[]
    for key in INPUTS:
        if key not in keys: continue
        slots=layer['actions'].get(key,{})
        if key in BUTTON_NAMES:
            factory=KEY.unpack_from(base,start+KEY_OFFSET+BUTTON_NAMES.index(key)*KEY.size)
            inherited=key not in layer.get('key_modes',{}) and all(v==LEGACY_EMPTY for v in slots.values())
            mode=KEY_MODES[factory[0]] if inherited else layer.get('key_modes',{}).get(key,inferred_mode(slots))
            active=(1,5,4)[KEY_MODES.index(mode)];actions={}
            for slot,g in enumerate(GESTURES):
                value=slots.get(g)
                default=factory[2+slot] if inherited or (value==DEFAULT_ACTION and mode=='Tap Dance') else (
                    factory[2] if slot==0 and mode!='Durchschalten' else factory[6] if slot==4 and mode=='Tap Dance' else 0)
                actions[g]=resolve(value,default) if slot<active else (value if value not in (None,LEGACY_EMPTY,DEFAULT_ACTION) else NO_ACTION)
            term=layer.get('key_terms',{}).get(key,factory[1])
        else:
            mode='Direkt';term=None
            offset=(ENCODER_OFFSET+2*ROTATION_ACTIONS.index(key)) if key in ROTATION_ACTIONS else SLIDER_OFFSET+4+2*SLIDER_ACTIONS.index(key)
            value=slots.get('1×',LEGACY_EMPTY)
            if key in SLIDER_ACTIONS and value==LEGACY_EMPTY:
                value=layer['actions'].get('Regler',{}).get('1×',LEGACY_EMPTY)
            actions={'1×':resolve(value,U16.unpack_from(base,start+offset)[0])}
        result.append({'key':key,'mode':mode,'actions':actions,'term':term})
    if not result: raise ValueError('Bitte zuerst Tasten auswählen.')
    return deepcopy(result)

def paste_assignments(project,index,keys,clipboard):
    targets=[k for k in INPUTS if k in keys]
    if not targets or not clipboard: raise ValueError('Bitte Belegungen kopieren und Zieltasten auswählen.')
    if len(clipboard)!=1 and len(clipboard)!=len(targets):
        raise ValueError('Bei mehreren kopierten Tasten bitte gleich viele Zieltasten auswählen. Eine einzelne Kopie kann auf mehrere Tasten eingefügt werden.')
    candidate=deepcopy(project);layer=candidate['layers'][index]
    for key,item in zip(targets,clipboard*len(targets) if len(clipboard)==1 else clipboard):
        if key not in BUTTON_NAMES and (item['mode']!='Direkt' or any(v!=NO_ACTION for g,v in item['actions'].items() if g!='1×')):
            raise ValueError('Mehrfach-Tipps und Halten können nur auf Drucktasten eingefügt werden.')
        for g,action in item['actions'].items():
            if action.startswith('Momentary Layer: ') and not momentary_allowed(key,item['mode'],g):
                raise ValueError('Momentary Layer benötigt eine Drucktaste mit Direkt oder Tap Dance/Halten.')
        layer['actions'][key]=deepcopy(item['actions']) if key in BUTTON_NAMES else {'1×':item['actions']['1×']}
        if key in BUTTON_NAMES:
            layer.setdefault('key_modes',{})[key]=item['mode']
            layer.setdefault('key_terms',{})[key]=item['term'] or 180
    validate(candidate)  # Reject stale library/layer references before changing anything.
    project['layers'][index]=layer
    return len(targets)


def clear_assignments(project,index,keys):
    keys=set(keys)
    if type(index) is not int or not 0<=index<len(project['layers']):
        raise ValueError('Bitte einen gültigen Layer auswählen.')
    if not keys or not keys.issubset(INPUTS):
        raise ValueError('Bitte gültige Tasten oder Eingaben auswählen.')
    layer=project['layers'][index];actions=layer['actions']
    if keys.intersection(SLIDER_ACTIONS):
        # The old Regler alias applies to both directions only while neither
        # direction is explicit. Preserve the opposite direction when clearing
        # just one of them instead of reverting it to its factory action.
        legacy=actions.get('Regler',{}).get('1×',LEGACY_EMPTY)
        if legacy!=LEGACY_EMPTY and all(actions.get(k,{}).get('1×',LEGACY_EMPTY)==LEGACY_EMPTY for k in SLIDER_ACTIONS):
            for key in SLIDER_ACTIONS:actions[key]={'1×':legacy}
    for key in keys:
        actions[key]={g:NO_ACTION for g in GESTURES} if key in BUTTON_NAMES else {'1×':NO_ACTION}
        if key in BUTTON_NAMES:
            layer.setdefault('key_modes',{})[key]='Direkt'
            layer.get('key_terms',{}).pop(key,None)
    return len(keys)


def assignment_changes(before,after):
    """Only changed assignment records; unrelated edits are never undone."""
    changes=[]
    for field in ('actions','key_modes','key_terms'):
        a,b=before.get(field,{}),after.get(field,{})
        if (field in before)!=(field in after):
            changes.append((field,None,(field in before,None),(field in after,None)))
        for key in set(a)|set(b):
            old=(key in a,deepcopy(a.get(key)));new=(key in b,deepcopy(b.get(key)))
            if old!=new:changes.append((field,key,old,new))
    return changes


def undo_assignment_changes(layer,changes):
    # Check every record before writing any; avoid a partial restore if one
    # cleared key has been edited again in the meantime.
    for field,key,old,new in changes:
        if key is None:continue
        values=layer.get(field,{})
        if (key in values,values.get(key))!=new:
            raise ValueError('Eine geleerte Belegung wurde inzwischen erneut bearbeitet. Rückgängig würde diese Änderung überschreiben.')
    for field,key,old,new in changes:
        if key is None:continue
        if old[0]:layer.setdefault(field,{})[key]=deepcopy(old[1])
        else:layer.get(field,{}).pop(key,None)
    for field,key,old,new in changes:
        if key is not None:continue
        if old[0]:layer.setdefault(field,{})
        elif not layer.get(field):layer.pop(field,None)
