#!/usr/bin/env python3
"""Windows ConPTY smoke for nib.

Usage: conpty_test.py <binary.exe>
Spawns the editor on a temporary file, types X/Ctrl-S/Ctrl-X through a real
pseudo console, checks the saved file, the screen and console restoration.
"""
import ctypes
from ctypes import wintypes
import os
import re
import sys
import tempfile
import time

k32 = ctypes.WinDLL("kernel32", use_last_error=True)

STD_INPUT_HANDLE = -10
STD_OUTPUT_HANDLE = -11
STD_ERROR_HANDLE = -12
PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE = 0x00020016
EXTENDED_STARTUPINFO_PRESENT = 0x00000400
WAIT_OBJECT_0 = 0
WAIT_TIMEOUT = 258
ERROR_NO_DATA = 232
ERROR_BROKEN_PIPE = 109
ERROR_INSUFFICIENT_BUFFER = 122

ANSI = re.compile(rb"\x1b\[[0-9;?]*[A-Za-z]")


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
        if i + 1 >= len(data) or data[i + 1] != 0x5B:
            i += 2
            continue
        j = i + 2
        private = False
        if j < len(data) and data[j] == 0x3F:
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
                row = min(rows - 1, max(0, int(p0 or "1") - 1))
                col = min(cols - 1, max(0, int(p1 or "1") - 1))
        i = j + 1
    return ["".join(line) for line in grid]


class SECURITY_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("nLength", wintypes.DWORD),
                ("lpSecurityDescriptor", ctypes.c_void_p),
                ("bInheritHandle", wintypes.BOOL)]


class COORD(ctypes.Structure):
    _fields_ = [("X", wintypes.SHORT), ("Y", wintypes.SHORT)]


class STARTUPINFOW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR),
        ("lpDesktop", wintypes.LPWSTR), ("lpTitle", wintypes.LPWSTR),
        ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
        ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD),
        ("dwXCountChars", wintypes.DWORD), ("dwYCountChars", wintypes.DWORD),
        ("dwFillAttribute", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
        ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD),
        ("lpReserved2", ctypes.POINTER(ctypes.c_byte)),
        ("hStdInput", wintypes.HANDLE), ("hStdOutput", wintypes.HANDLE),
        ("hStdError", wintypes.HANDLE),
    ]


class STARTUPINFOEXW(ctypes.Structure):
    _fields_ = [("StartupInfo", STARTUPINFOW), ("lpAttributeList", ctypes.c_void_p)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE),
        ("dwProcessId", wintypes.DWORD), ("dwThreadId", wintypes.DWORD),
    ]


k32.CreatePipe.argtypes = [ctypes.POINTER(wintypes.HANDLE),
                           ctypes.POINTER(wintypes.HANDLE),
                           ctypes.c_void_p, wintypes.DWORD]
k32.CreatePipe.restype = wintypes.BOOL
k32.CreatePseudoConsole.argtypes = [COORD, wintypes.HANDLE, wintypes.HANDLE,
                                    wintypes.DWORD,
                                    ctypes.POINTER(wintypes.HANDLE)]
k32.CreatePseudoConsole.restype = ctypes.c_long
k32.WriteFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                          ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
k32.WriteFile.restype = wintypes.BOOL
k32.ReadFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                         ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
k32.ReadFile.restype = wintypes.BOOL
k32.PeekNamedPipe.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                              ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD),
                              ctypes.c_void_p]
k32.PeekNamedPipe.restype = wintypes.BOOL
k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
k32.WaitForSingleObject.restype = wintypes.DWORD
k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
k32.GetExitCodeProcess.restype = wintypes.BOOL
k32.InitializeProcThreadAttributeList.argtypes = [ctypes.c_void_p, wintypes.DWORD,
                                                  wintypes.DWORD,
                                                  ctypes.POINTER(wintypes.DWORD)]
