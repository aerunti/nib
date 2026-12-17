#!/usr/bin/env python3
"""PTY smoke for nib: real raw mode, input, save, restore.

Usage: pty_test.py <binary>
The editor is opened on a temporary file containing "hello\\n". The probe
types X, Ctrl-S and Ctrl-X, checks the saved file, replays the ANSI frames
into a small virtual screen and checks the terminal was restored.
Linux/macOS PTY only; Windows needs a ConPTY gate.
"""
import fcntl
import os
import pty
import select
import signal
import struct
import sys
import tempfile
import termios
import time


def render(data, rows, cols):
    grid = [[" "] * cols for _ in range(rows)]
    row = col = 0
    i = 0
    while i < len(data):
        if data[i] != 0x1B:
            grid[row][col] = chr(data[i])
            col += 1
            if col >= cols:
                col = 0
            i += 1
            continue
        if i + 1 >= len(data):
            break
        if data[i + 1] != 0x5B:  # '['
            i += 2
            continue
        j = i + 2
        private = False
        if j < len(data) and data[j] == 0x3F:  # '?'
            private = True
            j += 1
        start = j
        while j < len(data) and not (0x40 <= data[j] <= 0x7E):
            j += 1
        if j >= len(data):
            break
        params = data[start:j].decode("ascii", "replace")
        final = chr(data[j])
        if not private:
            if final == "J":
                grid = [[" "] * cols for _ in range(rows)]
            elif final in ("H", "f"):
                parts = params.split(";")
                p0 = parts[0] if parts else "1"
                p1 = parts[1] if len(parts) > 1 else "1"
                row = max(0, int(p0 or "1") - 1)
                col = max(0, int(p1 or "1") - 1)
                row = min(row, rows - 1)
                col = min(col, cols - 1)
        i = j + 1
    return ["".join(line) for line in grid]


def main():
    binary = os.path.abspath(sys.argv[1])
    path = tempfile.mktemp(prefix="nib-", suffix=".txt")
    with open(path, "wb") as handle:
        handle.write(b"hello\n")

    rows, cols = 12, 60
    winsize = struct.pack("HHHH", rows, cols, 0, 0)
    pid, fd = pty.fork()
    if pid == 0:
        fcntl.ioctl(0, termios.TIOCSWINSZ, winsize)
        os.execv(binary, [binary, path])
    fcntl.ioctl(fd, termios.TIOCSWINSZ, winsize)

    out = b""

    def drain(seconds):
        nonlocal out
        end = time.time() + seconds
        while time.time() < end:
            ready, _, _ = select.select([fd], [], [], 0.1)
            if not ready:
                continue
            try:
                data = os.read(fd, 4096)
            except OSError:
                break
            if not data:
                break
            out += data

    drain(1.0)
    os.write(fd, b"X")
    drain(0.5)
    os.write(fd, b"\x13")  # Ctrl-S
    drain(0.5)
    os.write(fd, b"\x18")  # Ctrl-X
    drain(1.0)
    _, status = os.waitpid(pid, 0)

    screen = render(out, rows, cols)
    saved = open(path, "rb").read()
    ok = True

    def check(condition, message):
        nonlocal ok
        if not condition:
            print("FAIL: " + message)
            ok = False

    check("nib" in screen[0], "header was not rendered")
    check("Xhello" in screen[1], "typed text missing from row 1: %r" % screen[1])
    check(b"Xhello\n" == saved, "saved file mismatch: %r" % saved)
    check(b"\x1b[?1049h" in out, "alternate screen was not entered")
    check(b"\x1b[?1049l" in out, "alternate screen was not left")
    check(b"\x1b[?25l" in out and b"\x1b[?25h" in out, "cursor not hidden/restored")
    check(not os.WIFSIGNALED(status), "editor was killed by a signal")

    os.unlink(path)
    if not sigterm_case(binary):
        ok = False
    if not abort_case(binary, "--abort"):
        ok = False
    # Synchronous fault guard is implemented via signalfd on Linux only;
    # macOS kqueue EVFILT_SIGNAL does not receive hardware faults.
    if sys.platform.startswith("linux"):
        if not abort_case(binary, "--segv"):
            ok = False
        if not abort_case(binary, "--bus"):
            ok = False
    if not feature_case(binary):
        ok = False
    if not sidebar_case(binary):
        ok = False
    print("pty_test: ok" if ok else "pty_test: FAILED")
    sys.exit(0 if ok else 1)


