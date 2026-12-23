#!/usr/bin/env bash
# Install and attest the pinned Chromium sysroot for a configured Linux target.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
# The pinned installer downloads the checksum-addressed archive. Run this
# explicit dependency fetch on the host; build and hook execution stay in the
# isolated Linux container, while the resulting checkout sysroot is mounted
# into it. This avoids relying on a hidden Docker network exception.
source "$REPO_ROOT/scripts/lib.sh"

target="${1:-${APOSTATE_TARGET:-$(target_default)}}"
case "$target" in
  linux-x64) arch=amd64; sysroot_dir=debian_bullseye_amd64-sysroot ;;
  linux-arm64) arch=arm64; sysroot_dir=debian_bullseye_arm64-sysroot ;;
  *) die "unsupported Linux sysroot target: $target" ;;
esac

sysroot_json="$SRC/build/linux/sysroot_scripts/sysroots.json"
sysroot="$SRC/build/linux/$sysroot_dir"
expected="$(python3 - "$sysroot_json" "$arch" <<'PY'
import json, sys
with open(sys.argv[1], encoding='utf-8') as stream:
    data = json.load(stream)
print(data['bullseye_' + sys.argv[2]]['Sha256Sum'])
PY
)"
say "installing pinned Chromium $arch sysroot"
python3 "$SRC/build/linux/sysroot_scripts/install-sysroot.py" --arch="$arch"
test -d "$sysroot" || die "Chromium did not install sysroot at $sysroot"

actual_tree="$(python3 - "$sysroot" <<'PY'
import hashlib, pathlib, sys
root = pathlib.Path(sys.argv[1])
h = hashlib.sha256()
for path in sorted(p for p in root.rglob('*') if p.is_file() and p.name != '.stamp'):
    h.update(str(path.relative_to(root)).encode() + b'\0')
    h.update(hashlib.sha256(path.read_bytes()).digest())
print(h.hexdigest())
PY
)"
receipt_dir="$WORKSPACE/sysroot-receipts"
mkdir -p "$receipt_dir"
receipt_path="$receipt_dir/$target.json"
if [ -e "$receipt_path" ]; then
  python3 - "$receipt_path" "$expected" "$actual_tree" <<'PY'
import json, pathlib, sys
path, expected, actual = sys.argv[1:]
data = json.loads(pathlib.Path(path).read_text(encoding='utf-8'))
if data.get('expected_tarball_sha256') != expected:
    raise SystemExit(f'cached sysroot receipt checksum mismatch: {path}')
if data.get('extracted_tree_sha256') != actual:
    raise SystemExit(f'cached sysroot tree drift detected: {path}')
PY
fi
# gclient sync and install-sysroot.py each replace the other's copy, so every
# run extracts the same files with new timestamps, and the next build compiles
# everything again. A tree whose digest the receipt already holds gets the
# timestamp of its first install back; a new tree keeps the current time.
installed_at="$(python3 - "$receipt_path" "$actual_tree" <<'PY'
import json, pathlib, sys, time
path, actual = pathlib.Path(sys.argv[1]), sys.argv[2]
data = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
same = data.get('extracted_tree_sha256') == actual
print(int(data.get('installed_at', 0)) if same and data.get('installed_at') else int(time.time()))
PY
)"
find "$sysroot" -type f -exec touch -d "@$installed_at" {} +
python3 - "$receipt_path" "$target" "$arch" "$expected" "$actual_tree" "$sysroot" "$installed_at" <<'PY'
import json, pathlib, sys
path, target, arch, expected, actual, sysroot, installed_at = sys.argv[1:]
data = {'target': target, 'arch': arch, 'expected_tarball_sha256': expected,
        'extracted_tree_sha256': actual, 'sysroot': sysroot,
        'installed_at': int(installed_at)}
pathlib.Path(path).write_text(json.dumps(data, sort_keys=True, separators=(',', ':')) + '\n', encoding='utf-8')
PY
say "sysroot ready  target=$target expected_tarball_sha256=$expected extracted_tree_sha256=$actual_tree"
