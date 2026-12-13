"""Portable, editable macro blocks compiled into one linear firmware stream."""
from copy import deepcopy
import struct

ENDING_ACTIONS={0x7E40,0x7E42,0x7E43,0x7E4D,0x7E4E}

def extended_code(code):
    return (0x5200<=code<0x5240 or 0x5260<=code<0x5280 or
            code in (0x7820,0x7823,0x7824,0x7827,0x7828,0x7829) or 0x7E40<=code<=0x7E50)

def extended_hold(code):return 0x5220<=code<0x5240 or code==0x7E4F

def workflow_steps(flow,action_codes=None,depth=0):
    from key_actions import BUILTINS,DEFAULT_ACTION,LIBRARY_PREFIX,compile_entry,text_key_steps
    if depth>8:raise ValueError('Ein Ablauf darf höchstens acht Ebenen verschachtelt sein.')
    if not isinstance(flow,dict) or flow.get('version')!=1 or not isinstance(flow.get('blocks'),list) or not flow['blocks']:
        raise ValueError('Bitte mindestens einen Ablaufschritt hinzufügen.')
    if len(flow['blocks'])>512:raise ValueError('Maximal 512 Ablaufschritte pro Ebene.')
    steps=[]
    for block in flow['blocks']:
        if not isinstance(block,dict):raise ValueError('Ungültiger Ablaufschritt.')
        repeat=block.get('repeat',1)
        if type(repeat) is not int or not 1<=repeat<=100:raise ValueError('Wiederholungen müssen zwischen 1 und 100 liegen.')
        kind=block.get('type')
        if kind=='pause':
            value=block.get('ms')
            if type(value) is not int or not 1<=value<=60000:raise ValueError('Eine Pause muss 1 bis 60000 ms lang sein.')
            part=[[4,value]]
        elif kind=='entry':
            entry=deepcopy(block.get('entry'))
            if not isinstance(entry,dict) or entry.get('kind') not in ('text','macro'):
                raise ValueError('Ungültiger eingebetteter Bibliotheksschritt.')
            if entry['kind']=='text' and not isinstance(entry.get('text'),str) or entry['kind']=='macro' and not isinstance(entry.get('steps'),list):
                raise ValueError('Der eingebettete Schritt ist unvollständig.')
            entry['storage']='sd'  # The outer entry determines the final capacity.
            data=compile_entry(entry,action_codes=action_codes,_depth=depth+1)
            part=[list(item) for item in struct.iter_unpack('<BH',data)]
        elif kind=='action':
            action=block.get('action')
            if not isinstance(action,str) or action==DEFAULT_ACTION or action.startswith(LIBRARY_PREFIX):
                raise ValueError('Bitte eine konkrete Aktion für den Ablaufschritt auswählen.')
            if action_codes is not None:
                if action not in action_codes:raise ValueError('Ein Ablaufschritt verweist auf eine fehlende Aktion oder einen gelöschten Layer.')
                code=action_codes[action]
            else:code=block.get('code') if action.startswith(('Layer: ','Momentary Layer: ')) else BUILTINS.get(action,block.get('code'))
            if type(code) is not int or not (code==0 or 4<=code<=0x1FFF or extended_code(code)):
                raise ValueError('Unbekannte Aktion im Ablauf.')
            operation=block.get('operation','tap')
            if operation not in ('tap','down','up'):raise ValueError('Unbekannte Schritt-Ausführung.')
            if 0x5220<=code<0x5240 and operation=='tap':
                raise ValueError('Momentary Layer benötigt einen Drücken- und später einen Loslassen-Schritt.')
            if code==0:part=[]
            elif code<=0x1FFF:part=[[{'tap':1,'down':2,'up':3}[operation],code]]
            else:
                if operation!='tap' and not extended_hold(code):
                    raise ValueError('Diese Layer-/Systemaktion kann nur ausgeführt, nicht gehalten werden.')
                part=[[{'tap':5,'down':6,'up':7}[operation],code]]
        else:raise ValueError('Unbekannter Ablaufschritt.')
        if (len(steps)+len(part)*repeat)*3>2_000_000:raise ValueError('Der Ablauf ist zu groß für den Gerätespeicher.')
        steps.extend(deepcopy(part)*repeat)
    for i,(op,code) in enumerate(steps):
        if op==5 and code in ENDING_ACTIONS and i!=len(steps)-1:
            raise ValueError('Diese Systemaktion beendet die Wiedergabe. Bitte als letzten Schritt anordnen.')
    return steps or [[4,1]]  # Explicitly disabled/deleted targets remain a valid no-op.

def resolve_entry(entry,action_codes):
    """Store current wire codes alongside stable names for standalone SD export."""
    entry=deepcopy(entry)
    if 'workflow' in entry:
        for block in entry['workflow']['blocks']:
            if block.get('type')=='action':
                if block.get('action') not in action_codes:raise ValueError('Ein Ablaufziel fehlt im Projekt.')
                block['code']=action_codes[block['action']]
            elif block.get('type')=='entry':block['entry']=resolve_entry(block['entry'],action_codes)
        entry['steps']=workflow_steps(entry['workflow'],action_codes)
    return entry

def workflow_entry(identifier,name,blocks,storage='sd',action_codes=None):
    from key_actions import compile_entry
    flow={'version':1,'blocks':deepcopy(blocks)}
    entry={'id':identifier,'name':name,'kind':'macro','storage':storage,'workflow':flow,
           'steps':workflow_steps(flow,action_codes)}
    if action_codes is not None:entry=resolve_entry(entry,action_codes)
    compile_entry(entry,action_codes=action_codes)
    return entry

def block_label(block):
    if block.get('type')=='pause':label=f"Pause · {block.get('ms',0)} ms"
    elif block.get('type')=='entry':
        entry=block['entry'];label=('Öffnen: ' if 'launcher' in entry else 'Ablauf: ' if 'workflow' in entry else 'Text: ' if entry['kind']=='text' else 'Makro: ')+entry.get('name','')
    else:label=({'tap':'','down':'Halten: ','up':'Loslassen: '}.get(block.get('operation','tap'),'')+block.get('action','Aktion'))
    if block.get('repeat',1)>1:label+=f" ×{block['repeat']}"
    return label

def move_block(blocks,source,destination):
    if not 0<=source<len(blocks) or not 0<=destination<len(blocks):raise ValueError('Ungültige Schrittposition.')
    blocks.insert(destination,blocks.pop(source));return destination


def refresh_project_workflows(project,deleted=None):
    from key_actions import project_actions,NO_ACTION
    actions=project_actions(project['layers'])
    def disable(entry):
        if 'workflow' not in entry:return
        for block in entry['workflow']['blocks']:
            if block.get('type')=='entry':disable(block['entry'])
            elif block.get('type')=='action' and block.get('action') in ('Layer: '+str(deleted),'Momentary Layer: '+str(deleted)):
                block.update(action=NO_ACTION,code=0,operation='tap')
    for i,entry in enumerate(project.get('library',[])):
        if 'workflow' in entry:
            entry=deepcopy(entry)
            if deleted is not None:disable(entry)
            project['library'][i]=resolve_entry(entry,actions)
