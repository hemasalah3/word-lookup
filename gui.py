from PySide6.QtCore import QKeyCombination, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QKeySequence, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSystemTrayIcon,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from settings import normalize_shortcut
from storage import delete_history_entry, load_history

HISTORY_PREVIEW_STYLE = """
QListWidget#wordList {
    background-color: #1f1e1d;
    border: 1px solid #353330;
    border-radius: 10px;
    padding: 6px;
    outline: none;
    color: #f5f5f4;
    font-family: "Segoe UI";
    font-size: 15px;
}
QListWidget#wordList::item {
    padding: 10px 14px;
    border-radius: 7px;
    margin: 2px 0;
}
QListWidget#wordList::item:hover {
    background-color: #2c2a28;
}
QListWidget#wordList::item:selected {
    background-color: #3a3723;
    color: #fef9c3;
}
QFrame#detailCard {
    background-color: #1f1e1d;
    border: 1px solid #353330;
    border-radius: 10px;
}
QLabel#detailWord {
    color: #fafaf9;
    font-family: "Segoe UI";
    font-size: 26px;
    font-weight: 700;
}
QLabel#detailDate {
    color: #a8a29e;
    font-family: "Segoe UI";
    font-size: 12px;
}
QLabel#detailTranslation {
    color: #fef08a;
    font-family: "Segoe UI";
    font-size: 22px;
    font-weight: 600;
}
QLabel#detailSection {
    color: #a8a29e;
    font-family: "Segoe UI";
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 1px;
}
QLabel#detailDefinition {
    color: #e7e5e4;
    font-family: "Segoe UI";
    font-size: 15px;
}
QLabel#detailEmpty {
    color: #a8a29e;
    font-family: "Segoe UI";
    font-size: 14px;
}
QFrame#detailDivider {
    background-color: #353330;
    border: none;
    max-height: 1px;
    min-height: 1px;
}
QPushButton#deleteButton {
    background-color: transparent;
    color: #fca5a5;
    border: 1px solid #5c2b2b;
    border-radius: 7px;
    font-family: "Segoe UI";
    font-size: 13px;
    font-weight: 500;
    padding: 6px 14px;
}
QPushButton#deleteButton:hover {
    background-color: #3d1f1f;
    border-color: #f87171;
    color: #fecaca;
}
QFrame#settingsCard {
    background-color: #1f1e1d;
    border: 1px solid #353330;
    border-radius: 10px;
}
QLabel#settingsLabel {
    color: #e7e5e4;
    font-family: "Segoe UI";
    font-size: 14px;
    font-weight: 500;
}
QLabel#settingsHint {
    color: #a8a29e;
    font-family: "Segoe UI";
    font-size: 12px;
}
QLabel#settingsStatusOk {
    color: #86efac;
    font-family: "Segoe UI";
    font-size: 13px;
}
QLabel#settingsStatusErr {
    color: #fca5a5;
    font-family: "Segoe UI";
    font-size: 13px;
}
QLineEdit#shortcutEdit {
    background-color: #292725;
    color: #fafaf9;
    border: 1px solid #44403c;
    border-radius: 7px;
    padding: 8px 12px;
    font-family: "Segoe UI";
    font-size: 14px;
}
QLineEdit#shortcutEdit:focus {
    border-color: #b8a92b;
    background-color: #302d28;
}
QPushButton#primaryButton {
    background-color: #8b7f1d;
    color: #fefce8;
    border: none;
    border-radius: 7px;
    font-family: "Segoe UI";
    font-size: 13px;
    font-weight: 600;
    padding: 9px 22px;
}
QPushButton#primaryButton:hover {
    background-color: #a39522;
}
QCheckBox#startupCheckbox {
    color: #e7e5e4;
    font-family: "Segoe UI";
    font-size: 14px;
    font-weight: 500;
    spacing: 10px;
}
QCheckBox#startupCheckbox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 5px;
    border: 1px solid #57534e;
    background-color: #292725;
}
QCheckBox#startupCheckbox::indicator:checked {
    background-color: #8b7f1d;
    border-color: #b8a92b;
}
"""


