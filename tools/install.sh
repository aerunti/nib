#!/bin/sh
# nib installer for Linux x86-64 and macOS arm64/x86-64.
#
#   curl --proto '=https' --tlsv1.2 -sSf \
#     https://raw.githubusercontent.com/aerunti/nib/main/tools/install.sh | sh
#
# Options (pass after `sh -s --` when piping):
#   --dir DIR           install directory (default: $HOME/.local/bin)
#   --link-dir DIR      symlink DIR/nib -> installed binary instead of editing
#                       shell profiles; DIR must exist and be on PATH
#   --no-modify-path    do not edit shell profiles; print the export hint
#   --force             replace an existing non-matching entry in --link-dir
#   -h, --help          show this help
#
# Environment: NIB_INSTALL_DIR, NIB_LINK_DIR, NIB_VERSION (tag v<version>),
# NIB_BASE_URL (release base URL override).
#
# The installer downloads one binary plus SHA256SUMS, verifies the checksum,
# and atomically replaces the installed file. Nothing is run as root.
set -eu

REPO="aerunti/nib"
LATEST_BASE="https://github.com/$REPO/releases/latest/download"
MARKER="added by nib"

usage() {
  cat <<'EOF'
nib installer

  curl --proto '=https' --tlsv1.2 -sSf \
    https://raw.githubusercontent.com/aerunti/nib/main/tools/install.sh | sh

  --dir DIR          install directory (default: $HOME/.local/bin)
  --link-dir DIR     create DIR/nib symlink instead of editing shell profiles
  --no-modify-path   do not edit shell profiles
  --force            replace an existing file/symlink in --link-dir
  -h, --help         this help

Environment: NIB_INSTALL_DIR, NIB_LINK_DIR, NIB_VERSION, NIB_BASE_URL.
EOF
}

die() {
  echo "nib: $*" >&2
  exit 1
}

install_dir="${NIB_INSTALL_DIR:-}"
link_dir="${NIB_LINK_DIR:-}"
modify_path=1
force=0
base_override="${NIB_BASE_URL:-}"
version="${NIB_VERSION:-}"

while [ $# -gt 0 ]; do
  case "$1" in
    --dir)
      [ $# -ge 2 ] || die "--dir needs a directory"
      install_dir="$2"; shift 2 ;;
    --dir=*) install_dir="${1#--dir=}"; shift ;;
    --link-dir)
      [ $# -ge 2 ] || die "--link-dir needs a directory"
      link_dir="$2"; shift 2 ;;
    --link-dir=*) link_dir="${1#--link-dir=}"; shift ;;
    --no-modify-path) modify_path=0; shift ;;
    --force) force=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "unknown option: $1 (try --help)" ;;
  esac
done

if [ -z "$install_dir" ]; then
  [ -n "${HOME:-}" ] || die "HOME is not set; pass --dir"
  install_dir="$HOME/.local/bin"
fi

if [ -n "$base_override" ]; then
  base="$base_override"
else
  if [ -n "$version" ]; then
    tag="$version"
    case "$tag" in v*) ;; *) tag="v$tag" ;; esac
    base="https://github.com/$REPO/releases/download/$tag"
  else
    base="$LATEST_BASE"
  fi
fi

os=$(uname -s 2>/dev/null || echo unknown)
arch=$(uname -m 2>/dev/null || echo unknown)
case "$os:$arch" in
  Linux:x86_64|Linux:amd64) asset="nib-linux-x86_64" ;;
  Darwin:arm64|Darwin:aarch64) asset="nib-macos-arm64" ;;
  Darwin:x86_64) asset="nib-macos-x86_64" ;;
  *)
    die "no prebuilt nib for $os $arch; see https://github.com/$REPO/releases"
    ;;
esac

command -v curl >/dev/null 2>&1 || die "curl is required"
if command -v sha256sum >/dev/null 2>&1; then
  hash_cmd="sha256sum"
elif command -v shasum >/dev/null 2>&1; then
  hash_cmd="shasum -a 256"
else
  die "sha256sum or shasum is required to verify the download"
fi

