from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from app.modules.metrics import format_bytes, format_duration, format_rate
from app.ui.components import card, label
from app.ui.theme import LIGHT


class Trend(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(152)
        self.samples = ()
        self.theme = None
        self.setAccessibleName("最近五分钟 CPU 和内存占用趋势")

    def paintEvent(self, event):
        if self.theme is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(44, 9, max(1, self.width() - 58), self.height() - 32)
        for value in (0, 25, 50, 75, 100):
            y = bounds.bottom() - bounds.height() * value / 100
            painter.setPen(QColor(self.theme.line))
            painter.drawLine(QPointF(bounds.left(), y), QPointF(bounds.right(), y))
            painter.setPen(QColor(self.theme.muted))
            painter.drawText(QPointF(1, y + 4), f"{value}%")
        painter.drawText(QPointF(bounds.left(), self.height() - 3), "5 分钟前")
        painter.drawText(QPointF(bounds.right() - 28, self.height() - 3), "现在")
        if not self.samples:
            painter.drawText(bounds, Qt.AlignmentFlag.AlignCenter, "等待采样")
            return
        end = self.samples[-1][0]
        for index, color in ((1, self.theme.accent), (2, "#258575" if self.theme == LIGHT else "#69C9B5")):
            painter.setPen(QPen(QColor(color), 2))
            trace = QPainterPath()
            last_time = None
            for sample in self.samples:
                value = sample[index]
                if value is None:
                    last_time = None
                    continue
                point = QPointF(
                    bounds.right() - (end - sample[0]) * bounds.width() / 300,
                    bounds.bottom() - bounds.height() * value / 100,
                )
                if last_time is None or sample[0] - last_time > 20:
                    trace.moveTo(point)
                    painter.drawEllipse(point, 1.8, 1.8)
                else:
                    trace.lineTo(point)
                last_time = sample[0]
            painter.drawPath(trace)


class MonitorPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        body = QVBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(12)
        self.state = label("正在获取实时数据…", "muted")
        body.addWidget(self.state)

        metrics = QGridLayout()
        metrics.setSpacing(12)
        self.values = {}
        for pos, (key, title) in enumerate((
            ("cpu", "CPU 使用率"), ("memory", "内存使用率"), ("disk", "磁盘读写"), ("network", "网络收发"),
        )):
            frame, column = card(self)
            column.addWidget(label(title, "cardTitle"))
            value = label("—", "value")
            detail = label("", "muted", wrap=True)
            column.addWidget(value)
            column.addWidget(detail)
            self.values[key] = (value, detail)
            metrics.addWidget(frame, pos // 2, pos % 2)
        metrics.setColumnStretch(0, 1)
        metrics.setColumnStretch(1, 1)
        body.addLayout(metrics)

        frame, contents = card(self)
        heading = QHBoxLayout()
        heading.addWidget(label("近 5 分钟", "section"))
        heading.addStretch()
        self.cpu_legend = label("● CPU", "muted")
        self.memory_legend = label("● 内存", "muted")
        heading.addWidget(self.cpu_legend)
        heading.addWidget(self.memory_legend)
        contents.addLayout(heading)
        self.trend = Trend(frame)
        contents.addWidget(self.trend)
        body.addWidget(frame)

        frame, contents = card(self)
        contents.addWidget(label("存储卷", "section"))
        self.volumes = label("—", "muted", wrap=True)
        contents.addWidget(self.volumes)
        body.addWidget(frame)
        body.addStretch()

    def set_theme(self, theme):
        self.trend.theme = theme
        self.cpu_legend.setStyleSheet(f"color: {theme.accent};")
        memory_color = "#258575" if theme == LIGHT else "#69C9B5"
        self.memory_legend.setStyleSheet(f"color: {memory_color};")
        self.trend.update()

    def render(self, sample, status):
        self.state.setText(status)
        if sample is None:
            for value, detail in self.values.values():
                value.setText("—")
                detail.clear()
            self.volumes.setText("—")
            self.trend.samples = ()
            self.trend.update()
            return

        percent = f"{sample.cpu:.1f}%" if sample.cpu is not None else "采样中"
        memory_used = sample.total_memory - sample.available_memory
        details = {
            "cpu": (
                percent, f"{sample.cpu_name} · {sample.physical_cores or '—'} 物理核 / "
                f"{sample.logical_cores} 逻辑核 · 已运行 {format_duration(sample.uptime)}",
            ),
            "memory": (
                f"{sample.memory:.1f}%", f"已用 {format_bytes(memory_used)} · "
                f"可用 {format_bytes(sample.available_memory)} / {format_bytes(sample.total_memory)}",
            ),
            "disk": (f"读 {format_rate(sample.disk_read)}", f"写 {format_rate(sample.disk_write)}"),
            "network": (f"下行 {format_rate(sample.download)}", f"上行 {format_rate(sample.upload)}"),
        }
        for key, widgets in self.values.items():
            for widget, text in zip(widgets, details[key]):
                if widget.text() != text:
                    widget.setText(text)
        volumes = "\n".join(
            f"{volume.mount}   可用 {format_bytes(volume.free)} / {format_bytes(volume.total)}"
            for volume in sample.volumes
        )
        if self.volumes.text() != (volumes or "未检测到可读取的本地卷"):
            self.volumes.setText(volumes or "未检测到可读取的本地卷")
        self.trend.samples = sample.history
        self.trend.update()
