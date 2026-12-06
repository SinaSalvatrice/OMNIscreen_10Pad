"""Compile and execute the real OmniPad action/routing code on the host."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--cc", help="Host C compiler (gcc or clang)")
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
compiler = args.cc or shutil.which("gcc") or shutil.which("clang")
if not compiler and Path(r"C:\QMK_MSYS\mingw64\bin\gcc.exe").exists():
    compiler = r"C:\QMK_MSYS\mingw64\bin\gcc.exe"
if not compiler:
    raise SystemExit("Host C compiler missing; pass --cc PATH.")
env = dict(os.environ)
env["PATH"] = str(Path(compiler).resolve().parent) + os.pathsep + env["PATH"]
firmware = root / "keyboards/icst7789v/keymaps/default"
source = (firmware/"cc_controls.h").read_text(encoding="utf-8")

def function(name):
    start = source.index("static bool " + name + "(")
    brace = source.index("{", start)
    depth = 1
    end = brace+1
    while depth:
        depth += (source[end] == "{") - (source[end] == "}")
        end += 1
    return source[start:end]

with tempfile.TemporaryDirectory(prefix="omnipad-momentary-") as temp:
    temp = Path(temp)
    # Use the exact production functions; no second implementation of routing.
    (temp/"cc_controls_momentary_test.h").write_text("\n".join(function(name) for name in
        ("cc_matrix_key_event", "cc_light_immediate_modifier", "cc_route_matrix_key")), encoding="utf-8")
    executable = temp/("momentary.exe" if os.name == "nt" else "momentary")
    subprocess.run([compiler, "-std=c11", "-Wall", "-Wextra", "-Werror",
                    "-Wno-unused-function", "-Wno-unused-variable",
                    "-I", str(root/"tests/qmk_mock"), "-I", str(temp), "-I", str(firmware),
                    str(root/"tests/test_omp_momentary.c"), "-o", str(executable)],
                   check=True, env=env)
    subprocess.run([str(executable)], check=True, env=env)
