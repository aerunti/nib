# nib — Product Requirements Document

**Status:** v0.6.0+ (2026-12-18): M0–M5 feature items are implemented,
including live forward/reverse search, selection-restoring undo, mouse,
recursive sidebar delete, copy/cut/paste, root picker, polling refresh,
per-root expansion state, config file, basic syntax highlighting, Linux
SIGSEGV/SIGBUS signalfd guard, clean non-VT console refusal, and
macOS/Windows supervisor guards for fatal-crash terminal restoration.
**Name:** `nib` (product, binary, repository and package; renamed from
`seed-editor` on 2026-12-17).  
**One line:** a small, cross-platform terminal text editor for people who would
reach for nano: instant to open, keyboard-first, no configuration, and the same
on Linux, macOS and Windows.

## 1. Problem and positioning

`nano` is the default "just edit a file" editor on many Unix-like systems, but it
is POSIX-centric, unevenly packaged on Windows, and has no built-in file
browser. Editors that do have a file tree (vim/emacs/helix/micro and GUI editors)
ask for modes, config, plugins or a larger install than a small rescue editor
should need.

`nib` is an alternative to nano, not a clone:

- open a file, type, save, quit, with the keys visible on screen;
- one built-in navigation feature: a left sidebar that browses the operating
  system's folders and files and opens them without leaving the editor;
- one binary per target, no runtime, no config file, no plugin system;
- identical behaviour across Linux x86-64, macOS arm64/x86-64 and Windows
  x86-64, including terminal restore and line-ending fidelity.

It is also the real consumer of the Seed TUI stack (`tui_core`, `tui_input`,
`tui_surface`, `tui_layout`, `tui_widgets`, `pty`, `vtbuf`), so every feature
here must stay usable from ordinary Seed code.

## 2. Goals

1. A user who knows nano can edit and save a file in under a minute without
   reading documentation.
2. The sidebar makes opening a nearby file a keyboard-only action and can be
   toggled without disturbing the buffer or the cursor.
3. The same keys, layout and file semantics work on Linux, macOS and Windows;
   the terminal is restored on every exit path, including errors and signals.
4. Shipping is self-service: prebuilt per-target binaries, checksum-verified
   installer scripts, and no toolchain requirement on the user's machine.

## 3. Non-goals (v1)

- No modal editing, LSP, syntax highlighting, git integration, tabs, split
  panes, multi-cursor or plugin/config system.
- No sidebar file mutations (create, rename, delete, drag-and-drop) in v1; the
  sidebar navigates and opens. Those are a later milestone with confirmation
  UX.
- No background filesystem watcher: directory listings refresh on expand/open.
- No network access, package manager or self-update inside the editor.
- No new Seed language features unless a real editor requirement cannot be met
  with the existing `seed-libs` surface.

## 4. Users and principles

- People on SSH sessions, servers, containers and rescue shells who want a
  visible-keys editor.
- Developers on Windows who want the same tiny editor they use on Linux/macOS.
- Contribution rule: every new key or widget must be reachable from the status
  bar or help overlay, and the help overlay is the source of truth for keys.

## 5. Functional requirements

### 5.1 Launch and exit

- `nib [PATH]`:
  - existing file → open it in the buffer; sidebar root starts at its parent
    directory;
  - existing directory → empty unnamed buffer, sidebar root at that directory
    and focused;
  - missing path → empty buffer that will be created at that path on first
    save; sidebar root at its parent directory (or cwd if the parent does not
    exist yet);
  - no argument → empty unnamed buffer, sidebar root at the current working
    directory.
- `nib --help` prints the key map and exits 0; `nib --version` prints the
  version and exits 0.
- A non-TTY stdin/stdout fails with a clear message instead of corrupting the
  terminal.
- Quitting with unsaved changes must prompt `Save / Discard / Cancel` rather
  than discarding silently. `Ctrl-X` on a clean buffer exits immediately.
- Saving an unnamed buffer (`Ctrl-S`) prompts for a path, resolved relative to
  the sidebar root or cwd. Existing paths in the prompt require explicit
  overwrite confirmation.

### 5.2 Editing baseline (already present, must not regress)

