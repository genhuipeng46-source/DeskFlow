from random import randint

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QActionGroup, QGuiApplication, QPainter
from PySide6.QtWidgets import (
    QApplication, QDialog, QHBoxLayout, QMenu, QSlider, QSpinBox, QVBoxLayout, QWidget,
)

from app.core.settings import PET_SIZE_DEFAULT, PET_SIZE_MAX, PET_SIZE_MIN, PET_STYLES
from app.ui.components import button, card, label
from app.ui.pet_art import ART_HEIGHT, ART_WIDTH, paint_mushroom, paint_seal


WINDOW_FLAGS = (
    Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
    | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus
)
EDGE_MARGIN = 6
SNAP_DISTANCE = 22


def fit_position(position: QPoint, size: QSize, area: QRect, *, snap=False) -> QPoint:
    def fit(value, low, high):
        high = max(low, high)
        value = max(low, min(value, high))
        if snap:
            if value - low <= SNAP_DISTANCE:
                return low
            if high - value <= SNAP_DISTANCE:
                return high
        return value

    return QPoint(
        fit(position.x(), area.left() + EDGE_MARGIN, area.right() + 1 - size.width() - EDGE_MARGIN),
        fit(position.y(), area.top() + EDGE_MARGIN, area.bottom() + 1 - size.height() - EDGE_MARGIN),
    )


