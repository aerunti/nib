# nib

A small nano-like editor used as the real consumer of the Seed TUI stack.
It proves that raw mode, structured input, dirty ANSI frames, resize handling
and terminal restoration are usable from an application, not just from unit
tests.

Product requirements, sidebar/file-tree specification and roadmap:
[PRD.md](PRD.md).

## Install (pure-Seed installer)

`tools/install.sd` is a cross-platform Seed installer. From this directory:

```sh
SEEDC=../../seed-lang/.build/seedc
$SEEDC tools/install.sd build/nib-install && chmod +x build/nib-install
./build/nib-install [--dir DIR] [--link-dir DIR] [--no-modify-path] [--force]
```

It downloads one release binary plus `SHA256SUMS`, verifies the checksum,
installs to `~/.local/bin` (Unix) or `%LOCALAPPDATA%\nib\bin` (Windows), and
makes `nib` reachable by updating `PATH`/shell profiles or by creating a
symlink in an existing `PATH` directory (`--link-dir DIR`).

- Options: `--dir DIR`, `--link-dir DIR`, `--no-modify-path`, `--force`,
  `-h`/`--help`.
- Environment: `NIB_INSTALL_DIR`, `NIB_LINK_DIR`, `NIB_VERSION` (release tag),
  `NIB_BASE_URL` (release base URL; `file://` supported for offline tests).
- On macOS the installer applies an ad-hoc `codesign --force --sign -` to the
  staged binary (Apple Silicon refuses unsigned Mach-O binaries).

Release `v0.6.0` publishes `nib-linux-x86_64`, `nib-macos-arm64`,
`nib-macos-x86_64`, `nib-windows-x86_64.exe` and `SHA256SUMS`.

Offline installer test (Linux x86-64): build/run `tests/install_test.sd`:

```sh
$SEEDC tests/install_test.sd build/install_test && chmod +x build/install_test
./build/install_test
```

## Build and test

From this directory:

```sh
SEEDC=../../seed-lang/.build/seedc
mkdir -p build
$SEEDC src/main.sd build/nib && chmod +x build/nib

$SEEDC tests/editor_test.sd build/editor_test && chmod +x build/editor_test
./build/editor_test                         # prints ok

$SEEDC tests/pty_test.sd build/pty_test && chmod +x build/pty_test
./build/pty_test build/nib                        # Linux/macOS PTY smoke
```

On Windows, build the small ConPTY shim (`tests/conpty_shim.c`) then the
ConPTY smoke and probe:

```sh
gcc -shared -O2 -o build/conpty_shim.dll tests/conpty_shim.c
$SEEDC tests/conpty_test.sd build/conpty_test.exe windows
$SEEDC tests/conpty_probe.sd build/conpty_probe.exe windows
./build/conpty_test.exe build/nib-windows-x86_64.exe
./build/conpty_probe.exe build/nib-windows-x86_64.exe
```

Cross-compile checks (no run on this host):

```sh
$SEEDC src/main.sd build/nib-macos-arm64 macos-arm64
$SEEDC src/main.sd build/nib-macos-x64 macos-x86-64
$SEEDC src/main.sd build/nib-windows.exe windows
```

Usage: `nib [--help] [--version] [FILE|DIR]`. A directory argument opens the
sidebar rooted there. Non-TTY startup fails through the PTY session with a
clear `terminal required` error instead of corrupting the terminal.

## Keys

Editing:

- arrows, Home, End: move the cursor; `Ctrl` + Left/Right by word;
  `Ctrl` + Up/Down first/last line; `Ctrl` + Home/End document start/end
- `Shift` + movement: select text; `Ctrl-C` copies selection; editing or
  Backspace/Delete replaces it
- `Ctrl-V`: paste the internal clipboard (multi-line aware); terminal paste
  works too
- printable keys: insert text; Enter: split line; Backspace/Delete: delete
- `Ctrl-S`: save (prompts for a path when the buffer is unnamed)
- `Ctrl-O`: Save As (prompt prefilled with the current path)
- `Ctrl-W`: live incremental search prompt (case-sensitive literal); typing
  previews matches and selects the current one, wraps; `Ctrl-N` next,
  `Ctrl-P` previous, Enter accepts, `Esc` restores the cursor/selection
- `Ctrl-R`: replace-all prompt (find, then replacement)
- `Ctrl-Z` / `Ctrl-Y`: undo / redo (bounded history, one step per edit event;
  cursor and selection are restored)
- `Ctrl-X`: quit; a dirty buffer asks `(s)ave (d)iscard (c)ancel`
- `Ctrl-G`: toggle help overlay; `Esc` closes the overlay

Sidebar explorer:

- `Ctrl-T`: show/hide the left file tree; showing focuses it, hiding returns
  focus to the editor
- `Esc`: switch focus between a visible wide sidebar and the editor; in a
  narrow terminal (`< 60` columns) the sidebar takes the whole body and `Esc`
  hides it
- Up/Down/Home/End/PageUp/PageDown: move; Right or Enter on a folder expands
  or collapses; Enter on a file opens it into the editor
- Left: collapse an open folder, move to the parent row, or ascend above the
  root when already at the top level