- Insert printable text; Enter splits; Backspace/Delete remove; arrows, Home,
  End move; `Ctrl+Left/Right` by word; `Ctrl+Up/Down` first/last line;
  `Ctrl+Home/End` document start/end.
- Shift+movement selects; `Ctrl-C` copies selection to the internal clipboard;
  `Ctrl-V` pastes (multi-line aware); editing replaces a selection.
- Line-number gutter, header with name, status bar with path, dirty `*`,
  cursor position and key hints, `Ctrl-G` help overlay, `Ctrl-S` save, `Ctrl-X`
  quit.
- Save preserves the file's line-ending style (LF or CRLF) and whether it
  ended with a trailing newline; no whole-file rewrite just to normalize line
  endings. New files default to LF.
- Terminal size changes re-layout on the next frame without artifacts.
- UTF-8: cursor movement and deletion stay on scalar boundaries; one column per
  scalar until width tables are added (documented limit).

### 5.3 Sidebar: filesystem tree

**Purpose:** navigate folders and files of the operating system and open a
file into the editor, without leaving the terminal.

**Visibility and focus**

- `Ctrl-T` toggles the sidebar. Showing it gives it focus; hiding it returns
  focus to the editor. Buffer, cursor, selection, scroll and dirty state are
  untouched by toggling.
- While the sidebar is visible, `Esc` moves focus from the sidebar to the
  editor (sidebar stays open); `Esc` in the editor with an overlay closed
  returns focus to the sidebar. A footer/status hint always shows which pane
  has focus.
- Opening a file from the sidebar (`Enter` on a file) loads it into the buffer,
  keeps the sidebar open and returns focus to the editor. If the current buffer
  is dirty, the same `Save / Discard / Cancel` guard from §5.1 applies before
  the buffer is replaced.
- `Ctrl-T` and `Esc` are handled only when no modal prompt/overlay is active.

**Tree model**

- The sidebar shows one root directory at a time plus descendants the user has
  expanded. It never scans recursively in the background.
- Entries are read lazily when a directory is expanded (root on sidebar open);
  directories are listed before regular files, then bytewise alphabetical by
  name. `.` and `..` are not listed. Dotfiles are shown like any other entry.
- Directories expand/collapse with `Right`/`Enter` and `Left`, or collapse and
  move to the parent with `Left` on an already-collapsed directory. A collapsed
  node hides its children; expansion state and selection survive toggling the
  sidebar.
- Ascending above the root reloads the tree with the parent directory as the
  new root (`Left` on a top-level collapsed entry, or a dedicated first
  `..` row); this continues to the filesystem root, or to the current drive
  root on Windows. Changing drives on Windows is deferred to a later milestone.
- One column per visible row: tree indent, expansion marker for directories,
  entry name; the open file is highlighted and marked with `*` when the buffer
  is dirty. Names are clipped to the pane width without wrapping.
- `Up`/`Down` move the selection, `Home`/`End` first/last visible row,
  `PageUp`/`PageDown` move by a page when the parser supplies them. The
  selected row is always kept in view with a per-pane scroll offset.
- Only directories and regular files are opened. `Enter` on a file whose read
  fails, or on an unreadable directory, reports the error in the status/message
  area and leaves buffer and tree state unchanged. Broken entries never crash
  the editor.
- The tree is rebuilt from `fs_list`/`stat` on expand or root change; there is
  no watcher and no persistent cache across runs.

**Layout and small terminals**

- Wide layout: sidebar occupies the left side of the body (below the header,
  above the status bar) with width `clamp(cols / 4, 20, 32)` plus a one-column
  separator; the editor gets the remaining columns. Sidebar and editor share
  the same body height.
- Narrow layout (`cols < 60`): the sidebar replaces the body full-width while
  open; hiding it restores the editor. The buffer remains intact.
- Sidebar header shows the current root path, clipped from the left if needed,
  and the status bar shows sidebar-specific key hints while it has focus.
  The help overlay (`Ctrl-G`) documents `Ctrl-T`, the tree keys and `Esc`.

### 5.4 Key map (v1 additions in bold)

