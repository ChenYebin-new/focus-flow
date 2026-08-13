from __future__ import annotations

from datetime import datetime, timedelta

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QCloseEvent, QFont, QIcon, QPainter, QResizeEvent
from PySide6.QtWidgets import (
    QComboBox, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QInputDialog, QLabel,
    QListWidget, QMainWindow, QMessageBox, QPushButton, QSpinBox, QStackedWidget,
    QSystemTrayIcon, QVBoxLayout, QWidget,
)

from .database import Database, default_database_path
from .models import BREAK_STAGES, StudySession
from .services import (
    POMODORO_FOCUS_SECONDS, ProjectService, SettingsService, TimerService,
    format_duration, natural_week_start, today_total_seconds, weekly_day_totals,
)


STAGE_LABELS = {
    "study_stopwatch": "自由专注",
    "study_countdown": "倒计时专注",
    "pomodoro_focus": "番茄钟专注",
    "short_break": "短休息",
    "long_break": "长休息",
}

COMPACT_WINDOW_MAX_HEIGHT = 740
NORMAL_FOCUS_CARD_MARGINS = (38, 26, 38, 28)
COMPACT_FOCUS_CARD_MARGINS = (26, 14, 26, 16)


class WeeklyChart(QWidget):
    """Small custom chart so bars remain visual primitives, not labels pretending to be bars."""

    def __init__(self) -> None:
        super().__init__()
        self.totals = [0] * 7
        self.setMinimumHeight(190)

    def set_totals(self, totals: list[int]) -> None:
        self.totals = totals
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = self.contentsRect().adjusted(8, 8, -8, -8)
        maximum = max(max(self.totals), 1)
        width = rect.width() / 7
        font = QFont("Microsoft YaHei UI", 9)
        painter.setFont(font)
        for index, seconds in enumerate(self.totals):
            bar_width = max(18, int(width * 0.48))
            height = max(5, int((rect.height() - 38) * seconds / maximum)) if seconds else 5
            x = int(rect.left() + index * width + (width - bar_width) / 2)
            y = rect.bottom() - 26 - height
            painter.setBrush(QColor("#5D63E8")); painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(x, y, bar_width, height, 6, 6)
            painter.setPen(QColor("#687083"))
            day = f"周{'一二三四五六日'[index]}"
            painter.drawText(int(rect.left() + index * width), rect.bottom() - 18, int(width), 18, Qt.AlignCenter, day)