k32.InitializeProcThreadAttributeList.restype = wintypes.BOOL
k32.UpdateProcThreadAttribute.argtypes = [ctypes.c_void_p, wintypes.DWORD,
                                          ctypes.c_void_p, ctypes.c_void_p,
                                          ctypes.c_size_t, ctypes.c_void_p,
                                          ctypes.c_void_p]
k32.UpdateProcThreadAttribute.restype = wintypes.BOOL
k32.GetStdHandle.argtypes = [wintypes.DWORD]
k32.GetStdHandle.restype = wintypes.HANDLE
k32.SetStdHandle.argtypes = [wintypes.DWORD, wintypes.HANDLE]
k32.SetStdHandle.restype = wintypes.BOOL
k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                            ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                            wintypes.HANDLE]
k32.CreateFileW.restype = wintypes.HANDLE
k32.CreateProcessW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p,
                               ctypes.c_void_p, wintypes.BOOL, wintypes.DWORD,
                               ctypes.c_void_p, wintypes.LPCWSTR,
                               ctypes.POINTER(STARTUPINFOW),
                               ctypes.POINTER(PROCESS_INFORMATION)]
k32.CreateProcessW.restype = wintypes.BOOL
k32.CloseHandle.argtypes = [wintypes.HANDLE]
k32.CloseHandle.restype = wintypes.BOOL


def check(ok, message):
    if not ok:
        raise RuntimeError(message + " (err=%d)" % ctypes.get_last_error())


def write_pipe(handle, data):
    written = wintypes.DWORD(0)
    ok = k32.WriteFile(handle, data, len(data), ctypes.byref(written), None)
    check(ok, "WriteFile failed: %d" % ctypes.get_last_error())


def drain(handle, seconds):
    out = b""
    end = time.time() + seconds
    while time.time() < end:
        available = wintypes.DWORD(0)
        ok = k32.PeekNamedPipe(handle, None, 0, None, ctypes.byref(available), None)
        if not ok or available.value == 0:
            time.sleep(0.05)
            continue
        chunk = ctypes.create_string_buffer(available.value)
        read = wintypes.DWORD(0)
        ok = k32.ReadFile(handle, chunk, available.value, ctypes.byref(read), None)
        if not ok or read.value == 0:
            break
        out += chunk.raw[:read.value]
    return out


