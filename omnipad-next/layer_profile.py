"""Map stable project layer identities into the existing 12-slot OMP2 format."""
import struct
from key_actions import NO_ACTION
from model import LAYER_IDS
from pad_profile import (KEY,KEY_OFFSET,LAYER_SIZE,ENCODER_OFFSET,SLIDER_OFFSET,
                         MAX_LAYERS,packed_text)

LAYER_BASES=(0x5200,0x5220,0x5240,0x5260,0x5280,0x52A0)

def remap_code(code,mapping):
    for base in LAYER_BASES:
        if base<=code<base+32:
            target=mapping.get(code-base)
            return base+target if target is not None else 0
    return code

def record_offsets(start):
    for key in range(12):
        yield from range(start+KEY_OFFSET+key*KEY.size+3,start+KEY_OFFSET+key*KEY.size+13,2)
    yield from (start+ENCODER_OFFSET,start+ENCODER_OFFSET+2,start+SLIDER_OFFSET+4,start+SLIDER_OFFSET+6)

def metadata(profile,project):
    profile[7]=2  # Explicit modern layer structure; no legacy count migrations.
    profile[4]=len(project['layers'])
    profile[5]=project.get('default_layer',1 if len(project['layers'])>1 else 0)
    for i,layer in enumerate(project['layers']):
        start=8+i*LAYER_SIZE
        profile[start:start+16]=packed_text(layer['name'],16)
        color=layer.get('accent')
        if color:
            r,g,b=(int(color[j:j+2],16) for j in (1,3,5))
            struct.pack_into('<H',profile,start+16,((r>>3)<<11)|((g>>2)<<5)|(b>>3))
    return profile

def project_factory(project,original):
    result=bytearray(original)
    indices={layer['id']:i for i,layer in enumerate(project['layers'])}
    mapping={i:indices[identity] for i,identity in enumerate(LAYER_IDS) if identity in indices}
    for i,layer in enumerate(project['layers']):
        origin=layer.get('template_id',layer['id'])
        source=LAYER_IDS.index(origin) if origin in LAYER_IDS else 1
        start=8+i*LAYER_SIZE
        old=8+source*LAYER_SIZE
        result[start:start+LAYER_SIZE]=original[old:old+LAYER_SIZE]
        for offset in record_offsets(start):
            code=struct.unpack_from('<H',result,offset)[0]
            struct.pack_into('<H',result,offset,remap_code(code,mapping) if origin in LAYER_IDS else 0)
        if origin not in LAYER_IDS:
            for key in range(12):
                result[start+KEY_OFFSET+key*KEY.size:start+KEY_OFFSET+(key+1)*KEY.size]=KEY.pack(0,180,0,0,0,0,0,b'-')
            result[start+SLIDER_OFFSET]=0
    return metadata(result,project)

def merge_layers(project,existing,base):
    result=bytearray(existing)
    old_names=[bytes(existing[8+i*LAYER_SIZE:8+i*LAYER_SIZE+16]).split(b'\0')[0]
               for i in range(existing[4])]
    manifest=project.get('device_layers',[])
    sources={};used=set()
    # A previous successful upload records the exact identity/name mapping.
    if len(manifest)==existing[4] and all(packed_text(item['name'],16).split(b'\0')[0]==old_names[i]
                                        for i,item in enumerate(manifest)):
        by_id={item['id']:i for i,item in enumerate(manifest)}
        sources={i:by_id[layer['id']] for i,layer in enumerate(project['layers']) if layer['id'] in by_id}
        used=set(sources.values())
    else:
        for i,layer in enumerate(project['layers']):
            # New blank layers never inherit a deleted layer solely by name.
            if layer['id'] not in LAYER_IDS: continue
            names=[layer['id'],layer['name'],*layer.get('wire_names',[])]
            candidates={packed_text(name,16).split(b'\0')[0] for name in names}
            match=next((j for j,name in enumerate(old_names) if j not in used and name in candidates),None)
            if match is not None:sources[i]=match;used.add(match)
    mapping={old:new for new,old in sources.items()}
    for i,layer in enumerate(project['layers']):
        start=8+i*LAYER_SIZE
        source=sources.get(i)
        if source is None and layer.get('copy_from'):
            source=next((sources[j] for j,other in enumerate(project['layers'])
                         if other['id']==layer['copy_from'] and j in sources),None)
        if source is None:
            result[start:start+LAYER_SIZE]=base[start:start+LAYER_SIZE]
            continue
        old=8+source*LAYER_SIZE
        result[start:start+LAYER_SIZE]=existing[old:old+LAYER_SIZE]
        for offset in record_offsets(start):
            code=struct.unpack_from('<H',result,offset)[0]
            struct.pack_into('<H',result,offset,remap_code(code,mapping))
        for key in range(12):
            offset=start+KEY_OFFSET+key*KEY.size
            if result[offset]==3:
                row=KEY.unpack_from(result,offset)
                result[offset:offset+KEY.size]=KEY.pack(1,row[1],*row[2:6],row[6] or row[2],row[7])
    # Retain screen fields only for layers that still exist; 255 means global.
    screen=8+MAX_LAYERS*LAYER_SIZE
    fields=[]
    for i in range(result[screen+1]):
        offset=screen+4+i*38
        field=bytearray(existing[offset:offset+38])
        target=field[11]
        if target!=255:
            if target not in mapping:continue
            field[11]=mapping[target]
        fields.append(field)
    result[screen+1]=len(fields)
    for i,field in enumerate(fields):result[screen+4+i*38:screen+4+(i+1)*38]=field
    return metadata(result,project)