| Key | Action |
|---|---|
| `Ctrl-S` | Save (prompt for path when unnamed) |
| `Ctrl-X` | Quit (confirm when dirty) |
| `Ctrl-G` | Toggle help overlay |
| `Ctrl-C` / `Ctrl-V` | Copy selection / paste internal clipboard |
| **`Ctrl-T`** | **Show/hide sidebar; focus follows visibility** |
| **`Esc`** | **Switch focus between visible sidebar and editor** |
| **Arrows / Enter / Left** | **Move, expand/collapse, open file in sidebar** |
| **Home / End / PageUp / PageDown** | **First/last visible row; page in sidebar** |

`Ctrl-T` is chosen because it is free in the current editor, survives every
terminal without function-key sequences, and is easy to press one-handed.
Existing editing keys keep their meaning while the editor has focus.

### 5.5 Platforms

| Target | Role | Required evidence |
|---|---|---|
| Linux x86-64 | Reference | PTY smoke + sidebar/editor tests green locally |
| macOS arm64 / x86-64 | Supported | Native macmini/MacBook PTY run of the same smoke |
| Windows x86-64 | Supported (console with VT/ConPTY) | Native Windows/ConPTY run; console-without-VT limit documented |

Each target must cross-compile from the same source with no platform `if` in
editor/tree logic; path joining and listing go through `fs` helpers (`/` is
accepted on Windows too). Only the existing `pty` backend differs per target.

### 5.6 Non-functional requirements

- Single-threaded event loop; no allocation per idle tick; memory scales with
  the open buffer and visible/expanded tree entries.
- No startup config read; first frame is drawn as soon as the terminal size is
  known.
- Every new widget/router state is covered by `tui_test` snapshots or
  `editor_test` assertions without a PTY; PTY/ConPTY smokes cover toggle,
  open-file and terminal-restore paths.
- No new `seed-libs` dependency unless it replaces something the editor already
  vendors; TUI packages stay generic widgets and never learn editor-specific
  keys.

## 6. Distribution and installation

- Release artifacts are bare prebuilt native binaries named
  `nib-linux-x86_64`, `nib-macos-arm64`, `nib-macos-x86_64` and
  `nib-windows-x86_64.exe`, plus `SHA256SUMS` and release notes. The release
  tag carries the version (`v<version>`); the installer itself needs no
  extraction step. Building from source stays supported through Seed's
  toolchain, but is never required to install.
- Installer UX follows the rustup.rs model: one pasted command per platform,
  no toolchain and no Rust dependency. The reference is the rustup website's
  "install with one command" pattern:
  a compiled pure-Seed installer (`tools/install.sd`) is the single
  cross-platform entry point; a release binary can also be installed
  manually after verifying `SHA256SUMS`. The script downloads the binary and
  `SHA256SUMS`, verifies the checksum, copies to a directory, and makes `nib`
  reachable either by editing `PATH` or by creating a symlink in a directory
  already on `PATH`.
- Pure-Seed [`tools/install.sd`](tools/install.sd) (compiled with `seedc`;
  POSIX and Windows install paths):
  - default install directory `${NIB_INSTALL_DIR:-$HOME/.local/bin}`,
    overridable with `--dir DIR`;
  - `NIB_VERSION` selects the release tag (default latest);
    `NIB_BASE_URL` overrides the release base URL for mirrors/tests;
  - idempotent upgrade in place; the new file is staged next to the target and
    renamed over it, so a failed download or checksum leaves the previous
    binary intact;
  - if the install directory is not on `PATH`, appends
    `export PATH="<dir>:$PATH"  # added by nib` once to existing shell profiles
    (`.profile`, `.bash_profile`, `.bashrc`, `.zshrc`, `.zprofile`; creates
    `.profile` when none exist) — skipped with `--no-modify-path`;
  - when `--link-dir DIR` / `NIB_LINK_DIR` is given, creates the symlink
    `DIR/nib -> <install_dir>/nib` instead of editing profiles; `DIR` must
    already exist, and an unrelated existing entry is replaced only with
    `--force`; warns if `DIR` is not on `PATH`.
- macOS: the installer runs `codesign --force --sign -` on the staged binary
  before the atomic rename (Apple Silicon rejects unsigned Mach-O binaries);
  a failure aborts before replacing the installed copy.
