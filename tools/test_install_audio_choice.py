#!/usr/bin/env python3
"""The feature branch installs display audio through AppleHDA/NMHDA, not NMXAudio.

The 1401 Mac app calls `install.sh --payload <package>`; that entry point and
the payload layout stay unchanged. This test extracts the audio-choice block
from the production installer and runs it with a fake payload/root, so a later
merge cannot silently restore the macOS 26 NMXAudio fallback.
"""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "package/install.sh").read_text()
START = 'AUDIO_NOTE=""'
END = '# The video codecs (vendor/nvenc)'
BLOCK = SRC[SRC.index(START):SRC.index(END)]


def run(major, has_nmhda):
    with tempfile.TemporaryDirectory(prefix="nm-audio-choice-") as d:
        root = Path(d)
        ext = root / "Library/Extensions"
        ext.mkdir(parents=True)
        if has_nmhda:
            (ext / "NMHDA.kext").mkdir()
        script = f'''
set -u
HERE={root!s}
KEXTS="NVRM NVAccel NVRMFB NVRMAGDC"
MAJ={major}
ioreg() {{ printf '%s\\n' '"class-code" = <00030400>'; }}
{BLOCK}
printf 'KEXTS=%s\\n' "$KEXTS"
printf 'NMHDA=%s\\n' "$NMHDA_PRESENT"
printf 'NOTE=%s\\n' "$AUDIO_NOTE"
'''
        result = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        return dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)


checks = 0


def check(name, ok, detail=""):
    global checks
    checks += 1
    print(("ok   " if ok else "FAIL ") + name + (f" ({detail})" if not ok else ""))
    assert ok, name


sel = run(26, True)
check("macOS 26 with NMHDA selects NMHDA", "NMHDA" in sel["KEXTS"].split())
check("macOS 26 never falls back to NMXAudio", "NMXAudio" not in sel["KEXTS"].split())
check("the choosing logic runs after the 1401 --payload directory is set",
      SRC.index('HERE=$(cd "$2" && pwd)') < SRC.index(START))
check("the installer tells the user when nmhdavol=1 is missing",
      "nmhdavol=1" in SRC and "AppleHDA display-audio volume and mute controls" in SRC)

sel = run(26, False)
check("a payload without NMHDA is reported instead of silently using NMXAudio",
      "NMHDA.kext" in sel["NOTE"] and "NMXAudio" not in sel["KEXTS"].split())

sel = run(15, True)
check("macOS 15 still selects NMHDA when the payload carries it", "NMHDA" in sel["KEXTS"].split())
check("macOS 15 does not select NMXAudio", "NMXAudio" not in sel["KEXTS"].split())

sel = run(15, False)
check("macOS 15 without NMHDA is reported instead of silently losing display audio",
      "NMHDA.kext" in sel["NOTE"] and "NMXAudio" not in sel["KEXTS"].split())

check("the uninstaller still knows about NMHDA for upgrades and removal",
      " NMHDA " in (ROOT / "package/uninstall.sh").read_text().split("KEXTS=", 1)[1].split(";", 1)[0])
print(f"PASS: {checks} installer audio checks")
