from __future__ import annotations

from PySide6.QtCore import Qt

from app.database import Database
from app.ui import MainWindow


def build_window(tmp_path, qtbot):
    database = Database(tmp_path / "ui.db")
    window = MainWindow(database)
    qtbot.addWidget(window)
    window.send_notification = lambda *_args: None
    window.show()
    project = window.projects.create("界面测试项目")
    window.selected_project_id = project.id
    window.refresh_projects()
    return window, database


def close_window(window, database) -> None:
    window.timer_service.discard()
    window.clock.stop()
    window.close()
    database.close()


def timer_text(window) -> str:
    return f"{window.timer_hours.text()}:{window.timer_minutes.text()}:{window.timer_seconds.text()}"


def resize_focus_window(window, qtbot, width: int, height: int) -> None:
    window.resize(width, height)
    window.show()
    qtbot.wait(20)


def test_navigation_exposes_focus_statistics_and_settings(tmp_path, qtbot):
    window, database = build_window(tmp_path, qtbot)
    try:
        assert window.pages.currentIndex() == 0
        qtbot.mouseClick(window.nav_buttons[1], Qt.LeftButton)
        assert window.pages.currentIndex() == 1
        qtbot.mouseClick(window.nav_buttons[2], Qt.LeftButton)
        assert window.pages.currentIndex() == 2
    finally:
        close_window(window, database)


def test_countdown_mode_displays_preset_and_starts_remaining_timer(tmp_path, qtbot):
    window, database = build_window(tmp_path, qtbot)
    try:
        qtbot.mouseClick(window.countdown_mode, Qt.LeftButton)
        assert window.selected_mode == "study_countdown"
        assert window.duration_input.isEnabled()
        assert timer_text(window) == "00:25:00"
        qtbot.mouseClick(window.preset_buttons[1], Qt.LeftButton)
        assert timer_text(window) == "00:45:00"
        qtbot.mouseClick(window.start_button, Qt.LeftButton)
        assert window.timer_service.active.stage == "study_countdown"
        assert timer_text(window).startswith("00:44:")
    finally:
        close_window(window, database)


def test_pomodoro_completion_offers_manual_break_and_goal_can_change(tmp_path, qtbot):
    window, database = build_window(tmp_path, qtbot)
    try:
        qtbot.mouseClick(window.pomodoro_mode, Qt.LeftButton)
        qtbot.mouseClick(window.start_button, Qt.LeftButton)
        session = window.timer_service.finish(completed=True)
        window.after_session(session, True)
        assert window.pending_stage == "short_break"
        assert not window.next_button.isHidden()
        assert "休息" in window.next_button.text()
        window.navigate(2)
        window.goal_input.setValue(180)
        window.save_goal()
        assert window.settings.daily_goal_minutes() == 180
    finally:
        close_window(window, database)


def test_focus_card_uses_readable_dark_text_and_transparent_labels(tmp_path, qtbot):
    window, database = build_window(tmp_path, qtbot)
    try:
        assert window.timer_display.objectName() == "timerDisplay"
        assert window.timer_hours.text() == "00"
        assert window.timer_first_colon.text() == ":"
        assert window.timer_first_colon.objectName() == "timerColon"
        assert "QWidget { background" not in window.styleSheet()
        assert "QLabel { background:transparent" in window.styleSheet()
        assert "color:#172554" in window.styleSheet()
        assert window.completion_banner.isHidden()
    finally:
        close_window(window, database)


def test_timer_card_adapts_without_clipping_at_supported_window_heights(tmp_path, qtbot):
    window, database = build_window(tmp_path, qtbot)
    try:
        resize_focus_window(window, qtbot, 1080, 700)
        compact_digits = window.timer_hours.font().pixelSize()
        compact_colon = window.timer_first_colon.font().pixelSize()
        assert window.size().width() == 1080 and window.size().height() == 700
        assert window.is_compact_focus_layout
        assert window.timer_display.height() >= window.timer_hours.fontMetrics().height()
        assert window.timer_hours.height() >= window.timer_hours.fontMetrics().height()
        assert not window.round_label.isVisible()
        assert window.start_button.isVisible()
        assert window.start_button.geometry().bottom() <= window.focus_card.contentsRect().bottom()

        resize_focus_window(window, qtbot, 1080, 725)
        assert window.is_compact_focus_layout
        assert window.timer_display.height() >= window.timer_hours.fontMetrics().height()

        resize_focus_window(window, qtbot, 1220, 780)
        assert not window.is_compact_focus_layout
        assert window.timer_hours.font().pixelSize() > compact_digits
        assert window.timer_first_colon.font().pixelSize() > compact_colon
        assert window.timer_display.height() >= window.timer_hours.fontMetrics().height()
    finally:
        close_window(window, database)


def test_compact_pomodoro_keeps_round_label_without_clipping_timer(tmp_path, qtbot):
    window, database = build_window(tmp_path, qtbot)
    try:
        resize_focus_window(window, qtbot, 1080, 700)
        qtbot.mouseClick(window.pomodoro_mode, Qt.LeftButton)
        assert window.round_label.isVisible()
        assert window.round_label.text() == "第 1 / 4 轮"
        assert window.timer_display.height() >= window.timer_hours.fontMetrics().height()
        assert window.round_label.geometry().bottom() < window.start_button.geometry().top()
    finally:
        close_window(window, database)


def test_project_combo_contains_multiple_readable_project_names(tmp_path, qtbot):
    window, database = build_window(tmp_path, qtbot)
    try:
        for name in ("英语阅读", "Python 练习"):
            window.projects.create(name)
        window.refresh_projects()
        names = [window.project_combo.itemText(index) for index in range(window.project_combo.count())]
        assert {"界面测试项目", "英语阅读", "Python 练习"}.issubset(set(names))
        assert "QComboBox QAbstractItemView" in window.styleSheet()
        window.project_combo.setCurrentText("Python 练习")
        assert window.selected_project_id == window.project_combo.currentData()
    finally:
        close_window(window, database)


def test_pending_break_locks_project_and_survives_a_new_window(tmp_path, qtbot):
    window, database = build_window(tmp_path, qtbot)
    try:
        project_id = window.selected_project_id
        qtbot.mouseClick(window.pomodoro_mode, Qt.LeftButton)
        qtbot.mouseClick(window.start_button, Qt.LeftButton)
        session = window.timer_service.finish(completed=True)
        window.after_session(session, True)
        assert not window.project_combo.isEnabled()
        assert window.database.load_pomodoro_state() == (project_id, 1, "short_break")
    finally:
        close_window(window, database)


def test_explicit_exit_persists_active_timer_and_closes_window(tmp_path, qtbot):
    window, database = build_window(tmp_path, qtbot)
    try:
        qtbot.mouseClick(window.start_button, Qt.LeftButton)
        window.request_exit()
        assert database.load_active() is not None
        assert window._exit_requested
    finally:
        window.timer_service.discard()
        window.clock.stop()
        database.close()
