from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QCheckBox, QFormLayout, QHBoxLayout, QKeySequenceEdit, QSpinBox, QVBoxLayout, QWidget

from app.core.settings import HOTKEY_ACTIONS, PAGES, PET_SIZE_MAX, PET_SIZE_MIN, PET_STYLES, THEME_OPTIONS, Settings
from app.ui.components import ComboBox, button, card, label


class SettingsPage(QWidget):
    save_requested = Signal(Settings)
    open_data_requested = Signal()
    workspace_transfer_requested = Signal(str)
    vault_requested = Signal(str)

    def __init__(self, settings: Settings, data_root: Path, parent=None):
        super().__init__(parent)
        self.saved = settings
        body = QVBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(16)

        appearance, appearance_layout = card(self, margin=20, spacing=12)
        appearance_layout.addWidget(label("外观", "section"))
        self.theme = self._combo(THEME_OPTIONS, settings.theme, appearance)
        form = self._form()
        form.addRow("应用主题", self.theme)
        appearance_layout.addLayout(form)
        body.addWidget(appearance)

        pet, pet_layout = card(self, margin=20, spacing=12)
        pet_layout.addWidget(label("桌宠", "section"))
        self.pet_visible = QCheckBox("在桌面显示桌宠", pet)
        self.pet_visible.setChecked(settings.pet_visible)
        pet_layout.addWidget(self.pet_visible)
        self.pet_style = self._combo(PET_STYLES, settings.pet_style, pet)
        self.pet_size = self._spin(PET_SIZE_MIN, PET_SIZE_MAX, settings.pet_size, "%", pet)
        self.pet_opacity = self._spin(55, 100, settings.pet_opacity, "%", pet)
        pet_form = self._form()
        pet_form.addRow("造型", self.pet_style)
        pet_form.addRow("大小", self.pet_size)
        pet_form.addRow("不透明度", self.pet_opacity)
        pet_layout.addLayout(pet_form)
        body.addWidget(pet)
        self.pet_visible.toggled.connect(self._clear_status)
        self.pet_style.currentIndexChanged.connect(self._clear_status)
        self.pet_size.valueChanged.connect(self._clear_status)
        self.pet_opacity.valueChanged.connect(self._clear_status)

        general, general_layout = card(self, margin=20, spacing=12)
        general_layout.addWidget(label("通用", "section"))
        self.startup = self._combo(PAGES, settings.startup_page, general)
        form = self._form()
        form.addRow("默认启动页面", self.startup)
        general_layout.addLayout(form)
        self.close_to_tray = QCheckBox("关闭主窗口时隐藏到系统托盘", general)
        self.close_to_tray.setChecked(settings.close_to_tray)
        general_layout.addWidget(self.close_to_tray)
        general_layout.addWidget(label("系统托盘不可用时，关闭窗口会退出应用。", "muted"))
        self.autostart = QCheckBox("登录 Windows 后在托盘启动", general)
        self.autostart.setChecked(settings.autostart)
        self.autostart.toggled.connect(self._clear_status)
        general_layout.addWidget(self.autostart)
        body.addWidget(general)

        keyboard, keyboard_layout = card(self, margin=20, spacing=12)
        keyboard_layout.addWidget(label("全局快捷键", "section"))
        keyboard_layout.addWidget(label("点击输入框后按下组合键，清除输入框可关闭对应快捷键。", "muted", wrap=True))
        keyboard_form = self._form()
        self.hotkey_editors = {}
        for name, shortcut in settings.hotkeys:
            editor = QKeySequenceEdit(QKeySequence.fromString(shortcut, QKeySequence.SequenceFormat.PortableText))
            editor.setMaximumSequenceLength(1)
            editor.setClearButtonEnabled(True)
            editor.setAccessibleName(HOTKEY_ACTIONS[name])
            editor.keySequenceChanged.connect(self._clear_status)
            self.hotkey_editors[name] = editor
            keyboard_form.addRow(HOTKEY_ACTIONS[name], editor)
        keyboard_layout.addLayout(keyboard_form)
        self.hotkey_status = label("", "muted", wrap=True)
        keyboard_layout.addWidget(self.hotkey_status)
        body.addWidget(keyboard)

        performance, performance_layout = card(self, margin=20, spacing=12)
        performance_layout.addWidget(label("性能采集", "section"))
        perf_form = self._form()
        self.system_interval = self._spin(1, 15, settings.system_interval, " 秒", performance)
        self.process_interval = self._spin(3, 30, settings.process_interval, " 秒", performance)
        self.cpu_threshold = self._spin(50, 100, settings.cpu_threshold, "%", performance)
        self.alert_duration = self._spin(5, 300, settings.alert_duration, " 秒", performance)
        self.monitor_paused = QCheckBox("暂停性能采集", performance)
        self.monitor_paused.setChecked(settings.monitor_paused)
        self.hidden_sampling = QCheckBox("隐藏或最小化时低频采集，暂停进程扫描", performance)
        self.hidden_sampling.setChecked(settings.hidden_sampling)
        self.cpu_alert = QCheckBox("启用持续高 CPU 占用提醒", performance)
        self.cpu_alert.setChecked(settings.cpu_alert)
        for title, control in (
            ("系统刷新间隔", self.system_interval), ("进程刷新间隔", self.process_interval),
            ("CPU 提醒阈值", self.cpu_threshold), ("提醒持续时间", self.alert_duration),
        ):
            perf_form.addRow(title, control)
            control.valueChanged.connect(self._clear_status)
        performance_layout.addLayout(perf_form)
        for check in (self.monitor_paused, self.hidden_sampling, self.cpu_alert):
            check.toggled.connect(self._clear_status)
            performance_layout.addWidget(check)
        body.addWidget(performance)

        security, security_layout = card(self, margin=20, spacing=12)
        security_layout.addWidget(label("保险库安全", "section"))
        self.vault_lock_minutes = self._spin(1, 120, settings.vault_lock_minutes, " 分钟", security)
        self.vault_clip_seconds = self._spin(5, 120, settings.vault_clip_seconds, " 秒", security)
        security_form = self._form()
        security_form.addRow("空闲自动锁定", self.vault_lock_minutes)
        security_form.addRow("剪贴板清除时间", self.vault_clip_seconds)
        security_layout.addLayout(security_form)
        self.vault_lock_minutes.valueChanged.connect(self._clear_status)
        self.vault_clip_seconds.valueChanged.connect(self._clear_status)
        security_actions = QHBoxLayout()
        for title, key in (("打开保险库", "open"), ("锁定", "lock"),
                           ("修改主密码", "rotate"), ("导出加密备份", "export")):
            control = button(title, "secondary", security)
            control.clicked.connect(lambda _checked=False, operation=key: self.vault_requested.emit(operation))
            security_actions.addWidget(control)
        security_actions.addStretch()
        security_layout.addLayout(security_actions)
        body.addWidget(security)

        local, local_layout = card(self, margin=20, spacing=12)
        local_layout.addWidget(label("本地数据目录", "section"))
        path = label(str(data_root), "muted", wrap=True)
        path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        directory = QHBoxLayout()
        directory.addWidget(path, 1)
        open_data = button("打开文件夹", "secondary", local)
        open_data.clicked.connect(self.open_data_requested)
        directory.addWidget(open_data)
        local_layout.addLayout(directory)
        local_layout.addWidget(label("普通工作区备份包含备忘录、待办和快捷入口。", "muted", wrap=True))
        transfers = QHBoxLayout()
        for title, key in (("导出备份", "export"), ("合并导入", "merge"), ("恢复备份", "restore")):
            control = button(title, "secondary", local)
            control.clicked.connect(lambda _checked=False, operation=key: self.workspace_transfer_requested.emit(operation))
            transfers.addWidget(control)
        transfers.addStretch()
        local_layout.addLayout(transfers)
        body.addWidget(local)

        actions = QHBoxLayout()
        self.status = label("", "muted", wrap=True)
        actions.addWidget(self.status, 1)
        save = button("保存设置", "primary", self)
        save.clicked.connect(self._save)
        actions.addWidget(save)
        body.addLayout(actions)
        body.addStretch()
        self.theme.currentIndexChanged.connect(self._clear_status)
        self.startup.currentIndexChanged.connect(self._clear_status)
        self.close_to_tray.toggled.connect(self._clear_status)

    @staticmethod
    def _form() -> QFormLayout:
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)
        form.setHorizontalSpacing(24)
        return form

    @staticmethod
    def _combo(options, active, parent) -> ComboBox:
        choice = ComboBox(parent)
        choice.setMinimumWidth(165)
        for key, title in options.items():
            choice.addItem(title, key)
        choice.setCurrentIndex(choice.findData(active))
        return choice

    @staticmethod
    def _spin(low, high, value, suffix, parent):
        control = QSpinBox(parent)
        control.setRange(low, high)
        control.setSuffix(suffix)
        control.setValue(value)
        return control

    def _save(self) -> None:
        keys = tuple((name, editor.keySequence().toString(QKeySequence.SequenceFormat.PortableText))
                     for name, editor in self.hotkey_editors.items())
        self.save_requested.emit(replace(
            self.saved,
            autostart=self.autostart.isChecked(),
            hotkeys=keys,
            theme=self.theme.currentData(),
            startup_page=self.startup.currentData(),
            close_to_tray=self.close_to_tray.isChecked(),
            pet_visible=self.pet_visible.isChecked(),
            pet_style=self.pet_style.currentData(),
            pet_size=self.pet_size.value(),
            pet_opacity=self.pet_opacity.value(),
            vault_lock_minutes=self.vault_lock_minutes.value(),
            vault_clip_seconds=self.vault_clip_seconds.value(),
            system_interval=self.system_interval.value(),
            process_interval=self.process_interval.value(),
            monitor_paused=self.monitor_paused.isChecked(),
            hidden_sampling=self.hidden_sampling.isChecked(),
            cpu_alert=self.cpu_alert.isChecked(),
            cpu_threshold=self.cpu_threshold.value(),
            alert_duration=self.alert_duration.value(),
        ))

    def _clear_status(self) -> None:
        self.status.clear()

    def show_status(self, text: str, *, error: bool = False) -> None:
        self.status.setProperty("role", "error" if error else "muted")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        self.status.setText(text)
