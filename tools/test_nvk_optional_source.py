#!/usr/bin/env python3
"""An optional NVK source patch resolves locally, falls back to a pinned download, and refuses a hash mismatch."""
import hashlib
import pathlib
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
REVISION = "c3f28b8ef1f92f1d7e4ffca1fb318682af6446cd"
fixture = r'''#!/bin/bash
set -e
NVK=$1; S=$2; CHAIN=nvk-optional
'''
body = (ROOT / "build/build_nvk.sh").read_text()
start = body.index("for p in $CHAIN; do")
end = body.index("done\n", start) + len("done\n")
loop = body[start:end]


def run(source_dir, target_dir, env):
    return subprocess.run(["/bin/bash", "-c", fixture + loop, "_", str(source_dir), str(target_dir)],
                          capture_output=True, text=True, env=env)


with tempfile.TemporaryDirectory(prefix="nm-nvk-optional-") as temp:
    temp = pathlib.Path(temp)
    source = temp / "source"
    target = temp / "target"
    bins = temp / "bins"
    source.mkdir(); target.mkdir(); bins.mkdir()
    local_patch = source / "nvk-optional.patch"
    local_patch.write_text("--- a/file\n+++ b/file\n@@ -1 +1 @@\n-old\n+new\n")
    remote_patch = source / "remote.patch"
    remote_patch.write_text("--- a/file\n+++ b/file\n@@ -1 +1 @@\n-old\n+remote\n")
    digest = hashlib.sha256(remote_patch.read_bytes()).hexdigest()
    (source / "nvk-optional.sha256").write_text(digest + "\n")
    (source / "SOURCE").write_text("https://invalid.invalid/Xelon233/NullMoth-PerfPack\n" + REVISION + "\nMIT\n")
    (target / "file").write_text("old\n")
    fake_curl = bins / "curl"
    fake_curl.write_text("#!/bin/sh\nwhile [ \"$#\" -gt 0 ]; do\n  if [ \"$1\" = -o ]; then cp \"$FAKE_PATCH\" \"$2\"; exit 0; fi\n  shift\ndone\nexit 1\n")
    fake_patch = bins / "patch"
    fake_patch.write_text("#!/bin/sh\ncat > /dev/null\n")
    for f in (fake_curl,):
        f.chmod(0o755)
    env = dict(__import__("os").environ, PATH=str(bins) + ":/opt/local/bin:/usr/bin:/bin",
               FAKE_PATCH=str(remote_patch), FAKE_DIGEST=digest, NM_SOURCE_BASE=str(source))
    local = run(source, target, env)
    assert local.returncode == 0, local.stdout + local.stderr
    (target / "file").write_text("old\n")
    local_patch.rename(source / "nvk-optional.patch.local")
    fallback = run(source, target, env)
    assert fallback.returncode == 0, fallback.stdout + fallback.stderr
    remote_patch.write_text(remote_patch.read_text() + "tampered\n")
    mismatch = run(source, target, env)
    assert mismatch.returncode != 0 and "does not match its recorded pinned hash" in mismatch.stdout + mismatch.stderr
    print("PASS: optional NVK source patch is local-first, pinned and fails closed")