class PetSizeDialog(QDialog):
    def __init__(self, pet, percent):
        super().__init__(pet, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle("调整桌宠大小")
        self.setFixedWidth(320)
        body = QVBoxLayout(self)
        body.setContentsMargins(16, 14, 16, 14)
        body.setSpacing(12)

        heading = QHBoxLayout()
        heading.addWidget(label("缩放比例", "cardTitle"))
        heading.addStretch()
        self.percent = QSpinBox(self)
        self.percent.setAccessibleName("桌宠缩放比例")
        self.percent.setRange(PET_SIZE_MIN, PET_SIZE_MAX)
        self.percent.setSuffix("%")
        self.percent.setValue(percent)
        heading.addWidget(self.percent)
        body.addLayout(heading)

        self.slider = QSlider(Qt.Orientation.Horizontal, self)
        self.slider.setAccessibleName("调整桌宠大小")
        self.slider.setRange(PET_SIZE_MIN, PET_SIZE_MAX)
        self.slider.setValue(percent)
        self.slider.valueChanged.connect(self.percent.setValue)
        self.percent.valueChanged.connect(self.slider.setValue)
        body.addWidget(self.slider)
        ends = QHBoxLayout()
        ends.addWidget(label(f"{PET_SIZE_MIN}%", "muted"))
        ends.addStretch()
        ends.addWidget(label(f"{PET_SIZE_MAX}%", "muted"))
        body.addLayout(ends)

        controls = QHBoxLayout()
        reset = button("恢复默认", "secondary", self)
        reset.clicked.connect(lambda: self.slider.setValue(PET_SIZE_DEFAULT))
        controls.addWidget(reset)
        controls.addStretch()
        cancel = button("取消", "secondary", self)
        cancel.clicked.connect(self.reject)
        controls.addWidget(cancel)
        save = button("保存", "primary", self)
        save.setDefault(True)
        save.clicked.connect(self.accept)
        controls.addWidget(save)
        body.addLayout(controls)
        self.slider.setFocus()


class PetPanel(QWidget):
    visibility_changed = Signal()
    search_requested = Signal()
    capture_requested = Signal()
    task_requested = Signal(int)
    website_requested = Signal(int)
    process_requested = Signal(int)
    content_resized = Signal()
    open_workbench = Signal()
    open_monitor = Signal()

    def __init__(self):
        super().__init__(None, WINDOW_FLAGS)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setWindowTitle("桌宠 · DeskFlow")
        self.setFixedWidth(298)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        frame, contents = card(self, margin=14, spacing=8)
        outer.addWidget(frame)

        header = QHBoxLayout()
        self.heading = label("", "section")
        header.addWidget(self.heading)
        header.addStretch()
        close = button("×", "petClose", frame)
        close.setAccessibleName("收起桌宠面板")
        close.clicked.connect(self.hide)
        header.addWidget(close)
        contents.addLayout(header)
        self.status = label("等待采样", "muted", wrap=True)
        self.status.setAccessibleName("性能采集状态")
        contents.addWidget(self.status)

        stats = QHBoxLayout()
        self.cpu = self._metric(stats, "CPU 使用率")
        self.memory = self._metric(stats, "内存使用率")
        contents.addLayout(stats)
        self.today = label("今日待办 —", "muted")
        contents.addWidget(self.today)
        self.task_rows = self._quick_rows(contents, self.task_requested, 2)
        self.website_rows = self._quick_rows(contents, self.website_requested, 1)
        self.process_title = label("CPU 占用前五", "muted")
        self.process_title.hide()
        contents.addWidget(self.process_title)
        self.process_rows = self._quick_rows(contents, self.process_requested, 5)
        actions = QHBoxLayout()
        monitor = button("系统监控", "secondary", frame)
        monitor.clicked.connect(self.open_monitor)
        workbench = button("工作台", "primary", frame)
        workbench.clicked.connect(self.open_workbench)
        actions.addWidget(monitor)
        actions.addWidget(workbench)
        contents.addLayout(actions)
        capture_tools = QHBoxLayout()
        capture = button("快速记一笔", "secondary", frame)
        capture.clicked.connect(self.capture_requested.emit)
        capture_tools.addWidget(capture)
        search = button("全局搜索", "secondary", frame)
        search.clicked.connect(self.search_requested.emit)
        capture_tools.addWidget(search)
        contents.addLayout(capture_tools)

    def _quick_rows(self, layout, signal, count):
        controls = []
        for _ in range(count):
            control = button("", "quietEntry", self)
            control.clicked.connect(lambda _checked=False, entry=control: signal.emit(entry.property("target")))
            control.hide()
            controls.append(control)
            layout.addWidget(control)
        return controls

    def _set_quick_rows(self, controls, rows):
        changed = False
        for index, control in enumerate(controls):
            changed |= control.isHidden() == (index < len(rows))
            if index >= len(rows):
                control.hide()
                continue
            identifier, title = rows[index]
            display = title if len(title) <= 24 else title[:23] + "…"
            control.setText(display.replace("&", "&&"))
            control.setToolTip(title)
            control.setProperty("target", identifier)
            control.show()
        if changed and self.isVisible():
            self.adjustSize()
            self.content_resized.emit()

    def set_workspace(self, today, count, websites):
        self.today.setText(f"今日待办  {count} 项")
        self._set_quick_rows(self.task_rows, [(row['id'], row['title']) for row in today])
        self._set_quick_rows(self.website_rows, [(row['id'], f"打开 {row['title']}") for row in websites])

    def set_processes(self, groups):
        ranked = sorted((group for group in groups if group.cpu is not None), key=lambda group: group.cpu, reverse=True)
        self.process_title.setVisible(bool(ranked))
        self._set_quick_rows(self.process_rows, [
            (group.root.identity.pid, f"{group.root.name}  {group.cpu:.1f}%") for group in ranked[:5]
        ])

    def showEvent(self, event):
        super().showEvent(event)
        self.visibility_changed.emit()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.visibility_changed.emit()

    @staticmethod
    def _metric(stats, title):
        column = QVBoxLayout()
        column.setSpacing(1)
        column.addWidget(label(title, "muted"))
        value = label("—", "value")
        value.setAccessibleName(title)
        column.addWidget(value)
        stats.addLayout(column, 1)
        return value

    def render(self, sample, status):
        for element, text in (
            (self.status, status),
            (self.cpu, f"{sample.cpu:.1f}%" if sample is not None and sample.cpu is not None else "—"),
            (self.memory, f"{sample.memory:.1f}%" if sample is not None else "—"),
        ):
            if element.text() != text:
                element.setText(text)


class DesktopPet(QWidget):
    open_workbench = Signal()
    open_monitor = Signal()
    hide_requested = Signal()
    position_changed = Signal(QPoint)
    size_requested = Signal()
    style_requested = Signal(str)

    def __init__(self):
        super().__init__(None, WINDOW_FLAGS)
        self.setWindowTitle("DeskFlow 桌宠")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.panel = PetPanel()
        self.panel.open_workbench.connect(self.open_workbench)
        self.panel.open_monitor.connect(self.open_monitor)
        self.panel.content_resized.connect(self._place_panel)
        self.menu = QMenu(self)
        self.menu.addAction("打开工作台", self.open_workbench.emit)
        self.menu.addAction("调整大小…", self.size_requested.emit)
        styles = self.menu.addMenu("换造型")
        group = QActionGroup(styles)
        group.setExclusive(True)
        self.style_actions = {}
        for key, title in PET_STYLES.items():
            action = styles.addAction(title)
            action.setCheckable(True)
            action.triggered.connect(lambda _checked=False, selected=key: self.style_requested.emit(selected))
            group.addAction(action)
            self.style_actions[key] = action
        self.menu.addAction("隐藏桌宠", self.hide_requested.emit)
        self.press_point = None
        self.press_position = QPoint()
        self.dragging = False
        self.initialized = False
        self.dark = False
        self.appearance = None
        self.blinking = False
        self.blink = QTimer(self, singleShot=True)
        self.blink.timeout.connect(self._blink)

        app = QApplication.instance()
        app.screenRemoved.connect(self._reposition)
        app.screenAdded.connect(self._screen_added)
        for screen in app.screens():
            screen.availableGeometryChanged.connect(self._reposition)
        app.primaryScreenChanged.connect(self._reposition)

    def apply_preferences(self, settings):
        self.set_appearance(settings.pet_style)
        size = self._size_at(settings.pet_size)
        size_changed = size != self.size()
        if size_changed:
            self.setFixedSize(size)
        opacity = settings.pet_opacity / 100
        if self.windowOpacity() != opacity:
            self.setWindowOpacity(opacity)
        if not self.initialized or size_changed:
            target = QPoint(*settings.pet_position) if settings.pet_position else None
            if target is None and self.initialized:
                target = self.pos()
            self._place(target)
            self.initialized = True

    def set_appearance(self, appearance):
        self.style_actions[appearance].setChecked(True)
        if self.appearance == appearance:
            return
        self.appearance = appearance
        name = "小红菇" if appearance == "mushroom" else "糯糯"
        self.panel.heading.setText(name)
        self.panel.setWindowTitle(f"{name} · DeskFlow")
        self.setAccessibleName(f"{name}。拖动移动，点击打开面板。")
        self.setToolTip(f"{name} · 拖动移动，点击打开面板")
        self.update()

    @staticmethod
    def _size_at(percent):
        return QSize(ART_WIDTH * percent // 100, ART_HEIGHT * percent // 100)

    def resized_geometry(self, percent, reference=None):
        if reference is None:
            reference = self.geometry()
        size = self._size_at(percent)
        screen = QGuiApplication.screenAt(reference.center()) or self.screen()
        if screen is None:
            return QRect(reference.topLeft(), size)

        area = screen.availableGeometry()
        target = reference.topLeft()
        # Keep the right and bottom margins when resizing next to a screen edge.
        if area.right() - reference.right() <= SNAP_DISTANCE + EDGE_MARGIN:
            target.setX(reference.right() + 1 - size.width())
        if area.bottom() - reference.bottom() <= SNAP_DISTANCE + EDGE_MARGIN:
            target.setY(reference.bottom() + 1 - size.height())
        return QRect(fit_position(target, size, area), size)

    def choose_size(self, percent):
        self.panel.hide()
        original = QRect(self.geometry())
        dialog = PetSizeDialog(self, percent)
        dialog.adjustSize()
        screen = QGuiApplication.screenAt(original.center()) or self.screen()
        if screen is not None:
            area = screen.availableGeometry()
            bounds = original.united(self.resized_geometry(PET_SIZE_MAX, original))
            x = bounds.left() - dialog.width() - 12
            if x < area.left():
                x = bounds.right() + 12
            target = QPoint(x, original.center().y() - dialog.height() // 2)
            dialog.move(fit_position(target, dialog.size(), area))

        def preview(value):
            geometry = self.resized_geometry(value, original)
            self.setFixedSize(geometry.size())
            self.move(geometry.topLeft())

        dialog.slider.valueChanged.connect(preview)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        selected = dialog.slider.value()
        dialog.deleteLater()
        self.setFixedSize(original.size())
        self._place(original.topLeft())
        return selected if accepted else None

    def _place(self, target=None):
        screen = QGuiApplication.screenAt(target + self.rect().center()) if target is not None else None
        if screen is None:
            screen = QGuiApplication.primaryScreen()
            if screen is None:
                return
            area = screen.availableGeometry()
            target = QPoint(area.right() - self.width() - 22, area.bottom() - self.height() - 13)
        self.move(fit_position(target, self.size(), screen.availableGeometry()))
        if self.panel.isVisible():
            self._place_panel()

    def _screen_added(self, screen):
        screen.availableGeometryChanged.connect(self._reposition)
        self._reposition(screen)

    def _reposition(self, _change):
        if self.initialized and not self.dragging:
            self._place(self.pos())

    def _blink(self):
        if not self.isVisible():
            return
        self.blinking = not self.blinking
        self.update()
        self.blink.start(145 if self.blinking else randint(3300, 6800))

    def set_dark(self, dark):
        self.dark = dark
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self.blink.start(randint(3000, 5300))

    def hideEvent(self, event):
        self.blink.stop()
        self.blinking = False
        self.panel.hide()
        self.menu.hide()
        super().hideEvent(event)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.scale(self.width() / ART_WIDTH, self.height() / ART_HEIGHT)
        if self.appearance == "mushroom":
            paint_mushroom(painter, blinking=self.blinking, hovering=self.underMouse())
        else:
            paint_seal(painter, blinking=self.blinking, hovering=self.underMouse(), dark=self.dark)

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.press_point = event.globalPosition().toPoint()
            self.press_position = self.pos()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.press_point is None:
            return
        delta = event.globalPosition().toPoint() - self.press_point
        if not self.dragging and delta.manhattanLength() >= QApplication.startDragDistance():
            self.dragging = True
            self.panel.hide()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        if self.dragging:
            self.move(self.press_position + delta)

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or self.press_point is None:
            return super().mouseReleaseEvent(event)
        dragging = self.dragging
        self.press_point = None
        self.dragging = False
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if dragging:
            screen = QGuiApplication.screenAt(event.globalPosition().toPoint()) or self.screen()
            if screen is not None:
                self.move(fit_position(self.pos(), self.size(), screen.availableGeometry(), snap=True))
            self.position_changed.emit(self.pos())
        else:
            self.toggle_panel()
        event.accept()

    def contextMenuEvent(self, event):
        self.panel.hide()
        self.menu.popup(event.globalPos())
        event.accept()

    def toggle_panel(self):
        if self.panel.isVisible():
            self.panel.hide()
            return
        self.panel.adjustSize()
        self._place_panel()
        self.panel.show()
        self.panel.raise_()

    def _place_panel(self):
        screen = QGuiApplication.screenAt(self.geometry().center()) or self.screen()
        if screen is None:
            return
        area = screen.availableGeometry()
        y = self.y() - self.panel.height() - 4
        if y < area.top():
            y = self.geometry().bottom() + 4
        x = self.geometry().center().x() - self.panel.width() // 2
        self.panel.move(fit_position(QPoint(x, y), self.panel.size(), area))

    def dispose(self):
        self.hide()
        self.panel.deleteLater()
        self.deleteLater()
