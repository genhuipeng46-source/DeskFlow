from pathlib import Path
from urllib.parse import urlsplit
import os
import subprocess

from app.database.workspace import WorkspaceError


KINDS = {
    "website": "网站", "application": "软件", "file": "文件",
    "folder": "文件夹", "command": "命令或脚本",
}
SCRIPTS = {".ps1", ".cmd", ".bat"}
EXECUTABLE_FILES = SCRIPTS | {
    ".appref-ms", ".com", ".cpl", ".exe", ".hta", ".inf", ".ins", ".isp", ".jar",
    ".js", ".jse", ".lnk", ".msc", ".msi", ".msp", ".pif", ".pl", ".ps1xml",
    ".py", ".pyw", ".rb", ".reg", ".scf", ".scr", ".sct", ".sh", ".url",
    ".vb", ".vbe", ".vbs", ".ws", ".wsc", ".wsf", ".wsh",
}


def validate_target(kind: str, value: str) -> str:
    value = value.strip()
    if not value or any(ord(char) < 32 for char in value):
        raise WorkspaceError("请输入有效地址或路径。")
    if kind == "website":
        try:
            url = urlsplit(value)
            if not url.scheme:
                value = "https://" + value
                url = urlsplit(value)
            if (
                url.scheme.lower() not in ("http", "https") or not url.hostname
                or url.username is not None or url.password is not None or "\\" in value
                or any(char.isspace() for char in value)
            ):
                raise ValueError
            # Accessing port validates its syntax and range.
            if url.port == 0:
                raise ValueError
        except ValueError as error:
            raise WorkspaceError("网址只支持有效的 HTTP 或 HTTPS 链接。") from error
        return value
    if kind not in KINDS:
        raise WorkspaceError("未知的快捷入口类型。")
    path = Path(value)
    if not path.is_absolute() or value.startswith(("\\\\", "//")):
        raise WorkspaceError("请选择本地磁盘上的绝对路径。")
    if kind == "application" and path.suffix.lower() != ".exe":
        raise WorkspaceError("软件入口请选择 .exe 文件。")
    if kind == "file" and path.suffix.casefold() in EXECUTABLE_FILES:
        raise WorkspaceError("请选择软件或命令类型打开可执行目标。")
    if kind == "command" and path.suffix.lower() not in {".exe", *SCRIPTS}:
        raise WorkspaceError("命令或脚本支持 .exe、.ps1、.bat 和 .cmd。")
    return str(path)


def windows_open(kind: str, target: str, arguments: str = ""):
    path = Path(validate_target(kind, target))
    if kind == "folder" and not path.is_dir() or kind != "folder" and not path.is_file():
        raise WorkspaceError("本地目标不存在或无法访问。")
    if kind != "command":
        os.startfile(path)
        return
    args = [line for line in arguments.splitlines() if line]
    suffix = path.suffix.lower()
    if suffix in {".cmd", ".bat"}:
        if args:
            raise WorkspaceError("批处理入口不支持附加参数。")
        os.startfile(path)
        return
    if suffix == ".ps1":
        powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        command = [str(powershell), "-NoProfile", "-File", str(path), *args]
    else:
        command = [str(path), *args]
    subprocess.Popen(command, cwd=path.parent)
