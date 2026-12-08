"""A-12 Windows handle-based resolution beneath authorized roots.

Windows has no openat. Each prefix of the requested path is opened in turn
with FILE_FLAG_OPEN_REPARSE_POINT (never follows junctions, symbolic links or
other reparse points) and kept open WITHOUT FILE_SHARE_DELETE, so no
component can be renamed, deleted or replaced while the operation runs. Any
component carrying FILE_ATTRIBUTE_REPARSE_POINT is refused. The final
handle's GetFinalPathNameByHandleW path must still lie beneath the root's own
final path (case-insensitive component comparison), which also covers drive
letter and UNC spellings.

STATUS: implemented without access to Windows on the authoring host; it must
pass the Windows joint acceptance before it may be reported as verified.
"""

from __future__ import annotations

import ctypes
import msvcrt
import ntpath
import os
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from ctypes import wintypes

from connector.local.secure_fs import AccessDenied, Grant

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x1
FILE_SHARE_WRITE = 0x2
OPEN_EXISTING = 3
OPEN_ALWAYS = 4
CREATE_NEW = 1
FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
FILE_ATTRIBUTE_DIRECTORY = 0x10
FILE_ATTRIBUTE_REPARSE_POINT = 0x400
INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value
ERROR_FILE_NOT_FOUND = 2
ERROR_PATH_NOT_FOUND = 3
ERROR_FILE_EXISTS = 80


class _ByHandleInfo(ctypes.Structure):
    _fields_ = [("dwFileAttributes", wintypes.DWORD), ("ftCreationTime", wintypes.FILETIME),
                ("ftLastAccessTime", wintypes.FILETIME), ("ftLastWriteTime", wintypes.FILETIME),
                ("dwVolumeSerialNumber", wintypes.DWORD), ("nFileSizeHigh", wintypes.DWORD),
                ("nFileSizeLow", wintypes.DWORD), ("nNumberOfLinks", wintypes.DWORD),
                ("nFileIndexHigh", wintypes.DWORD), ("nFileIndexLow", wintypes.DWORD)]


_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                             wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
_k32.CreateFileW.restype = wintypes.HANDLE
_k32.GetFileInformationByHandle.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ByHandleInfo)]
_k32.GetFileInformationByHandle.restype = wintypes.BOOL
_k32.GetFinalPathNameByHandleW.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
_k32.GetFinalPathNameByHandleW.restype = wintypes.DWORD
_k32.CloseHandle.argtypes = [wintypes.HANDLE]


def _open(path: str, *, access: int, disposition: int, directory: bool) -> int:
    flags = FILE_FLAG_OPEN_REPARSE_POINT | (FILE_FLAG_BACKUP_SEMANTICS if directory else 0)
    handle = _k32.CreateFileW(path, access, FILE_SHARE_READ | FILE_SHARE_WRITE, None, disposition, flags, None)
    if handle in (None, INVALID_HANDLE_VALUE):
        error = ctypes.get_last_error()
        if error in (ERROR_FILE_NOT_FOUND, ERROR_PATH_NOT_FOUND):
            raise FileNotFoundError(path)
        if error == ERROR_FILE_EXISTS:
            raise FileExistsError(path)
        raise AccessDenied(f"cannot open path (winerror {error})")
    return handle


def _info(handle: int) -> _ByHandleInfo:
    info = _ByHandleInfo()
    if not _k32.GetFileInformationByHandle(handle, ctypes.byref(info)):
        raise AccessDenied("cannot inspect handle")
    return info


def _final_path(handle: int) -> str:
    buffer = ctypes.create_unicode_buffer(32768)
    length = _k32.GetFinalPathNameByHandleW(handle, buffer, len(buffer), 0)
    if not length or length >= len(buffer):
        raise AccessDenied("cannot resolve final path")
    value = buffer.value
    if value.startswith("\\\\?\\UNC\\"):
        value = "\\\\" + value[8:]
    elif value.startswith("\\\\?\\"):
        value = value[4:]
    return value


def _components(path: str) -> list[str]:
    drive, rest = ntpath.splitdrive(path.replace("/", "\\"))
    parts = [p for p in rest.split("\\") if p not in ("", ".")]
    if any(p == ".." for p in parts) or "\x00" in path:
        raise AccessDenied("parent traversal is not allowed")
    return [drive.casefold(), *[p.casefold() for p in parts]]


def _beneath(final: str, root_final: str) -> bool:
    child, root = _components(final), _components(root_final)
    return child[: len(root)] == root