tmp=$(mktemp -d 2>/dev/null || mktemp -d -t nib-install) || die "cannot create temp dir"
stage=""
cleanup() {
  [ -z "$stage" ] || rm -f "$stage" 2>/dev/null || true
  rm -rf "$tmp" 2>/dev/null || true
}
trap cleanup EXIT
trap 'cleanup; exit 1' HUP INT TERM

fetch() {
  case "$1" in
    https://*)
      curl -fsSL --proto '=https' --tlsv1.2 -o "$2" "$1" || die "download failed: $1" ;;
    *)
      curl -fsSL -o "$2" "$1" || die "download failed: $1" ;;
  esac
}

echo "nib: downloading $asset"
fetch "$base/$asset" "$tmp/$asset"
fetch "$base/SHA256SUMS" "$tmp/SHA256SUMS"

want=$(awk -v name="$asset" '$2 == name { print $1; exit }' "$tmp/SHA256SUMS")
[ -n "$want" ] || die "$asset is not listed in SHA256SUMS"
want=$(printf '%s' "$want" | tr 'A-F' 'a-f')
got=$($hash_cmd "$tmp/$asset" | awk '{ print $1 }')
got=$(printf '%s' "$got" | tr 'A-F' 'a-f')
[ "$got" = "$want" ] || die "checksum mismatch for $asset"

mkdir -p "$install_dir" || die "cannot create $install_dir"
dest="$install_dir/nib"
[ ! -d "$dest" ] || die "$dest is a directory"
stage="$install_dir/.nib.tmp.$$"
cp "$tmp/$asset" "$stage" || die "cannot copy binary to $install_dir"
chmod 755 "$stage" || die "cannot chmod $stage"
if [ "$os" = "Darwin" ]; then
  command -v codesign >/dev/null 2>&1 || die "codesign is required on macOS"
  codesign --force --sign - "$stage" >/dev/null 2>&1 \
    || die "ad-hoc codesign failed for $asset"
fi
mv -f "$stage" "$dest" || die "cannot replace $dest"
stage=""
echo "nib: installed $dest"

if [ -n "$link_dir" ]; then
  [ -d "$link_dir" ] || die "--link-dir $link_dir does not exist"
  link="$link_dir/nib"
  linked_dest=""
  if [ -L "$link" ]; then
    linked_dest=$(readlink "$link" 2>/dev/null || true)
  fi
  if [ "$linked_dest" = "$dest" ]; then
    :
  else
    if [ -e "$link" ] || [ -L "$link" ]; then
      [ "$force" -eq 1 ] || die "$link already exists; use --force to replace it"
      rm -f "$link" || die "cannot replace $link"
    fi
    ln -s "$dest" "$link" || die "cannot create symlink $link"
  fi
  echo "nib: linked $link -> $dest"
  case ":${PATH:-}:" in
    *":$link_dir:"*) ;;
    *) echo "nib: warning: $link_dir is not in PATH" ;;
  esac
elif [ "$modify_path" -eq 1 ]; then
  case ":${PATH:-}:" in
    *":$install_dir:"*) ;;
    *)
      line="export PATH=\"$install_dir:\$PATH\"  # $MARKER"
      touched=0
      found=0
      for rc in \
        "$HOME/.profile" "$HOME/.bash_profile" "$HOME/.bashrc" \
        "$HOME/.zshrc" "$HOME/.zprofile"; do
        [ -e "$rc" ] || continue
        found=1
        if grep -Fq "$line" "$rc" 2>/dev/null; then continue; fi
        printf '\n%s\n' "$line" >> "$rc" || die "cannot write $rc"
        touched=1
      done
      if [ "$found" -eq 0 ]; then
        printf '%s\n' "$line" >> "$HOME/.profile" || die "cannot write $HOME/.profile"
        touched=1
      fi
      if [ "$touched" -eq 1 ]; then
        echo "nib: added $install_dir to PATH; open a new shell to use nib"
      fi
      ;;
  esac
else
  case ":${PATH:-}:" in
    *":$install_dir:"*) ;;
    *) echo "nib: $install_dir is not in PATH; add it with: export PATH=\"$install_dir:\$PATH\"" ;;
  esac
fi

if [ -x "$dest" ]; then
  "$dest" --version 2>/dev/null || true
fi
