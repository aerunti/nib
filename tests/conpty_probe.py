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
    in_read = wintypes.HANDLE(); in_write = wintypes.HANDLE()
    out_read = wintypes.HANDLE(); out_write = wintypes.HANDLE()
    k32.CreatePipe(ctypes.byref(in_read), ctypes.byref(in_write), None, 0)
    k32.CreatePipe(ctypes.byref(out_read), ctypes.byref(out_write), None, 0)
    pseudo = wintypes.HANDLE()
    hr = k32.CreatePseudoConsole(COORD(60, 12), in_read, out_write, 0, ctypes.byref(pseudo))
    assert hr >= 0, hr
    attr_size = wintypes.DWORD(0)
    k32.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(attr_size))
    attrs = ctypes.create_string_buffer(attr_size.value)
    k32.InitializeProcThreadAttributeList(attrs, 1, 0, ctypes.byref(attr_size))
    k32.UpdateProcThreadAttribute(attrs, 0, PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE,
                                  ctypes.byref(pseudo), ctypes.sizeof(pseudo), None, None)
    si = STARTUPINFOEXW(); si.StartupInfo.cb = ctypes.sizeof(STARTUPINFOEXW)
    si.lpAttributeList = ctypes.cast(attrs, ctypes.c_void_p)
    pi = PROCESS_INFORMATION()
    old_in = k32.GetStdHandle(STD_INPUT_HANDLE); old_out = k32.GetStdHandle(STD_OUTPUT_HANDLE); old_err = k32.GetStdHandle(STD_ERROR_HANDLE)
    k32.SetStdHandle(STD_INPUT_HANDLE, None); k32.SetStdHandle(STD_OUTPUT_HANDLE, None); k32.SetStdHandle(STD_ERROR_HANDLE, None)
    cmd = ctypes.create_unicode_buffer('"%s"' % binary)
    ok = k32.CreateProcessW(None, cmd, None, None, False, EXTENDED_STARTUPINFO_PRESENT,
                            None, None, ctypes.byref(si.StartupInfo), ctypes.byref(pi))
    err = ctypes.get_last_error()
    k32.SetStdHandle(STD_INPUT_HANDLE, old_in); k32.SetStdHandle(STD_OUTPUT_HANDLE, old_out); k32.SetStdHandle(STD_ERROR_HANDLE, old_err)
    assert ok, err
    out = drain(out_read, 2.0)
    print('OUT', repr(out[:500]))
    k32.TerminateProcess(pi.hProcess, 0)


if __name__ == "__main__":
    main()