def feature_case(binary):
    """Exercise everyday editing keys through a real PTY and check the screen."""
    path = tempfile.mktemp(prefix="nib-feat-", suffix=".txt")
    with open(path, "wb") as handle:
        handle.write(b"abcdef\nsecond\n")
    rows, cols = 12, 60
    winsize = struct.pack("HHHH", rows, cols, 0, 0)
    pid, fd = pty.fork()
    if pid == 0:
        fcntl.ioctl(0, termios.TIOCSWINSZ, winsize)
        os.execv(binary, [binary, path])
    fcntl.ioctl(fd, termios.TIOCSWINSZ, winsize)
    out = b""

    def drain(seconds):
        nonlocal out
        end = time.time() + seconds
        while time.time() < end:
            ready, _, _ = select.select([fd], [], [], 0.05)
            if not ready:
                continue
            try:
                data = os.read(fd, 4096)
            except OSError:
                break
            if not data:
                break
            out += data

    def send(data):
        os.write(fd, data)
        drain(0.15)

    def lines():
        return [line.rstrip() for line in render(out, rows, cols)]

    drain(0.5)
    ok = True

    def check(condition, message):
        nonlocal ok
        if not condition:
            print("FAIL: " + message)
            ok = False

    # Backspace at end must erase both the model and the stale screen cell.
    send(b"\x1b[F")
    send(b"\x7f")
    check(lines()[1] == "1 abcde", "backspace screen: %r" % lines()[1])
    # Delete at end of line joins the next line and clears the old row.
    send(b"\x1b[3~")
    check(lines()[1] == "1 abcdesecond", "delete join: %r" % lines()[1])
    check(lines()[2] == "", "delete clears old second row: %r" % lines()[2])
    # Home, arrows, delete in the middle, backspace, typing and Enter.
    send(b"\x1b[H")
    send(b"\x1b[C")
    send(b"\x1b[C")
    send(b"\x1b[3~")
    send(b"\x7f")
    send(b"XY")
    send(b"\r")
    send(b"e")
    check(lines()[1] == "1 aXY", "after split row 1: %r" % lines()[1])
    check(lines()[2] == "2 edesecond", "after split row 2: %r" % lines()[2])
    # Selection, copy, paste and replacing a selection.
    send(b"\x1b[A")
    send(b"\x1b[H")
    send(b"\x1b[C")
    send(b"\x1b[1;2C")
    send(b"\x1b[1;2C")
    send(b"\x03")
    send(b"\x1b[F")
    send(b"\x16")
    check(lines()[1] == "1 aXYXY", "paste row 1: %r" % lines()[1])
    send(b"\x1b[1;2D")
    send(b"\x1b[1;2D")
    send(b"Z")
    check(lines()[1] == "1 aXYZ", "selection replace: %r" % lines()[1])
    # Help overlay toggles.
    send(b"\x07")
    check(any("HELP" in line for line in lines()), "help overlay visible")
    send(b"\x07")
    check(not any("HELP" in line for line in lines()), "help overlay closes")
    # Save and quit.
    send(b"\x13")
    send(b"\x18")
    drain(0.4)
    _, status = os.waitpid(pid, 0)
    check(os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0, "clean exit")
    saved = open(path, "rb").read()
    check(saved == b"aXYZ\nedesecond\n", "saved file: %r" % saved)
    os.unlink(path)
    return ok


def abort_case(binary, flag="--abort"):
    """Fatal signal path is caught through signalfd/EVFILT_SIGNAL and restored."""
    pid, fd = pty.fork()
    if pid == 0:
        fcntl.ioctl(0, termios.TIOCSWINSZ,
                    struct.pack("HHHH", 12, 60, 0, 0))
        os.execv(binary, [binary, flag])
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 12, 60, 0, 0))
    out = b""

    def drain(seconds):
        nonlocal out
        end = time.time() + seconds
        while time.time() < end:
            ready, _, _ = select.select([fd], [], [], 0.1)
            if not ready:
                continue
            try:
                data = os.read(fd, 4096)
            except OSError:
                break
            if not data:
                break
            out += data

    drain(2.0)
    status = 0
    for _ in range(20):
        done, result = os.waitpid(pid, os.WNOHANG)
        if done:
            status = result
            break
        time.sleep(0.1)
    else:
        os.kill(pid, signal.SIGKILL)
        _, status = os.waitpid(pid, 0)

    ok = True
    if not os.WIFEXITED(status) or os.WEXITSTATUS(status) != 0:
        print("FAIL: %s did not produce a clean exit: %r" % (flag, status))
        ok = False
    if b"\x1b[?1049h" not in out or b"\x1b[?1049l" not in out:
        print("FAIL: alt screen was not restored after %s" % flag)
        ok = False
    if b"\x1b[?25l" not in out or b"\x1b[?25h" not in out:
        print("FAIL: cursor was not restored after %s" % flag)
        ok = False
    return ok


