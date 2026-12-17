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

Release `v0.2.0` publishes `nib-linux-x86_64`, `nib-macos-arm64`,
`nib-macos-x86_64`, `nib-windows-x86_64.exe` and `SHA256SUMS`; the one-liners
above install from the latest release.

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

Usage: `nib [--help] [--version] [FILE|DIR]`. A directory argument opens the
sidebar rooted there. A non-TTY stdin fails with a clear message instead of
corrupting the terminal.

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
- `Ctrl-W`: search prompt; Enter searches the next match and wraps
- `Ctrl-R`: replace-all prompt (find, then replacement)
- `Ctrl-Z` / `Ctrl-Y`: undo / redo (bounded history, one step per edit event)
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
- directories sort before files, names bytewise; dotfiles are shown; listings
  load lazily when a folder expands; no file watcher

Prompts and dialogs:

- Enter confirms the prompt; `Esc` cancels; `Ctrl-U` clears the prompt text
- `Ctrl-O` / Save As asks `y/n` before overwriting an existing different file
- opening another file or quitting with unsaved changes asks
  `s save`, `d discard`, `c cancel`; saving an unnamed buffer continues into
  the Save As prompt and then completes the pending action

The status bar shows the file name, `*` when dirty, cursor position and hints;
the header shows `nib 0.2` and, when open, the sidebar root path.

## Scope and limits

- Line-oriented text buffer over `List[string]`. Search is a case-sensitive
  literal prompt (not incremental/live, no regex or reverse search); replace
  replaces all occurrences (no single-match confirmation). Undo/redo stores
  text snapshots per edit event (bounded to 100), not grouped word edits.
- Save normalizes line endings to LF and writes a trailing newline; CRLF and
  trailing-newline preservation are still open (`PRD.md` M2).
- Sidebar is read-only navigation: no create/rename/delete/drag, no file
  watcher, no Windows drive switcher, no mouse; the tree uses lazy `fs_list`
  and `stat`.
- No tabs, split panes, syntax highlighting, config file or system clipboard
  (internal clipboard only; no OSC 52).
- One column per Unicode scalar; CJK/emoji widths are not modeled yet.
- Terminal restore is explicit on normal exit, handled I/O errors and caught
  signals on Linux. Native macOS PTY and Windows ConPTY gates, and the
  SIGSEGV/SIGABRT guard beyond the existing Linux signal path, remain open in
  `PRD.md` M2 and `roadmap_tui.md`.
- Linux PTY smoke (`tests/pty_test.py`) covers editing, save, restore,
  `SIGTERM`/`SIGABRT`, and the sidebar open/expand/open-file/hide flow.
