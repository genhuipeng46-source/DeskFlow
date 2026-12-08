from PySide6.QtCore import QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QHBoxLayout, QLineEdit, QListWidget, QPlainTextEdit,
    QSplitter, QStackedWidget, QVBoxLayout, QWidget,
)

from app.modules.workspace_data import display_time
from app.ui.components import button, card, label
from app.ui.workspace_widgets import (
    Categories, FAILED, ITEM_ID, MarkdownView, choice, confirm, perform, row_item, set_categories,
)


class NotesPage(QWidget):
    changed = Signal()
    todos_requested = Signal()

    def __init__(self, repository, parent=None):
        super().__init__(parent)
        self.data = repository
        self.note_id = None
        self.dirty = False
        self.loading = False
        self.trashed = False
        self.view_mode = 0
        self.floaters = {}
        body = QVBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(10)
        toolbar = QHBoxLayout()
        self.search = QLineEdit(placeholderText="搜索标题、正文和标签")
        self.search.setClearButtonEnabled(True)
        toolbar.addWidget(self.search, 1)
        self.mode = choice((("全部", "all"), ("收藏", "favorite"), ("回收站", "trash")))
        toolbar.addWidget(self.mode)
        self.filter_category = choice((("全部分类", None),))
        toolbar.addWidget(self.filter_category)
        add = button("新建备忘录", "primary", self)
        add.clicked.connect(self.create_note)
        toolbar.addWidget(add)
        body.addLayout(toolbar)

        tools = QHBoxLayout()
        categories = button("管理分类", "secondary", self)
        categories.clicked.connect(self.manage_categories)
        tools.addWidget(categories)
        todos = button("前往待办", "secondary", self)
        todos.clicked.connect(self.todos_requested.emit)
        tools.addWidget(todos)
        tools.addStretch()
        self.status = label("", "muted", wrap=True)
        tools.addWidget(self.status)
        body.addLayout(tools)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        self.list = QListWidget()
        self.list.setAccessibleName("备忘录列表")
        self.list.setMinimumWidth(155)
        split.addWidget(self.list)
        self.editor, fields = card(self, margin=14, spacing=8)
        split.addWidget(self.editor)
        split.setSizes((230, 550))
        split.setStretchFactor(1, 1)
        body.addWidget(split, 1)

        self.title = QLineEdit(placeholderText="备忘录标题")
        fields.addWidget(self.title)
        properties = QHBoxLayout()
        self.category = choice((("未分类", None),))
        self.tags = QLineEdit(placeholderText="标签，用逗号分隔")
        self.favorite = QCheckBox("收藏")
        self.pinned = QCheckBox("置顶")
        for field in (self.category, self.tags, self.favorite, self.pinned):
            properties.addWidget(field, 1 if field is self.tags else 0)
        fields.addLayout(properties)

        self.content = QStackedWidget()
        self.text = QPlainTextEdit(placeholderText="开始记录，支持 Markdown")
        self.text.setMinimumHeight(190)
        self.preview = MarkdownView()
        self.content.addWidget(self.text)
        self.content.addWidget(self.preview)
        fields.addWidget(self.content, 1)
        actions = QHBoxLayout()
        self.preview_button = button("预览", "secondary", self)
        self.preview_button.clicked.connect(self.toggle_preview)
        actions.addWidget(self.preview_button)
        self.float_button = button("悬浮", "secondary", self)
        self.float_button.clicked.connect(self.float_note)
        actions.addWidget(self.float_button)
        actions.addStretch()
        self.restore_button = button("恢复", "secondary", self)
        self.restore_button.clicked.connect(self.restore_note)
        actions.addWidget(self.restore_button)
        self.remove_button = button("移到回收站", "danger", self)
        self.remove_button.clicked.connect(self.remove_note)
        actions.addWidget(self.remove_button)
        fields.addLayout(actions)
        self.dates = label("选择或新建一条备忘录", "muted", wrap=True)
        fields.addWidget(self.dates)

        self.autosave = QTimer(self, interval=450, singleShot=True)
        self.autosave.timeout.connect(self.flush)
        self.search_timer = QTimer(self, interval=200, singleShot=True)
        self.search_timer.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda: self.search_timer.start())
        self.mode.currentIndexChanged.connect(self.change_mode)
        self.filter_category.currentIndexChanged.connect(self.refresh)
        self.list.currentItemChanged.connect(self.select_note)
        for field in (self.title, self.tags, self.text):
            field.textChanged.connect(self.mark_dirty)
        self.category.currentIndexChanged.connect(self.mark_dirty)
        self.favorite.toggled.connect(self.mark_dirty)
        self.pinned.toggled.connect(self.mark_dirty)
        self.load_note(None)

    def change_mode(self, index):
        if not self.flush():
            with QSignalBlocker(self.mode):
                self.mode.setCurrentIndex(self.view_mode)
            return
        self.view_mode = index
        self.load_note(None)
        self.refresh()

    def refresh(self, *, reload_editor=False):
        rows = perform(self.status, self.data.categories, "notes")
        if rows is FAILED:
            return
        set_categories(self.filter_category, rows, "全部分类")
        set_categories(self.category, rows, "未分类")
        self.refresh_list()
        if reload_editor:
            self.load_note(self.note_id)

    def refresh_list(self):
        rows = perform(
            self.status, self.data.notes, self.search.text(),
            category=self.filter_category.currentData(), mode=self.mode.currentData(),
        )
        if rows is FAILED:
            return
        with QSignalBlocker(self.list):
            self.list.clear()
            for row in rows:
                flags = ("置顶  " if row["pinned"] else "") + ("收藏  " if row["favorite"] else "")
                name = flags + row["title"]
                item = row_item(name, row["id"])
                item.setToolTip(" · ".join(filter(None, (row["category"], row["tags"], display_time(row["updated_at"])))))
                self.list.addItem(item)
                if row["id"] == self.note_id:
                    self.list.setCurrentItem(item)

    def load_note(self, identifier):
        row = perform(self.status, self.data.note, identifier) if identifier is not None else None
        if row is FAILED:
            return
        self.loading = True
        try:
            self.note_id = row["id"] if row else None
            self.dirty = False
            self.trashed = bool(row and row["deleted_at"] is not None)
            editable = row is not None and not self.trashed
            self.title.setText(row["title"] if row else "")
            self.text.setPlainText(row["body"] if row else "")
            self.tags.setText(row["tags"] if row else "")
            self.category.setCurrentIndex(max(0, self.category.findData(row["category_id"] if row else None)))
            self.favorite.setChecked(bool(row and row["favorite"]))
            self.pinned.setChecked(bool(row and row["pinned"]))
            for control in (self.title, self.text, self.tags, self.category, self.favorite, self.pinned):
                control.setEnabled(editable)
            self.preview_button.setEnabled(row is not None)
            self.preview_button.setVisible(not self.trashed)
            self.float_button.setEnabled(editable)
            self.restore_button.setVisible(self.trashed)
            self.remove_button.setEnabled(row is not None)
            self.remove_button.setText("永久删除" if self.trashed else "移到回收站")
            self.dates.setText(
                f"创建 {display_time(row['created_at'])}  ·  修改 {display_time(row['updated_at'])}"
                if row else "选择或新建一条备忘录"
            )
            self.content.setCurrentIndex(0)
            self.preview_button.setText("预览")
            if self.trashed:
                self.toggle_preview()
        finally:
            self.loading = False

    def select_note(self, item, _previous):
        if item is None:
            return
        identifier = item.data(ITEM_ID)
        if identifier != self.note_id:
            if self.flush():
                self.load_note(identifier)
                self.select_current_item()
            else:
                self.select_current_item()

    def select_current_item(self):
        with QSignalBlocker(self.list):
            self.list.setCurrentRow(next((
                index for index in range(self.list.count())
                if self.list.item(index).data(ITEM_ID) == self.note_id
            ), -1))

    def mark_dirty(self, *_):
        if not self.loading and self.note_id is not None and not self.trashed:
            self.dirty = True
            self.status.setText("待保存…")
            self.autosave.start()

    def flush(self):
        if not self.dirty:
            return True
        self.autosave.stop()
        done = perform(
            self.status, self.data.save_note, self.note_id,
            title=self.title.text(), body=self.text.toPlainText(), tags=self.tags.text(),
            category_id=self.category.currentData(), favorite=self.favorite.isChecked(), pinned=self.pinned.isChecked(),
        )
        if done is FAILED:
            # Retain the editor and retry without discarding user input.
            self.autosave.start(2500)
            return False
        self.autosave.setInterval(450)
        self.dirty = False
        self.status.setText("已保存")
        saved = perform(self.status, self.data.note, self.note_id)
        if saved is not FAILED and saved:
            self.dates.setText(f"创建 {display_time(saved['created_at'])}  ·  修改 {display_time(saved['updated_at'])}")
        if self.note_id in self.floaters:
            pane, view = self.floaters[self.note_id]
            pane.setWindowTitle(self.title.text() or "未命名备忘录")
            view.render(self.text.toPlainText())
        self.refresh_list()
        self.changed.emit()
        return True

    def create_note(self):
        if not self.flush():
            return
        identifier = perform(self.status, self.data.create_note)
        if identifier is not FAILED:
            self.mode.setCurrentIndex(0)
            self.filter_category.setCurrentIndex(0)
            self.search.clear()
            self.load_note(identifier)
            self.refresh_list()
            self.title.setFocus()
            self.title.selectAll()
            self.changed.emit()

    def toggle_preview(self):
        if self.content.currentIndex() == 0:
            self.preview.render(self.text.toPlainText())
            self.content.setCurrentIndex(1)
            self.preview_button.setText("返回编辑")
        elif not self.trashed:
            self.content.setCurrentIndex(0)
            self.preview_button.setText("预览")

    def manage_categories(self):
        if not self.flush():
            return
        dialog = Categories(self.data, "notes", self)
        dialog.exec()
        if dialog.changed:
            self.refresh(reload_editor=True)
            self.changed.emit()

    def remove_note(self):
        if not self.flush():
            return
        if self.trashed and not confirm(self, "永久删除备忘录", "这条备忘录将从回收站删除。", "永久删除"):
            return
        action = self.data.delete_note if self.trashed else self.data.trash_note
        if perform(self.status, action, self.note_id) is not FAILED:
            floater = self.floaters.get(self.note_id)
            if floater:
                floater[0].close()
            self.load_note(None)
            self.refresh_list()
            self.changed.emit()

    def restore_note(self):
        identifier = self.note_id
        if perform(self.status, self.data.trash_note, identifier, restore=True) is not FAILED:
            self.open_note(identifier)
            self.changed.emit()

    def open_note(self, identifier):
        if self.flush():
            self.mode.setCurrentIndex(0)
            self.filter_category.setCurrentIndex(0)
            self.search.clear()
            self.load_note(identifier)
            self.refresh()

    def float_note(self):
        if not self.flush():
            return
        identifier = self.note_id
        if identifier in self.floaters:
            self.floaters[identifier][0].raise_()
            return
        pane = QDialog(None, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        pane.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        pane.setWindowTitle(self.title.text() or "未命名备忘录")
        pane.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        pane.resize(350, 275)
        layout = QVBoxLayout(pane)
        view = MarkdownView(pane)
        view.render(self.text.toPlainText())
        layout.addWidget(view)
        pane.finished.connect(lambda: self.floaters.pop(identifier, None))
        self.floaters[identifier] = (pane, view)
        pane.show()

    def close_floaters(self):
        for pane, _view in list(self.floaters.values()):
            pane.close()