class MainWindow(QMainWindow):
    def __init__(self, database: Database, icon: QIcon | None = None, enable_tray: bool = True) -> None:
        super().__init__()
        self.database = database
        self.projects = ProjectService(database)
        self.settings = SettingsService(database)
        self.timer_service = TimerService(database)
        saved = database.load_pomodoro_state()
        self.pomodoro_project_id, self.pomodoro_round, self.pending_stage = saved or (None, 1, None)
        self.selected_project_id: str | None = self.pomodoro_project_id
        self.selected_mode = "study_stopwatch"
        self.setWindowTitle("FocusFlow · 专注空间")
        if icon:
            self.setWindowIcon(icon)
        self._exit_requested = False
        self.tray_icon: QSystemTrayIcon | None = None
        self._compact_focus_layout: bool | None = None
        self.setMinimumSize(1080, 700)
        self.resize(1220, 780)
        self._build_ui()
        self._apply_style()
        self._update_focus_density()
        self.refresh_projects()
        self.navigate(0)
        self.refresh_all()
        self.clock = QTimer(self)
        self.clock.setInterval(250)
        self.clock.timeout.connect(self.on_tick)
        self.clock.start()
        if enable_tray:
            self._create_tray()
        if self.timer_service.active:
            QTimer.singleShot(0, self.ask_to_restore)

    def _create_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(self.windowIcon(), self)
        from PySide6.QtWidgets import QMenu
        menu = QMenu(self)
        toggle = QAction("显示 / 隐藏 FocusFlow", self)
        toggle.triggered.connect(self.toggle_window_visibility)
        exit_action = QAction("退出 FocusFlow", self)
        exit_action.triggered.connect(self.request_exit)
        menu.addAction(toggle)
        menu.addSeparator()
        menu.addAction(exit_action)
        tray.setContextMenu(menu)
        tray.activated.connect(self._tray_activated)
        tray.show()
        self.tray_icon = tray
        self._refresh_tray()

    def _tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.toggle_window_visibility()

    def toggle_window_visibility(self) -> None:
        if self.isVisible() and not self.isMinimized():
            self.hide()
            return
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def request_exit(self) -> None:
        if self.timer_service.active:
            self.timer_service.persist()
        self._exit_requested = True
        if self.tray_icon:
            self.tray_icon.hide()
        self.close()

    def _refresh_tray(self) -> None:
        if not self.tray_icon:
            return
        active = self.timer_service.active
        if not active:
            self.tray_icon.setToolTip("FocusFlow — 准备开始专注")
            return
        seconds = self.timer_service.remaining_seconds() if active.target_end_at is not None else self.timer_service.elapsed_seconds()
        state = "已暂停" if active.status == "paused" else "正在计时"
        self.tray_icon.setToolTip(f"FocusFlow — {state} {format_duration(seconds)}")

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("appRoot")
        layout = QHBoxLayout(root)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(18)
        layout.addWidget(self._navigation(), 1)
        self.pages = QStackedWidget()
        self.pages.addWidget(self._focus_page())
        self.pages.addWidget(self._statistics_page())
        self.pages.addWidget(self._settings_page())
        layout.addWidget(self.pages, 5)
        self.setCentralWidget(root)

    def _navigation(self) -> QWidget:
        panel = QFrame(); panel.setObjectName("navPanel")
        layout = QVBoxLayout(panel); layout.setContentsMargins(16, 20, 16, 16); layout.setSpacing(7)
        brand = QLabel("FocusFlow")
        brand.setObjectName("brand")
        layout.addWidget(brand)
        tagline = QLabel("专注空间")
        tagline.setObjectName("navCaption")
        layout.addWidget(tagline); layout.addSpacing(28)
        self.nav_buttons: list[QPushButton] = []
        for index, label in enumerate(("专注", "统计", "设置")):
            button = QPushButton(label)
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.clicked.connect(lambda _=False, page=index: self.navigate(page))
            layout.addWidget(button); self.nav_buttons.append(button)
        layout.addStretch()
        self.nav_total = QLabel("今日专注\n00:00:00")
        self.nav_total.setObjectName("navTotal")
        layout.addWidget(self.nav_total)
        return panel

    def _focus_page(self) -> QWidget:
        page = QWidget(); layout = QVBoxLayout(page); layout.setContentsMargins(6, 0, 0, 0); layout.setSpacing(18)
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("今天，慢慢做成一件重要的事")
        title.setObjectName("pageTitle")
        subtitle = QLabel("选择项目和模式，开始一段不被打扰的专注。")
        subtitle.setObjectName("pageSubtitle")
        title_box.addWidget(title); title_box.addWidget(subtitle); header.addLayout(title_box); header.addStretch()
        self.focus_goal = QLabel(); self.focus_goal.setObjectName("goalPill"); header.addWidget(self.focus_goal)
        layout.addLayout(header)
        layout.addWidget(self._focus_card())
        bottom = QHBoxLayout(); bottom.setSpacing(18); bottom.addWidget(self._project_card(), 3); bottom.addWidget(self._recent_card(), 4); layout.addLayout(bottom)
        return page

    def _focus_card(self) -> QWidget:
        card = QFrame(); card.setObjectName("focusCard")
        self.focus_card = card
        self.focus_card_layout = QVBoxLayout(card); self.focus_card_layout.setContentsMargins(*NORMAL_FOCUS_CARD_MARGINS); self.focus_card_layout.setSpacing(12)
        self.completion_banner = QLabel()
        self.completion_banner.setObjectName("completionBanner")
        self.completion_banner.setAlignment(Qt.AlignCenter)
        self.completion_banner.setWordWrap(True)
        self.focus_card_layout.addWidget(self.completion_banner)
        self.stage_label = QLabel("自由专注"); self.stage_label.setObjectName("eyebrow"); self.stage_label.setAlignment(Qt.AlignCenter); self.focus_card_layout.addWidget(self.stage_label)
        self.project_label = QLabel("选择一个学习项目"); self.project_label.setObjectName("focusProject"); self.project_label.setAlignment(Qt.AlignCenter); self.focus_card_layout.addWidget(self.project_label)
        self.timer_display = QWidget(); self.timer_display.setObjectName("timerDisplay")
        timer_layout = QHBoxLayout(self.timer_display); timer_layout.setContentsMargins(0, 0, 0, 0); timer_layout.setSpacing(6); timer_layout.setAlignment(Qt.AlignCenter)
        self.timer_hours = self._label("00", "timerDigits"); self.timer_first_colon = self._label(":", "timerColon")
        self.timer_minutes = self._label("00", "timerDigits"); self.timer_second_colon = self._label(":", "timerColon")
        self.timer_seconds = self._label("00", "timerDigits")
        self.timer_parts = (self.timer_hours, self.timer_first_colon, self.timer_minutes, self.timer_second_colon, self.timer_seconds)
        for part in self.timer_parts: timer_layout.addWidget(part)
        self.focus_card_layout.addWidget(self.timer_display)
        self.round_label = QLabel(); self.round_label.setObjectName("roundLabel"); self.round_label.setAlignment(Qt.AlignCenter); self.focus_card_layout.addWidget(self.round_label)
        modes = QHBoxLayout(); modes.setAlignment(Qt.AlignCenter); modes.setSpacing(0)
        self.free_mode = self._mode_button("自由计时", "study_stopwatch")
        self.countdown_mode = self._mode_button("倒计时", "study_countdown")
        self.pomodoro_mode = self._mode_button("番茄钟", "pomodoro_focus")
        self.stopwatch_mode = self.free_mode
        for button in (self.free_mode, self.countdown_mode, self.pomodoro_mode): modes.addWidget(button)
        self.focus_card_layout.addLayout(modes)
        duration = QHBoxLayout(); duration.setAlignment(Qt.AlignCenter); duration.setSpacing(8)
        self.preset_buttons: list[QPushButton] = []
        for minutes in (25, 45, 60):
            button = QPushButton(f"{minutes} 分钟"); button.setObjectName("presetButton"); button.clicked.connect(lambda _=False, value=minutes: self.set_duration(value)); duration.addWidget(button); self.preset_buttons.append(button)
        self.duration_input = QSpinBox(); self.duration_input.setRange(1, 720); self.duration_input.setValue(25); self.duration_input.setSuffix(" 分钟"); self.duration_input.valueChanged.connect(lambda _: self.refresh_focus()); duration.addWidget(self.duration_input)
        self.focus_card_layout.addLayout(duration)
        controls = QHBoxLayout(); controls.setAlignment(Qt.AlignCenter); controls.setSpacing(10)
        self.start_button = self._button("开始专注", "primaryButton", self.start_timer)
        self.pause_button = self._button("暂停", "secondaryButton", self.pause_timer)
        self.resume_button = self._button("继续", "primaryButton", self.resume_timer)
        self.finish_button = self._button("结束并保存", "secondaryButton", self.finish_timer)
        self.discard_button = self._button("放弃", "dangerButton", self.discard_timer)
        self.next_button = self._button("开始休息", "primaryButton", self.start_pending_stage)
        for button in (self.start_button, self.pause_button, self.resume_button, self.finish_button, self.discard_button, self.next_button): controls.addWidget(button)
        self.focus_card_layout.addLayout(controls)
        return card

    def _mode_button(self, text: str, mode: str) -> QPushButton:
        button = QPushButton(text); button.setObjectName("modeButton"); button.setCheckable(True); button.clicked.connect(lambda: self.select_mode(mode)); return button

    def _button(self, text: str, object_name: str, callback) -> QPushButton:
        button = QPushButton(text); button.setObjectName(object_name); button.clicked.connect(callback); return button

    def _project_card(self) -> QWidget:
        card = QFrame(); card.setObjectName("surfaceCard"); layout = QVBoxLayout(card); layout.setContentsMargins(22, 20, 22, 20); layout.setSpacing(12)
        header = QHBoxLayout(); heading = QLabel("当前项目"); heading.setObjectName("cardTitle"); header.addWidget(heading); header.addStretch(); header.addWidget(self._button("＋ 新建", "textButton", self.create_project)); layout.addLayout(header)
        self.project_combo = QComboBox(); self.project_combo.currentIndexChanged.connect(self.project_selected); layout.addWidget(self.project_combo)
        actions = QHBoxLayout(); actions.addWidget(self._button("重命名", "secondaryButton", self.rename_project)); actions.addWidget(self._button("归档", "secondaryButton", self.archive_project)); layout.addLayout(actions)
        self.project_hint = QLabel("计时或等待下一阶段时会锁定项目，确保学习与休息记录始终属于同一个项目。")
        self.project_hint.setObjectName("mutedText"); self.project_hint.setWordWrap(True); layout.addWidget(self.project_hint); layout.addStretch(); return card

    def _recent_card(self) -> QWidget:
        card = QFrame(); card.setObjectName("surfaceCard"); layout = QVBoxLayout(card); layout.setContentsMargins(22, 20, 22, 20)
        heading = QLabel("最近记录"); heading.setObjectName("cardTitle"); layout.addWidget(heading)
        self.recent_list = QListWidget(); self.recent_list.setObjectName("recordList"); self.recent_list.setFocusPolicy(Qt.NoFocus); layout.addWidget(self.recent_list); return card

    def _statistics_page(self) -> QWidget:
        page = QWidget(); layout = QVBoxLayout(page); layout.setContentsMargins(6, 0, 0, 0); layout.setSpacing(18)
        title = QLabel("专注统计"); title.setObjectName("pageTitle"); layout.addWidget(title)
        subtitle = QLabel("所有学习统计只计算专注阶段，休息记录单独保留。")
        subtitle.setObjectName("pageSubtitle"); layout.addWidget(subtitle)
        metrics = QHBoxLayout(); self.stat_today = self._metric("今日学习"); self.stat_goal = self._metric("今日目标完成"); self.stat_pomodoros = self._metric("今日完成番茄钟")
        for card in (self.stat_today, self.stat_goal, self.stat_pomodoros): metrics.addWidget(card)
        layout.addLayout(metrics)
        body = QHBoxLayout(); chart_card = QFrame(); chart_card.setObjectName("surfaceCard"); chart_layout = QVBoxLayout(chart_card); chart_layout.setContentsMargins(22, 20, 22, 20); chart_layout.addWidget(self._label("本周学习时长", "cardTitle")); self.week_chart = WeeklyChart(); chart_layout.addWidget(self.week_chart); body.addWidget(chart_card, 3)
        ranking = QFrame(); ranking.setObjectName("surfaceCard"); ranking_layout = QVBoxLayout(ranking); ranking_layout.setContentsMargins(22, 20, 22, 20); ranking_layout.addWidget(self._label("本周项目排行", "cardTitle")); self.ranking_list = QListWidget(); self.ranking_list.setObjectName("recordList"); ranking_layout.addWidget(self.ranking_list); body.addWidget(ranking, 2); layout.addLayout(body)
        records = QFrame(); records.setObjectName("surfaceCard"); records_layout = QVBoxLayout(records); records_layout.setContentsMargins(22, 20, 22, 20); records_layout.addWidget(self._label("学习与休息记录", "cardTitle")); self.statistics_records = QListWidget(); self.statistics_records.setObjectName("recordList"); records_layout.addWidget(self.statistics_records); layout.addWidget(records, 2)
        return page

    def _metric(self, caption: str) -> QWidget:
        card = QFrame(); card.setObjectName("metricCard"); layout = QVBoxLayout(card); layout.setContentsMargins(20, 18, 20, 18); layout.addWidget(self._label(caption, "mutedText")); value = self._label("—", "metricValue"); layout.addWidget(value); card.value_label = value; return card

    def _settings_page(self) -> QWidget:
        page = QWidget(); layout = QVBoxLayout(page); layout.setContentsMargins(6, 0, 0, 0); layout.setSpacing(18); layout.addWidget(self._label("设置", "pageTitle"))
        layout.addWidget(self._label("调整目标与查看 FocusFlow 的本地数据边界。", "pageSubtitle"))
        goal_card = QFrame(); goal_card.setObjectName("surfaceCard"); goal_layout = QVBoxLayout(goal_card); goal_layout.setContentsMargins(22, 20, 22, 20); goal_layout.addWidget(self._label("每日专注目标", "cardTitle")); goal_layout.addWidget(self._label("范围为 30 至 720 分钟，休息不计入目标。", "mutedText"))
        row = QHBoxLayout(); self.goal_input = QSpinBox(); self.goal_input.setRange(30, 720); self.goal_input.setSuffix(" 分钟"); self.goal_save_status = self._label("", "saveStatus"); row.addWidget(self.goal_input); row.addWidget(self._button("保存目标", "primaryButton", self.save_goal)); row.addWidget(self.goal_save_status); row.addStretch(); goal_layout.addLayout(row); layout.addWidget(goal_card)
        rules = QFrame(); rules.setObjectName("surfaceCard"); rules_layout = QVBoxLayout(rules); rules_layout.setContentsMargins(22, 20, 22, 20); rules_layout.addWidget(self._label("番茄钟规则", "cardTitle")); rules_layout.addWidget(self._label("专注 25 分钟；短休息 5 分钟；每完成第 4 轮专注后，建议长休息 15 分钟。\n每次专注结束后由你决定何时开始休息。", "bodyText")); layout.addWidget(rules)
        privacy = QFrame(); privacy.setObjectName("surfaceCard"); privacy_layout = QVBoxLayout(privacy); privacy_layout.setContentsMargins(22, 20, 22, 20); privacy_layout.addWidget(self._label("数据与隐私", "cardTitle")); path = self._label(f"所有数据仅保存在当前电脑：\n{default_database_path()}", "mutedText"); path.setWordWrap(True); privacy_layout.addWidget(path); layout.addWidget(privacy); layout.addStretch(); return page

    @staticmethod
    def _label(text: str, object_name: str) -> QLabel:
        label = QLabel(text); label.setObjectName(object_name); return label

    def _apply_style(self) -> None:
        self.setStyleSheet("""
            QWidget#appRoot { background:#F7F6F3; font-family:'Microsoft YaHei UI','Segoe UI',sans-serif; color:#1F2937; }
            QLabel { background:transparent; color:#1F2937; } QFrame#navPanel { background:#202A44; border-radius:20px; }
            QLabel#brand { color:#FFFFFF; font-size:24px; font-weight:800; } QLabel#navCaption { color:#AAB5CE; font-size:12px; }
            QPushButton#navButton { color:#CDD6E7; text-align:left; background:transparent; border:0; border-radius:10px; padding:12px 14px; font-size:15px; }
            QPushButton#navButton:hover { background:#2C3857; color:#FFFFFF; } QPushButton#navButton:checked { background:#5564D9; color:#FFFFFF; font-weight:700; }
            QLabel#navTotal { color:#EAF0FF; background:#2C3857; border-radius:12px; padding:12px; font-size:13px; }
            QLabel#pageTitle { color:#16213A; font-size:26px; font-weight:800; } QLabel#pageSubtitle { color:#687083; font-size:14px; }
            QLabel#goalPill { color:#3648B5; background:#E8ECFF; border:1px solid #D5DCFF; border-radius:15px; padding:9px 13px; font-weight:700; }
            QFrame#focusCard { background:#FFFFFF; border:1px solid #E7E8ED; border-top:4px solid #6673E8; border-radius:20px; }
            QLabel#completionBanner { color:#2F5C3C; background:#EAF7EE; border:1px solid #CBE9D2; border-radius:9px; padding:8px; font-weight:700; }
            QLabel#eyebrow { color:#596579; font-size:13px; font-weight:700; } QLabel#focusProject { color:#27334A; font-size:22px; font-weight:700; }
            QWidget#timerDisplay { background:transparent; } QLabel#timerDigits { color:#172554; font-family:'Segoe UI Semibold','Microsoft YaHei UI'; font-size:68px; font-weight:800; padding:0; }
            QLabel#timerColon { color:#64748B; font-family:'Segoe UI','Microsoft YaHei UI'; font-size:44px; font-weight:600; padding:0 1px 8px 1px; }
            QLabel#timerDigits[compact="true"] { font-size:48px; } QLabel#timerColon[compact="true"] { font-size:32px; padding-bottom:5px; }
            QLabel#eyebrow[compact="true"] { font-size:12px; } QLabel#focusProject[compact="true"] { font-size:19px; }
            QLabel#roundLabel { color:#667085; font-size:13px; min-height:18px; }
            QFrame#surfaceCard, QFrame#metricCard { background:#FFFFFF; border:1px solid #E7E8ED; border-radius:16px; }
            QLabel#cardTitle { color:#26334A; font-size:16px; font-weight:800; } QLabel#bodyText { color:#445166; font-size:14px; } QLabel#mutedText { color:#727B8C; font-size:13px; }
            QLabel#metricValue { color:#273B82; font-size:28px; font-weight:800; } QLabel#saveStatus { color:#2F7A48; font-size:13px; font-weight:700; }
            QPushButton { min-height:20px; border-radius:9px; padding:8px 13px; font-family:'Microsoft YaHei UI','Segoe UI'; }
            QPushButton#modeButton { min-width:112px; color:#506078; background:#F3F5F8; border:1px solid #DFE4EC; border-radius:0; }
            QPushButton#modeButton:first { border-top-left-radius:9px; border-bottom-left-radius:9px; } QPushButton#modeButton:last { border-top-right-radius:9px; border-bottom-right-radius:9px; }
            QPushButton#modeButton:hover { background:#EAF0FF; } QPushButton#modeButton:checked { color:#FFFFFF; background:#5264D8; border-color:#5264D8; font-weight:700; }
            QPushButton#primaryButton { color:#FFFFFF; background:#5264D8; border:1px solid #5264D8; font-weight:700; } QPushButton#primaryButton:hover { background:#4658C9; }
            QPushButton#secondaryButton, QPushButton#textButton, QPushButton#presetButton { color:#38465E; background:#FFFFFF; border:1px solid #DCE1E9; } QPushButton#secondaryButton:hover, QPushButton#textButton:hover, QPushButton#presetButton:hover { background:#F1F4F9; border-color:#BFC9DB; }
            QPushButton#dangerButton { color:#B54444; background:#FFF8F7; border:1px solid #F0D1CF; } QPushButton#dangerButton:hover { background:#FDECEA; }
            QPushButton:disabled { color:#AAB1BE; background:#F5F6F8; border-color:#ECEEF2; }
            QComboBox, QSpinBox { color:#27334A; background:#FFFFFF; border:1px solid #DCE1E9; border-radius:9px; padding:8px 10px; min-height:22px; }
            QComboBox:hover, QSpinBox:hover { border-color:#AEBBDA; } QComboBox QAbstractItemView { color:#27334A; background:#FFFFFF; border:1px solid #C9D1DF; border-radius:8px; padding:4px; outline:0; selection-background-color:#E8ECFF; selection-color:#263A9B; } QComboBox QAbstractItemView::item { min-height:30px; padding:7px 10px; } QComboBox QAbstractItemView::item:hover { background:#F1F4FF; color:#1E3A8A; }
            QListWidget#recordList { color:#334155; background:transparent; border:0; outline:0; } QListWidget#recordList::item { padding:9px 8px; border-bottom:1px solid #EEF0F3; } QListWidget#recordList::item:selected { background:#EEF2FF; color:#25377D; }
        """)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if hasattr(self, "timer_display"):
            self._update_focus_density()

    def _update_focus_density(self) -> None:
        compact = self.height() <= COMPACT_WINDOW_MAX_HEIGHT
        if compact == self._compact_focus_layout:
            return
        self._compact_focus_layout = compact
        margins = COMPACT_FOCUS_CARD_MARGINS if compact else NORMAL_FOCUS_CARD_MARGINS
        self.focus_card_layout.setContentsMargins(*margins)
        self.focus_card_layout.setSpacing(8 if compact else 12)
        for label in (*self.timer_parts, self.stage_label, self.project_label):
            label.setProperty("compact", compact)
            label.style().unpolish(label)
            label.style().polish(label)
        self.timer_display.setFixedHeight(max(part.sizeHint().height() for part in self.timer_parts) + 4)
        self.focus_card_layout.invalidate()

    @property
    def is_compact_focus_layout(self) -> bool:
        return bool(self._compact_focus_layout)

    def navigate(self, page: int) -> None:
        self.pages.setCurrentIndex(page)
        for index, button in enumerate(self.nav_buttons): button.setChecked(index == page)
        effect = QGraphicsOpacityEffect(self.pages.currentWidget()); self.pages.currentWidget().setGraphicsEffect(effect)
        animation = QPropertyAnimation(effect, b"opacity", self); animation.setDuration(140); animation.setStartValue(0.72); animation.setEndValue(1.0); animation.setEasingCurve(QEasingCurve.OutCubic); animation.start(QPropertyAnimation.DeleteWhenStopped)
        if page == 1: self.refresh_statistics()

    def refresh_projects(self) -> None:
        current = self.selected_project_id
        self.project_combo.blockSignals(True); self.project_combo.clear()
        for project in self.database.list_projects(): self.project_combo.addItem(project.name, project.id)
        index = self.project_combo.findData(current)
        if index >= 0: self.project_combo.setCurrentIndex(index)
        self.project_combo.blockSignals(False)
        self.project_selected()

    def project_selected(self) -> None:
        if self._project_locked():
            index = self.project_combo.findData(self._locked_project_id())
            if index >= 0: self.project_combo.blockSignals(True); self.project_combo.setCurrentIndex(index); self.project_combo.blockSignals(False)
            return
        self.selected_project_id = self.project_combo.currentData()
        self.refresh_focus()

    def _locked_project_id(self) -> str | None:
        return self.timer_service.active.project_id if self.timer_service.active else self.pomodoro_project_id if self.pending_stage else None

    def _project_locked(self) -> bool:
        return self.timer_service.active is not None or self.pending_stage is not None

    def create_project(self) -> None:
        name, accepted = QInputDialog.getText(self, "新建学习项目", "项目名称：")
        if not accepted: return
        try:
            project = self.projects.create(name); self.selected_project_id = project.id; self.refresh_projects()
        except ValueError as error: self.show_error(str(error))

    def rename_project(self) -> None:
        if self._project_locked(): return self.show_error("计时或等待下一阶段时不能修改项目。")
        project = self.database.get_project(self.selected_project_id) if self.selected_project_id else None
        if not project: return
        name, accepted = QInputDialog.getText(self, "重命名项目", "项目名称：", text=project.name)
        if accepted:
            try: self.projects.rename(project.id, name); self.refresh_projects()
            except ValueError as error: self.show_error(str(error))

    def archive_project(self) -> None:
        if self._project_locked(): return self.show_error("计时或等待下一阶段时不能归档项目。")
        project = self.database.get_project(self.selected_project_id) if self.selected_project_id else None
        if project and QMessageBox.question(self, "归档项目", f"归档“{project.name}”？历史记录会保留。") == QMessageBox.Yes:
            self.database.set_project_archived(project.id, True); self.selected_project_id = None; self.refresh_projects()

    def select_mode(self, mode: str) -> None:
        if not self._project_locked(): self.selected_mode = mode; self.refresh_focus()

    def set_duration(self, minutes: int) -> None:
        self.duration_input.setValue(minutes); self.select_mode("study_countdown")

    def start_timer(self) -> None:
        if not self.selected_project_id: return self.show_error("请先创建并选择一个学习项目。")
        try:
            if self.selected_mode == "pomodoro_focus":
                self.pomodoro_project_id = self.selected_project_id; self._persist_pomodoro()
                self.timer_service.start_pomodoro_focus(self.selected_project_id, self.pomodoro_round)
            elif self.selected_mode == "study_countdown": self.timer_service.start(self.selected_project_id, "study_countdown", self.duration_input.value() * 60)
            else: self.timer_service.start(self.selected_project_id, "study_stopwatch")
            self.refresh_all()
        except (ValueError, RuntimeError) as error: self.show_error(str(error))

    def start_pending_stage(self) -> None:
        project_id = self.pomodoro_project_id
        if not self.pending_stage or not project_id: return
        try:
            if self.pending_stage in BREAK_STAGES: self.timer_service.start_break(project_id, self.pomodoro_round)
            else:
                self.pomodoro_round = 1 if self.pomodoro_round == 4 else self.pomodoro_round + 1
                self.timer_service.start_pomodoro_focus(project_id, self.pomodoro_round)
            self.pending_stage = None; self._persist_pomodoro(); self.refresh_all()
        except RuntimeError as error: self.show_error(str(error))

    def pause_timer(self) -> None:
        try: self.timer_service.pause()
        except RuntimeError as error: self.show_error(str(error))
        self.refresh_focus()

    def resume_timer(self) -> None:
        try: self.timer_service.resume()
        except RuntimeError as error: self.show_error(str(error))
        self.refresh_focus()

    def finish_timer(self) -> None:
        session = self.timer_service.finish(False)
        if session: self.after_session(session, False)

    def discard_timer(self) -> None:
        if QMessageBox.question(self, "放弃计时", "确定放弃本次计时且不保存记录吗？") == QMessageBox.Yes:
            self.timer_service.discard(); self._clear_pomodoro_if_active(); self.refresh_all()

    def on_tick(self) -> None:
        session = self.timer_service.poll()
        if session: self.after_session(session, True)
        self.refresh_focus()

    def after_session(self, session: StudySession, completed: bool) -> None:
        if completed and session.stage == "pomodoro_focus":
            self.pomodoro_project_id = session.project_id
            self.pomodoro_round = session.pomodoro_round or 1
            self.pending_stage = "long_break" if self.pomodoro_round == 4 else "short_break"
        elif completed and session.stage in BREAK_STAGES:
            self.pomodoro_project_id = session.project_id
            self.pomodoro_round = session.pomodoro_round or 1
            self.pending_stage = "pomodoro_focus"
        elif not completed: self._clear_pomodoro_if_active()
        self._persist_pomodoro(); self.refresh_all()
        if completed:
            message = "专注完成，休息一下再回来。" if session.stage == "pomodoro_focus" else "休息完成，准备开始下一轮专注。"
            self.send_notification("FocusFlow", message)

    def _persist_pomodoro(self) -> None:
        if self.pomodoro_project_id:
            self.database.save_pomodoro_state(self.pomodoro_project_id, self.pomodoro_round, self.pending_stage, self.timer_service.now())

    def _clear_pomodoro_if_active(self) -> None:
        active = self.timer_service.active
        if not active or active.stage in {"pomodoro_focus", "short_break", "long_break"}:
            self.pending_stage = None; self.pomodoro_project_id = None; self.pomodoro_round = 1; self.database.clear_pomodoro_state()

    def refresh_focus(self) -> None:
        active = self.timer_service.active; mode = active.stage if active else self.selected_mode; project_id = self._locked_project_id() or self.selected_project_id
        project = self.database.get_project(project_id) if project_id else None
        locked = self._project_locked()
        for button, value in ((self.free_mode, "study_stopwatch"), (self.countdown_mode, "study_countdown"), (self.pomodoro_mode, "pomodoro_focus")):
            button.setChecked(mode == value); button.setEnabled(not locked)
        is_countdown = mode != "study_stopwatch"
        if active: seconds = self.timer_service.remaining_seconds() if is_countdown else self.timer_service.elapsed_seconds()
        elif mode == "study_countdown": seconds = self.duration_input.value() * 60
        elif mode == "pomodoro_focus": seconds = POMODORO_FOCUS_SECONDS
        else: seconds = 0
        self.stage_label.setText(STAGE_LABELS.get(mode, "专注")); self.project_label.setText(project.name if project else "选择一个学习项目"); self._set_timer_text(seconds)
        round_number = active.pomodoro_round if active else self.pomodoro_round
        shows_round = mode in {"pomodoro_focus", "short_break", "long_break"}
        self.round_label.setText(f"第 {round_number} / 4 轮" if shows_round else "")
        self.round_label.setVisible(shows_round)
        self.duration_input.setEnabled(not locked and mode == "study_countdown")
        for button in self.preset_buttons: button.setEnabled(not locked and mode == "study_countdown")
        self.project_combo.setEnabled(not locked); self.start_button.setVisible(not active and not self.pending_stage); self.start_button.setEnabled(bool(project) and not self.pending_stage)
        self.pause_button.setVisible(bool(active and active.status == "running")); self.resume_button.setVisible(bool(active and active.status == "paused")); self.finish_button.setVisible(bool(active)); self.discard_button.setVisible(bool(active and active.status == "paused")); self.next_button.setVisible(bool(not active and self.pending_stage))
        if self.pending_stage == "long_break": self.next_button.setText("开始长休息 · 15 分钟")
        elif self.pending_stage == "short_break": self.next_button.setText("开始休息 · 5 分钟")
        else: self.next_button.setText("开始下一轮专注")
        if self.pending_stage:
            self.completion_banner.setText("专注完成。下一阶段已经准备好，你可以在合适的时候继续。")
            self.completion_banner.show()
        else: self.completion_banner.hide()

    def refresh_all(self) -> None:
        self.refresh_focus(); self.refresh_recent(); self.refresh_statistics(); self.refresh_goal(); self._refresh_tray()

    def refresh_goal(self) -> None:
        today_sessions = self.database.sessions_since(self._day_start().timestamp()); total = today_total_seconds(today_sessions); goal = self.settings.daily_goal_minutes() * 60; remaining = max(0, goal - total)
        self.focus_goal.setText(f"今日 {format_duration(total)} / {format_duration(goal)} · 还差 {format_duration(remaining)}"); self.nav_total.setText(f"今日专注\n{format_duration(total)}"); self.goal_input.setValue(self.settings.daily_goal_minutes())

    def refresh_recent(self) -> None:
        self.recent_list.clear(); sessions = self.database.recent_sessions(8)
        if not sessions: self.recent_list.addItem("还没有记录，开始第一段专注吧。")
        for session in sessions: self.recent_list.addItem(self._session_text(session))

    def refresh_statistics(self) -> None:
        today_start = self._day_start(); week_start = natural_week_start(); today_sessions = self.database.sessions_since(today_start.timestamp()); week_sessions = self.database.sessions_since(week_start.timestamp())
        total = today_total_seconds(today_sessions); goal = self.settings.daily_goal_minutes() * 60; completed = sum(1 for s in today_sessions if s.stage == "pomodoro_focus" and s.completed)
        self.stat_today.value_label.setText(format_duration(total)); self.stat_goal.value_label.setText(f"{min(100, round(total / goal * 100)) if goal else 0}%"); self.stat_pomodoros.value_label.setText(f"{completed} 个")
        self.week_chart.set_totals(weekly_day_totals(week_sessions))
        project_totals: dict[str, int] = {}
        for session in week_sessions:
            if session.is_study: project_totals[session.project_name] = project_totals.get(session.project_name, 0) + session.actual_seconds
        self.ranking_list.clear()
        if not project_totals: self.ranking_list.addItem("本周还没有学习记录。")
        for name, seconds in sorted(project_totals.items(), key=lambda item: item[1], reverse=True): self.ranking_list.addItem(f"{name} · {format_duration(seconds)}")
        self.statistics_records.clear(); records = self.database.recent_sessions(15)
        if not records: self.statistics_records.addItem("还没有学习或休息记录。")
        for session in records: self.statistics_records.addItem(self._session_text(session))

    @staticmethod
    def _session_text(session: StudySession) -> str:
        kind = "短休息" if session.stage == "short_break" else "长休息" if session.stage == "long_break" else "学习"
        return f"{kind} · {session.project_name} · {format_duration(session.actual_seconds)} · {datetime.fromtimestamp(session.ended_at).strftime('%m-%d %H:%M')}"

    def _set_timer_text(self, seconds: int) -> None:
        hours, remainder = divmod(max(0, int(seconds)), 3600)
        minutes, secs = divmod(remainder, 60)
        self.timer_hours.setText(f"{hours:02d}")
        self.timer_minutes.setText(f"{minutes:02d}")
        self.timer_seconds.setText(f"{secs:02d}")

    def save_goal(self) -> None:
        try:
            self.settings.set_daily_goal_minutes(self.goal_input.value()); self.goal_save_status.setText("已保存"); self.refresh_all()
        except ValueError as error: self.show_error(str(error))

    @staticmethod
    def _day_start() -> datetime: return datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

    def ask_to_restore(self) -> None:
        active = self.timer_service.active
        if not active: return
        if active.status == "running" and active.target_end_at and self.timer_service.now() >= active.target_end_at:
            session = self.timer_service.resume_after_restart()
            if session: self.after_session(session, True)
            return
        dialog = QMessageBox(self); dialog.setWindowTitle("恢复未结束的计时"); dialog.setText("检测到未正常结束的专注或休息。")
        keep = dialog.addButton("继续", QMessageBox.AcceptRole); finish = dialog.addButton("按上次保存时刻结束", QMessageBox.ActionRole); discard = dialog.addButton("放弃", QMessageBox.RejectRole); dialog.exec()
        if dialog.clickedButton() is keep: self.timer_service.resume_after_restart()
        elif dialog.clickedButton() is finish:
            session = self.timer_service.finish_at_last_save()
            if session: self.after_session(session, False)
        else: self.timer_service.discard(); self._clear_pomodoro_if_active()
        self.refresh_all()

    @staticmethod
    def send_notification(title: str, message: str) -> None:
        try:
            from plyer import notification
            notification.notify(title=title, message=message, app_name="FocusFlow", timeout=10)
        except Exception: pass

    @staticmethod
    def show_error(message: str) -> None: QMessageBox.warning(None, "FocusFlow", message)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._exit_requested:
            event.accept()
            return
        if self.tray_icon and self.tray_icon.isVisible():
            if self.timer_service.active:
                self.timer_service.persist()
            self.hide()
            event.ignore()
            return
        if not self.timer_service.active: event.accept(); return
        choice = QMessageBox.question(self, "正在计时", "关闭后可在下次启动时恢复。是否保留当前状态？", QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel, QMessageBox.Yes)
        if choice == QMessageBox.Yes: self.timer_service.persist(); event.accept()
        elif choice == QMessageBox.No:
            session = self.timer_service.finish(False)
            if session: self.after_session(session, False)
            event.accept()
        else: event.ignore()
