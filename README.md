# seed-editor

A small nano-like editor used as the real consumer of the Seed TUI stack.
It proves that raw mode, structured input, dirty ANSI frames, resize handling
and terminal restoration are usable from an application, not just from unit
tests.

## Build and test

From this directory:

```sh
SEEDC=../../seed-lang/.build/seedc
mkdir -p build
$SEEDC src/main.sd build/seed-editor && chmod +x build/seed-editor

$SEEDC tests/editor_test.sd build/editor_test && chmod +x build/editor_test
./build/editor_test                         # prints ok

python3 tests/pty_test.py build/seed-editor # Linux/macOS PTY smoke
```

Cross-compile checks (no run on this host):

```sh
$SEEDC src/main.sd build/seed-editor-macos-arm64 macos-arm64
$SEEDC src/main.sd build/seed-editor-macos-x64 macos-x86-64
$SEEDC src/main.sd build/seed-editor-windows.exe windows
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
