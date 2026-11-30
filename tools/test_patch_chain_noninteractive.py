#!/usr/bin/env python3
"""The patch-chain check maps the legacy header path without waiting for a patch prompt."""
import pathlib
import subprocess
import os
import tempfile
import textwrap

root = pathlib.Path(__file__).resolve().parents[1]
tmp = tempfile.mkdtemp(prefix="nm-patch-chain-test.")
try:
    tree = pathlib.Path(tmp) / "tree"
    (tree / "src" / "nvidia-modeset").mkdir(parents=True)
    patch = textwrap.dedent("""\
        --- a/src/nvkms-sample.c
        +++ b/src/nvkms-sample.c
        @@ -1 +1 @@
        -old
        +new
        """).rstrip("\n")
    (tree / "src" / "nvidia-modeset" / "src").mkdir()
    (tree / "src" / "nvidia-modeset" / "src" / "nvkms-sample.c").write_bytes(b"old\n")
    test_patch = pathlib.Path(tmp) / "patch-chain.sh"
    source = (root / "tools" / "test_patch_chain.sh").read_text()
    test_patch.write_text(source.replace('P="$HERE/kexts/NVRM/patches"', f'P="{pathlib.Path(tmp) / "patches"}"'))
    patches = pathlib.Path(tmp) / "patches"
    patches.mkdir()
    (patches / "no-final-newline.patch").write_bytes(patch.encode())
    result = subprocess.run(
        ["/bin/bash", str(test_patch), str(tree)],
        input="",
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert result.returncode == 0, "patch replay hung or failed: " + result.stdout + result.stderr
    assert "OK   no-final-newline.patch" in result.stdout, result.stdout
finally:
    trash = pathlib.Path.home() / ".Trash"
    trash.mkdir(exist_ok=True)
    try:
        os.replace(tmp, trash / f"nm-patch-chain-test.{os.getpid()}.{os.urandom(3).hex()}")
    except OSError:
        pass
print("PASS: patch-chain replay is noninteractive")
