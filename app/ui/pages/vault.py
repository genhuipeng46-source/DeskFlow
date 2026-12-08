from PySide6.QtCore import QSignalBlocker, QSize, QTimer, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QHeaderView, QLabel, QStackedWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from app.security.vault_records import available_types
from app.ui.components import button, card, label
from app.ui.icons import icon
from app.ui.pages.vault_editor import VaultLine
from app.ui.workspace_widgets import ITEM_ID, choice


class VaultPage(QWidget):
    action = Signal(str)
    filter_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.initialized = False
        self.busy = False
        self.current_dialog = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        self.stack = QStackedWidget(self)
        self.make_locked()
        self.make_open()
        layout.addWidget(self.stack, 1)
        self.status = label("", "muted", wrap=True)
        layout.addWidget(self.status)
        self.set_state(initialized=False, unlocked=False)

    def make_locked(self):
        pane = QWidget(self.stack)
        body = QVBoxLayout(pane)
        body.setContentsMargins(0, 0, 0, 0)
        surface, contents = card(pane, margin=25, spacing=13)
        self.mark = QLabel(surface)
        self.mark.setProperty("role", "tile")
        self.mark.setFixedSize(48, 48)
        self.mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        contents.addWidget(self.mark)
        self.heading = label("个人保险库", "section")
        contents.addWidget(self.heading)
        self.description = label("", "muted", wrap=True)
        contents.addWidget(self.description)
        actions = QHBoxLayout()
        self.primary = button("设置主密码", "primary", pane)
        self.primary.clicked.connect(lambda: self.action.emit("unlock" if self.initialized else "initialize"))
        actions.addWidget(self.primary)
        self.pin_button = button("本机 PIN 解锁", "secondary", pane)
        self.pin_button.clicked.connect(lambda: self.action.emit("pin_unlock"))
        self.pin_button.hide()
        actions.addWidget(self.pin_button)
        self.restore = button("恢复加密备份", "secondary", pane)
        self.restore.clicked.connect(lambda: self.action.emit("restore"))
        actions.addWidget(self.restore)
        actions.addStretch()
        contents.addLayout(actions)
        body.addWidget(surface)
        body.addStretch()
        self.stack.addWidget(pane)

    def make_open(self):
        pane = QWidget(self.stack)
        body = QVBoxLayout(pane)
        body.setContentsMargins(0, 0, 0, 0)
        controls = QHBoxLayout()
        self.search = VaultLine()
        self.search.setPlaceholderText("搜索名称、分类或标签")
        self.search.setMaxLength(500)
        self.search.setClearButtonEnabled(True)
        controls.addWidget(self.search, 1)
        self.types = choice((("全部类型", None),))
        controls.addWidget(self.types)
        self.categories = choice((("全部分类", None),))
        controls.addWidget(self.categories)
        self.view = choice((("全部记录", "all"), ("仅收藏", "favorite")))
        controls.addWidget(self.view)
        body.addLayout(controls)
        create = QHBoxLayout()
        self.kind = choice(())
        create.addWidget(self.kind)
        self.open_buttons = {}
        for key, title, style in (
            ("new", "新建记录", "primary"), ("type", "新建类型", "secondary"),
            ("lock", "锁定", "secondary"),
        ):
            control = button(title, style, pane)
            control.clicked.connect(lambda _selected=False, name=key: self.action.emit(name))
            self.open_buttons[key] = control
            create.addWidget(control)
        create.addStretch()
        body.addLayout(create)

        self.rows = QTreeWidget()
        self.rows.setHeaderLabels(("名称", "类型", "分类", "标签"))
        self.rows.setRootIsDecorated(False)
        self.rows.setAlternatingRowColors(True)
        self.rows.header().setStretchLastSection(False)
        self.rows.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column, width in ((1, 86), (2, 84), (3, 105)):
            self.rows.setColumnWidth(column, width)
        self.rows.setMinimumHeight(254)
        self.rows.currentItemChanged.connect(self.update_controls)
        self.rows.itemDoubleClicked.connect(lambda *_: self.action.emit("edit"))
        body.addWidget(self.rows, 1)

        actions = QHBoxLayout()
        for key, title, style in (
            ("edit", "查看或编辑", "primary"), ("website", "打开网址", "secondary"),
            ("delete", "删除", "danger"),
        ):
            control = button(title, style, pane)
            control.clicked.connect(lambda _selected=False, name=key: self.action.emit(name))
            self.open_buttons[key] = control
            actions.addWidget(control)
        actions.addStretch()
        body.addLayout(actions)
        maintenance = QHBoxLayout()
        for key, title in (("export", "导出加密备份"), ("restore", "恢复加密备份"), ("rotate", "修改主密码")):
            control = button(title, "secondary", pane)
            control.clicked.connect(lambda _selected=False, name=key: self.action.emit(name))
            self.open_buttons[key] = control
            maintenance.addWidget(control)
        maintenance.addStretch()
        body.addLayout(maintenance)
        pin_actions = QHBoxLayout()
        for key, title in (("pin_setup", "设置本机 PIN"), ("pin_remove", "移除本机 PIN")):
            control = button(title, "secondary", pane)
            control.clicked.connect(lambda _selected=False, name=key: self.action.emit(name))
            self.open_buttons[key] = control
            pin_actions.addWidget(control)
        pin_actions.addStretch()
        body.addLayout(pin_actions)
        body.addWidget(label("敏感内容请使用记录内的「复制」。Windows 剪贴板历史和云同步仍可能保留副本。", "muted", wrap=True))

        self.debounce = QTimer(self, interval=180, singleShot=True)
        self.debounce.timeout.connect(self.filter_changed)
        self.search.textChanged.connect(lambda: self.debounce.start())
        for control in (self.types, self.categories, self.view):
            control.currentIndexChanged.connect(self.filter_changed)
        self.stack.addWidget(pane)

    def set_theme(self, theme):
        self.mark.setPixmap(icon("vault", theme.accent, 27).pixmap(QSize(27, 27), self.mark.devicePixelRatioF()))

    def set_state(self, *, initialized, unlocked):
        self.initialized = initialized
        self.stack.setCurrentIndex(1 if unlocked else 0)
        if initialized:
            self.heading.setText("保险库已锁定")
            self.description.setText("输入独立主密码，解锁此设备上的加密记录。")
            self.primary.setText("解锁保险库")
        else:
            self.heading.setText("设置本地保险库")
            self.description.setText("请设置独立主密码。保险库内容仅保存在此设备，遗忘主密码后可能无法恢复。")
            self.primary.setText("设置主密码")
        self.update_controls()

    def indicate_pin(self, paired):
        self.pin_button.setVisible(paired)
        self.open_buttons["pin_remove"].setVisible(paired)

    def update_controls(self, *_):
        enabled = not self.busy
        self.primary.setEnabled(enabled)
        self.pin_button.setEnabled(enabled)
        self.restore.setEnabled(enabled)
        for key, control in self.open_buttons.items():
            valid_selection = key not in ("edit", "website", "delete") or self.selected() is not None
            control.setEnabled(key == "lock" or (enabled and valid_selection))

    def selected(self):
        row = self.rows.currentItem()
        return row.data(0, ITEM_ID) if row is not None else None

    def set_busy(self, busy):
        self.busy = busy
        self.update_controls()

    @staticmethod
    def reset_choices(control, entries):
        active = control.currentData()
        with QSignalBlocker(control):
            control.clear()
            for title, value in entries:
                control.addItem(title, value)
            control.setCurrentIndex(max(0, control.findData(active)))

    def render(self, data):
        types = available_types(data)
        options = [(title, key) for key, (title, _fields) in types.items()]
        self.reset_choices(self.types, [("全部类型", None), *options])
        self.reset_choices(self.kind, options)
        categories = sorted({record["category"] for record in data["records"].values() if record["category"]})
        self.reset_choices(self.categories, [("全部分类", None), *((tag, tag) for tag in categories)])
        terms = self.search.text().casefold().split()
        current = self.selected()
        records = sorted(
            data["records"].items(),
            key=lambda item: (not item[1]["pinned"], not item[1]["favorite"], item[1]["title"].casefold()),
        )
        with QSignalBlocker(self.rows):
            self.rows.clear()
            for identifier, row in records:
                if self.types.currentData() not in (None, row["kind"]):
                    continue
                if self.categories.currentData() not in (None, row["category"]):
                    continue
                if self.view.currentData() == "favorite" and not row["favorite"]:
                    continue
                kind_name, fields = types[row["kind"]]
                searchable = [
                    row["title"], kind_name, row["category"], *row["tags"],
                    *(row["fields"].get(field.key, "") for field in fields if field.style != "secret"),
                ]
                haystack = " ".join(searchable).casefold() if terms else ""
                if not all(term in haystack for term in terms):
                    continue
                mark = ("置顶 · " if row["pinned"] else "") + ("收藏 · " if row["favorite"] else "")
                item = QTreeWidgetItem((mark + row["title"], kind_name, row["category"], "，".join(row["tags"])))
                item.setData(0, ITEM_ID, identifier)
                self.rows.addTopLevelItem(item)
                if identifier == current:
                    self.rows.setCurrentItem(item)
        self.update_controls()

    def wipe(self):
        if self.current_dialog is not None:
            self.current_dialog.wipe()
            self.current_dialog.reject()
        with QSignalBlocker(self.search):
            self.search.setText("")
        self.debounce.stop()
        self.rows.clear()
        self.reset_choices(self.types, [("全部类型", None)])
        self.reset_choices(self.categories, [("全部分类", None)])
        self.reset_choices(self.kind, [])
        self.view.setCurrentIndex(0)
        self.status.clear()
