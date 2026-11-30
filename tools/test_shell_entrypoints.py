#!/usr/bin/env python3
"""Every shell script this tree runs keeps working when the caller's shell is zsh.

macOS defaults to zsh, so `zsh build/fb_build.sh ...` or `zsh tools/test_patch_chain.sh` is what people
type. The scripts are bash programs (arrays, `local`, `[[ ]]`), and a `#!/bin/bash` line is ignored when a
script is named as an argument to another shell. Each one therefore re-executes itself under bash. This
check fails when a script loses that guard, or when a guard is added above a non-bash shebang.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
DIRS = ("build", "kexts", "package", "tools", "gl")
GUARD = re.compile(r'^\[ -n "\$\{BASH_VERSION:-\}" \] \|\| exec /bin/bash "\$0" "\$@"$', re.M)

fails = 0


def arm(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f" ({detail})"))
    fails += not ok


scripts = sorted(p for d in DIRS for p in (ROOT / d).rglob("*.sh"))
arm("the check found the tree's shell scripts", len(scripts) > 80, str(len(scripts)))

bash_scripts = [p for p in scripts if p.read_text(errors="replace").startswith("#!/bin/bash\n")]
other_shebangs = [p for p in scripts if not p.read_text(errors="replace").startswith("#!/bin/bash\n")]

unguarded = [p for p in bash_scripts if not GUARD.search(p.read_text(errors="replace")[:400])]
arm("every bash script re-executes itself under bash when started from zsh or sh",
    not unguarded, ", ".join(str(p.relative_to(ROOT)) for p in unguarded[:6]))

misplaced = [p for p in other_shebangs if GUARD.search(p.read_text(errors="replace")[:400])]
arm("a script that is not bash does not carry the bash re-execution guard",
    not misplaced, ", ".join(str(p.relative_to(ROOT)) for p in misplaced[:6]))

# A fragment meant to be sourced (package/dmc_pins.sh) has no shebang and is not an entry point.
sourced = set()
for p in scripts:
    for m in re.finditer(r'^\s*(?:\.|source)\s+"?\$\{?HERE\}?/([A-Za-z0-9_.-]+\.sh)"?', p.read_text(errors="replace"), re.M):
        sourced.add(p.parent / m.group(1))
broken = [p for p in scripts if p not in sourced and not p.read_text(errors="replace").startswith("#!")]
arm("every shell script that is an entry point starts with a shebang", not broken,
    ", ".join(str(p.relative_to(ROOT)) for p in broken[:6]))

print("PASS" if not fails else "FAILED")
sys.exit(1 if fails else 0)
