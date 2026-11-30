#!/bin/bash
# Runs under bash when started from zsh or sh: the body uses bash arrays, local and [[ ]].
[ -n "${BASH_VERSION:-}" ] || exec /bin/bash "$0" "$@"
# test_patch_chain.sh <pristine open-gpu-kernel-modules 620.70.06 tree>: every patch in kexts/NVRM/patches applies with --fuzz=0, in order.
# The tree is copied first; the original is not touched. Patch targets use either an uncompressed source-tree header
# (a/src/nvkms-rm.c) or a relative modeset header (a/kapi/src/nvkms-kapi.c); both map to src/nvidia-modeset.
# patch is always noninteractive: it otherwise prompts for a filename when the target cannot be found.
set -u
SRC=${1:?pristine tree}; HERE=$(cd "$(dirname "$0")/.." && pwd); P="$HERE/kexts/NVRM/patches"
W=$(mktemp -d); trap 'if [ -d "$W" ]; then T="$HOME/.Trash/nm-patch-chain.$$.$(date +%s)"; mkdir -p "$HOME/.Trash"; mv "$W" "$T" 2>/dev/null || true; fi' EXIT
cp -R "$SRC" "$W/t"; fail=0
for f in "$P"/*.patch; do
  ok=0
  for root in "src/nvidia-modeset" "src/nvidia-modeset/src" ""; do
    ( cd "$W/t/$root" 2>/dev/null && patch -p1 --batch --fuzz=0 --dry-run </dev/null < "$f" >/dev/null 2>&1 && patch -p1 --batch --fuzz=0 </dev/null < "$f" >/dev/null ) && { echo "OK   $(basename "$f")"; ok=1; break; }
  done
  [ $ok = 1 ] || { echo "FAIL $(basename "$f")"; fail=1; }
done
exit $fail
