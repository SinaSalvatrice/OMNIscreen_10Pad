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

def function(name, return_type="bool", text=source):
    start = text.index("static " + return_type + ("" if return_type.endswith("*") else " ") + name + "(")
    brace = text.index("{", start)
    depth = 1
    end = brace+1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    return text[start:end]

with tempfile.TemporaryDirectory(prefix="omnipad-momentary-") as temp:
    temp = Path(temp)
    # Use the exact production functions; no second implementation of routing.
    fixed = (firmware/"cc_fixed_gestures.h").read_text(encoding="utf-8")
    runtime=(firmware/"cc_runtime.h").read_text(encoding="utf-8")
    (temp/"cc_controls_momentary_test.h").write_text("\n".join([
        function("cc_slider_calibration_active",text=runtime),
        function("cc_fixed_binding", "const omp_key_t *", fixed),
        function("cc_handle_fixed_modifier"),
        function("cc_profile_button_event"),
        function("cc_encoder_button_action", "void"),
        *(function(name) for name in ("cc_matrix_key_event", "cc_light_immediate_modifier",
                                     "cc_route_matrix_key", "cc_encoder_rotate"))]), encoding="utf-8")
    executable = temp/("momentary.exe" if os.name == "nt" else "momentary")
    command = [compiler, "-std=c11", "-Wall", "-Wextra", "-Werror",
                    "-Wno-unused-function", "-Wno-unused-variable",
                    "-I", str(root/"tests/qmk_mock"), "-I", str(temp), "-I", str(firmware),
                    str(root/"tests/test_omp_momentary.c"), "-o", str(executable)]
    subprocess.run(command, check=True, env=env)
    subprocess.run([str(executable)], check=True, env=env)

    subprocess.run([*command[:1],'-include',str(root/'tests/firmware_override_fixture.h'),*command[1:]],check=True,env=env)
    subprocess.run([str(executable)],check=True,env=env)
