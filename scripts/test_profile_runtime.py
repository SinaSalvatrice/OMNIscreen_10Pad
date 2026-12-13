"""Exercise the actual profile boot code with and without a compiled override."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'omnipad-next'))
from model import new_project
from layer_operations import add_layer,delete_layer
from firmware_override import prepare_override,DISABLED
from pad_profile import profile_with_assignments
compiler=shutil.which('gcc') or r'C:\QMK_MSYS\mingw64\bin\gcc.exe'
env=dict(os.environ);env['PATH']=str(Path(compiler).parent)+os.pathsep+env['PATH']
firmware=root/'keyboards/icst7789v/keymaps/default'
with tempfile.TemporaryDirectory(prefix='omnipad-profile-') as name:
    temp=Path(name)
    for header in ('cc_editor_types.h','cc_firmware_override.h','cc_editor_macro_codes.h'):
        shutil.copyfile(firmware/header,temp/header)
    project=new_project();add_layer(project,'Eleven');add_layer(project,'Twelve')
    profile=profile_with_assignments(project,encoder_push=True,momentary_layers=True)+bytes(4)
    (temp/'fixture.bin').write_bytes(profile)
    while len(project['layers'])>7:delete_layer(project,len(project['layers'])-1)
    compiled=prepare_override(project)
    for content in (DISABLED,compiled['header']):
        (temp/'cc_firmware_profile_override.h').write_text(content,encoding='utf-8')
        executable=temp/'profile.exe'
        subprocess.run([compiler,'-std=c11','-Wall','-Wextra','-Werror','-Wno-unused-variable',
                        '-Wno-unused-function','-I',str(temp),'-I',str(root/'tests/qmk_mock'),
                        str(root/'tests/test_omp_profile.c'),'-o',str(executable)],check=True,env=env)
        subprocess.run([str(executable),str(temp/'fixture.bin')],check=True,env=env)