def sigterm_case(binary):
    """SIGTERM must be observed through signalfd and restore the terminal."""
    path = tempfile.mktemp(prefix="nib-sig-", suffix=".txt")
    with open(path, "wb") as handle:
        handle.write(b"keep\n")
    winsize = struct.pack("HHHH", 12, 60, 0, 0)
    pid, fd = pty.fork()
    if pid == 0:
        fcntl.ioctl(0, termios.TIOCSWINSZ, winsize)
        os.execv(binary, [binary, path])
    fcntl.ioctl(fd, termios.TIOCSWINSZ, winsize)
    out = b""

    def drain(seconds):
        nonlocal out
        end = time.time() + seconds
        while time.time() < end:
            ready, _, _ = select.select([fd], [], [], 0.1)
            if not ready:
                continue
            try:
                data = os.read(fd, 4096)
            except OSError:
                break
            if not data:
                break
            out += data

    drain(0.8)
    os.kill(pid, signal.SIGTERM)
    drain(1.2)
    status = 0
    for _ in range(20):
        done, result = os.waitpid(pid, os.WNOHANG)
        if done:
            status = result
            break
        time.sleep(0.1)
    else:
        os.kill(pid, signal.SIGKILL)
        _, status = os.waitpid(pid, 0)

    ok = True
    if not os.WIFEXITED(status) or os.WEXITSTATUS(status) != 0:
        print("FAIL: SIGTERM did not produce a clean exit: %r" % status)
        ok = False
    if b"\x1b[?1049h" not in out or b"\x1b[?1049l" not in out:
        print("FAIL: alt screen was not restored after SIGTERM")
        ok = False
    if b"\x1b[?25l" not in out or b"\x1b[?25h" not in out:
        print("FAIL: cursor was not restored after SIGTERM")
        ok = False
    if open(path, "rb").read() != b"keep\n":
        print("FAIL: file changed during SIGTERM")
        ok = False
    os.unlink(path)
    return ok


def sidebar_case(binary):
    """Ctrl-T sidebar: expand a folder, open a nested file, hide and quit."""
    root = tempfile.mkdtemp(prefix="nib-tree-")
    os.mkdir(os.path.join(root, "sub"))
    for rel, data in (("a.txt", b"A"), ("b.txt", b"B"),
                      (os.path.join("sub", "c.txt"), b"C")):
        with open(os.path.join(root, rel), "wb") as handle:
            handle.write(data)
    path = os.path.join(root, "a.txt")
    rows, cols = 12, 60
    winsize = struct.pack("HHHH", rows, cols, 0, 0)
    pid, fd = pty.fork()
    if pid == 0:
        fcntl.ioctl(0, termios.TIOCSWINSZ, winsize)
        os.execv(binary, [binary, path])
    fcntl.ioctl(fd, termios.TIOCSWINSZ, winsize)
    out = b""

    def drain(seconds):
        nonlocal out
        end = time.time() + seconds
        while time.time() < end:
            ready, _, _ = select.select([fd], [], [], 0.05)
            if not ready:
                continue
            try:
                data = os.read(fd, 4096)
            except OSError:
                break
            if not data:
                break
            out += data

    def send(data):
        os.write(fd, data)
        drain(0.3)

    def lines():
        return [line.rstrip() for line in render(out, rows, cols)]

    drain(1.0)
    ok = True

    def check(condition, message):
        nonlocal ok
        if not condition:
            print("FAIL: " + message)
            ok = False

    send(b"\x14")  # Ctrl-T show sidebar
    screen = lines()
    check(any("Explorer" in line for line in screen), "sidebar status missing")
    check(any("> sub" in line for line in screen), "tree root missing")
    send(b"\x1b[A")  # Up: sub is selected
    send(b"\x1b[C")  # Right: expand sub
    screen = lines()
    check(any("v sub" in line for line in screen), "expanded folder marker missing")
    send(b"\x1b[B")  # Down: c.txt
    screen = lines()
    check(any("c.txt" in line for line in screen), "nested file row missing")
    send(b"\r")  # Enter: open c.txt
    screen = lines()
    check(any("1 C" in line for line in screen), "opened file not rendered")
    check("C" in open(os.path.join(root, "sub", "c.txt")).read(), "tree file changed")
    send(b"\x14")  # Ctrl-T hide sidebar
    screen = lines()
    check("1 C" in screen[1], "editor did not take full width: %r" % screen[1])
    send(b"\x18")  # Ctrl-X quit clean
    drain(0.6)
    _, status = os.waitpid(pid, 0)
    check(not os.WIFSIGNALED(status), "sidebar run killed by signal")
    check(b"\x1b[?1049l" in out, "sidebar run did not restore terminal")

    for rel in (("a.txt",), ("b.txt",), ("sub", "c.txt")):
        os.unlink(os.path.join(root, *rel))
    os.rmdir(os.path.join(root, "sub"))
    os.rmdir(root)
    return ok


if __name__ == "__main__":
    main()
