#!/bin/sh
# install_test.sh — offline tests for tools/install.sh using file:// releases.
set -eu

here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
installer="$here/../tools/install.sh"

if [ "$(uname -s):$(uname -m)" != "Linux:x86_64" ]; then
  echo "install_test: skipped (needs Linux x86_64)"
  exit 0
fi

root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT

fail() {
  echo "install_test: $*" >&2
  exit 1
}

make_release() {
  dir="$1"
  version="$2"
  mkdir -p "$dir"
  cat > "$dir/nib-linux-x86_64" <<EOF
#!/bin/sh
echo "nib $version"
EOF
  chmod 755 "$dir/nib-linux-x86_64"
  (cd "$dir" && sha256sum nib-linux-x86_64 > SHA256SUMS)
}

# 1. Default dir under $HOME, PATH profile edit, idempotent re-run.
rel1="$root/rel1"
make_release "$rel1" "0.1.0"
home1="$root/home1"
mkdir -p "$home1"
: > "$home1/.profile"
: > "$home1/.bashrc"
HOME="$home1" NIB_BASE_URL="file://$rel1" NIB_INSTALL_DIR="$home1/.local/bin" \
  sh "$installer" > "$root/out1" 2>&1 || { cat "$root/out1"; fail "basic install failed"; }
[ -x "$home1/.local/bin/nib" ] || fail "binary not installed"
[ "$("$home1/.local/bin/nib" --version)" = "nib 0.1.0" ] || fail "wrong version"
[ "$(grep -c 'added by nib' "$home1/.profile")" -eq 1 ] || fail "profile not updated"
[ "$(grep -c 'added by nib' "$home1/.bashrc")" -eq 1 ] || fail "bashrc not updated"
HOME="$home1" NIB_BASE_URL="file://$rel1" NIB_INSTALL_DIR="$home1/.local/bin" \
  sh "$installer" > "$root/out1b" 2>&1 || { cat "$root/out1b"; fail "re-run failed"; }
[ "$(grep -c 'added by nib' "$home1/.profile")" -eq 1 ] || fail "profile duplicated"
[ "$(grep -c 'added by nib' "$home1/.bashrc")" -eq 1 ] || fail "bashrc duplicated"
if find "$home1/.local/bin" -name '.nib.tmp.*' | grep -q .; then
  fail "temp file left behind"
fi

# 2. --link-dir creates a symlink and leaves profiles alone; --force replaces.
home2="$root/home2"
mkdir -p "$home2" "$root/pathbin"
: > "$home2/.profile"
HOME="$home2" NIB_BASE_URL="file://$rel1" NIB_INSTALL_DIR="$home2/bin" \
  sh "$installer" --link-dir "$root/pathbin" > "$root/out2" 2>&1 \
  || { cat "$root/out2"; fail "link install failed"; }
[ -L "$root/pathbin/nib" ] || fail "symlink not created"
[ "$(readlink "$root/pathbin/nib")" = "$home2/bin/nib" ] || fail "symlink target wrong"
[ "$(grep -c 'added by nib' "$home2/.profile" || true)" -eq 0 ] || fail "profile touched in link mode"

mkdir -p "$root/pathbin2"
printf 'keep\n' > "$root/pathbin2/nib"
if HOME="$home2" NIB_BASE_URL="file://$rel1" NIB_INSTALL_DIR="$home2/bin2" \
    sh "$installer" --link-dir "$root/pathbin2" > "$root/out2b" 2>&1; then
  fail "existing file in --link-dir replaced without --force"
fi
[ "$(cat "$root/pathbin2/nib")" = "keep" ] || fail "existing file was modified"
HOME="$home2" NIB_BASE_URL="file://$rel1" NIB_INSTALL_DIR="$home2/bin2" \
  sh "$installer" --link-dir "$root/pathbin2" --force > "$root/out2c" 2>&1 \
  || { cat "$root/out2c"; fail "forced link install failed"; }
[ -L "$root/pathbin2/nib" ] || fail "force did not replace file with symlink"

# 3. Checksum mismatch fails before replacing the previous version.
rel2="$root/rel2"
make_release "$rel2" "0.2.0"
printf '0000000000000000000000000000000000000000000000000000000000000000  nib-linux-x86_64\n' \
  > "$rel2/SHA256SUMS"
if HOME="$home1" NIB_BASE_URL="file://$rel2" NIB_INSTALL_DIR="$home1/.local/bin" \
    sh "$installer" > "$root/out3" 2>&1; then
  fail "checksum mismatch accepted"
fi
grep -q "checksum mismatch" "$root/out3" || fail "missing checksum error"
[ "$("$home1/.local/bin/nib" --version)" = "nib 0.1.0" ] || fail "previous binary replaced"
if find "$home1/.local/bin" -name '.nib.tmp.*' | grep -q .; then
  fail "temp file left behind after failure"
fi

# 4. --dir + --no-modify-path, and bad option handling.
home4="$root/home4"
mkdir -p "$home4"
HOME="$home4" NIB_BASE_URL="file://$rel1" \
  sh "$installer" --dir "$home4/custom" --no-modify-path > "$root/out4" 2>&1 \
  || { cat "$root/out4"; fail "--dir install failed"; }
[ -x "$home4/custom/nib" ] || fail "custom dir install failed"
[ ! -e "$home4/.profile" ] || fail "--no-modify-path created a profile"
sh "$installer" --help > "$root/out5" 2>&1 || fail "--help failed"
if NIB_BASE_URL="file://$rel1" sh "$installer" --bogus > "$root/out6" 2>&1; then
  fail "unknown option accepted"
fi

echo "install_test: ok"
