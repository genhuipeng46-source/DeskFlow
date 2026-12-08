import ctypes
from ctypes.wintypes import BOOL, HWND, MSG, UINT

from PySide6.QtCore import QAbstractNativeEventFilter, Qt
from PySide6.QtGui import QKeySequence

from app.core.settings import HOTKEY_ACTIONS


WM_HOTKEY = 0x0312
MOD_NOREPEAT = 0x4000
MODIFIERS = {
    Qt.KeyboardModifier.AltModifier: 0x0001,
    Qt.KeyboardModifier.ControlModifier: 0x0002,
    Qt.KeyboardModifier.ShiftModifier: 0x0004,
    Qt.KeyboardModifier.MetaModifier: 0x0008,
}
NAMED_KEYS = {
    Qt.Key.Key_Space: 0x20, Qt.Key.Key_Tab: 0x09, Qt.Key.Key_Return: 0x0D,
    Qt.Key.Key_Escape: 0x1B, Qt.Key.Key_Insert: 0x2D, Qt.Key.Key_Delete: 0x2E,
    Qt.Key.Key_Home: 0x24, Qt.Key.Key_End: 0x23, Qt.Key.Key_PageUp: 0x21,
    Qt.Key.Key_PageDown: 0x22, Qt.Key.Key_Left: 0x25, Qt.Key.Key_Up: 0x26,
    Qt.Key.Key_Right: 0x27, Qt.Key.Key_Down: 0x28,
}
ACTION_IDS = {name: i for i, name in enumerate(HOTKEY_ACTIONS, start=0x4101)}

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.RegisterHotKey.argtypes = (HWND, ctypes.c_int, UINT, UINT)
user32.RegisterHotKey.restype = BOOL
user32.UnregisterHotKey.argtypes = (HWND, ctypes.c_int)
user32.UnregisterHotKey.restype = BOOL


class HotkeyError(ValueError):
    pass


def parse_shortcut(shortcut: str):
    sequence = QKeySequence.fromString(shortcut, QKeySequence.SequenceFormat.PortableText)
    if sequence.count() != 1 or sequence.isEmpty():
        raise HotkeyError("请输入一个组合键。")
    combination = sequence[0]
    modifiers = combination.keyboardModifiers()
    mask = sum(flag for modifier, flag in MODIFIERS.items() if modifiers & modifier)
    if not mask or modifiers & Qt.KeyboardModifier.KeypadModifier:
        raise HotkeyError("请使用 Ctrl、Alt、Shift 或 Win 加上一个主键。")
    key = combination.key()
    if Qt.Key.Key_0 <= key <= Qt.Key.Key_9 or Qt.Key.Key_A <= key <= Qt.Key.Key_Z:
        code = int(key)
    elif Qt.Key.Key_F1 <= key <= Qt.Key.Key_F24 and key != Qt.Key.Key_F12:
        code = 0x70 + int(key) - int(Qt.Key.Key_F1)
    else:
        code = NAMED_KEYS.get(key)
    if code is None:
        raise HotkeyError("请使用字母、数字、方向键、空格或受支持的功能键。")
    return mask | MOD_NOREPEAT, code


class WindowsHotkeys(QAbstractNativeEventFilter):
    def __init__(self, app, callback):
        super().__init__()
        self.app = app
        self.callback = callback
        self.hwnd = None
        self.bindings = {}
        self.by_id = {value: name for name, value in ACTION_IDS.items()}

    def open(self, hwnd):
        self.hwnd = hwnd
        self.app.installNativeEventFilter(self)

    def apply(self, choices):
        bindings = {}
        for name, text in choices:
            if not text:
                continue
            try:
                pair = parse_shortcut(text)
            except HotkeyError as error:
                raise HotkeyError(f"「{HOTKEY_ACTIONS[name]}」{error}") from error
            if pair in bindings.values():
                raise HotkeyError(f"「{HOTKEY_ACTIONS[name]}」与其他 DeskFlow 快捷键重复。")
            bindings[name] = pair
        if self.hwnd is None:
            return
        previous = dict(self.bindings)
        revisions = {name for name in ACTION_IDS if previous.get(name) != bindings.get(name)}
        for name in revisions:
            self._remove(name)
        for name in ACTION_IDS:
            if name in revisions and name in bindings and not self._register(name, bindings[name]):
                for changed in revisions:
                    self._remove(changed)
                for changed in revisions & previous.keys():
                    self._register(changed, previous[changed])
                raise HotkeyError(f"「{HOTKEY_ACTIONS[name]}」的快捷键被系统或其他程序占用，请换一个。")

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) == b"windows_generic_MSG":
            msg = MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and msg.hWnd == self.hwnd:
                name = self.by_id.get(msg.wParam)
                if name in self.bindings:
                    self.callback(name)
                    return True, 0
        return False, 0

    def _register(self, name, pair):
        if user32.RegisterHotKey(self.hwnd, ACTION_IDS[name], *pair):
            self.bindings[name] = pair
            return True
        return False

    def _remove(self, name):
        if name in self.bindings:
            user32.UnregisterHotKey(self.hwnd, ACTION_IDS[name])
            self.bindings.pop(name)

    def close(self):
        if self.hwnd is None:
            return
        for name in tuple(self.bindings):
            self._remove(name)
        self.app.removeNativeEventFilter(self)
        self.hwnd = None
