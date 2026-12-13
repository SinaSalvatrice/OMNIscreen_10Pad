"""Local layer edits with stable destinations, independent of display names."""
from copy import deepcopy
import unicodedata
from uuid import uuid4

from key_actions import NO_ACTION
from model import LAYER_IDS, ZONES, SUBZONES, GESTURES, new_light, validate

MAX_LAYERS=12

def wire_name(name):
    return unicodedata.normalize('NFKD',name.replace('ß','ss')).encode('ascii','ignore').decode().strip().upper()

def check_name(project,name,index=None):
    if not isinstance(name,str) or not name.strip() or not wire_name(name.strip()):
        raise ValueError('Bitte einen Layernamen eingeben.')
    name=name.strip()
    if len(wire_name(name))>15:
        raise ValueError('Der Layername darf auf dem Display höchstens 15 Zeichen haben.')
    if any(wire_name(layer['name'])==wire_name(name) for i,layer in enumerate(project['layers']) if i!=index):
        raise ValueError('Dieser Layername ist bereits vergeben.')
    return name

def rename_layer(project,index,name):
    name=check_name(project,name,index)
    layer=project['layers'][index]
    layer.setdefault('wire_names',[]).append(layer['name'])
    layer['name']=name
    project['layer_schema']=2
    return index

def add_layer(project,name,source=None):
    if len(project['layers'])>=MAX_LAYERS:
        raise ValueError('Das Geräteprofil unterstützt maximal 12 Layer.')
    name=check_name(project,name)
    if source is None:
        groups={zone:new_light(zone) for zone in ZONES}
        for zone in SUBZONES: groups[zone]['override']=False
        layer={'groups':groups,'led_overrides':{},'actions':{},'key_modes':{},'template_id':None}
        from key_actions import BUTTON_ACTION_KEYS
        for key in BUTTON_ACTION_KEYS:
            layer['actions'][key]={g:NO_ACTION for g in GESTURES}
            layer['key_modes'][key]='Direkt'
        for key in ('Encoder links','Encoder rechts','Regler runter','Regler hoch'):
            layer['actions'][key]={'1×':NO_ACTION}
    else:
        original=project['layers'][source]
        layer=deepcopy(original)
        layer['template_id']=original.get('template_id',original['id'] if original['id'] in LAYER_IDS else None)
        layer['copy_from']=original['id']
        layer.pop('wire_names',None)
    layer.update(id='CUSTOM_'+uuid4().hex,name=name)
    layer.setdefault('accent','#55A69D')
    project['layers'].append(layer)
    project['layer_schema']=2
    return len(project['layers'])-1

def delete_layer(project,index):
    if len(project['layers'])<2:
        raise ValueError('Der letzte Layer kann nicht gelöscht werden.')
    old=list(project['layers'])
    deleted=old[index]['id']
    active=old[project['active_layer']]['id']
    default=old[project.get('default_layer',1 if len(old)>1 else 0)]['id']
    project['layers'].pop(index)
    ids=[layer['id'] for layer in project['layers']]
    fallback=min(index,len(ids)-1)
    project['active_layer']=ids.index(active) if active in ids else fallback
    project['default_layer']=ids.index(default) if default in ids else fallback
    for layer in project['layers']:
        for slots in layer['actions'].values():
            for gesture,action in slots.items():
                if action in ('Layer: '+deleted,'Momentary Layer: '+deleted): slots[gesture]=NO_ACTION
    from workflow import refresh_project_workflows
    refresh_project_workflows(project,deleted)
    project['layer_schema']=2
    return project['active_layer']

def move_layer(project,index,destination):
    if not 0<=destination<len(project['layers']):
        raise ValueError('Ungültige Layerposition.')
    active=project['layers'][project['active_layer']]['id']
    default=project['layers'][project.get('default_layer',1 if len(project['layers'])>1 else 0)]['id']
    layer=project['layers'].pop(index)
    project['layers'].insert(destination,layer)
    ids=[layer['id'] for layer in project['layers']]
    project['active_layer']=ids.index(active)
    project['default_layer']=ids.index(default)
    from workflow import refresh_project_workflows
    refresh_project_workflows(project)
    project['layer_schema']=2
    return destination


def clear_layers(project,indices):
    from key_actions import BUTTON_ACTION_KEYS
    indices=sorted(set(indices))
    if not indices or any(type(i) is not int or not 0<=i<len(project['layers']) for i in indices):
        raise ValueError('Bitte gültige Layer auswählen.')
    for index in indices:
        layer=project['layers'][index]
        layer['actions']={key:{g:NO_ACTION for g in GESTURES} for key in BUTTON_ACTION_KEYS}
        layer['actions'].update({key:{'1×':NO_ACTION} for key in ('Encoder links','Encoder rechts','Regler runter','Regler hoch','Regler')})
        layer['key_modes']={key:'Direkt' for key in BUTTON_ACTION_KEYS}
        layer.pop('key_terms',None)
    return indices[0]