- Windows x86-64 (`tools/install.sd` on Windows):
  - default install directory `%LOCALAPPDATA%\nib\bin`;
  - verifies the SHA-256, stages the binary next to the target and renames it
    over the target;
  - with `--link-dir DIR`, creates `DIR\nib.exe` as a symlink to the installed
    binary (requires Developer Mode or an elevated shell; clear error if not),
    replacing an unrelated entry only with `--force`; otherwise adds the
    install directory to the user `PATH` unless `--no-modify-path` is passed;
  - rejects non-x86-64 architectures clearly, since only Windows x86-64 is a
    published target.
- The installer is covered offline by
  [`tests/install_test.sd`](tests/install_test.sd) against `file://` releases:
  default profile update and idempotence, custom dir, no-modify-path, symlink
  mode and conflict/force handling, checksum mismatch preserving the previous
  binary, and leftover temp-file checks. The PowerShell script needs a
  Windows runner test.

## 7. Roadmap

### M0 — Baseline (already in tree)

Nano-like editor over the Seed TUI stack: editing, selection, internal
clipboard, gutter, status bar, help overlay, save, PTY tests, cross-compile
checks for macOS and Windows.

### M1 — `nib` rename + sidebar MVP

- [x] Rename product/binary strings, build paths, tests, package metadata and
      repository/paths from `seed-editor` to `nib` (2026-12-17).
- [x] Tree model independent of the terminal: root/expand/collapse/selection/
      scroll, lazy `fs_list` + `stat` classification, sorted directories-first,
      ascending to parent root, unreadable/broken-entry errors.
- [x] Sidebar rendering/layout below header and above status bar, separator,
      root header, current-file highlight, `*` dirty marker, narrow full-width
      mode, focus indicator and sidebar key hints.
- [x] `Ctrl-T` toggle, focus handoff (`Esc`, Enter on file), buffer/cursor/
      selection untouched by toggling; help overlay and status keys updated.
- [x] Manual `nib_DIR` browsing, `--help`, `--version`, terminal-required
      startup error for non-TTY stdio.
- [x] Tests: tree model unit tests with temp fixtures, layout/snapshot tests
      for wide+narrow+scroll, Linux PTY smoke covering toggle/open/save/exit
      (sidebar open/expand/open-file/hide added to `tests/pty_test.sd`).
- **Done when:** a user can launch `nib` in a directory, toggle the sidebar,
  expand folders, open a file, edit and save it with the same keys on Linux,
  and the tree model/snapshots pass without a PTY.

### M2 — Safe editing and cross-platform parity

- [x] Unsaved-changes prompt (`Save / Discard / Cancel`) on quit and on opening
      another file from the sidebar; unnamed-buffer save path prompt with
      overwrite confirmation (letters `s`/`d`/`c`; `y/n` for overwrite).
- [x] Line-ending and trailing-newline fidelity; binary/file-read diagnostics
      (LF/CRLF and final-newline preserved; NUL files refused; open errors shown).
- [x] Native macOS PTY gates (Mac mini arm64, MacBook x86-64) and Windows
      ConPTY gate covering editor + sidebar flow; macOS install signs ad-hoc
      (`codesign --sign -`); legacy console without VT documented unsupported.
- [x] Backslash command-line paths normalized on Windows; terminal restoration
      verified in native PTY/ConPTY runs on normal exit/errors and tested signal
      paths (Linux SIGTERM/SIGABRT).
- [x] Windows drive-root/UNC path normalization and root picker prompt (`g`,
      accepts `C:/` and `//server/share`); legacy non-VT console startup is
      refused before raw mode by the Windows pty backend (modes restored,
      `terminal required` error; no ANSI garbage).
- [x] Linux PTY fatal-signal guard: signalfd mask extended to SIGSEGV/SIGBUS;
      `tests/pty_test.sd` exercises `--abort`/`--segv`/`--bus` and verifies
      alt-screen/cursor restoration and clean exit.
- [x] macOS fatal-fault guard (`src/guard/macos.sd`): supervisor parent stays
      session leader, worker runs TUI; parent forwards terminal signals via
      kqueue and restores termios + alt-screen/cursor reset when the worker
      dies from SIGSEGV/SIGBUS/SIGKILL (verified on Mac mini arm64 and
      MacBook x86-64: `pty_test: ok` including `--segv`/`--bus`).
