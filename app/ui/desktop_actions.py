from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication

from app.core.hotkeys import HotkeyError, WindowsHotkeys
from app.modules.workspace_data import day_bounds
from app.ui.cross_search import CaptureDialog, DesktopSearch
from app.ui.workspace_widgets import FAILED, perform


class DesktopActions(QObject):
    def __init__(self, app, window, tray, pet, workspace_session, vault, parent=None):
        super().__init__(parent)
        self.window = window
        self.pet = pet
        self.stopped = False
        self.workspace_session = workspace_session
        self.workspace = workspace_session.data
        self.vault = vault
        self.search = DesktopSearch(self.workspace, vault, self)
        self.keyboard = WindowsHotkeys(app, self.run_action)
        self.search.dialog.submitted.connect(self.open_result)
        window.search_requested.connect(self.open_search)
        tray.search_requested.connect(self.open_search)
        pet.panel.search_requested.connect(self.open_search)
        pet.panel.capture_requested.connect(lambda: self.capture("note"))
        pet.panel.task_requested.connect(self.open_today)
        pet.panel.website_requested.connect(self.open_shortcut)
        pet.panel.process_requested.connect(self.open_process)

    def start(self):
        self.keyboard.open(int(self.window.winId()))
        try:
            self.keyboard.apply(self.window.settings.hotkeys)
        except HotkeyError as error:
            self.window.settings_page.hotkey_status.setText(str(error))

    def stop(self):
        if self.stopped:
            return
        self.stopped = True
        self.keyboard.close()
        self.search.close()

    def run_action(self, name):
        if name == "lock":
            self.vault.lock()
            return
        if QApplication.activeModalWidget() is not None or self.window.workspace_busy:
            return
        if name == "search":
            if self.search.dialog.isVisible():
                self.search.dialog.hide()
            else:
                self.open_search()
        elif name == "workbench":
            self.window.restore()
        elif name in ("note", "task"):
            self.capture(name)

    def open_search(self):
        if self.window.workspace_busy or QApplication.activeModalWidget() is not None:
            return
        self.pet.panel.hide()
        if self.window.notes_page.flush():
            self.search.show()

    def open_result(self, result):
        self.search.dialog.hide()
        if result.kind in ("quick_note", "quick_task"):
            self.capture(result.target)
        elif result.kind == "note":
            if self.window.navigate("notes"):
                self.window.restore()
                self.window.notes_page.open_note(result.target)
        elif result.kind == "task":
            row = perform(self.window.tasks_page.status, self.workspace.task, result.target)
            if row and row is not FAILED and self.window.navigate("tasks"):
                self.window.restore()
                self.window.tasks_page.open_task(row)
        elif result.kind == "shortcut":
            self.open_shortcut(result.target)
        elif result.kind == "process":
            self.open_process(result.target)
        elif result.kind == "vault" and self.vault.state is not None and self.window.navigate("vault"):
            self.window.restore()
            self.vault.open_from_search(result.target)

    def open_today(self, identifier):
        self.pet.panel.hide()
        if self.window.navigate("tasks"):
            self.window.restore()
            self.window.tasks_page.open_today(identifier)

    def open_process(self, pid):
        self.pet.panel.hide()
        if self.window.navigate("processes"):
            self.window.restore()
            self.window.process_page.search.setText(str(pid))

    def open_shortcut(self, identifier):
        self.pet.panel.hide()
        launch = self.window.launcher_page
        row = perform(launch.status, self.workspace.shortcut, identifier)
        if row and row is not FAILED:
            if row["kind"] == "command":
                if not self.window.navigate("launcher"):
                    return
                self.window.restore()
            if not launch.open_entry(row):
                message = launch.status.text()
                if self.window.navigate("launcher"):
                    self.window.restore()
                    launch.status.setText(message)

    def capture(self, kind):
        if self.window.workspace_busy or QApplication.activeModalWidget() is not None:
            return
        self.search.dialog.hide()
        self.pet.panel.hide()
        dialog = CaptureDialog(kind)

        def save():
            raw = dialog.input.toPlainText().strip()
            if not raw:
                dialog.status.setText("请先输入要保存的内容。")
                return
            if dialog.kind.currentData() == "task":
                identifier = perform(dialog.status, self.workspace.save_task, title=" ".join(raw.splitlines()),
                                     due_at=day_bounds()[1] - 60)
            else:
                first, _, rest = raw.partition("\n")
                identifier = perform(dialog.status, self.workspace.create_note, title=first[:120],
                                     body=rest if len(first) <= 120 else raw)
            if identifier is not FAILED:
                self.workspace_session.refresh_summary()
                if self.window.active_page == "notes":
                    self.window.notes_page.refresh_list()
                if self.window.active_page == "tasks":
                    self.window.tasks_page.refresh()
                dialog.accept()

        dialog.save.clicked.connect(save)
        dialog.exec()
        dialog.deleteLater()
