from PySide6.QtCore import QSignalBlocker, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout,
    QLineEdit, QListWidget, QPlainTextEdit, QVBoxLayout, QWidget,
)

from app.database.workspace import WorkspaceError
from app.modules.shortcut_targets import KINDS, validate_target, windows_open
from app.modules.workspace_data import display_time
from app.ui.components import button, label
from app.ui.icons import icon
from app.ui.workspace_widgets import (
    Categories, FAILED, ITEM_ID, choice, confirm, perform, row_item, set_categories,
)


class ShortcutEditor(QDialog):
    def __init__(self, row, repository, parent):
        super().__init__(parent)
        self.data = repository
        self.row = row or {}
        self.setWindowTitle("编辑快捷入口" if row else "新建快捷入口")
        self.resize(550, 410)
        body = QVBoxLayout(self)
        form = QFormLayout()
        self.title = QLineEdit(self.row.get("title", ""))
        self.kind = choice(tuple((title, key) for key, title in KINDS.items()))
        self.kind.setCurrentIndex(self.kind.findData(self.row.get("kind", "website")))
        self.category = choice((("未分类", None),))
        self.target = QLineEdit(self.row.get("target", ""))
        self.browse = button("选择…", "secondary", self)
        self.browse.clicked.connect(self.browse_target)
        target = QHBoxLayout()
        target.addWidget(self.target, 1)
        target.addWidget(self.browse)
        self.args = QPlainTextEdit(self.row.get("arguments", ""))
        self.args.setPlaceholderText("可选，每行一个参数")
        self.args.setMaximumHeight(72)
        self.description = QLineEdit(self.row.get("description", ""))
        self.tags = QLineEdit(self.row.get("tags", ""))
        self.tags.setPlaceholderText("用逗号分隔")
        for title, field in (
            ("名称", self.title), ("类型", self.kind), ("地址或路径", target),
            ("参数", self.args), ("分类", self.category), ("标签", self.tags), ("用途", self.description),
        ):
            form.addRow(title, field)
        body.addLayout(form)
        flags = QHBoxLayout()
        self.favorite = QCheckBox("收藏")
        self.favorite.setChecked(bool(self.row.get("favorite")))
        self.pinned = QCheckBox("置顶")
        self.pinned.setChecked(bool(self.row.get("pinned")))
        flags.addWidget(self.favorite)
        flags.addWidget(self.pinned)
        flags.addStretch()
        body.addLayout(flags)
        self.status = label("", "muted", wrap=True)
        body.addWidget(self.status)
        actions = QHBoxLayout()
        actions.addStretch()
        cancel = button("取消", "secondary", self)
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        save = button("保存入口", "primary", self)
        save.clicked.connect(self.save)
        actions.addWidget(save)
        body.addLayout(actions)
        self.kind.currentIndexChanged.connect(self.update_kind)
        self.update_kind()
        categories = perform(self.status, self.data.categories, "launcher")
        if categories is not FAILED:
            set_categories(self.category, categories, "未分类")
            self.category.setCurrentIndex(max(0, self.category.findData(self.row.get("category_id"))))

    def update_kind(self):
        kind = self.kind.currentData()
        self.browse.setEnabled(kind != "website")
        self.args.setEnabled(kind == "command")
        self.target.setPlaceholderText("https://example.com" if kind == "website" else "本地绝对路径")

    def browse_target(self):
        kind = self.kind.currentData()
        if kind == "folder":
            selected = QFileDialog.getExistingDirectory(self, "选择文件夹")
        else:
            formats = {
                "application": "可执行程序 (*.exe)", "command": "命令或脚本 (*.exe *.bat *.cmd *.ps1)",
            }
            selected, _ = QFileDialog.getOpenFileName(self, "选择入口", "", formats.get(kind, "所有文件 (*)"))
        if selected:
            self.target.setText(selected)

    def save(self):
        kind = self.kind.currentData()
        target = perform(self.status, validate_target, kind, self.target.text())
        if target is FAILED:
            return
        result = perform(
            self.status, self.data.save_shortcut, title=self.title.text(), kind=kind, target=target,
            arguments=self.args.toPlainText() if kind == "command" else "",
            description=self.description.text(), tags=self.tags.text(), category_id=self.category.currentData(),
            favorite=self.favorite.isChecked(), pinned=self.pinned.isChecked(), shortcut_id=self.row.get("id"),
        )
        if result is not FAILED:
            self.accept()


class ReorderList(QListWidget):
    reordered = Signal()

    def dropEvent(self, event):
        super().dropEvent(event)
        if event.isAccepted():
            self.reordered.emit()


