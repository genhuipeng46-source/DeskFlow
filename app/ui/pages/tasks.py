from PySide6.QtCore import QDateTime, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QDateTimeEdit, QDialog, QFormLayout, QHBoxLayout, QLineEdit, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget, QHeaderView,
)

from app.modules.workspace_data import day_bounds, display_time
from app.ui.components import button, label
from app.ui.workspace_widgets import FAILED, ITEM_ID, choice, confirm, perform


PRIORITIES = (("低", 0), ("普通", 1), ("高", 2))
FILTERS = (("未完成", "all"), ("今日", "today"), ("未来七天", "soon"), ("已逾期", "overdue"), ("已完成归档", "done"))


class TaskEditor(QDialog):
    def __init__(self, row, repository, parent):
        super().__init__(parent)
        self.data = repository
        self.row = row or {}
        self.setWindowTitle("编辑待办" if row else "新建待办")
        self.resize(445, 245)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.title_input = QLineEdit(self.row.get("title", ""))
        form.addRow("待办", self.title_input)
        self.priority = choice(PRIORITIES)
        self.priority.setCurrentIndex(self.row.get("priority", 1))
        form.addRow("优先级", self.priority)
        self.due = self.datetime_row(form, "截止时间", self.row.get("due_at"))
        self.reminder = self.datetime_row(form, "提醒时间", self.row.get("remind_at"))
        layout.addLayout(form)
        self.status = label("", "muted", wrap=True)
        layout.addWidget(self.status)
        layout.addStretch()
        actions = QHBoxLayout()
        actions.addStretch()
        cancel = button("取消", "secondary", self)
        cancel.clicked.connect(self.reject)
        save = button("保存待办", "primary", self)
        save.clicked.connect(self.save)
        actions.addWidget(cancel)
        actions.addWidget(save)
        layout.addLayout(actions)
        self.title_input.setFocus()

    @staticmethod
    def datetime_row(form, name, value):
        enabled = QCheckBox("启用")
        date = QDateTimeEdit(QDateTime.fromSecsSinceEpoch(value) if value is not None else QDateTime.currentDateTime())
        date.setMinimumDateTime(QDateTime.fromSecsSinceEpoch(0))
        date.setDisplayFormat("yyyy-MM-dd HH:mm")
        date.setCalendarPopup(True)
        date.setAccessibleName(name)
        enabled.setChecked(value is not None)
        date.setEnabled(enabled.isChecked())
        enabled.toggled.connect(date.setEnabled)
        row = QHBoxLayout()
        row.addWidget(enabled)
        row.addWidget(date, 1)
        form.addRow(name, row)
        return enabled, date

    @staticmethod
    def date_value(pair):
        enabled, date = pair
        return date.dateTime().toSecsSinceEpoch() if enabled.isChecked() else None

    def save(self):
        saved = perform(
            self.status, self.data.save_task, title=self.title_input.text(), priority=self.priority.currentData(),
            due_at=self.date_value(self.due), remind_at=self.date_value(self.reminder), task_id=self.row.get("id"),
        )
        if saved is not FAILED:
            self.accept()


