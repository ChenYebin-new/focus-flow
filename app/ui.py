from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QCloseEvent
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QDialog, QDialogButtonBox,
    QFormLayout, QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QPushButton,
    QSpinBox, QVBoxLayout, QWidget,
)

from .database import Database
from .models import ActiveTimer, Project, StudySession
from .services import ProjectService, TimerService, format_duration, today_total_seconds


class MainWindow(QMainWindow):
    def __init__(self, database: Database) -> None:
        super().__init__()
        self.database = database
        self.projects = ProjectService(database)
        self.timer_service = TimerService(database)
        self.selected_project_id: str | None = None
        self.selected_mode = "stopwatch"
        self.setWindowTitle("FocusFlow · 专注计时")
        self.setMinimumSize(920, 600)
        self.resize(1080, 680)
        self._build_ui()
        self._apply_style()
        self.refresh_projects()
        self.refresh_history()
        self.clock = QTimer(self)
        self.clock.setInterval(250)
        self.clock.timeout.connect(self.on_tick)
        self.clock.start()
        if self.timer_service.active:
            QTimer.singleShot(0, self.ask_to_restore)
        self.refresh_timer_view()

    def _build_ui(self) -> None:
        root = QWidget()
        layout = QHBoxLayout(root)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(20)
        layout.addWidget(self._project_panel(), 2)
        layout.addWidget(self._timer_panel(), 5)
        self.setCentralWidget(root)

    def _project_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("sidebar")
        layout = QVBoxLayout(panel)
        title_row = QHBoxLayout()
        title = QLabel("学习项目")
        title.setObjectName("sectionTitle")
        self.add_project_button = QPushButton("＋ 新建")
        self.add_project_button.clicked.connect(self.create_project)
        title_row.addWidget(title)
        title_row.addStretch()
        title_row.addWidget(self.add_project_button)
        layout.addLayout(title_row)

        self.project_list = QListWidget()
        self.project_list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.project_list.itemSelectionChanged.connect(self.project_selected)
        layout.addWidget(self.project_list)

        actions = QHBoxLayout()
        self.rename_project_button = QPushButton("重命名")
        self.rename_project_button.clicked.connect(self.rename_project)
        self.archive_project_button = QPushButton("归档")
        self.archive_project_button.clicked.connect(self.archive_project)
        actions.addWidget(self.rename_project_button)
        actions.addWidget(self.archive_project_button)
        layout.addLayout(actions)

        self.archived_toggle = QPushButton("查看归档项目")
        self.archived_toggle.setCheckable(True)
        self.archived_toggle.toggled.connect(self.refresh_projects)
        layout.addWidget(self.archived_toggle)
        return panel

    def _timer_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("timerPanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(46, 38, 46, 30)
        layout.setSpacing(16)

        self.current_project_label = QLabel("选择一个学习项目")
        self.current_project_label.setObjectName("currentProject")
        self.current_project_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.current_project_label)

        self.timer_display = QLabel("00:00:00")
        self.timer_display.setObjectName("timerDisplay")
        self.timer_display.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.timer_display)

        mode_layout = QHBoxLayout()
        mode_layout.setAlignment(Qt.AlignCenter)
        self.stopwatch_mode = QPushButton("正向计时")
        self.countdown_mode = QPushButton("倒计时")
        self.stopwatch_mode.setObjectName("modeButton")
        self.countdown_mode.setObjectName("modeButton")
        self.stopwatch_mode.setCheckable(True)
        self.countdown_mode.setCheckable(True)
        self.stopwatch_mode.clicked.connect(lambda: self.select_mode("stopwatch"))
        self.countdown_mode.clicked.connect(lambda: self.select_mode("countdown"))
        mode_layout.addWidget(self.stopwatch_mode)
        mode_layout.addSpacing(16)
        mode_layout.addWidget(self.countdown_mode)
        layout.addLayout(mode_layout)

        preset_layout = QHBoxLayout()
        preset_layout.setAlignment(Qt.AlignCenter)
        self.preset_buttons: list[QPushButton] = []
        for minutes in (25, 45, 60):
            button = QPushButton(f"{minutes} 分钟")
            button.clicked.connect(lambda _checked=False, value=minutes: self.duration_input.setValue(value))
            self.preset_buttons.append(button)
            preset_layout.addWidget(button)
        self.duration_input = QSpinBox()
        self.duration_input.setRange(1, 720)
        self.duration_input.setValue(25)
        self.duration_input.setSuffix(" 分钟")
        self.duration_input.valueChanged.connect(self.duration_changed)
        preset_layout.addWidget(self.duration_input)
        layout.addLayout(preset_layout)

        control_layout = QHBoxLayout()
        control_layout.setAlignment(Qt.AlignCenter)
        self.start_button = QPushButton("开始专注")
        self.start_button.setObjectName("primaryButton")
        self.pause_button = QPushButton("暂停")
        self.resume_button = QPushButton("继续")
        self.finish_button = QPushButton("结束并保存")
        self.discard_button = QPushButton("放弃")
        self.start_button.clicked.connect(self.start_timer)
        self.pause_button.clicked.connect(self.pause_timer)
        self.resume_button.clicked.connect(self.resume_timer)
        self.finish_button.clicked.connect(self.finish_timer)
        self.discard_button.clicked.connect(self.discard_timer)
        for button in (self.start_button, self.pause_button, self.resume_button, self.finish_button, self.discard_button):
            control_layout.addWidget(button)
        layout.addLayout(control_layout)

        layout.addStretch()
        today_title = QLabel("今天已记录")
        today_title.setObjectName("muted")
        today_title.setAlignment(Qt.AlignCenter)
        self.today_total_label = QLabel("00:00:00")
        self.today_total_label.setObjectName("todayTotal")
        self.today_total_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(today_title)
        layout.addWidget(self.today_total_label)

        history_title = QLabel("最近记录")
        history_title.setObjectName("sectionTitle")
        layout.addWidget(history_title)
        self.history_list = QListWidget()
        self.history_list.setMaximumHeight(155)
        self.history_list.setFocusPolicy(Qt.NoFocus)
        layout.addWidget(self.history_list)
        return panel

    def _apply_style(self) -> None:
        self.setStyleSheet("""
            QWidget { background: #F6F7FB; color: #283042; font-family: 'Microsoft YaHei UI'; font-size: 14px; }
            QFrame#sidebar, QFrame#timerPanel { background: #FFFFFF; border: 1px solid #E7E9F0; border-radius: 16px; }
            QLabel#sectionTitle { font-size: 16px; font-weight: 700; }
            QLabel#currentProject { font-size: 21px; font-weight: 600; color: #4D5870; }
            QLabel#timerDisplay { font-size: 76px; font-weight: 700; color: #273B77; padding: 18px; }
            QLabel#todayTotal { font-size: 28px; font-weight: 700; color: #273B77; }
            QLabel#muted { color: #7F879A; }
            QPushButton { background: #F2F4F8; border: 1px solid #E0E4EC; border-radius: 8px; padding: 8px 12px; }
            QPushButton:hover { background: #E8ECF7; }
            QPushButton:disabled { color: #ABB1BF; background: #F8F9FB; }
            QPushButton#primaryButton { background: #526FDB; color: white; border: none; padding: 10px 22px; font-weight: 700; }
            QPushButton#primaryButton:hover { background: #425FC6; }
            QPushButton#modeButton { min-width: 112px; background: #F4F6FA; color: #536078; }
            QPushButton#modeButton:checked { background: #E7ECFD; color: #283D81; border: 1px solid #526FDB; font-weight: 700; }
            QListWidget { background: #FAFBFD; border: 1px solid #E7E9F0; border-radius: 10px; padding: 5px; }
            QListWidget::item { padding: 9px; border-radius: 7px; }
            QListWidget::item:selected { background: #E7ECFD; color: #283D81; font-weight: 700; }
            QRadioButton { spacing: 6px; }
            QSpinBox { min-width: 92px; padding: 6px; background: #FAFBFD; border: 1px solid #E0E4EC; border-radius: 8px; }
        """)

    def refresh_projects(self) -> None:
        keep = self.selected_project_id
        self.project_list.blockSignals(True)
        self.project_list.clear()
        for project in self.database.list_projects(include_archived=self.archived_toggle.isChecked()):
            prefix = "◌ " if project.is_archived else "● "
            item = QListWidgetItem(prefix + project.name)
            item.setData(Qt.UserRole, project.id)
            item.setForeground(QColor("#8B92A3") if project.is_archived else QColor(project.color))
            self.project_list.addItem(item)
            if project.id == keep:
                self.project_list.setCurrentItem(item)
        self.project_list.blockSignals(False)
        if self.project_list.currentItem() is None and self.project_list.count():
            self.project_list.setCurrentRow(0)
        self.project_selected()

    def project_selected(self) -> None:
        item = self.project_list.currentItem()
        self.selected_project_id = item.data(Qt.UserRole) if item else None
        project = self.database.get_project(self.selected_project_id) if self.selected_project_id else None
        if not self.timer_service.active:
            self.current_project_label.setText(project.name if project else "选择一个学习项目")
        enabled = bool(project) and not project.is_archived and not self.timer_service.active
        self.rename_project_button.setEnabled(bool(project) and not self.timer_service.active)
        self.archive_project_button.setEnabled(bool(project) and not self.timer_service.active)
        self.start_button.setEnabled(enabled)

    def create_project(self) -> None:
        name, accepted = QInputDialog.getText(self, "新建学习项目", "项目名称：")
        if accepted:
            try:
                project = self.projects.create(name)
                self.selected_project_id = project.id
                self.archived_toggle.setChecked(False)
                self.refresh_projects()
            except ValueError as error:
                self.show_error(str(error))

    def rename_project(self) -> None:
        project = self.database.get_project(self.selected_project_id) if self.selected_project_id else None
        if not project:
            return
        name, accepted = QInputDialog.getText(self, "重命名项目", "项目名称：", text=project.name)
        if accepted:
            try:
                self.projects.rename(project.id, name)
                self.refresh_projects()
                self.refresh_history()
            except ValueError as error:
                self.show_error(str(error))

    def archive_project(self) -> None:
        project = self.database.get_project(self.selected_project_id) if self.selected_project_id else None
        if not project:
            return
        if project.is_archived:
            self.database.set_project_archived(project.id, False)
        else:
            answer = QMessageBox.question(self, "归档项目", f"归档“{project.name}”？历史记录会保留。")
            if answer != QMessageBox.Yes:
                return
            self.database.set_project_archived(project.id, True)
        self.selected_project_id = None
        self.refresh_projects()

    def start_timer(self) -> None:
        if not self.selected_project_id:
            self.show_error("请先选择或新建一个学习项目。")
            return
        mode = self.selected_mode
        duration = self.duration_input.value() * 60 if mode == "countdown" else None
        try:
            self.timer_service.start(self.selected_project_id, mode, duration)
            self.refresh_timer_view()
        except (ValueError, RuntimeError) as error:
            self.show_error(str(error))

    def select_mode(self, mode: str) -> None:
        """Select a timer mode through the two visible mode buttons."""
        if self.timer_service.active:
            return
        self.selected_mode = mode
        self.stopwatch_mode.blockSignals(True)
        self.countdown_mode.blockSignals(True)
        self.stopwatch_mode.setChecked(mode == "stopwatch")
        self.countdown_mode.setChecked(mode == "countdown")
        self.stopwatch_mode.blockSignals(False)
        self.countdown_mode.blockSignals(False)
        self.refresh_timer_view()

    def duration_changed(self, _minutes: int) -> None:
        """Show an edited countdown duration immediately before starting."""
        if not self.timer_service.active and self.selected_mode == "countdown":
            self.refresh_timer_view()

    def pause_timer(self) -> None:
        try:
            self.timer_service.pause()
        except RuntimeError as error:
            self.show_error(str(error))
        self.refresh_timer_view()

    def resume_timer(self) -> None:
        try:
            self.timer_service.resume()
        except RuntimeError as error:
            self.show_error(str(error))
        self.refresh_timer_view()

    def finish_timer(self) -> None:
        session = self.timer_service.finish(completed=False)
        if session:
            self.after_session(session)

    def discard_timer(self) -> None:
        if QMessageBox.question(self, "放弃本次计时", "确定放弃本次计时且不保存记录吗？") == QMessageBox.Yes:
            self.timer_service.discard()
            self.refresh_timer_view()

    def on_tick(self) -> None:
        session = self.timer_service.poll()
        if session:
            self.after_session(session, completed_message=True)
        self.refresh_timer_view()

    def after_session(self, session: StudySession, completed_message: bool = False) -> None:
        self.refresh_history()
        self.refresh_timer_view()
        if completed_message:
            QMessageBox.information(self, "专注完成", f"“{session.project_name}”的倒计时已完成。\n已自动保存本次学习记录。")
            self.send_notification("FocusFlow", f"{session.project_name} 的专注计时已完成。")

    def refresh_timer_view(self) -> None:
        active = self.timer_service.active
        if active:
            self.selected_mode = active.mode
            project = self.database.get_project(active.project_id)
            self.current_project_label.setText(project.name if project else "正在专注")
            seconds = self.timer_service.remaining_seconds() if active.mode == "countdown" else self.timer_service.elapsed_seconds()
            self.timer_display.setText(format_duration(seconds))
            self.stopwatch_mode.setChecked(active.mode == "stopwatch")
            self.countdown_mode.setChecked(active.mode == "countdown")
            is_running = active.status == "running"
            self.start_button.setVisible(False)
            self.pause_button.setVisible(is_running)
            self.resume_button.setVisible(not is_running)
            self.finish_button.setVisible(True)
            self.discard_button.setVisible(not is_running)
            self.stopwatch_mode.setEnabled(False)
            self.countdown_mode.setEnabled(False)
            self.duration_input.setEnabled(False)
            for button in self.preset_buttons:
                button.setEnabled(False)
        else:
            is_countdown = self.selected_mode == "countdown"
            project = self.database.get_project(self.selected_project_id) if self.selected_project_id else None
            self.current_project_label.setText(project.name if project else "选择一个学习项目")
            self.timer_display.setText(format_duration(self.duration_input.value() * 60) if is_countdown else "00:00:00")
            self.start_button.setVisible(True)
            self.pause_button.setVisible(False)
            self.resume_button.setVisible(False)
            self.finish_button.setVisible(False)
            self.discard_button.setVisible(False)
            self.stopwatch_mode.setEnabled(True)
            self.countdown_mode.setEnabled(True)
            self.stopwatch_mode.setChecked(not is_countdown)
            self.countdown_mode.setChecked(is_countdown)
            self.duration_input.setEnabled(is_countdown)
            for button in self.preset_buttons:
                button.setEnabled(is_countdown)
            self.project_selected()
        self.add_project_button.setEnabled(not active)
        self.rename_project_button.setEnabled(bool(self.selected_project_id) and not active)
        self.archive_project_button.setEnabled(bool(self.selected_project_id) and not active)

    def refresh_history(self) -> None:
        sessions = self.database.recent_sessions()
        self.history_list.clear()
        for session in sessions:
            date = datetime.fromtimestamp(session.ended_at).strftime("%m-%d %H:%M")
            suffix = "完成" if session.completed else "提前结束"
            self.history_list.addItem(f"{date}  ·  {session.project_name}  ·  {format_duration(session.actual_seconds)}  ·  {suffix}")
        self.today_total_label.setText(format_duration(today_total_seconds(sessions)))

    def ask_to_restore(self) -> None:
        active = self.timer_service.active
        if not active:
            return
        if active.status == "running" and active.mode == "countdown" and active.target_end_at and self.timer_service.now() >= active.target_end_at:
            session = self.timer_service.resume_after_restart()
            if session:
                self.after_session(session, completed_message=True)
            return
        dialog = QMessageBox(self)
        dialog.setWindowTitle("恢复未结束的计时")
        dialog.setText("检测到一段未正常结束的学习计时。")
        dialog.setInformativeText("你可以继续计时、按上次保存时刻结算，或放弃这次记录。")
        continue_button = dialog.addButton("继续", QMessageBox.AcceptRole)
        finish_button = dialog.addButton("按上次保存时刻结束", QMessageBox.DestructiveRole)
        discard_button = dialog.addButton("放弃", QMessageBox.RejectRole)
        dialog.exec()
        clicked = dialog.clickedButton()
        if clicked is continue_button:
            self.timer_service.resume_after_restart()
        elif clicked is finish_button:
            session = self.timer_service.finish_at_last_save()
            if session:
                self.after_session(session)
        elif clicked is discard_button:
            self.timer_service.discard()
        self.refresh_timer_view()

    @staticmethod
    def send_notification(title: str, message: str) -> None:
        try:
            from plyer import notification
            notification.notify(title=title, message=message, app_name="FocusFlow", timeout=10)
        except Exception:
            pass

    @staticmethod
    def show_error(message: str) -> None:
        QMessageBox.warning(None, "FocusFlow", message)

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self.timer_service.active:
            event.accept()
            return
        dialog = QMessageBox(self)
        dialog.setWindowTitle("正在专注")
        dialog.setText("当前有未结束的计时。")
        dialog.setInformativeText("关闭后可在下次启动时恢复，或者现在结束并保存。")
        keep = dialog.addButton("保留并关闭", QMessageBox.AcceptRole)
        finish = dialog.addButton("结束并保存", QMessageBox.ActionRole)
        cancel = dialog.addButton("取消", QMessageBox.RejectRole)
        dialog.exec()
        if dialog.clickedButton() is keep:
            self.timer_service.persist()
            event.accept()
        elif dialog.clickedButton() is finish:
            session = self.timer_service.finish(completed=False)
            if session:
                self.refresh_history()
            event.accept()
        else:
            event.ignore()