def _relative(grants: list[Grant], raw: str, default_root: str) -> tuple[Grant, list[str]]:
    if not isinstance(raw, str) or "\x00" in raw:
        raise AccessDenied("invalid path")
    if raw.startswith(("\\\\?\\", "\\\\.\\")):
        raise AccessDenied("device and verbatim paths are not supported")
    absolute = raw if ntpath.isabs(raw) else ntpath.join(default_root, raw)
    target = _components(absolute)
    best = None
    for grant in grants:
        root = _components(grant.root)
        if target[: len(root)] == root and (best is None or len(root) > len(best[1])):
            best = (grant, root)
    if best is None:
        raise AccessDenied("path is outside the authorized directories")
    _drive, rest = ntpath.splitdrive(absolute.replace("/", "\\"))
    original = [p for p in rest.split("\\") if p not in ("", ".")]
    return best[0], original[len(best[1]) - 1:]


@contextmanager
def open_beneath(grants: list[Grant], raw_path: str, *, default_root: str, want: str,
                 write_flags: int = 0) -> Iterator[tuple[int, str]]:
    grant, parts = _relative(grants, raw_path, default_root)
    with ExitStack() as stack:
        # TA-04: open the authorized root from its volume root one component at a
        # time; every ancestor must be a real directory (no junction/symlink/reparse
        # point) and stays open without FILE_SHARE_DELETE for the whole operation.
        drive, rest = ntpath.splitdrive(grant.root.replace("/", "\\"))
        if not drive:
            raise AccessDenied("authorized root must include a drive or UNC share")
        current = drive + "\\"
        root_handle = _open(current, access=GENERIC_READ, disposition=OPEN_EXISTING, directory=True)
        stack.callback(_k32.CloseHandle, root_handle)
        for component in [p for p in rest.split("\\") if p not in ("", ".")]:
            if component == "..":
                raise AccessDenied("parent traversal is not allowed")
            current = ntpath.join(current, component)
            root_handle = _open(current, access=GENERIC_READ, disposition=OPEN_EXISTING, directory=True)
            stack.callback(_k32.CloseHandle, root_handle)
            info = _info(root_handle)
            if info.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT:
                raise AccessDenied("authorized root or one of its ancestors is a reparse point")
            if not info.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY:
                raise AccessDenied("authorized root must be a real directory")
        root_final = _final_path(root_handle)
        current = grant.root
        leaf_is_file = want == "file" or bool(write_flags)
        walk = parts[:-1] if leaf_is_file else parts
        for part in walk:
            current = ntpath.join(current, part)
            handle = _open(current, access=GENERIC_READ, disposition=OPEN_EXISTING, directory=True)
            stack.callback(_k32.CloseHandle, handle)
            attrs = _info(handle).dwFileAttributes
            if attrs & FILE_ATTRIBUTE_REPARSE_POINT:
                raise AccessDenied("junctions and reparse points are not followed")
            if not attrs & FILE_ATTRIBUTE_DIRECTORY:
                raise NotADirectoryError(current)
        if leaf_is_file:
            if not parts:
                raise AccessDenied("a file path is required")
            current = ntpath.join(current, parts[-1])
            access = GENERIC_READ | (GENERIC_WRITE if write_flags else 0)
            if write_flags & os.O_EXCL:
                disposition = CREATE_NEW
            elif write_flags & os.O_CREAT:
                disposition = OPEN_ALWAYS
            else:
                disposition = OPEN_EXISTING
            handle = _open(current, access=access, disposition=disposition, directory=False)
            attrs = _info(handle).dwFileAttributes
            if attrs & (FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_DIRECTORY):
                _k32.CloseHandle(handle)
                raise AccessDenied("not a regular file")
            final = _final_path(handle)
            if not _beneath(final, root_final):
                _k32.CloseHandle(handle)
                raise AccessDenied("resolved path escaped the authorized directory")
            fd = msvcrt.open_osfhandle(handle, os.O_RDWR if write_flags else os.O_RDONLY)
            stack.callback(os.close, fd)  # closes the handle too
            yield fd, current
        else:
            final = _final_path(handle if walk else root_handle)
            if not _beneath(final, root_final):
                raise AccessDenied("resolved path escaped the authorized directory")
            # Directory handles stay open (no FILE_SHARE_DELETE): listing by path below is
            # bound to this exact directory for the lifetime of the context.
            yield -1, current


def list_entries(directory: str) -> list[tuple[str, str, int | None]]:
    """(name, kind, size) for a directory held open by open_beneath; reparse points are 'other'."""
    entries = []
    with os.scandir(directory) as iterator:
        for entry in iterator:
            try:
                st = entry.stat(follow_symlinks=False)
            except OSError:
                entries.append((entry.name, "other", None))
                continue
            attributes = getattr(st, "st_file_attributes", 0)
            if attributes & FILE_ATTRIBUTE_REPARSE_POINT:
                entries.append((entry.name, "other", None))
            elif attributes & FILE_ATTRIBUTE_DIRECTORY:
                entries.append((entry.name, "directory", None))
            else:
                entries.append((entry.name, "file", st.st_size))
    return sorted(entries)
