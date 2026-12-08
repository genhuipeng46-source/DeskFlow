import ctypes
from ctypes.wintypes import BOOL, DWORD
from hashlib import sha256
import os

import pywintypes
import win32con
import win32file
from PySide6.QtCore import QEventLoop, QObject, QTimer, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket


user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.AllowSetForegroundWindow.argtypes = (DWORD,)
user32.AllowSetForegroundWindow.restype = BOOL


class InstanceGate(QObject):
    activated = Signal()

    def __init__(self, paths, parent=None):
        super().__init__(parent)
        self.lock_path = paths.settings.parent / "instance.lock"
        digest = sha256(os.path.normcase(str(paths.root.resolve())).encode("utf-8")).hexdigest()[:24]
        self.endpoint = f"DeskFlow-{digest}"
        self.guard = None
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.server.newConnection.connect(self._accept)

    def claim(self) -> bool:
        # Windows releases this exclusive share mode even when a process crashes.
        try:
            self.guard = win32file.CreateFile(
                str(self.lock_path), win32con.GENERIC_READ | win32con.GENERIC_WRITE, 0, None,
                win32con.OPEN_ALWAYS, win32con.FILE_ATTRIBUTE_NORMAL, None,
            )
        except pywintypes.error as error:
            if error.winerror == 32:  # ERROR_SHARING_VIOLATION
                return False
            raise OSError("Cannot lock the local workspace") from error
        if not self.server.listen(self.endpoint):
            self.close()
            raise OSError("Cannot listen for local activation")
        return True

    def wake_existing(self) -> bool:
        for _ in range(15):
            client = QLocalSocket()
            loop = QEventLoop()
            timer = QTimer(singleShot=True, interval=235)
            timer.timeout.connect(loop.quit)
            acknowledged = False

            def read_answer():
                nonlocal acknowledged
                while client.canReadLine():
                    line = bytes(client.readLine(32)).strip()
                    if line.startswith(b"pid ") and line[4:].isdigit():
                        pid = int(line[4:])
                        if 0 < pid < 0xFFFFFFFF:
                            user32.AllowSetForegroundWindow(pid)
                            client.write(b"show\n")
                    elif line == b"ok":
                        acknowledged = True
                        loop.quit()
            client.readyRead.connect(read_answer)
            timer.start()
            client.connectToServer(self.endpoint)
            # The Windows pipe writer needs a running Qt dispatcher to finish I/O.
            if not acknowledged:
                loop.exec()
            timer.stop()
            client.abort()
            if acknowledged:
                return True
        return False

    def _accept(self):
        while self.server.hasPendingConnections():
            client = self.server.nextPendingConnection()
            client.setReadBufferSize(32)
            client.disconnected.connect(client.deleteLater)
            client.readyRead.connect(lambda socket=client: self._request(socket))
            QTimer.singleShot(1500, client, client.disconnectFromServer)
            client.write(f"pid {os.getpid()}\n".encode("ascii"))
            if client.bytesAvailable():
                self._request(client)

    def _request(self, client):
        if client.canReadLine():
            if bytes(client.readLine(16)) == b"show\n":
                self.activated.emit()
                client.write(b"ok\n")
            client.disconnectFromServer()

    def close(self):
        self.server.close()
        if self.guard is not None:
            self.guard.Close()
            self.guard = None