def main():
    binary = os.path.abspath(sys.argv[1])
    path = tempfile.mktemp(prefix="nib-win-", suffix=".txt")
    with open(path, "wb") as handle:
        handle.write(b"hello\n")

    in_read = wintypes.HANDLE()
    in_write = wintypes.HANDLE()
    out_read = wintypes.HANDLE()
    out_write = wintypes.HANDLE()
    sa = SECURITY_ATTRIBUTES()
    sa.nLength = ctypes.sizeof(SECURITY_ATTRIBUTES)
    sa.lpSecurityDescriptor = None
    sa.bInheritHandle = True
    check(k32.CreatePipe(ctypes.byref(in_read), ctypes.byref(in_write),
                         ctypes.byref(sa), 0), "input pipe failed")
    check(k32.CreatePipe(ctypes.byref(out_read), ctypes.byref(out_write),
                         ctypes.byref(sa), 0), "output pipe failed")

    size = COORD(60, 12)
    pseudo = wintypes.HANDLE()
    hr = k32.CreatePseudoConsole(size, in_read, out_write, 0,
                                ctypes.byref(pseudo))
    check(hr >= 0, "CreatePseudoConsole failed: HRESULT=%d" % hr)

    attr_size = wintypes.DWORD(0)
    k32.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(attr_size))
    attrs = ctypes.create_string_buffer(attr_size.value)
    check(k32.InitializeProcThreadAttributeList(attrs, 1, 0,
                                                ctypes.byref(attr_size)),
          "InitializeProcThreadAttributeList failed")
    check(k32.UpdateProcThreadAttribute(attrs, 0,
                                        PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE,
                                        ctypes.byref(pseudo),
                                        ctypes.sizeof(pseudo), None, None),
          "UpdateProcThreadAttribute failed")

    si = STARTUPINFOEXW()
    si.StartupInfo.cb = ctypes.sizeof(STARTUPINFOEXW)
    si.StartupInfo.dwFlags = 0x00000100  # STARTF_USESTDHANDLES
    si.StartupInfo.hStdInput = in_read
    si.StartupInfo.hStdOutput = out_write
    si.StartupInfo.hStdError = out_write
    si.lpAttributeList = ctypes.cast(attrs, ctypes.c_void_p)
    pi = PROCESS_INFORMATION()
    cmd = ctypes.create_unicode_buffer('"%s" "%s"' % (binary, path))
    created = k32.CreateProcessW(None, cmd, None, None, True,
                                 EXTENDED_STARTUPINFO_PRESENT, None, None,
                                 ctypes.byref(si.StartupInfo), ctypes.byref(pi))
    check(created, "CreateProcessW failed: %d" % ctypes.get_last_error())

    out = drain(out_read, 1.0)
    write_pipe(in_write, b"X")
    out += drain(out_read, 0.5)
    write_pipe(in_write, b"\x13")
    out += drain(out_read, 0.5)
    write_pipe(in_write, b"\x18")
    out += drain(out_read, 1.0)

    wait = k32.WaitForSingleObject(pi.hProcess, 5000)
    check(wait == WAIT_OBJECT_0, "editor did not exit")
    code = wintypes.DWORD(0)
    check(k32.GetExitCodeProcess(pi.hProcess, ctypes.byref(code)), "exit code failed")
    out += drain(out_read, 0.3)

    plain = ANSI.sub(b"", out).decode(errors="replace")
    screen = render(out, 12, 60)
    saved = open(path, "rb").read()
    ok = True

    def expect(condition, message):
        nonlocal ok
        if not condition:
            print("FAIL: " + message)
            ok = False

    expect("nib" in plain, "header missing: %r" % plain[:200])
    expect("Xhello" in screen[1], "typed text missing: %r" % screen[1])
    expect(b"Xhello\n" == saved, "saved file mismatch: %r" % saved)
    expect(b"\x1b[?1049h" in out and b"\x1b[?1049l" in out,
           "alternate screen was not restored")
    expect(b"\x1b[?25l" in out and b"\x1b[?25h" in out,
           "cursor was not restored")
    expect(code.value == 0, "clean exit expected, got %d" % code.value)

    k32.CloseHandle(pseudo)
    k32.CloseHandle(pi.hThread)
    k32.CloseHandle(pi.hProcess)
    for handle in (in_read, in_write, out_read, out_write):
        k32.CloseHandle(handle)
    os.unlink(path)
    if not sidebar_case(binary):
        ok = False
    print("conpty_test: ok" if ok else "conpty_test: FAILED")
    sys.exit(0 if ok else 1)