class LauncherPage(QWidget):
    changed = Signal()

    def __init__(self, repository, parent=None):
        super().__init__(parent)
        self.data = repository
        self.rows = {}
        self.icons = {}
        body = QVBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        top = QHBoxLayout()
        self.search = QLineEdit(placeholderText="搜索名称、标签或路径")
        self.search.setClearButtonEnabled(True)
        top.addWidget(self.search, 1)
        self.mode = choice((("全部", "all"), ("收藏", "favorite"), ("最近访问", "recent")))
        top.addWidget(self.mode)
        self.category = choice((("全部分组", None),))
        top.addWidget(self.category)
        body.addLayout(top)
        actions = QHBoxLayout()
        manage = button("管理分组", "secondary", self)
        manage.clicked.connect(self.manage)
        actions.addWidget(manage)
        actions.addStretch()
        self.status = label("", "muted", wrap=True)
        actions.addWidget(self.status)
        add = button("新建快捷入口", "primary", self)
        add.clicked.connect(lambda: self.edit(None))
        actions.addWidget(add)
        body.addLayout(actions)

        self.list = ReorderList(self)
        self.list.setMinimumHeight(275)
        self.list.setSpacing(4)
        self.list.reordered.connect(lambda: QTimer.singleShot(0, self.reorder))
        self.list.itemDoubleClicked.connect(lambda *_: self.open_entry(self.selected()))
        self.list.currentItemChanged.connect(self.update_actions)
        body.addWidget(self.list, 1)

        footer = QHBoxLayout()
        self.open_button = button("打开", "primary", self)
        self.open_button.clicked.connect(lambda: self.open_entry(self.selected()))
        footer.addWidget(self.open_button)
        self.edit_button = button("编辑", "secondary", self)
        self.edit_button.clicked.connect(lambda: self.edit(self.selected()))
        footer.addWidget(self.edit_button)
        self.delete_button = button("删除", "danger", self)
        self.delete_button.clicked.connect(self.remove)
        footer.addWidget(self.delete_button)
        footer.addStretch()
        body.addLayout(footer)
        self.hint = label("", "muted", wrap=True)
        body.addWidget(self.hint)
        self.debounce = QTimer(self, interval=200, singleShot=True)
        self.debounce.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda: self.debounce.start())
        self.mode.currentIndexChanged.connect(self.refresh)
        self.category.currentIndexChanged.connect(self.refresh)
        self.update_actions()

    def set_theme(self, theme):
        mapping = {"website": "launcher", "application": "monitor", "file": "notes", "folder": "launcher", "command": "processes"}
        self.icons = {key: icon(symbol, theme.accent, 19) for key, symbol in mapping.items()}
        for index in range(self.list.count()):
            item = self.list.item(index)
            item.setIcon(self.icons[self.rows[item.data(ITEM_ID)]["kind"]])

    def refresh(self):
        cats = perform(self.status, self.data.categories, "launcher")
        if cats is FAILED:
            return
        set_categories(self.category, cats, "全部分组")
        rows = perform(
            self.status, self.data.shortcuts, self.search.text(),
            category=self.category.currentData(), mode=self.mode.currentData(),
        )
        if rows is FAILED:
            return
        current = self.selected()
        self.rows = {row["id"]: row for row in rows}
        with QSignalBlocker(self.list):
            self.list.clear()
            for row in rows:
                facts = [KINDS[row["kind"]], row["category"], row["tags"]]
                if row["last_used_at"] and self.mode.currentData() == "recent":
                    facts.append(display_time(row["last_used_at"]))
                flags = ("置顶 · " if row["pinned"] else "") + ("收藏 · " if row["favorite"] else "")
                text = f"{flags}{row['title']}\n" + "  ·  ".join(filter(None, facts))
                item = row_item(text, row["id"], self.icons.get(row["kind"]))
                item.setToolTip("\n".join(filter(None, (row["target"], row["description"]))))
                self.list.addItem(item)
                if current and current["id"] == row["id"]:
                    self.list.setCurrentItem(item)
        sortable = not self.search.text().strip() and self.category.currentData() is None and self.mode.currentData() == "all"
        self.list.setDragDropMode(
            QAbstractItemView.DragDropMode.InternalMove if sortable else QAbstractItemView.DragDropMode.NoDragDrop
        )
        self.list.setDragDropOverwriteMode(False)
        self.hint.setText("可拖动排序，置顶入口始终排在前面。" if sortable and rows else "")
        self.status.setText(f"{len(rows)} 个入口" if rows else "没有匹配的快捷入口")
        self.update_actions()

    def selected(self):
        item = self.list.currentItem()
        return self.rows.get(item.data(ITEM_ID)) if item is not None else None

    def update_actions(self, *_):
        for control in (self.open_button, self.edit_button, self.delete_button):
            control.setEnabled(self.selected() is not None)

    def edit(self, row):
        editor = ShortcutEditor(row, self.data, self)
        if editor.exec():
            self.refresh()
            self.changed.emit()

    def remove(self):
        row = self.selected()
        if row and confirm(self, "删除快捷入口", f"删除「{row['title']}」入口？", "删除"):
            if perform(self.status, self.data.delete_shortcut, row["id"]) is not FAILED:
                self.refresh()
                self.changed.emit()

    def manage(self):
        dialog = Categories(self.data, "launcher", self)
        dialog.exec()
        if dialog.changed:
            self.refresh()
            self.changed.emit()

    def reorder(self):
        identifiers = [self.list.item(index).data(ITEM_ID) for index in range(self.list.count())]
        if perform(self.status, self.data.reorder_shortcuts, identifiers) is not FAILED:
            self.refresh()
            self.changed.emit()

    def open_entry(self, row):
        if row is None:
            return True
        target = perform(self.status, validate_target, row["kind"], row["target"])
        if target is FAILED:
            return False
        if row["kind"] == "command" and not confirm(
            self, "确认执行命令或脚本",
            f"{row['title']}\n{target}\n{row['arguments']}", "执行",
        ):
            return True
        if row["kind"] == "website":
            if not QDesktopServices.openUrl(QUrl(target)):
                self.status.setText("无法打开网址。")
                return False
        elif perform(self.status, windows_open, row["kind"], target, row["arguments"]) is FAILED:
            return False
        if perform(self.status, self.data.mark_opened, row["id"]) is not FAILED:
            if self.isVisible():
                self.refresh()
            self.changed.emit()
            return True
        return False
