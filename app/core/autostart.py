from pathlib import Path
import subprocess
import sys
import winreg


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = "DeskFlow"


def startup_command():
    target = Path(sys.executable)
    if getattr(sys, "frozen", False):
        command = [str(target), "--background"]
    else:
        windowed = target.with_name("pythonw.exe")
        if windowed.is_file():
            target = windowed
        entry = Path(__file__).resolve().parents[2] / "main.py"
        command = [str(target), str(entry), "--background"]
    return subprocess.list2cmdline(command)


def set_autostart(enabled: bool):
    if enabled:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, VALUE, 0, winreg.REG_SZ, startup_command())
        return
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, VALUE)
    except FileNotFoundError:
        pass
