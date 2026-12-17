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

Release `v0.5.0` publishes `nib-linux-x86_64`, `nib-macos-arm64`,
`nib-macos-x86_64`, `nib-windows-x86_64.exe` and `SHA256SUMS`; the one-liners
above install from the latest release. On macOS the installer applies an
ad-hoc `codesign --force --sign -` to the staged binary (Apple Silicon refuses
unsigned Mach-O binaries).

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
  delete the selected entry after `y/n` confirmation (files and empty folders
  only). Names are single components (no `/` or `\`), existing targets are
  refused, renaming the open file/folder updates the buffer path and expanded
  tree entries, and deleting the open file clears the buffer.
- directories sort before files, names bytewise; dotfiles are shown; listings
  load lazily when a folder expands; no file watcher

Prompts and dialogs:

- Enter confirms the prompt; `Esc` cancels; `Ctrl-U` clears the prompt text;
  in search, `Ctrl-N`/`Ctrl-P` switch forward/previous preview
- `Ctrl-O` / Save As asks `y/n` before overwriting an existing different file
- opening another file or quitting with unsaved changes asks
  `s save`, `d discard`, `c cancel`; saving an unnamed buffer continues into
  the Save As prompt and then completes the pending action

The status bar shows the file name, `*` when dirty, cursor position and hints;
the header shows `nib 0.5` and, when open, the sidebar root path.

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
- Sidebar supports new file, new folder, rename and confirmed delete of files
  or empty folders; recursive folder delete, move/copy, drag, a file watcher,
  Windows drive switcher and mouse are not implemented. The tree uses lazy
  `fs_list`/`stat`. Backslash command-line paths are normalized on Windows;
  drive roots/UNC paths are not deeply exercised yet. Deleting a folder that
  is not empty fails and reports the error instead of recursing (avoids
  following symlinked directories through `stat`).
- No tabs, split panes, syntax highlighting, config file or system clipboard
  (internal clipboard only; no OSC 52).
- One column per Unicode scalar; CJK/emoji widths are not modeled yet.
- Terminal restore is explicit on normal exit, handled I/O errors and caught
  signals. Native PTY/ConPTY coverage exists on Linux, macOS arm64/x86-64 and
  Windows x86-64; legacy Windows consoles without VT/ConPTY are unsupported,
  and the SIGSEGV/SIGABRT guard outside the tested `--abort` path remains open
  in `PRD.md` M2 and `roadmap_tui.md`.
- `tests/pty_test.py` (Linux/macOS) and `tests/conpty_test.py` (Windows) cover
  editing, save, restore, signals where available, and the sidebar
  open/expand/open-file/hide flow; `tests/editor_test.sd` covers CRLF/trailing
  newline fidelity, binary detection, prompts, search/replace, sidebar model
  and undo/redo.