- `n`: new empty file in the selected folder (or the selected file's parent);
  `m`: new folder in the same place; `r`: rename the selected entry; `d`:
  delete the selected entry after `y/n` confirmation. Folders are removed
  recursively with `fs_remove`/`fs_list`: a symlinked folder is unlinked by
  `fs_remove` before any listing, so recursion does not follow symlinks out of
  the tree. Names are single components (no `/` or `\`), existing targets are
  refused, renaming the open file/folder updates the buffer path and expanded
  tree entries, and deleting the open file clears the buffer.
- `c`: copy selected entry to the internal file clipboard; `x`: cut/move it;
  `v`: paste into the selected folder (or the selected file's parent),
  refusing collisions and pasting a folder into itself.
- `g`: prompt for a directory root (useful for Windows drives `D:/` and UNC
  `//server/share` paths); backslash paths are normalized.
- Mouse: left click selects a sidebar row and focuses the sidebar; a second
  click on the same row opens a file or toggles a folder. Clicking the editor
  focuses it and moves the cursor to that line.
- Directories sort before files, names bytewise; dotfiles are shown; listings
  load lazily when a folder expands. A polling watcher refreshes the open tree
  every `watch_ms` (default 750 ms), and expanded folders are remembered per
  root across runs in `~/.config/nib/state` (`NIB_STATE` overrides).
- Config file `~/.config/nib/config` (`NIB_CONFIG` overrides) accepts
  `highlight=0|1` (default 1: comment/string/keyword syntax highlighting) and
  `watch_ms=N` (0 disables polling).

Prompts and dialogs:

- Enter confirms the prompt; `Esc` cancels; `Ctrl-U` clears the prompt text;
  in search, `Ctrl-N`/`Ctrl-P` switch forward/previous preview
- `Ctrl-O` / Save As asks `y/n` before overwriting an existing different file
- opening another file or quitting with unsaved changes asks
  `s save`, `d discard`, `c cancel`; saving an unnamed buffer continues into
  the Save As prompt and then completes the pending action

The status bar shows the file name, `*` when dirty, cursor position and hints;
the header shows `nib 0.6` and, when open, the sidebar root path.

## Scope and limits

- Line-oriented text buffer over `List[string]`. Search is a case-sensitive
  literal live preview (wrap plus Ctrl-N/Ctrl-P; no regex or case folding);
  replace replaces all occurrences (no single-match confirmation). Undo/redo
  stores text snapshots per edit event (bounded to 100) and restores cursor
  and selection, but does not group word edits.
- Save preserves the file's line-ending style (LF or CRLF) and whether it
  ended with a trailing newline; empty new buffers default to LF + trailing
  newline. Files containing NUL bytes are refused as binary; open errors are
  reported instead of silently truncating. Mixed CRLF/LF files normalize to
  CRLF on save.
- Sidebar supports new file/folder, rename, recursive delete, copy/cut/paste,
  root picker (`g`), mouse click/double-click, polling refresh, per-root
  remembered expansion, config file and basic syntax highlighting. Recursive
  delete/copy use the Seed `fs` helpers only (no external `rm`/`cp`); copying
  dereferences symlinks and stops at depth 32. Drag-and-drop and a Windows
  drive list UI are not implemented (use `g` with `C:/` or a UNC path). The
  polling watcher is not an inotify/FSEvents/ReadDirectoryChangesW backend.
- Syntax highlighting is intentionally small: comments (`//`), double-quoted
  strings and Seed keywords in bold/dim; no language grammars or themes.
- No tabs, split panes or system clipboard (internal clipboard only; no
  OSC 52).
- One column per Unicode scalar; CJK/emoji widths are not modeled yet.
- Terminal restore is explicit on normal exit, handled I/O errors and caught
  signals. Linux PTY blocks/catches SIGHUP/SIGINT/SIGTERM/SIGABRT plus
  SIGSEGV/SIGBUS via `signalfd` (restores terminal and exits cleanly). macOS
  runs a supervisor parent (`src/guard/macos.sd`): the worker does the TUI,
  the parent stays session leader, forwards terminal signals through kqueue,
  and restores termios plus alt-screen/cursor reset if the worker dies from
  any signal including SIGSEGV/SIGBUS/SIGKILL (exits cleanly like Linux).
  Windows runs a supervisor parent (`src/guard/windows.sd`) that captures
  console handles/modes, runs the TUI worker, waits for it, restores
  `SetConsoleMode` and writes the reset sequence even after a native crash.
  Windows legacy consoles without VT/ConPTY are rejected before raw mode
  (`pty_backend_open` restores modes and returns an error; the editor reports
  `terminal required`), so ANSI bytes are not written into non-VT consoles.
- Copy/delete failures are reported by status message; partial copies are not
  rolled back.
- `tests/pty_test.sd` (Linux/macOS) and `tests/conpty_test.sd` (Windows,
  using the `tests/conpty_shim.c` bridge for Win32 calls beyond Seed's
  six-argument FFI limit) cover editing, save, restore, signals/fatal faults
  (`--abort`/`--segv`/`--bus` and Windows `--crash`), and the sidebar
  open/expand/open-file/hide flow; `tests/conpty_probe.sd` covers the raw
  ConPTY launch; `tests/editor_test.sd` covers CRLF/trailing newline fidelity,
  binary detection, prompts, search/replace, sidebar model, file operations,
  copy/cut/paste, root picker, config/state, mouse, syntax frame and undo/redo;
  `tests/install_test.sd` covers the pure-Seed installer offline.
- Native validation (2026-12-18): Linux local PTY, Mac mini arm64 and MacBook
  x86-64 `pty_test` (including `--segv`/`--bus`), Windows x86-64
  `conpty_test` (including `--crash`) and pure-Seed installer execution pass.
