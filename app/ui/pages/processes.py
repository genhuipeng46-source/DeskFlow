import os
import time

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QHeaderView, QLineEdit, QListWidget, QMessageBox, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from app.modules.metrics import format_bytes, format_duration
from app.modules.processes import path_key
from app.ui.components import button, label
from app.ui.icons import icon


UID = Qt.ItemDataRole.UserRole
STATES = {
    "observed": "存活", "limited": "读取受限", "running": "运行中", "sleeping": "休眠", "stopped": "挂起",
    "idle": "空闲", "dead": "已结束", "zombie": "已退出",
}


class ProcessItem(QTreeWidgetItem):
    def __lt__(self, other):
        column = self.treeWidget().sortColumn()
        if column in (1, 2, 3, 4):
            left, right = self.data(column, UID), other.data(column, UID)
            return (-1 if left is None else left) < (-1 if right is None else right)
        return self.text(column).casefold() < other.text(column).casefold()


class ProcessPage(QWidget):
    request = Signal(str, object)
    protection_change = Signal(str, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        body = QVBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(10)
        self.store = {}
        self.fallback = QIcon()
        self.pixmaps = {}
        self.protected = ()
        self.pending = False
        self.top = {}
        self.state = label("正在获取进程数据…", "muted")
        body.addWidget(self.state)

        topbar = QHBoxLayout()
        self.search = QLineEdit(self)
        self.search.setPlaceholderText("按名称、PID 或路径搜索")
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("搜索进程")
        topbar.addWidget(self.search, 1)
        manage = button("保护名单", "secondary", self)
        manage.clicked.connect(self._manage_protection)
        topbar.addWidget(manage)
        body.addLayout(topbar)
        self.debounce = QTimer(self, interval=180, singleShot=True)
        self.debounce.timeout.connect(self._filter)
        self.search.textChanged.connect(lambda _text: self.debounce.start())

        self.tree = QTreeWidget(self)
        self.tree.setHeaderLabels(("应用 / 进程", "PID", "CPU", "内存", "已运行", "状态"))
        self.tree.setUniformRowHeights(True)
        self.tree.setAlternatingRowColors(True)
        self.tree.setMinimumHeight(290)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column, width in ((1, 65), (2, 68), (3, 86), (4, 102), (5, 82)):
            self.tree.setColumnWidth(column, width)
        self.tree.header().setStretchLastSection(False)
        self.tree.setSortingEnabled(True)
        self.tree.sortItems(2, Qt.SortOrder.DescendingOrder)
        self.tree.currentItemChanged.connect(self._update_actions)
        self.tree.itemDoubleClicked.connect(lambda *_: self._details())
        body.addWidget(self.tree, 1)

        actions = QHBoxLayout()
        self.commands = {}
        for name, text, action in (
            ("details", "详情", self._details), ("folder", "所在文件夹", self._open_folder),
            ("protect", "加入保护", self._toggle_protection), ("close", "正常关闭", self._close),
            ("force", "强制结束", self._force), ("tree", "结束进程树", self._tree),
        ):
            control = button(text, "danger" if name in ("force", "tree") else "secondary", self)
            control.clicked.connect(action)
            self.commands[name] = control
            actions.addWidget(control)
        actions.addStretch()
        body.addLayout(actions)
        self.outcome = label("", "muted", wrap=True)
        body.addWidget(self.outcome)
        self._update_actions()

    def set_theme(self, theme):
        self.fallback = icon("processes", theme.muted, 18)
        for item in self.store.values():
            row = item.data(0, UID)
            if row is not None:
                item.setIcon(0, self.pixmaps.get(row.path, self.fallback))

    def update_protection(self, protected):
        self.protected = protected
        self._update_actions()

    def render(self, groups, images, status):
        self.state.setText(status)
        for path, image in images.items():
            if path not in self.pixmaps:
                self.pixmaps[path] = QIcon(QPixmap.fromImage(image))
        if len(self.pixmaps) > 256:
            self.pixmaps = {path: self.pixmaps[path] for path in images}

        next_top, active = {}, set()
        self.tree.setUpdatesEnabled(False)
        try:
            for group in groups:
                row = group.root
                key = ("root", row.identity)
                item = self.store.get(key)
                if item is None:
                    item = ProcessItem(self.tree)
                    self.store[key] = item
                next_top[key] = group
                active.add(key)
                grouped = len(group.members) > 1
                self._fill(item, row, group.cpu, group.rss, len(group.members) if grouped else 0)
                if grouped:
                    for leaf in group.members:
                        child_key = (row.identity, leaf.identity)
                        child = self.store.get(child_key)
                        if child is None:
                            child = ProcessItem(item)
                            self.store[child_key] = child
                        active.add(child_key)
                        self._fill(child, leaf, leaf.cpu, leaf.rss, 0)

            # Detach leaves before their parents so the keyed items stay coherent.
            removed = self.store.keys() - active
            for key in sorted(removed, key=lambda key: key[0] == "root"):
                item = self.store.pop(key)
                parent = item.parent()
                if parent is not None:
                    parent.removeChild(item)
                else:
                    self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(item))
            self.top = next_top
            self._filter()
        finally:
            self.tree.setUpdatesEnabled(True)
        self._update_actions()

    def _fill(self, item, row, cpu, rss, count):
        previous = item.data(0, UID)
        if previous is None or row.path != previous.path or (row.path in self.pixmaps and item.icon(0).cacheKey() != self.pixmaps[row.path].cacheKey()):
            item.setIcon(0, self.pixmaps.get(row.path, self.fallback))
        if row != previous:
            item.setData(0, UID, row)
            item.setToolTip(0, row.path)
        age = time.time() - row.identity.created if row.identity.created is not None else None
        values = (
            f"{row.name}  ·  {count} 个进程" if count else row.name,
            str(row.identity.pid), f"{cpu:.2f}%" if cpu is not None else "—",
            format_bytes(rss), format_duration(age), "合计" if count else STATES.get(row.status, "未知"),
        )
        for column, value in enumerate(values):
            if item.text(column) != value:
                item.setText(column, value)
        for column, number in ((1, row.identity.pid), (2, cpu), (3, rss), (4, int(age // 60) if age is not None else None)):
            raw = number if number is not None else -1
            if item.data(column, UID) != raw:
                item.setData(column, UID, raw)

    def _filter(self):
        term = self.search.text().strip().casefold()
        for key, group in self.top.items():
            item = self.store[key]
            matches = [
                row.identity for row in group.members
                if not term or term in f"{row.name} {row.path} {row.identity.pid}".casefold()
            ]
            item.setHidden(not matches)
            for index in range(item.childCount()):
                child = item.child(index)
                child.setHidden(child.data(0, UID).identity not in matches)
            if term and matches and item.childCount():
                item.setExpanded(True)
        self._update_actions()

    def _selected(self):
        item = self.tree.currentItem()
        return item.data(0, UID) if item is not None and not item.isHidden() else None

    def _update_actions(self, *_):
        row = self._selected()
        permitted = bool(row and row.identity.pid > 4 and row.identity.created is not None and not self.pending)
        protected = bool(row and path_key(row.path) in self.protected)
        for action in ("close", "force", "tree"):
            self.commands[action].setEnabled(permitted and not protected)
        self.commands["details"].setEnabled(row is not None)
        self.commands["folder"].setEnabled(bool(row and row.path))
        self.commands["protect"].setEnabled(bool(row and row.path and not self.pending))
        self.commands["protect"].setText("移出保护" if protected else "加入保护")

    def _details(self):
        row = self._selected()
        if row is None:
            return
        age = time.time() - row.identity.created if row.identity.created is not None else None
        cpu = f"{row.cpu:.2f}%" if row.cpu is not None else "—"
        message = (
            f"{row.name}\nPID  {row.identity.pid}\nCPU  {cpu}\n内存  {format_bytes(row.rss)}\n"
            f"状态  {STATES.get(row.status, '未知')}\n已运行  {format_duration(age)}\n"
            f"路径  {row.path or '不可读取'}"
        )
        self._message("进程详情", message)

    def _open_folder(self):
        row = self._selected()
        if row and row.path and not QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(row.path))):
            self.outcome.setText("无法打开程序所在文件夹。")

    def _toggle_protection(self):
        row = self._selected()
        if row and row.path:
            key = path_key(row.path)
            self.protection_change.emit(key, key not in self.protected)

    def _manage_protection(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("进程保护名单")
        dialog.resize(560, 260)
        layout = QVBoxLayout(dialog)
        layout.addWidget(label("名单按可执行文件的完整路径匹配。", "muted"))
        paths = QListWidget(dialog)
        paths.addItems(self.protected)
        layout.addWidget(paths)
        actions = QHBoxLayout()
        remove = button("移除选中项", "secondary", dialog)
        remove.setEnabled(False)
        paths.currentTextChanged.connect(lambda path: remove.setEnabled(bool(path)))

        def remove_selected():
            item = paths.currentItem()
            if item is None:
                return
            path = item.text()
            self.protection_change.emit(path, False)
            if path not in self.protected:
                paths.takeItem(paths.row(item))

        remove.clicked.connect(remove_selected)
        actions.addWidget(remove)
        actions.addStretch()
        close = button("关闭", "secondary", dialog)
        close.clicked.connect(dialog.accept)
        actions.addWidget(close)
        layout.addLayout(actions)
        dialog.exec()

    def _send(self, operation, target):
        self.pending = True
        self.outcome.setText("正在校验并请求 Windows 执行…")
        self._update_actions()
        self.request.emit(operation, target)

    def _close(self):
        row = self._selected()
        if row is not None:
            self._send("close", row.identity)

    def _force(self):
        row = self._selected()
        if row is not None and self._message(
            "确认强制结束", f"{row.name} · PID {row.identity.pid}\n\n未保存的内容可能丢失。",
            confirm="强制结束",
        ):
            self._send("force", row.identity)

    def _tree(self):
        row = self._selected()
        if row is not None:
            self._send("inspect", row.identity)

    def confirm_tree(self, plan):
        if not self.isVisible():
            self.complete("窗口已隐藏，请在进程页重新确认。")
            return
        pids = ", ".join(str(target.pid) for target in plan.targets)
        count = len(plan.targets)
        confirmed = self._message(
            "确认结束进程树",
            f"将结束 {count} 个进程，未保存的内容可能丢失。",
            confirm="结束已列出的进程", details=f"PID：{pids}",
        )
        if confirmed:
            self._send("tree", plan)
        else:
            self.complete("已取消结束进程树。")

    def complete(self, outcome):
        self.pending = False
        self.outcome.setText(outcome)
        self._update_actions()

    def _message(self, title, text, *, confirm=None, details=None):
        dialog = QMessageBox(self)
        dialog.setWindowTitle(title)
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText(text)
        if confirm:
            dialog.setIcon(QMessageBox.Icon.Warning)
            accepted = dialog.addButton(confirm, QMessageBox.ButtonRole.DestructiveRole)
            cancel = dialog.addButton("取消", QMessageBox.ButtonRole.RejectRole)
            dialog.setDefaultButton(cancel)
            dialog.setEscapeButton(cancel)
        else:
            accepted = dialog.addButton("关闭", QMessageBox.ButtonRole.AcceptRole)
        if details:
            # Full PID list is shown before confirmation, including unrelated executable names.
            dialog.setInformativeText(details)
        dialog.exec()
        return dialog.clickedButton() is accepted
