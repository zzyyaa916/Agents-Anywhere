"""Own executor descendants from launch; never terminate by process name."""
import ctypes as c
import os
import signal
import subprocess
import time


class OwnedCommand:
    def __init__(self, argv, **kwargs):
        self.job = None
        self.closed = False
        if os.name != 'nt':
            self.process = subprocess.Popen(argv, start_new_session=True, **kwargs)
            return
        self.api = c.WinDLL('kernel32', use_last_error=True)
        handle, dword, boolean = c.c_void_p, c.c_uint32, c.c_int
        signatures = {
            'CreateJobObjectW': ([handle, c.c_wchar_p], handle),
            'SetInformationJobObject': ([handle, c.c_int, handle, dword], boolean),
            'AssignProcessToJobObject': ([handle, handle], boolean),
            'TerminateJobObject': ([handle, dword], boolean),
            'QueryInformationJobObject': ([handle, c.c_int, handle, dword, handle], boolean),
            'CloseHandle': ([handle], boolean),
            'CreateToolhelp32Snapshot': ([dword, dword], handle),
            'Thread32First': ([handle, handle], boolean),
            'Thread32Next': ([handle, handle], boolean),
            'OpenThread': ([dword, boolean, dword], handle),
            'ResumeThread': ([handle], dword),
        }
        for name, (args, result) in signatures.items():
            function = getattr(self.api, name)
            function.argtypes, function.restype = args, result
        self.job = self.api.CreateJobObjectW(None, None)
        if not self.job:
            raise c.WinError(c.get_last_error())
        try:
            # JOBOBJECT_EXTENDED_LIMIT_INFORMATION: use native pointer-size alignment.
            class Basic(c.Structure):
                _fields_ = [('times', c.c_int64 * 2), ('flags', dword), ('minimum', c.c_size_t),
                            ('maximum', c.c_size_t), ('active', dword), ('affinity', c.c_size_t),
                            ('priority', dword), ('scheduling', dword)]
            class Limits(c.Structure):
                _fields_ = [('basic', Basic), ('io', c.c_uint64 * 6), ('memory', c.c_size_t * 4)]
            limits = Limits()
            limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE, no breakaway.
            if not self.api.SetInformationJobObject(self.job, 9, c.byref(limits), c.sizeof(limits)):
                raise c.WinError(c.get_last_error())
            self.process = subprocess.Popen(argv, creationflags=0x4, **kwargs)  # CREATE_SUSPENDED
            if not self.api.AssignProcessToJobObject(self.job, int(self.process._handle)):
                raise c.WinError(c.get_last_error())
            self._resume_owned_threads()
        except BaseException:
            if hasattr(self, 'process'):
                self.process.kill()
                self.process.wait()
            self.api.CloseHandle(self.job)
            self.job = None
            raise

    def _resume_owned_threads(self):
        class Thread(c.Structure):
            _fields_ = [(name, c.c_uint32) for name in ('size', 'usage', 'tid', 'pid')] + [
                ('base', c.c_int32), ('delta', c.c_int32), ('flags', c.c_uint32)]
        snapshot = self.api.CreateToolhelp32Snapshot(4, 0)
        if snapshot == c.c_void_p(-1).value:
            raise c.WinError(c.get_last_error())
        resumed = 0
        try:
            entry = Thread()
            entry.size = c.sizeof(entry)
            found = self.api.Thread32First(snapshot, c.byref(entry))
            while found:
                if entry.pid == self.process.pid:
                    thread = self.api.OpenThread(2, False, entry.tid)
                    if not thread:
                        raise c.WinError(c.get_last_error())
                    try:
                        if self.api.ResumeThread(thread) == 0xFFFFFFFF:
                            raise c.WinError(c.get_last_error())
                        resumed += 1
                    finally:
                        self.api.CloseHandle(thread)
                found = self.api.Thread32Next(snapshot, c.byref(entry))
            if not resumed:
                raise OSError('owned suspended process thread missing')
        finally:
            self.api.CloseHandle(snapshot)

    def terminate_tree(self):
        if self.closed:
            return True
        if os.name == 'nt':
            if self.job is None:
                return True
            if not self.api.TerminateJobObject(self.job, 125):
                raise c.WinError(c.get_last_error())
            # JOBOBJECT_BASIC_ACCOUNTING_INFORMATION.ActiveProcesses at byte 40.
            accounting = (c.c_uint32 * 12)()
            for _ in range(100):
                if not self.api.QueryInformationJobObject(self.job, 1, c.byref(accounting), c.sizeof(accounting), None):
                    raise c.WinError(c.get_last_error())
                if accounting[10] == 0:
                    self.api.CloseHandle(self.job)
                    self.job = None
                    self.closed = True
                    self.process.wait()
                    return True
                time.sleep(0.05)
            return False
        try:
            os.killpg(self.process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        self.process.wait()
        self.closed = True
        return True  # Linux control tests separately assert descendants have exited.