- [x] Windows fatal-crash guard (`src/guard/windows.sd`): supervisor parent
      captures console modes/handles, runs the TUI worker, waits and restores
      modes + reset escapes after exit or native exception. Verified natively
      on Windows x86-64: `conpty_test.exe` → `conpty_test: ok` including the
      new `--crash` access-violation case that checks alt-screen/cursor reset.
- [x] Native PTY/ConPTY test scripts migrated from Python to pure Seed
      (`tests/pty_test.sd`, `tests/conpty_test.sd`, `tests/conpty_probe.sd`,
      with `tests/conpty_shim.c` for >6-argument Win32 calls); macOS arm64
      `pty_test` (including `--segv`/`--bus`) and Windows `conpty_test`
      (including `--crash`) pass natively.
- **Done when:** the same sidebar/edit/save smoke passes natively on Linux,
  macOS and Windows, and dirty/open guards behave identically.

### M3 — Nano-table-stakes editing

- [x] Undo/redo (`Ctrl-Z`/`Ctrl-Y`) with a bounded history (100 text
      snapshots, one per edit event; cursor and selection restored).
- [x] Live incremental search (`Ctrl-W`): typing previews matches, wraps,
      `Ctrl-N`/`Ctrl-P` go next/previous, Enter accepts, Esc restores the
      search origin cursor/selection; status hint and error message on a miss.
      No regex, case folding or highlight-all.
- [x] Replace-all prompt (`Ctrl-R`): find, then replacement; count reported;
      single-match/replace-next remains future.
- [x] Save-as prompt (`Ctrl-O`) and unnamed-buffer path prompt reuse from M2.
- [x] Optional mouse: left click focuses/selects sidebar rows (and moves the
      editor cursor line on body clicks); second click on the same row opens a
      file or toggles a folder; separator/header/status are ignored.
- **Done when:** the key map is complete in the help overlay and covered by
  deterministic tests; config is optional (works with defaults).

### M4 — Installer and releases

- [x] `tools/install.sd` implementing §6 for raw
      per-target binaries: download, checksum, copy, default dir, PATH update
      or symlink/link-dir, idempotent atomic upgrade.
- [x] Offline installer tests (`tests/install_test.sd`) covering Unix paths;
      Windows host execution pending a Windows runner.
- [x] Publish release artifacts and `SHA256SUMS` for Linux x86-64, macOS
      arm64/x86-64, Windows x86-64 (releases `v0.1.0`, `v0.2.0`, `v0.3.0`,
      `v0.4.0`, `v0.5.0`, `v0.6.0`, 2026-12-17; assets named `nib-<target>`).
- [x] README install docs: one-liners per platform, options and asset names;
      raw/release URLs point to `aerunti/nib`.
- [x] Publish `v0.6.0` so the one-liners resolve; macOS assets are ad-hoc
      signed by the installer before the atomic rename.
- [x] Windows installer path exercised on the native Windows host against the
      published release (download, SHA-256, install, `--version`).
- **Done when:** a fresh user on each platform installs `nib` into a directory
  of choice, can run `nib` from a new shell either through PATH or a link, and
  a corrupted download leaves the previous version intact.

### M5 — Sidebar file operations and later work

- [x] Sidebar new file (`n`) and new folder (`m`) in the selected folder or
      selected file's parent; single-component names only, existing targets
      refused, new entry expanded/selected in the tree.
- [x] Rename (`r`) selected entry with prefilled name; refuses invalid/duplicate
      names; updates the open buffer path and expanded subtree paths.
- [x] Delete (`d`) with `y/n` confirmation: files/folders removed recursively
      with `fs_remove`/`fs_list` (symlinked folders are unlinked before any
      listing, so recursion never follows symlinks); deleting the current file
      clears the buffer; tree reloads and reports.
- [x] Copy/cut/paste (`c`/`x`/`v`) using Seed `fs` helpers (`fs_list`,
      `fs_read`/`fs_write`, `fs_mkdir`, `fs_rename`; dereferences symlinks,
      depth cap 32), collision and paste-into-self guards; cut updates open
      buffer and expanded paths.
