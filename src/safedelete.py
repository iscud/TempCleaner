from __future__ import annotations

import ctypes
import os
import stat
from contextlib import contextmanager
from ctypes import wintypes

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
_userenv = ctypes.WinDLL("userenv", use_last_error=True)

_kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
    wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
]
_kernel32.CreateFileW.restype = wintypes.HANDLE
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.GetFinalPathNameByHandleW.argtypes = [
    wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD,
]
_kernel32.GetFileInformationByHandleEx.argtypes = [
    wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD,
]
_kernel32.SetFileInformationByHandle.argtypes = [
    wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD,
]
_kernel32.GetLongPathNameW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
_kernel32.GetSystemWindowsDirectoryW.argtypes = [wintypes.LPWSTR, wintypes.UINT]
_kernel32.GetCurrentProcess.restype = wintypes.HANDLE
_advapi32.OpenProcessToken.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE),
]
_userenv.GetUserProfileDirectoryW.argtypes = [
    wintypes.HANDLE, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD),
]

_DELETE = 0x00010000
_READ_ATTRIBUTES = 0x0080
_WRITE_ATTRIBUTES = 0x0100
_SHARE_ALL = 7
_OPEN_EXISTING = 3
_BACKUP_SEMANTICS = 0x02000000
_OPEN_REPARSE_POINT = 0x00200000
_TOKEN_QUERY = 0x0008
_BASIC_INFO = 0
_DISPOSITION_INFO = 4
_ATTRIBUTE_TAG_INFO = 9
_BUFFER = 32768


class _BasicInfo(ctypes.Structure):
    _fields_ = [("times", ctypes.c_longlong * 4), ("attributes", wintypes.DWORD)]


class _AttributeTagInfo(ctypes.Structure):
    _fields_ = [("attributes", wintypes.DWORD), ("tag", wintypes.DWORD)]


class UnsafePathError(OSError):
    pass


def _error() -> OSError:
    return ctypes.WinError(ctypes.get_last_error())


@contextmanager
def _opened(path: str, access: int, share: int):
    handle = _kernel32.CreateFileW(
        path, access, share, None, _OPEN_EXISTING,
        _BACKUP_SEMANTICS | _OPEN_REPARSE_POINT, None,
    )
    if handle == wintypes.HANDLE(-1).value:
        raise _error()
    try:
        yield handle
    finally:
        _kernel32.CloseHandle(handle)


def _real_path(handle: int) -> str:
    buffer = ctypes.create_unicode_buffer(_BUFFER)
    size = _kernel32.GetFinalPathNameByHandleW(handle, buffer, _BUFFER, 0)
    if not 0 < size < _BUFFER:
        raise _error()
    return buffer.value


def _attributes(handle: int) -> int:
    info = _AttributeTagInfo()
    if not _kernel32.GetFileInformationByHandleEx(
            handle, _ATTRIBUTE_TAG_INFO, ctypes.byref(info), ctypes.sizeof(info)):
        raise _error()
    return info.attributes


def _set(handle: int, kind: int, info) -> None:
    if not _kernel32.SetFileInformationByHandle(
            handle, kind, ctypes.byref(info), ctypes.sizeof(info)):
        raise _error()


def _verify(handle: int, path: str) -> int:
    attributes = _attributes(handle)
    if attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise UnsafePathError(f"is a link: {path}")
    if os.path.normcase(_real_path(handle)) != os.path.normcase(long_path(path)):
        raise UnsafePathError(f"leads somewhere else: {path}")
    return attributes


def long_path(path: str) -> str:
    path = os.path.abspath(path)
    return path if path.startswith("\\\\") else "\\\\?\\" + path


def full_name(path: str) -> str:
    path = os.path.abspath(path)
    buffer = ctypes.create_unicode_buffer(_BUFFER)
    size = _kernel32.GetLongPathNameW(path, buffer, _BUFFER)
    return buffer.value if 0 < size < _BUFFER else path


def is_direct(path: str) -> bool:
    try:
        with _opened(long_path(path), _READ_ATTRIBUTES, _SHARE_ALL) as handle:
            _verify(handle, path)
    except OSError:
        return False
    return True


def delete(path: str) -> None:
    access = _DELETE | _READ_ATTRIBUTES
    with _opened(long_path(path), access, 0) as handle:
        read_only = _verify(handle, path) & stat.FILE_ATTRIBUTE_READONLY
        if not read_only:
            _set(handle, _DISPOSITION_INFO, ctypes.c_ubyte(1))
            return
    with _opened(long_path(path), access | _WRITE_ATTRIBUTES, 0) as handle:
        attributes = _verify(handle, path)
        info = _BasicInfo()
        info.attributes = (attributes & ~stat.FILE_ATTRIBUTE_READONLY
                           or stat.FILE_ATTRIBUTE_NORMAL)
        _set(handle, _BASIC_INFO, info)
        _set(handle, _DISPOSITION_INFO, ctypes.c_ubyte(1))


def windows_dir() -> str:
    buffer = ctypes.create_unicode_buffer(_BUFFER)
    if not _kernel32.GetSystemWindowsDirectoryW(buffer, _BUFFER):
        raise _error()
    return buffer.value


def profile_dir() -> str:
    token = wintypes.HANDLE()
    if not _advapi32.OpenProcessToken(
            _kernel32.GetCurrentProcess(), _TOKEN_QUERY, ctypes.byref(token)):
        raise _error()
    try:
        buffer = ctypes.create_unicode_buffer(_BUFFER)
        size = wintypes.DWORD(_BUFFER)
        if not _userenv.GetUserProfileDirectoryW(token, buffer, ctypes.byref(size)):
            raise _error()
        return buffer.value
    finally:
        _kernel32.CloseHandle(token)
