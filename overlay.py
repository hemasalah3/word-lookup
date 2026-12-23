import ctypes
import threading

from PySide6.QtCore import QRect, Qt, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QKeySequence, QPainter, QPen
from PySide6.QtWidgets import QWidget

from lookup import clean_word, lookup_word
from ocr import extract_words, get_context_sentence
from popup import WordPopup
from settings import parse_mouse_shortcut
from storage import save_lookup

QT_MOUSE_BUTTONS = {
    Qt.MouseButton.MiddleButton: "middle",
    Qt.MouseButton.XButton1: "x1",
    Qt.MouseButton.XButton2: "x2",
}


class ScreenOverlay(QWidget):
    """Borderless full-screen overlay that freezes the screen and highlights words."""

    ocr_finished = Signal(int, list, str)
    lookup_finished = Signal(int, dict)
    history_updated = Signal()

    def __init__(self):
        super().__init__()
        self.screenshot = None
        self.words = []
        self.hovered_word = None
        self.selected_word = None
        self.status_message = ""
        self.status_is_error = False
        self._capture_id = 0
        self._lookup_id = 0
        self._prev_hwnd = 0
        self.close_shortcut = QKeySequence("Esc")
        self.close_mouse = None
        self.popup = WordPopup(self)

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.ocr_finished.connect(self._on_ocr_finished)
        self.lookup_finished.connect(self._on_lookup_finished)

    def freeze(self):
        if self.isVisible():
            return

        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return

        self._capture_id += 1
        self._lookup_id += 1
        capture_id = self._capture_id
        self.screenshot = screen.grabWindow(0)
        self.words = []
        self.hovered_word = None
        self.selected_word = None
        self.status_message = "Reading text..."
        self.status_is_error = False
        self.popup.hide()

        # Remember the active window (e.g., a game) so Esc returns focus right back to it.
        user32 = ctypes.windll.user32
        self._prev_hwnd = user32.GetForegroundWindow()

        self.setGeometry(screen.geometry())
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()

        # Convert to QImage on the UI thread (QImage is safe to use in a worker thread).
        qimage = self.screenshot.toImage()
        threading.Thread(
            target=self._run_ocr,
            args=(capture_id, qimage),
            daemon=True,
        ).start()

    def _run_ocr(self, capture_id, qimage):
        try:
            words = extract_words(qimage)
            error = ""
        except Exception as exc:
            words = []
            error = str(exc)

        self.ocr_finished.emit(capture_id, words, error)

    def _on_ocr_finished(self, capture_id, words, error):
        if capture_id != self._capture_id or not self.isVisible():
            return

        if error:
            self.words = []
            self.status_message = error
            self.status_is_error = True
        elif not words:
            self.words = []
            self.status_message = "No English words detected on screen."
            self.status_is_error = True
        else:
            self.words = words
            self.status_message = ""
            self.status_is_error = False

        self.update()

    def _find_word_at(self, pos):
        for word in self.words:
            if word["rect"].adjusted(-2, -1, 2, 1).contains(pos):
                return word
        return None

    def mouseMoveEvent(self, event):
        word = self._find_word_at(event.position().toPoint())
        if word is not self.hovered_word:
            self.hovered_word = word
            cursor = (
                Qt.CursorShape.PointingHandCursor
                if word is not None
                else Qt.CursorShape.CrossCursor
            )
            self.setCursor(cursor)
            self.update()

    def mousePressEvent(self, event):
        if self.close_mouse is not None:
            btn_name = QT_MOUSE_BUTTONS.get(event.button())
            if btn_name == self.close_mouse[1]:
                req_mods = self.close_mouse[0]
                mods = event.modifiers()
                held = set()
                if mods & Qt.KeyboardModifier.ControlModifier:
                    held.add("ctrl")
                if mods & Qt.KeyboardModifier.AltModifier:
                    held.add("alt")
                if mods & Qt.KeyboardModifier.ShiftModifier:
                    held.add("shift")
                if mods & Qt.KeyboardModifier.MetaModifier:
                    held.add("meta")
                if held == req_mods:
                    self.close_overlay()
                    return

        if event.button() != Qt.MouseButton.LeftButton:
            return

        word = self._find_word_at(event.position().toPoint())
        self._lookup_id += 1
        lookup_id = self._lookup_id

        if word is None:
            self.selected_word = None
            self.popup.hide()
            self.update()
            return

        before_text, core_word, after_text = get_context_sentence(self.words, word)
        cleaned = clean_word(core_word)
        if not cleaned:
            self.selected_word = None
            self.popup.hide()
            self.update()
            return

        self.selected_word = word
        self.update()
        self.popup.show_loading(cleaned, word["rect"])
        threading.Thread(
            target=self._run_lookup,
            args=(lookup_id, cleaned, before_text, after_text),
            daemon=True,
        ).start()

    def _run_lookup(self, lookup_id, word, before_text, after_text):
        result = lookup_word(word, before_text, after_text)
        self.lookup_finished.emit(lookup_id, result)

    def _on_lookup_finished(self, lookup_id, result):
        if lookup_id != self._lookup_id or not self.isVisible():
            return
        self.popup.show_result(result)
        save_error = save_lookup(
            result["word"],
            result["definition"],
            result["translation"],
        )
        if save_error:
            self.status_message = save_error
            self.status_is_error = True
            self.update()
        elif self.status_is_error and self.status_message.startswith("Could not save history.csv"):
            self.status_message = ""
            self.status_is_error = False
            self.update()
        if not save_error and result["translation"]:
            self.history_updated.emit()

    def paintEvent(self, event):
        if self.screenshot is None:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.drawPixmap(self.rect(), self.screenshot)
        # Subtle tint so it is obvious the screen is frozen.
        painter.fillRect(self.rect(), QColor(0, 0, 0, 40))

        active_word = self.hovered_word
        if self.selected_word is not None and self.popup.isVisible():
            active_word = self.selected_word
        if active_word is not None:
            box = active_word["rect"].adjusted(-3, -2, 3, 2)
            painter.setBrush(QColor(180, 165, 30, 90))
            painter.setPen(QPen(QColor(215, 198, 55, 220), 2))
            painter.drawRoundedRect(box, 4, 4)

        if self.status_message:
            self._draw_status_banner(painter)

    def _draw_status_banner(self, painter):
        font = QFont("Segoe UI", 10)
        painter.setFont(font)
        metrics = painter.fontMetrics()
        text_width = metrics.horizontalAdvance(self.status_message)
        banner_w = min(text_width + 36, self.width() - 40)
        banner_h = 38
        banner = QRect((self.width() - banner_w) // 2, 20, banner_w, banner_h)

        bg = QColor(127, 29, 29, 235) if self.status_is_error else QColor(24, 24, 27, 225)
        border = QColor(248, 113, 113, 220) if self.status_is_error else QColor(82, 82, 91, 220)

        painter.setBrush(bg)
        painter.setPen(QPen(border, 1))
        painter.drawRoundedRect(banner, 8, 8)
        painter.setPen(QColor(255, 255, 255))
        painter.drawText(banner, Qt.AlignmentFlag.AlignCenter, self.status_message)

    def set_close_shortcut(self, shortcut_str):
        """Update the keyboard or mouse shortcut that closes the frozen overlay."""
        self.close_mouse = parse_mouse_shortcut(shortcut_str)
        if self.close_mouse is not None:
            self.close_shortcut = QKeySequence()
            return

        seq = QKeySequence(shortcut_str)
        if not seq.isEmpty():
            self.close_shortcut = seq

    def close_overlay(self):
        self._capture_id += 1
        self._lookup_id += 1
        prev_hwnd = self._prev_hwnd
        self._prev_hwnd = 0
        own_hwnd = int(self.winId())

        self.popup.hide()
        self.hide()
        self.screenshot = None
        self.words = []
        self.hovered_word = None
        self.selected_word = None
        self.status_message = ""
        self.status_is_error = False

        # Restore focus to the game/window that was active before freezing.
        if prev_hwnd and prev_hwnd != own_hwnd:
            user32 = ctypes.windll.user32
            if user32.IsWindow(prev_hwnd):
                if user32.IsIconic(prev_hwnd):
                    user32.ShowWindow(prev_hwnd, 9)  # SW_RESTORE
                user32.SetForegroundWindow(prev_hwnd)

    def keyPressEvent(self, event):
        if self.close_mouse is None:
            pressed = QKeySequence(event.keyCombination())
            if pressed == self.close_shortcut or (
                self.close_shortcut == QKeySequence("Esc")
                and event.key() == Qt.Key.Key_Escape
            ):
                self.close_overlay()
                return
        super().keyPressEvent(event)
