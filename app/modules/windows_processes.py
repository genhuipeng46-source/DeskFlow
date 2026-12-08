"""Windows process metadata from one Toolhelp enumeration."""

from contextlib import contextmanager
from ctypes import POINTER, Structure, WinDLL, WinError, byref, c_size_t, create_unicode_buffer, sizeof
from ctypes.wintypes import BOOL, DWORD, FILETIME, HANDLE, LONG, LPWSTR, WCHAR
from dataclasses import dataclass
import os

import pywintypes
import win32api


QUERY_LIMITED = 0x1000
SNAP_PROCESS = 0x00000002
INVALID_HANDLE = HANDLE(-1).value


class ProcessEntry(Structure):
    _fields_ = [
        ("size", DWORD), ("usage", DWORD), ("pid", DWORD), ("heap", c_size_t),
        ("module", DWORD), ("threads", DWORD), ("parent_pid", DWORD),
        ("priority", LONG), ("flags", DWORD), ("name", WCHAR * 260),
    ]


class MemoryCounters(Structure):
    _fields_ = [
        ("size", DWORD), ("page_faults", DWORD), ("peak_rss", c_size_t),
        ("rss", c_size_t), ("peak_paged", c_size_t), ("paged", c_size_t),
        ("peak_nonpaged", c_size_t), ("nonpaged", c_size_t),
        ("pagefile", c_size_t), ("peak_pagefile", c_size_t),
    ]


kernel = WinDLL("kernel32", use_last_error=True)
kernel.CreateToolhelp32Snapshot.argtypes = (DWORD, DWORD)
kernel.CreateToolhelp32Snapshot.restype = HANDLE
kernel.Process32FirstW.argtypes = kernel.Process32NextW.argtypes = (HANDLE, POINTER(ProcessEntry))
kernel.Process32FirstW.restype = kernel.Process32NextW.restype = BOOL
kernel.CloseHandle.argtypes = (HANDLE,)
kernel.CloseHandle.restype = BOOL
kernel.GetProcessTimes.argtypes = (HANDLE, POINTER(FILETIME), POINTER(FILETIME), POINTER(FILETIME), POINTER(FILETIME))
kernel.GetProcessTimes.restype = BOOL
kernel.IsProcessCritical.argtypes = (HANDLE, POINTER(BOOL))
kernel.IsProcessCritical.restype = BOOL
kernel.QueryFullProcessImageNameW.argtypes = (HANDLE, DWORD, LPWSTR, POINTER(DWORD))
kernel.QueryFullProcessImageNameW.restype = BOOL
kernel.K32GetProcessMemoryInfo.argtypes = (HANDLE, POINTER(MemoryCounters), DWORD)
kernel.K32GetProcessMemoryInfo.restype = BOOL


@dataclass(frozen=True)
class NativeRow:
    pid: int
    ppid: int
    name: str
    created: float | None
    path: str
    cpu_seconds: float | None
    rss: int | None


@contextmanager
def open_process(pid, rights=QUERY_LIMITED):
    handle = win32api.OpenProcess(rights, False, pid)
    try:
        yield handle
    finally:
        handle.Close()


def _ticks(value: FILETIME) -> int:
    return (value.dwHighDateTime << 32) | value.dwLowDateTime


def process_times(handle) -> tuple[float, float]:
    created, exit_time, kernel_time, user = (FILETIME() for _ in range(4))
    if not kernel.GetProcessTimes(int(handle), byref(created), byref(exit_time), byref(kernel_time), byref(user)):
        raise WinError()
    return (
        (_ticks(created) - 116444736000000000) / 10_000_000,
        (_ticks(kernel_time) + _ticks(user)) / 10_000_000,
    )


def process_image(handle) -> str:
    size = DWORD(32768)
    path = create_unicode_buffer(size.value)
    if not kernel.QueryFullProcessImageNameW(int(handle), 0, path, byref(size)):
        raise WinError()
    return path.value


def process_critical(handle) -> bool:
    flag = BOOL()
    if not kernel.IsProcessCritical(int(handle), byref(flag)):
        raise WinError()
    return bool(flag.value)


def _process_ids():
    snapshot = kernel.CreateToolhelp32Snapshot(SNAP_PROCESS, 0)
    if snapshot == INVALID_HANDLE:
        raise WinError()
    processes = []
    try:
        entry = ProcessEntry()
        entry.size = sizeof(entry)
        if kernel.Process32FirstW(snapshot, byref(entry)):
            while True:
                processes.append((entry.pid, entry.parent_pid, entry.name))
                if not kernel.Process32NextW(snapshot, byref(entry)):
                    break
        else:
            raise WinError()
    finally:
        kernel.CloseHandle(snapshot)
    return processes


def sample_process_table(paths: dict[tuple[int, float], str]) -> tuple[NativeRow, ...]:
    rows = []
    for pid, ppid, name in _process_ids():
        created, seconds, rss = None, None, None
        path = ""
        try:
            with open_process(pid) as handle:
                created, seconds = process_times(handle)
                cached = paths.get((pid, created))
                if cached:
                    path = cached
                else:
                    try:
                        path = process_image(handle)
                    except OSError:
                        pass
                memory = MemoryCounters()
                memory.size = sizeof(memory)
                if kernel.K32GetProcessMemoryInfo(int(handle), byref(memory), memory.size):
                    rss = memory.rss
        except (OSError, pywintypes.error):
            pass
        rows.append(NativeRow(pid, ppid, os.path.basename(path) or name, created, path, seconds, rss))
    return tuple(rows)