class SingleShortcutEdit(QLineEdit):
    """Read-only box that stores a single pressed key combo (replaces previous one)."""

    MODIFIER_KEYS = {
        Qt.Key.Key_Control,
        Qt.Key.Key_Shift,
        Qt.Key.Key_Alt,
        Qt.Key.Key_AltGr,
        Qt.Key.Key_Meta,
    }

    MOUSE_LABELS = {
        Qt.MouseButton.MiddleButton: "MiddleClick",
        Qt.MouseButton.XButton1: "Mouse4",
        Qt.MouseButton.XButton2: "Mouse5",
    }

    def __init__(self, shortcut_str):
        super().__init__(shortcut_str)
        self.setObjectName("shortcutEdit")
        self.setReadOnly(True)
        self.setFixedWidth(220)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setPlaceholderText("Press a key or mouse button...")
        self._shortcut = shortcut_str

    def set_shortcut(self, shortcut_str):
        self._shortcut = shortcut_str
        self.setText(shortcut_str)

    def shortcut(self):
        return self._shortcut

    def mousePressEvent(self, event):
        label = self.MOUSE_LABELS.get(event.button())
        if label is not None and self.hasFocus():
            mods = event.modifiers()
            parts = []
            if mods & Qt.KeyboardModifier.ControlModifier:
                parts.append("Ctrl")
            if mods & Qt.KeyboardModifier.AltModifier:
                parts.append("Alt")
            if mods & Qt.KeyboardModifier.ShiftModifier:
                parts.append("Shift")
            if mods & Qt.KeyboardModifier.MetaModifier:
                parts.append("Meta")
            parts.append(label)
            self.set_shortcut("+".join(parts))
            self.clearFocus()
            event.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if key in self.MODIFIER_KEYS or key == Qt.Key.Key_unknown:
            event.accept()
            return

        mods = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        seq = QKeySequence(QKeyCombination(mods, Qt.Key(key)))
        shortcut_str = normalize_shortcut(
            seq.toString(QKeySequence.SequenceFormat.PortableText)
        )
        if shortcut_str:
            self.set_shortcut(shortcut_str)
            self.clearFocus()
        event.accept()


def create_app_icon():
    """Draw a simple crisp app icon in memory (no extra image files needed)."""
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#201f1e"))
    painter.setPen(QColor("#b8a92b"))
    painter.drawRoundedRect(3, 3, 58, 58, 14, 14)

    painter.setPen(QColor("#f5f5f4"))
    font = QFont("Segoe UI", 28, QFont.Weight.Bold)
    painter.setFont(font)
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "A")
    painter.end()
    return QIcon(pixmap)


