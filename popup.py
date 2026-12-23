import html

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)


POPUP_STYLE = """
QFrame#wordPopup {
    background-color: #201f1e;
    border: 1px solid #3f3c38;
    border-radius: 12px;
}
QLabel#sectionTitle {
    color: #a8a29e;
    font-family: "Segoe UI";
    font-size: 12px;
    font-weight: 500;
}
QLabel#contextText {
    color: #f5f5f4;
    font-family: "Segoe UI";
    font-size: 15px;
    line-height: 1.5;
}
QLabel#wordTitle {
    color: #fafaf9;
    font-family: "Segoe UI";
    font-size: 20px;
    font-weight: 700;
}
QLabel#posBadge {
    color: #d6d3d1;
    background-color: #3a3733;
    border-radius: 4px;
    font-family: "Segoe UI";
    font-size: 11px;
    font-weight: 600;
    padding: 2px 8px;
}
QLabel#definitionText {
    color: #e7e5e4;
    font-family: "Segoe UI";
    font-size: 13px;
}
QLabel#statusText {
    color: #a8a29e;
    font-family: "Segoe UI";
    font-size: 13px;
}
QLabel#errorText {
    color: #fca5a5;
    font-family: "Segoe UI";
    font-size: 12px;
}
QFrame#dividerLine {
    background-color: #3a3733;
    border: none;
    max-height: 1px;
    min-height: 1px;
}
QPushButton#closeButton {
    color: #a8a29e;
    background: transparent;
    border: none;
    font-size: 16px;
    padding: 0 2px;
}
QPushButton#closeButton:hover {
    color: #fafaf9;
}
"""


class WordPopup(QFrame):
    """Dark floating card showing contextual Arabic translation and English definition."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("wordPopup")
        self.setStyleSheet(POPUP_STYLE)
        self.setFixedWidth(380)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self._anchor_rect = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 16)
        layout.setSpacing(10)

        # Top section header: "Context Translation" + thin divider + close button.
        ctx_header = QHBoxLayout()
        ctx_header.setContentsMargins(0, 0, 0, 0)
        ctx_header.setSpacing(10)
        ctx_title = QLabel("Context Translation")
        ctx_title.setObjectName("sectionTitle")
        close_btn = QPushButton("×")
        close_btn.setObjectName("closeButton")
        close_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.hide)
        ctx_header.addWidget(ctx_title)
        ctx_header.addWidget(self._make_divider(), 1)
        ctx_header.addWidget(close_btn)
        layout.addLayout(ctx_header)

        self.context_label = QLabel()
        self.context_label.setObjectName("contextText")
        self.context_label.setWordWrap(True)
        self.context_label.setTextFormat(Qt.TextFormat.RichText)
        self.context_label.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.context_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        layout.addWidget(self.context_label)

        # Bottom section header: "Dictionary" + thin divider.
        self.dict_header_widget = QFrame()
        self.dict_header_widget.setStyleSheet("border: none; background: transparent;")
        dict_header = QHBoxLayout(self.dict_header_widget)
        dict_header.setContentsMargins(0, 4, 0, 0)
        dict_header.setSpacing(10)
        dict_title = QLabel("Dictionary")
        dict_title.setObjectName("sectionTitle")
        dict_header.addWidget(dict_title)
        dict_header.addWidget(self._make_divider(), 1)
        layout.addWidget(self.dict_header_widget)

        self.word_label = QLabel()
        self.word_label.setObjectName("wordTitle")
        self.word_label.setWordWrap(True)
        layout.addWidget(self.word_label)

        pos_row = QHBoxLayout()
        pos_row.setContentsMargins(0, 0, 0, 0)
        self.pos_badge = QLabel()
        self.pos_badge.setObjectName("posBadge")
        pos_row.addWidget(self.pos_badge, 0, Qt.AlignmentFlag.AlignLeft)
        pos_row.addStretch(1)
        layout.addLayout(pos_row)

        self.definition_label = QLabel()
        self.definition_label.setObjectName("definitionText")
        self.definition_label.setWordWrap(True)
        layout.addWidget(self.definition_label)

        self.hide()

    def _make_divider(self):
        line = QFrame()
        line.setObjectName("dividerLine")
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Plain)
        line.setLineWidth(1)
        return line

    def _refresh_style(self, widget):
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    def _render_context_html(self, segments):
        parts = []
        for text, is_highlighted in segments:
            escaped = html.escape(text)
            if is_highlighted:
                parts.append(
                    f'<span style="background-color:#7d741a; color:#fef9c3;">'
                    f"&nbsp;{escaped}&nbsp;</span>"
                )
            else:
                parts.append(escaped)
        return f'<div dir="rtl" style="text-align:right;">{"".join(parts)}</div>'

    def show_loading(self, word, anchor_rect):
        self._anchor_rect = anchor_rect

        self.context_label.setObjectName("statusText")
        self.context_label.setTextFormat(Qt.TextFormat.PlainText)
        self.context_label.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.context_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.context_label.setText("Translating in context...")
        self._refresh_style(self.context_label)

        self.dict_header_widget.show()
        self.word_label.setText(word)
        self.word_label.show()
        self.pos_badge.hide()
        self.definition_label.hide()

        self._resize_and_place()
        self.show()
        self.raise_()

    def show_result(self, result):
        if result["context_segments"]:
            self.context_label.setObjectName("contextText")
            self.context_label.setTextFormat(Qt.TextFormat.RichText)
            self.context_label.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
            self.context_label.setAlignment(Qt.AlignmentFlag.AlignRight)
            self.context_label.setText(self._render_context_html(result["context_segments"]))
        else:
            self.context_label.setObjectName("errorText")
            self.context_label.setTextFormat(Qt.TextFormat.PlainText)
            self.context_label.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
            self.context_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
            self.context_label.setText(result["translation_error"])
        self._refresh_style(self.context_label)

        self.dict_header_widget.show()
        self.word_label.setText(result["word"])
        self.word_label.show()

        if result["pos"]:
            self.pos_badge.setText(result["pos"])
            self.pos_badge.show()
        else:
            self.pos_badge.hide()

        self.definition_label.show()
        if result["definition"]:
            self.definition_label.setObjectName("definitionText")
            self.definition_label.setText(result["definition"])
        else:
            self.definition_label.setObjectName("errorText")
            self.definition_label.setText(result["definition_error"])
        self._refresh_style(self.definition_label)

        self._resize_and_place()
        self.show()
        self.raise_()

    def _resize_and_place(self):
        self.layout().activate()
        self.adjustSize()
        parent = self.parentWidget()
        if parent is None or self._anchor_rect is None:
            return

        margin = 12
        gap = 8
        pw, ph = self.width(), self.height()

        x = self._anchor_rect.left()
        x = max(margin, min(x, parent.width() - pw - margin))

        y = self._anchor_rect.bottom() + gap
        if y + ph + margin > parent.height():
            y = self._anchor_rect.top() - ph - gap
        y = max(margin, min(y, parent.height() - ph - margin))

        self.move(x, y)

    def mousePressEvent(self, event):
        # Keep clicks inside the popup from triggering the overlay underneath.
        event.accept()