- [x] Root picker (`g`) accepts drive roots and UNC paths; backslash paths
      normalized; sidebar root ascends to drive/filesystem roots safely.
- [x] Polling file-watcher refresh every `watch_ms` (default 750 ms), with
      configurable interval and explicit manual refresh helper.
- [x] Per-root expanded folder memory persisted in `~/.config/nib/state`
      (`NIB_STATE` override), loaded at startup/root changes and saved on
      expand/collapse/delete.
- [x] Config file `~/.config/nib/config` (`NIB_CONFIG` override):
      `highlight=0|1`, `watch_ms=N`.
- [x] Basic syntax highlighting for `//` comments, double-quoted strings and
      Seed keywords (bold/dim chunks; disabled with `highlight=0`); selection
      rendering remains inverse over plain text.
- [x] Unit tests for create/reject/duplicate/rename/delete (including
      recursive), current-buffer updates, copy/cut/paste, root picker, config
      loading, expansion state persistence, mouse clicks/double-click, syntax
      frame and path normalization.

## 8. Risks and open questions

- **`Ctrl-T` vs nano muscle memory:** nano uses many Ctrl bindings; `Ctrl-T` is
  free here today. Revisit only if user testing shows real conflict, and update
  help/status in the same change.
- **Sidebar breadth:** full OS navigation (parent roots, Windows drives,
  unreadable dirs, large directories) is the largest source of edge cases.
  Lazy loading and a pure tree model keep it testable without a PTY.
- **Unsaved-changes prompt** adds a modal input/focus state; it must not leak
  keys into the buffer and needs snapshot tests.
- **Installer release assets:** `tools/install.sd` installs from the latest
  release tag (`v0.6.0`). New builds must publish all four target binaries and
  `SHA256SUMS`; macOS arm64 assets need the installer's ad-hoc signing step.
- **Save fidelity:** LF/CRLF and trailing-newline state are preserved for
  ordinary LF/CRLF files; mixed line endings collapse to CRLF. Windows
  drive/UNC roots work through path normalization and the `g` root picker;
  legacy non-VT consoles are unsupported.
- **File operations:** recursive delete/copy use Seed `fs` helpers only; copy
  dereferences symlinks and stops at depth 32, and failed copies are not
  rolled back. Delete unlinks non-directory entries first, protecting against
  symlinked directory escape.
- **Runtime/editor limits:** Linux catches HUP/INT/TERM/ABRT/SIGSEGV/SIGBUS
  via signalfd; macOS/Windows restore terminal state through a surviving
  supervisor parent (macOS fork/kqueue, Windows console-mode snapshot +
  worker). Failures inside the supervisor itself still lack a C callback
  handler; legacy non-VT Windows consoles are refused cleanly; no
  regex/case-folding search, single replace, undo word grouping, tabs or
  system clipboard. Copy/delete operations are not transactional.

## 9. Acceptance scenarios

1. `nib notes.md` opens the buffer, sidebar hidden; `Ctrl-T` shows the sidebar
   focused on the parent directory with `notes.md` highlighted; toggling again
   returns focus to the editor at the same row/column, selection intact.
2. In the sidebar, arrows move the selection, `Right`/`Enter` expand a folder,
   `Left` collapses or ascends, and expanding a directory with many entries
   keeps the selection visible via scrolling.
3. `Enter` on another file opens it, keeps the sidebar visible and focuses the
   editor; with unsaved changes, the editor asks `Save / Discard / Cancel`
   before replacing the buffer.
4. `Esc` switches focus between sidebar and editor without closing the sidebar;
   the status bar shows the focused pane's keys; `Ctrl-G` lists them.
5. On a 40-column terminal, opening the sidebar shows the tree full-body;
   hiding it restores the editor; resizing wider splits the body again without
   losing buffer, cursor or tree selection.
6. An unreadable directory or missing file reports an error in the status area
   and leaves buffer/tree usable.
7. Saving a CRLF file on Windows keeps CRLF and the original trailing-newline
   state; exiting with dirty changes prompts instead of discarding.
8. `install.sd --link-dir ~/.local/bin` makes `nib --version` work from a
   fresh shell; a checksum mismatch aborts without replacing the previous
   binary.
