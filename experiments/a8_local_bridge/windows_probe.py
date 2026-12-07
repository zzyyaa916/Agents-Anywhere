"""Read-only Windows official IPC endpoint probe. Router PID is NOT a model-execution proof."""
import ctypes
import hashlib
import os

import psutil


def probe():
    if os.name != 'nt':
        return {'windows_actual': False, 'ipc_probe': 'requires Windows; not simulated'}
    from ctypes import wintypes

    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                  wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.GetNamedPipeServerProcessId.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.ULONG)]
    kernel.GetNamedPipeServerProcessId.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    handle = kernel.CreateFileW(r'\\.\pipe\codex-ipc', 0x80000000 | 0x40000000, 0, None, 3, 0x40000000, None)
    if handle == ctypes.c_void_p(-1).value:
        return {'windows_actual': True, 'ipc_probe': 'unavailable', 'winerror': ctypes.get_last_error()}
    try:
        first, second = wintypes.ULONG(), wintypes.ULONG()
        if not kernel.GetNamedPipeServerProcessId(handle, ctypes.byref(first)):
            return {'windows_actual': True, 'ipc_probe': 'owner unavailable', 'winerror': ctypes.get_last_error()}
        process = psutil.Process(first.value)
        created, executable = process.create_time(), process.exe()
        if not kernel.GetNamedPipeServerProcessId(handle, ctypes.byref(second)) or second.value != first.value:
            return {'windows_actual': True, 'ipc_probe': 'owner changed; no proof'}
        fresh = psutil.Process(second.value)  # A new object avoids cached process identity during PID reuse.
        if fresh.create_time() != created or fresh.exe() != executable:
            return {'windows_actual': True, 'ipc_probe': 'owner changed; no proof'}
        with open(executable, 'rb') as source:
            digest = hashlib.file_digest(source, 'sha256').hexdigest()
        return {'windows_actual': True, 'ipc_probe': 'kernel endpoint owner observed',
                'router_pid': first.value, 'router_created': created, 'router_executable': executable,
                'router_executableSHA256': digest, 'actual_model_host_proved': False,
                'owner_follower_execution_tested': False, 'application_messages_sent': 0}
    except (psutil.Error, OSError):
        return {'windows_actual': True, 'ipc_probe': 'process unavailable; no proof'}
    finally:
        kernel.CloseHandle(handle)