class MainWindow(QMainWindow):
    """Main window with History and Settings tabs; closing hides it to the tray."""

    shortcuts_requested = Signal(str, str)
    startup_toggled = Signal(bool)

    def __init__(self, icon, settings):
        super().__init__()
        self.setWindowTitle("Word Lookup")
        self.setWindowIcon(icon)
        self.resize(820, 500)
        self.setMinimumSize(640, 400)
        self._capture_shortcut = settings["capture_shortcut"]
        self._close_shortcut = settings["close_shortcut"]
        self._start_with_windows = bool(settings.get("start_with_windows", False))

        self.tabs = QTabWidget()
        self.history_tab = self._build_history_tab()
        self.settings_tab = self._build_settings_tab()
        self.tabs.addTab(self.history_tab, "History")
        self.tabs.addTab(self.settings_tab, "Settings")

        self.setCentralWidget(self.tabs)
        self.refresh_history()

    def _make_divider(self):
        line = QFrame()
        line.setObjectName("detailDivider")
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Plain)
        return line

    def _build_history_tab(self):
        page = QWidget()
        page.setStyleSheet(HISTORY_PREVIEW_STYLE)
        layout = QHBoxLayout(page)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        # Left side: clean list of English words (newest first).
        self.word_list = QListWidget()
        self.word_list.setObjectName("wordList")
        self.word_list.setFixedWidth(240)
        self.word_list.currentItemChanged.connect(self._on_word_selected)
        layout.addWidget(self.word_list)

        # Right side: clean detail card shown when a word is clicked.
        card = QFrame()
        card.setObjectName("detailCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(24, 22, 24, 22)
        card_layout.setSpacing(12)

        self.detail_empty = QLabel(
            f"No saved words yet. Press {self._capture_shortcut} and click a word to start."
        )
        self.detail_empty.setObjectName("detailEmpty")
        self.detail_empty.setWordWrap(True)
        self.detail_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(self.detail_empty)

        self.detail_content = QWidget()
        self.detail_content.setStyleSheet("background: transparent; border: none;")
        content_layout = QVBoxLayout(self.detail_content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(12)

        word_row = QHBoxLayout()
        word_row.setContentsMargins(0, 0, 0, 0)
        self.detail_word = QLabel()
        self.detail_word.setObjectName("detailWord")
        self.detail_word.setWordWrap(True)
        self.detail_word.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.delete_btn = QPushButton("Delete")
        self.delete_btn.setObjectName("deleteButton")
        self.delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_btn.clicked.connect(self._on_delete_clicked)
        word_row.addWidget(self.detail_word, 1)
        word_row.addWidget(self.delete_btn, 0, Qt.AlignmentFlag.AlignTop)
        content_layout.addLayout(word_row)

        self.detail_date = QLabel()
        self.detail_date.setObjectName("detailDate")
        content_layout.addWidget(self.detail_date)

        content_layout.addWidget(self._make_divider())

        trans_header = QLabel("TRANSLATION")
        trans_header.setObjectName("detailSection")
        content_layout.addWidget(trans_header)

        self.detail_translation = QLabel()
        self.detail_translation.setObjectName("detailTranslation")
        self.detail_translation.setWordWrap(True)
        self.detail_translation.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.detail_translation.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.detail_translation.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        content_layout.addWidget(self.detail_translation)

        content_layout.addWidget(self._make_divider())

        def_header = QLabel("DEFINITION")
        def_header.setObjectName("detailSection")
        content_layout.addWidget(def_header)

        self.detail_definition = QLabel()
        self.detail_definition.setObjectName("detailDefinition")
        self.detail_definition.setWordWrap(True)
        self.detail_definition.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        content_layout.addWidget(self.detail_definition)
        content_layout.addStretch(1)

        card_layout.addWidget(self.detail_content)
        layout.addWidget(card, 1)
        return page

    def _on_word_selected(self, current, previous):
        if current is None:
            self.detail_content.hide()
            self.detail_empty.show()
            return

        word, definition, translation, date_str = current.data(Qt.ItemDataRole.UserRole)
        self.detail_word.setText(word)
        self.detail_date.setText(date_str)
        self.detail_translation.setText(translation)
        self.detail_definition.setText(definition or "No English definition saved.")
        self.detail_empty.hide()
        self.detail_content.show()

    def _on_delete_clicked(self):
        current = self.word_list.currentItem()
        if current is None:
            return

        row = current.data(Qt.ItemDataRole.UserRole)
        prev_index = self.word_list.currentRow()
        error = delete_history_entry(row)
        if error:
            QMessageBox.warning(self, "Word Lookup", error)
            return

        self.refresh_history(select_row=prev_index)

    def refresh_history(self, select_row=0):
        """Reload history.csv into the word list, newest first."""
        rows = load_history()
        self.word_list.clear()
        for row in rows:
            word = row[0]
            item = QListWidgetItem(word)
            item.setData(Qt.ItemDataRole.UserRole, row)
            self.word_list.addItem(item)

        if rows:
            target_row = min(select_row, len(rows) - 1)
            self.word_list.setCurrentRow(target_row)
        else:
            self._on_word_selected(None, None)

    def _build_settings_tab(self):
        page = QWidget()
        page.setStyleSheet(HISTORY_PREVIEW_STYLE)
        outer = QVBoxLayout(page)
        outer.setContentsMargins(16, 16, 16, 16)

        card = QFrame()
        card.setObjectName("settingsCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(16)

        # Capture shortcut
        cap_label = QLabel("Capture shortcut")
        cap_label.setObjectName("settingsLabel")
        cap_hint = QLabel(
            "Click the box and press one key combination, then click Save. Default: Alt+Q."
        )
        cap_hint.setObjectName("settingsHint")
        self.capture_edit = SingleShortcutEdit(self._capture_shortcut)
        layout.addWidget(cap_label)
        layout.addWidget(cap_hint)
        layout.addWidget(self.capture_edit)

        layout.addWidget(self._make_divider())

        # Close shortcut
        close_label = QLabel("Close shortcut")
        close_label.setObjectName("settingsLabel")
        close_hint = QLabel(
            "Click the box and press one key combination, then click Save. Default: Esc."
        )
        close_hint.setObjectName("settingsHint")
        self.close_edit = SingleShortcutEdit(self._close_shortcut)
        layout.addWidget(close_label)
        layout.addWidget(close_hint)
        layout.addWidget(self.close_edit)

        layout.addWidget(self._make_divider())

        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)
        save_btn = QPushButton("Save")
        save_btn.setObjectName("primaryButton")
        save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_btn.clicked.connect(self._on_save_clicked)
        self.settings_status = QLabel("")
        self.settings_status.setObjectName("settingsStatusOk")
        self.settings_status.setWordWrap(True)
        btn_row.addWidget(save_btn)
        btn_row.addWidget(self.settings_status, 1)
        layout.addLayout(btn_row)

        layout.addWidget(self._make_divider())

        self.startup_checkbox = QCheckBox("Start with Windows (hidden in tray)")
        self.startup_checkbox.setObjectName("startupCheckbox")
        self.startup_checkbox.setCursor(Qt.CursorShape.PointingHandCursor)
        self.startup_checkbox.setChecked(self._start_with_windows)
        self.startup_checkbox.toggled.connect(self.startup_toggled.emit)
        startup_hint = QLabel(
            "Launches silently in the system tray when you sign in to Windows."
        )
        startup_hint.setObjectName("settingsHint")
        layout.addWidget(self.startup_checkbox)
        layout.addWidget(startup_hint)
        layout.addStretch(1)

        outer.addWidget(card)
        outer.addStretch(1)
        return page

    def _on_save_clicked(self):
        capture_str = self.capture_edit.shortcut()
        close_str = self.close_edit.shortcut()
        if not capture_str or not close_str:
            self.show_settings_status("Please set both shortcuts.", is_error=True)
            return
        if capture_str.lower() == close_str.lower():
            self.show_settings_status(
                "Capture and close shortcuts must be different.", is_error=True
            )
            return

        self.shortcuts_requested.emit(capture_str, close_str)

    def show_settings_status(self, message, is_error=False):
        self.settings_status.setObjectName(
            "settingsStatusErr" if is_error else "settingsStatusOk"
        )
        self.settings_status.style().unpolish(self.settings_status)
        self.settings_status.style().polish(self.settings_status)
        self.settings_status.setText(message)

    def set_startup_checked(self, checked):
        self._start_with_windows = checked
        self.startup_checkbox.blockSignals(True)
        self.startup_checkbox.setChecked(checked)
        self.startup_checkbox.blockSignals(False)

    def update_shortcut_labels(self, capture_str, close_str):
        self._capture_shortcut = capture_str
        self._close_shortcut = close_str
        self.capture_edit.set_shortcut(capture_str)
        self.close_edit.set_shortcut(close_str)
        self.detail_empty.setText(
            f"No saved words yet. Press {capture_str} and click a word to start."
        )

    def _make_placeholder(self, text):
        page = QWidget()
        layout = QVBoxLayout(page)
        label = QLabel(text)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(label)
        return page

    def show_and_focus(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        # Hide to the system tray instead of quitting the app.
        event.ignore()
        self.hide()


def create_tray_icon(icon, parent, on_open, on_quit):
    """Create the system tray icon with Open and Quit actions."""
    tray = QSystemTrayIcon(icon, parent)
    tray.setToolTip("Word Lookup")

    menu = QMenu()
    open_action = menu.addAction("Open")
    open_action.triggered.connect(on_open)
    menu.addSeparator()
    quit_action = menu.addAction("Quit")
    quit_action.triggered.connect(on_quit)

    tray.setContextMenu(menu)
    # Keep a reference so Python does not garbage-collect the menu.
    tray._menu = menu
    tray.activated.connect(
        lambda reason: on_open()
        if reason
        in (
            QSystemTrayIcon.ActivationReason.DoubleClick,
            QSystemTrayIcon.ActivationReason.Trigger,
        )
        else None
    )
    tray.show()
    return tray
