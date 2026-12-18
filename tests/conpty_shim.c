// Tiny Win32 bridge for the Seed ConPTY smokes. Seed's extern ABI supports at
// most six integer/pointer arguments and no C structs by value, so the three
// calls that need more (CreatePseudoConsole's COORD, UpdateProcThreadAttribute's
// seven arguments and CreateProcessW's ten) live here. Everything else in the
// scripts is direct Seed FFI.

#define WIN32_LEAN_AND_MEAN
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <stdlib.h>

#ifndef PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE
#define PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE 0x00020016
#endif

typedef HRESULT (WINAPI *NibCreatePseudoConsole)(COORD, HANDLE, HANDLE,
                                                 DWORD, void **);

__declspec(dllexport) int nib_conpty_create(int cols, int rows,
                                            long long in_handle,
                                            long long out_handle,
                                            void *pseudo_out) {
  HMODULE kernel = GetModuleHandleW(L"kernel32.dll");
  if (!kernel) { return (int)HRESULT_FROM_WIN32(GetLastError()); }
  NibCreatePseudoConsole create =
    (NibCreatePseudoConsole)GetProcAddress(kernel, "CreatePseudoConsole");
  if (!create) { return (int)HRESULT_FROM_WIN32(ERROR_PROC_NOT_FOUND); }
  COORD size = {(SHORT)cols, (SHORT)rows};
  HRESULT hr = create(size, (HANDLE)in_handle, (HANDLE)out_handle, 0,
                      (void **)pseudo_out);
  return (int)hr;
}

__declspec(dllexport) int nib_conpty_pseudo_attr(void *attrs,
                                                 long long pseudo) {
  HANDLE value = (HANDLE)pseudo;
  if (!UpdateProcThreadAttribute(attrs, 0,
                                 PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE,
                                 &value, sizeof(value), NULL, NULL)) {
    return (int)GetLastError();
  }
  return 0;
}

__declspec(dllexport) int nib_conpty_spawn(const char *cmd_utf8,
                                           void *startup, void *pi,
                                           int inherit) {
  int count = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, cmd_utf8,
                                  -1, NULL, 0);
  if (count <= 0) { return -1; }
  wchar_t *wide = (wchar_t *)malloc((size_t)count * sizeof(wchar_t));
  if (!wide) { return -2; }
  if (MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, cmd_utf8, -1,
                          wide, count) <= 0) {
    free(wide);
    return -3;
  }
  BOOL ok = CreateProcessW(NULL, wide, NULL, NULL,
                           inherit ? TRUE : FALSE,
                           0, NULL, NULL,
                           (STARTUPINFOW *)startup,
                           (PROCESS_INFORMATION *)pi);
  int error = ok ? 0 : (int)GetLastError();
  free(wide);
  return error;
}
