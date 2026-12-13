"""Exercise and optionally render the actual compact firmware Layer Map."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--preview',type=Path,help='Optional output PPM showing all five gestures')
args=parser.parse_args()
root=Path(__file__).resolve().parents[1]
fw=root/'keyboards/icst7789v/keymaps/default'
sys.path.insert(0,str(root/'omnipad-next'))
from pad_profile import firmware_code

def function(source,name):
    start=source.rfind('static ',0,source.index(name+'('))
    brace=source.index('{',start);end=brace+1;depth=1
    while depth:
        depth+=(source[end]=='{')-(source[end]=='}');end+=1
    return source[start:end]

compiler=shutil.which('gcc') or r'C:\QMK_MSYS\mingw64\bin\gcc.exe'
env=dict(os.environ);env['PATH']=str(Path(compiler).parent)+os.pathsep+env['PATH']
with tempfile.TemporaryDirectory(prefix='omnipad-map-') as name:
    temp=Path(name)
    generated=(fw/'generated_layers.h').read_text(encoding='utf-8')
    definitions=['#define KC_PGDN 78u'] + ['#define %s(c) ((c)|%s)'%(n,v) for n,v in [('LCTL','0x100'),('LSFT','0x200'),('LALT','0x400'),('LGUI','0x800')]]
    for symbol in sorted(set(re.findall(r'\b(?:KC_\w+|MS_\w+|UG_\w+|QK_MACRO_\d+)\b',generated))):
        code=0x7700+int(symbol[9:]) if symbol.startswith('QK_MACRO_') else firmware_code(symbol)
        definitions.append('#define %s %su'%(symbol,code))
    (temp/'fixture_layers.h').write_text('\n'.join(definitions)+'\n'+generated,encoding='utf-8')
    types=(fw/'cc_editor_types.h').read_text(encoding='utf-8')
    typedefs=[]
    for kind in ('omp_key_t','omp_zone_t','omp_slider_t','omp_layer_t'):
        end=types.index('} '+kind+';')+len('} '+kind+';')
        start=types.rfind('typedef struct',0,end)
        typedefs.append(types[start:end])
    omni=(fw/'cc_omni_keymap.h').read_text(encoding='utf-8')
    runtime=(fw/'cc_runtime.h').read_text(encoding='utf-8')
    native=runtime[runtime.rfind('static void cc_map_native_key('):]
    constants=re.findall(r'^#define CC_\w+_LAYER \d+',omni,re.M)
    dest=re.search(r'static const uint8_t cc_td_dest[^;]+;',omni).group()
    (temp/'fixture_types.h').write_text('\n'.join(typedefs)+'\n'+function(types,'omp_fixed_base_code'),encoding='utf-8')
    (temp/'fixture_native.h').write_text('\n'.join(constants)+'\n'+dest+'\n'+native,encoding='utf-8')
    executable=temp/'map.exe'
    subprocess.run([compiler,'-std=c11','-Wall','-Wextra','-Werror','-Wno-unused-function',
                    '-I',str(temp),'-I',str(fw),str(root/'tests/test_layer_map.c'),'-o',str(executable)],check=True,env=env)
    command=[str(executable)]
    if args.preview:
        args.preview.parent.mkdir(parents=True,exist_ok=True)
        command.append(str(args.preview.resolve()))
    subprocess.run(command,check=True,env=env)
