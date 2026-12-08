import ctypes
from ctypes.wintypes import BOOL, DWORD, HWND, MSG
import os
import struct

import pywintypes
import win32clipboard
import win32con
from PySide6.QtCore import QAbstractNativeEventFilter, QObject, QTimer


user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.GetClipboardSequenceNumber.argtypes = ()
user32.GetClipboardSequenceNumber.restype = DWORD
wtsapi = ctypes.WinDLL("wtsapi32", use_last_error=True)
wtsapi.WTSRegisterSessionNotification.argtypes = (HWND, DWORD)
wtsapi.WTSRegisterSessionNotification.restype = BOOL
wtsapi.WTSUnRegisterSessionNotification.argtypes = (HWND,)
wtsapi.WTSUnRegisterSessionNotification.restype = BOOL


class WindowsSessionGuard(QAbstractNativeEventFilter):
    def __init__(self, app, lock):
        super().__init__()
        self.app = app
        self.lock = lock
        self.hwnd = None

    def register(self, hwnd):
        if self.hwnd == hwnd:
            return True
        if self.hwnd is not None:
            self.unregister()
        if not wtsapi.WTSRegisterSessionNotification(hwnd, 0):  # NOTIFY_FOR_THIS_SESSION
            return False
        self.hwnd = hwnd
        self.app.installNativeEventFilter(self)
        return True

    def unregister(self):
        if self.hwnd is None:
            return
        self.app.removeNativeEventFilter(self)
        wtsapi.WTSUnRegisterSessionNotification(self.hwnd)
        self.hwnd = None

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) == b"windows_generic_MSG":
            event = MSG.from_address(int(message))
            if event.hWnd == self.hwnd and (
                (event.message == 0x02B1 and event.wParam in (0x2, 0x4, 0x6, 0x7))
                or (event.message == win32con.WM_POWERBROADCAST and event.wParam == 0x0004)
                or (event.message == win32con.WM_ENDSESSION and event.wParam)
            ):
                self.lock()
        return False, 0


class ProtectedClipboard(QObject):
    def __init__(self, owner, parent=None):
        super().__init__(parent)
        self.owner = owner
        self.marker = win32clipboard.RegisterClipboardFormat("DeskFlow.Vault.CopyToken")
        self.exclusion = win32clipboard.RegisterClipboardFormat("ExcludeClipboardContentFromMonitorProcessing")
        self.no_history = win32clipboard.RegisterClipboardFormat("CanIncludeInClipboardHistory")
        self.no_cloud = win32clipboard.RegisterClipboardFormat("CanUploadToCloudClipboard")
        self.token = None
        self.sequence = None
        self.retries = 0
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.clear_owned)

    def copy(self, value, seconds):
        # Win32 keeps the compare-and-clear operation under the same clipboard lock.
        if "\0" in value:
            return False
        token = os.urandom(24)
        try:
            win32clipboard.OpenClipboard(int(self.owner.winId()))
            try:
                win32clipboard.EmptyClipboard()
                win32clipboard.SetClipboardData(self.marker, token)
                win32clipboard.SetClipboardData(self.exclusion, b"\0")
                win32clipboard.SetClipboardData(self.no_history, struct.pack("<I", 0))
                win32clipboard.SetClipboardData(self.no_cloud, struct.pack("<I", 0))
                win32clipboard.SetClipboardText(value, win32con.CF_UNICODETEXT)
                sequence = user32.GetClipboardSequenceNumber()
            finally:
                win32clipboard.CloseClipboard()
        except (OSError, pywintypes.error, ValueError, UnicodeError):
            return False
        self.token = token
        self.sequence = sequence
        self.retries = 0
        self.timer.start(seconds * 1000)
        return True

    def clear_owned(self):
        if self.token is None:
            return
        try:
            win32clipboard.OpenClipboard(int(self.owner.winId()))
            try:
                sequence = user32.GetClipboardSequenceNumber()
                if (
                    sequence == self.sequence
                    and win32clipboard.IsClipboardFormatAvailable(self.marker)
                    and bytes(win32clipboard.GetClipboardData(self.marker))[:len(self.token)] == self.token
                ):
                    win32clipboard.EmptyClipboard()
            finally:
                win32clipboard.CloseClipboard()
        except (OSError, pywintypes.error):
            self.retries += 1
            if self.retries <= 12:
                self.timer.start(150)
                return
        self.timer.stop()
        self.token = self.sequence = None
