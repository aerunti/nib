# nib

A small nano-like editor used as the real consumer of the Seed TUI stack.
It proves that raw mode, structured input, dirty ANSI frames, resize handling
and terminal restoration are usable from an application, not just from unit
tests.

Product requirements, sidebar/file-tree specification and roadmap:
[PRD.md](PRD.md).

## Install (rustup-style one-liners)

Linux x86-64 and macOS arm64/x86-64:

```sh
curl --proto '=https' --tlsv1.2 -sSf https://raw.githubusercontent.com/aerunti/nib/main/tools/install.sh | sh
```

Windows x86-64 (PowerShell 7):

```powershell
irm https://raw.githubusercontent.com/aerunti/nib/main/tools/install.ps1 | iex
```

The scripts download one binary plus `SHA256SUMS`, verify the checksum, install
to `~/.local/bin` (Unix) or `%LOCALAPPDATA%\nib\bin` (Windows), and make `nib`
reachable by updating `PATH` or by creating a symlink in an existing `PATH`
directory (`--link-dir DIR` on Unix; `-LinkDir DIR` on Windows).

- Unix options: `--dir DIR`, `--link-dir DIR`, `--no-modify-path`, `--force`
  (`--dir`/`--link-dir` also via `NIB_INSTALL_DIR`/`NIB_LINK_DIR`; when piping,
  pass flags after `sh -s --`). `NIB_VERSION` selects a tag, `NIB_BASE_URL`
  overrides the release base URL.
- Windows options: `-InstallDir`, `-LinkDir`, `-NoModifyPath`, `-Force`, or the
  same `NIB_*` environment variables; `irm ... | iex` runs with defaults, so
  download and run `tools/install.ps1` directly to pass flags.

Expected release assets are `nib-linux-x86_64`, `nib-macos-arm64`,
`nib-macos-x86_64`, `nib-windows-x86_64.exe` and `SHA256SUMS`. No release with
those assets is published yet (`PRD.md` M4); until then build from source.

Offline installer test: `sh tests/install_test.sh` (Linux x86-64).

## Build and test

From this directory:

```sh
SEEDC=../../seed-lang/.build/seedc
mkdir -p build
$SEEDC src/main.sd build/nib && chmod +x build/nib

$SEEDC tests/editor_test.sd build/editor_test && chmod +x build/editor_test
./build/editor_test                         # prints ok

python3 tests/pty_test.py build/nib # Linux/macOS PTY smoke
```

Cross-compile checks (no run on this host):

```sh
$SEEDC src/main.sd build/nib-macos-arm64 macos-arm64
$SEEDC src/main.sd build/nib-macos-x64 macos-x86-64
$SEEDC src/main.sd build/nib-windows.exe windows
```

## Keys

- arrows, Home, End: move the cursor
- `Shift` + arrows/Home/End: select text; `Ctrl-C` copies selection
- `Ctrl` + Left/Right: move by word; `Ctrl` + Up/Down: first/last line
- `Ctrl` + Home/End: document start/end; add `Shift` to select
- `Ctrl-V`: paste the internal clipboard (multi-line aware)
- printable keys: insert text
- Backspace / Delete: delete text
- Enter: split line
- `Ctrl-S`: save
- `Ctrl-G`: toggle help overlay
- `Ctrl-X`: quit

The status bar shows the file name, a `*` when there are unsaved changes, the
cursor position and the key hints.

## Scope and limits

- Line-oriented text buffer over `List[string]`; no undo, search, tabs or
  syntax highlighting. Layout comes from `tui_layout`; the status bar and
  help overlay come from `tui_widgets`.
- One column per Unicode scalar; CJK/emoji widths are not modeled yet.
- The clipboard is internal to the editor (no system clipboard / OSC 52);
  terminal paste of plain text still works.
- Terminal restore is explicit on normal exit, handled I/O errors and caught
  SIGINT/SIGTERM/SIGHUP on Linux (the event loop observes them through
  `signalfd`). SIGSEGV/SIGABRT and native macOS/Windows signal guards remain
  open in `roadmap_tui.md`.
- Linux PTY smoke is executed here. macOS PTY and Windows ConPTY gates are
  still pending, though all three targets cross-compile.