def sidebar_case(binary):
    """ConPTY sidebar smoke: Ctrl-T, expand, open nested file, hide, quit."""
    root = tempfile.mkdtemp(prefix="nib-win-tree-")
    os.mkdir(os.path.join(root, "sub"))
    for rel, data in (("a.txt", b"A"), ("b.txt", b"B"),
                      (os.path.join("sub", "c.txt"), b"C")):
        with open(os.path.join(root, rel), "wb") as handle:
            handle.write(data)
    path = os.path.join(root, "a.txt")

    in_read = wintypes.HANDLE()
    in_write = wintypes.HANDLE()
    out_read = wintypes.HANDLE()
    out_write = wintypes.HANDLE()
    sa = SECURITY_ATTRIBUTES()
    sa.nLength = ctypes.sizeof(SECURITY_ATTRIBUTES)
    sa.lpSecurityDescriptor = None
    sa.bInheritHandle = True
    check(k32.CreatePipe(ctypes.byref(in_read), ctypes.byref(in_write),
                         ctypes.byref(sa), 0), "input pipe failed")
    check(k32.CreatePipe(ctypes.byref(out_read), ctypes.byref(out_write),
                         ctypes.byref(sa), 0), "output pipe failed")
    size = COORD(60, 12)
    pseudo = wintypes.HANDLE()
    hr = k32.CreatePseudoConsole(size, in_read, out_write, 0,
                                ctypes.byref(pseudo))
    check(hr >= 0, "CreatePseudoConsole failed: HRESULT=%d" % hr)
    attr_size = wintypes.DWORD(0)
    k32.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(attr_size))
    attrs = ctypes.create_string_buffer(attr_size.value)
    check(k32.InitializeProcThreadAttributeList(attrs, 1, 0,
                                                ctypes.byref(attr_size)),
          "InitializeProcThreadAttributeList failed")
    check(k32.UpdateProcThreadAttribute(attrs, 0,
                                        PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE,
                                        ctypes.byref(pseudo),
                                        ctypes.sizeof(pseudo), None, None),
          "UpdateProcThreadAttribute failed")
    si = STARTUPINFOEXW()
    si.StartupInfo.cb = ctypes.sizeof(STARTUPINFOEXW)
    si.StartupInfo.dwFlags = 0x00000100
    si.StartupInfo.hStdInput = in_read
    si.StartupInfo.hStdOutput = out_write
    si.StartupInfo.hStdError = out_write
    si.lpAttributeList = ctypes.cast(attrs, ctypes.c_void_p)
    pi = PROCESS_INFORMATION()
    cmd = ctypes.create_unicode_buffer('"%s" "%s"' % (binary, path))
    created = k32.CreateProcessW(None, cmd, None, None, True,
                                 EXTENDED_STARTUPINFO_PRESENT, None, None,
                                 ctypes.byref(si.StartupInfo), ctypes.byref(pi))
    check(created, "CreateProcessW failed: %d" % ctypes.get_last_error())

    out = drain(out_read, 1.0)

    def send(data):
        nonlocal out
        write_pipe(in_write, data)
        out += drain(out_read, 0.4)

    def lines():
        return [line.rstrip() for line in render(out, 12, 60)]

    ok = True

    def expect(condition, message):
        nonlocal ok
        if not condition:
            print("FAIL: " + message)
            ok = False

    send(b"\x14")
    screen = lines()
    expect(any("Explorer" in line for line in screen), "sidebar status missing")
    expect(any("> sub" in line for line in screen), "sidebar tree missing")
    send(b"\x1b[A")
    send(b"\x1b[C")
    screen = lines()
    expect(any("v sub" in line for line in screen), "expanded folder missing")
    send(b"\x1b[B")
    screen = lines()
    expect(any("c.txt" in line for line in screen), "nested file missing")
    send(b"\r")
    screen = lines()
    expect(any("1 C" in line for line in screen), "opened file not rendered: %r" % screen[1])
    send(b"\x14")
    screen = lines()
    expect("1 C" in screen[1], "editor not full width: %r" % screen[1])
    send(b"\x18")
    wait = k32.WaitForSingleObject(pi.hProcess, 5000)
    expect(wait == WAIT_OBJECT_0, "sidebar run did not exit")
    code = wintypes.DWORD(0)
    k32.GetExitCodeProcess(pi.hProcess, ctypes.byref(code))
    out += drain(out_read, 0.4)
    expect(code.value == 0, "sidebar exit code %d" % code.value)
    expect(b"\x1b[?1049l" in out, "sidebar run did not restore terminal")

    k32.CloseHandle(pseudo)
    k32.CloseHandle(pi.hThread)
    k32.CloseHandle(pi.hProcess)
    for handle in (in_read, in_write, out_read, out_write):
        k32.CloseHandle(handle)
    for rel in ("a.txt", "b.txt", os.path.join("sub", "c.txt")):
        os.unlink(os.path.join(root, rel))
    os.rmdir(os.path.join(root, "sub"))
    os.rmdir(root)
    return ok


if __name__ == "__main__":
    main()
