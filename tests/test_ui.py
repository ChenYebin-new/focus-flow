from __future__ import annotations

from PySide6.QtCore import Qt

from app.database import Database
from app.ui import MainWindow


def build_window(tmp_path, qtbot):
    database = Database(tmp_path / "ui.db")
    window = MainWindow(database)
    qtbot.addWidget(window)
    project = window.projects.create("界面测试项目")
    window.selected_project_id = project.id
    window.refresh_projects()
    return window, database


def close_window(window, database) -> None:
    window.timer_service.discard()
    window.close()
    database.close()


def test_countdown_mode_enables_duration_controls_and_displays_preset(tmp_path, qtbot):
    window, database = build_window(tmp_path, qtbot)
    try:
        qtbot.mouseClick(window.countdown_mode, Qt.LeftButton)
        assert window.selected_mode == "countdown"
        assert window.countdown_mode.isChecked()
        assert not window.stopwatch_mode.isChecked()
        assert window.duration_input.isEnabled()
        assert all(button.isEnabled() for button in window.preset_buttons)
        assert window.timer_display.text() == "00:25:00"

        window.duration_input.setValue(45)
        window.refresh_timer_view()
        assert window.timer_display.text() == "00:45:00"
    finally:
        close_window(window, database)


def test_starting_countdown_uses_remaining_time_not_stopwatch_elapsed(tmp_path, qtbot):
    window, database = build_window(tmp_path, qtbot)
    try:
        qtbot.mouseClick(window.countdown_mode, Qt.LeftButton)
        window.duration_input.setValue(25)
        qtbot.mouseClick(window.start_button, Qt.LeftButton)
        active = window.timer_service.active
        assert active is not None
        assert active.mode == "countdown"
        assert window.selected_mode == "countdown"
        assert window.countdown_mode.isChecked()
        assert not window.stopwatch_mode.isChecked()
        assert window.timer_display.text().startswith("00:24:")
        assert not window.duration_input.isEnabled()
        assert all(not button.isEnabled() for button in window.preset_buttons)
    finally:
        close_window(window, database)


def test_stopwatch_mode_disables_duration_controls_and_resets_display(tmp_path, qtbot):
    window, database = build_window(tmp_path, qtbot)
    try:
        qtbot.mouseClick(window.countdown_mode, Qt.LeftButton)
        assert window.duration_input.isEnabled()
        qtbot.mouseClick(window.stopwatch_mode, Qt.LeftButton)
        assert window.stopwatch_mode.isChecked()
        assert not window.countdown_mode.isChecked()
        assert not window.duration_input.isEnabled()
        assert all(not button.isEnabled() for button in window.preset_buttons)
        assert window.timer_display.text() == "00:00:00"
    finally:
        close_window(window, database)
