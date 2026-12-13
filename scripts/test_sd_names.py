"""Compile the actual SD name parser/cache against a read-only FatFs fixture."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
root=Path(__file__).resolve().parents[1]
compiler=shutil.which('gcc') or r'C:\QMK_MSYS\mingw64\bin\gcc.exe'
env=dict(os.environ);env['PATH']=str(Path(compiler).parent)+os.pathsep+env['PATH']
with tempfile.TemporaryDirectory(prefix='omnipad-sd-names-') as name:
    output=Path(name)/'names.exe'
    subprocess.run([compiler,'-std=c11','-Wall','-Wextra','-Werror','-I',str(root/'keyboards/icst7789v/keymaps/default'),str(root/'tests/test_sd_names.c'),'-o',str(output)],check=True,env=env)
    subprocess.run([str(output)],check=True,env=env)