class TasksPage(QWidget):
    changed = Signal()

    def __init__(self, repository, parent=None):
        super().__init__(parent)
        self.data = repository
        self.rows = {}
        body = QVBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        top = QHBoxLayout()
        self.quick = QLineEdit(placeholderText="输入待办，按 Enter 快速添加")
        self.quick.returnPressed.connect(self.quick_add)
        top.addWidget(self.quick, 1)
        add = button("添加", "primary", self)
        add.clicked.connect(self.quick_add)
        top.addWidget(add)
        detail = button("设置日期与提醒", "secondary", self)
        detail.clicked.connect(lambda: self.edit(None))
        top.addWidget(detail)
        body.addLayout(top)
        line = QHBoxLayout()
        self.mode = choice(FILTERS)
        self.mode.currentIndexChanged.connect(self.refresh)
        line.addWidget(self.mode)
        line.addStretch()
        self.status = label("", "muted", wrap=True)
        line.addWidget(self.status)
        body.addLayout(line)

        self.list = QTreeWidget()
        self.list.setRootIsDecorated(False)
        self.list.setHeaderLabels(("待办", "优先级", "截止时间", "提醒时间"))
        self.list.header().setStretchLastSection(False)
        self.list.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column, width in ((1, 64), (2, 128), (3, 128)):
            self.list.setColumnWidth(column, width)
        self.list.setMinimumHeight(260)
        self.list.setAlternatingRowColors(True)
        self.list.itemDoubleClicked.connect(lambda *_: self.edit(self.selected()))
        body.addWidget(self.list, 1)
        actions = QHBoxLayout()
        self.complete_button = button("标记完成", "primary", self)
        self.complete_button.clicked.connect(self.toggle_done)
        actions.addWidget(self.complete_button)
        self.edit_button = button("编辑", "secondary", self)
        self.edit_button.clicked.connect(lambda: self.edit(self.selected()))
        actions.addWidget(self.edit_button)
        self.delete_button = button("删除", "danger", self)
        self.delete_button.clicked.connect(self.remove)
        actions.addWidget(self.delete_button)
        actions.addStretch()
        body.addLayout(actions)
        self.list.currentItemChanged.connect(self.update_actions)
        self.update_actions()

    def refresh(self):
        current = self.selected()
        rows = perform(self.status, self.data.tasks, self.mode.currentData())
        if rows is FAILED:
            return
        if rows == list(self.rows.values()):
            if not self.status.text():
                self.status.setText(f"{len(rows)} 项待办" if rows else "当前没有待办")
            return
        self.rows = {row["id"]: row for row in rows}
        self.list.clear()
        for row in rows:
            item = QTreeWidgetItem((
                row["title"], PRIORITIES[row["priority"]][0], display_time(row["due_at"]),
                display_time(row["remind_at"]),
            ))
            item.setData(0, ITEM_ID, row["id"])
            item.setToolTip(0, row["title"])
            self.list.addTopLevelItem(item)
            if current and current["id"] == row["id"]:
                self.list.setCurrentItem(item)
        self.status.setText(f"{len(rows)} 项待办" if rows else "当前没有待办")
        self.update_actions()

    def selected(self):
        item = self.list.currentItem()
        return self.rows.get(item.data(0, ITEM_ID)) if item is not None else None

    def update_actions(self, *_):
        row = self.selected()
        self.complete_button.setText("恢复未完成" if row and row["completed_at"] is not None else "标记完成")
        for control in (self.complete_button, self.edit_button, self.delete_button):
            control.setEnabled(row is not None)

    def quick_add(self):
        due = day_bounds()[1] - 60 if self.mode.currentData() == "today" else None
        result = perform(self.status, self.data.save_task, title=self.quick.text(), due_at=due)
        if result is not FAILED:
            self.quick.clear()
            self.mode.setCurrentIndex(1 if due is not None else 0)
            self.refresh()
            self.changed.emit()

    def edit(self, row):
        dialog = TaskEditor(row, self.data, self)
        if dialog.exec():
            if row is None:
                self.mode.setCurrentIndex(0)
            self.refresh()
            self.changed.emit()

    def toggle_done(self):
        row = self.selected()
        if row and perform(self.status, self.data.complete_task, row["id"], row["completed_at"] is None) is not FAILED:
            self.refresh()
            self.changed.emit()

    def remove(self):
        row = self.selected()
        if row and confirm(self, "删除待办", f"删除「{row['title']}」？", "删除"):
            if perform(self.status, self.data.delete_task, row["id"]) is not FAILED:
                self.refresh()
                self.changed.emit()

    def open_task(self, row):
        mode = "done" if row["completed_at"] is not None else "all"
        self.mode.setCurrentIndex(self.mode.findData(mode))
        self.refresh()
        self.select_task(row["id"])

    def open_today(self, identifier=None):
        self.mode.setCurrentIndex(1)
        self.refresh()
        if identifier is not None:
            self.select_task(identifier)

    def select_task(self, identifier):
        for index in range(self.list.topLevelItemCount()):
            item = self.list.topLevelItem(index)
            if item.data(0, ITEM_ID) == identifier:
                self.list.setCurrentItem(item)
                self.list.scrollToItem(item)
                break
