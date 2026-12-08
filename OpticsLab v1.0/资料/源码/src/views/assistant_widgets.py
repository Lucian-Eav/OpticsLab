"""Native controls for the experiment assistant."""
from PyQt5.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QPainter, QPen, QTextBlockFormat, QTextCharFormat, QTextCursor
from PyQt5.QtWidgets import QLabel, QPlainTextEdit, QPushButton, QTextBrowser, QWidget


STYLE = """
QDialog#assistant { background:#050505; }
QDialog#assistant QLabel { background:transparent; color:#fff; }
QDialog#assistant QLabel#title { font-size:23px; font-weight:600; }
QDialog#assistant QLabel#welcomeTitle { font-size:20px; font-weight:600; }
QDialog#assistant QLabel#context, QDialog#assistant QLabel#detail { font-size:12px; color:#d1ccd5; }
QDialog#assistant QLabel#planTitle { font-size:14px; font-weight:600; }
QFrame#rule { border:none; background:#302d33; max-height:1px; }
QDialog#assistant QPushButton { color:white; background:#27192f; border:1px solid #554062;
    border-radius:6px; font-size:13px; min-height:20px; padding:4px 10px; }
QDialog#assistant QPushButton#starter { text-align:left; padding:6px 32px 6px 12px;
    background:#19141d; border:1px solid #423649; }
QDialog#assistant QPushButton#action { background:#492964; border-color:#79588e; font-weight:600; }
QDialog#assistant QPushButton:hover, QDialog#assistant QPushButton#starter:hover,
QDialog#assistant QPushButton#action:hover { background:#523366; border-color:#a383b7; }
QDialog#assistant QPushButton:pressed, QDialog#assistant QPushButton#starter:pressed,
QDialog#assistant QPushButton#action:pressed { background:#65417a; }
QDialog#assistant QPushButton:focus, QDialog#assistant QPushButton#starter:focus,
QDialog#assistant QPushButton#action:focus { border-color:#e1c3f2; }
QDialog#assistant QPushButton:disabled, QDialog#assistant QPushButton#action:disabled {
    background:#1d1920; border-color:#37303b; color:#a29aa9; }
QFrame#composer { background:#131214; border:1px solid #53485b; border-radius:9px; }
QFrame#composer[editing="true"] { border-color:#a07abb; }
QFrame#plan { background:#19131d; border:1px solid #61456f; border-radius:8px; }
QDialog#assistant QPlainTextEdit, QDialog#assistant QTextBrowser { background:transparent;
    border:none; padding:0; color:white; selection-color:white; selection-background-color:#583a6a; }
QDialog#assistant QPlainTextEdit#planNotes { font-size:13px; }
QDialog#assistant QProgressBar { border:none; border-radius:2px; background:#312a35; max-height:4px; }
QDialog#assistant QProgressBar::chunk { background:#ac8bbf; border-radius:2px; }
"""


def label(text, name):
    item = QLabel(text)
    item.setObjectName(name)
    item.setTextFormat(Qt.PlainText)
    return item


def button(text, action, name=""):
    item = QPushButton(text)
    item.setObjectName(name)
    item.setAutoDefault(False)
    item.setCursor(Qt.PointingHandCursor)
    item.clicked.connect(action)
    return item


class OpticsMark(QWidget):
    """Two apertures emitting wavefronts, drawn at the device's pixel density."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(43, 43)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor("#24182d"))
        painter.setPen(QPen(QColor("#62446f"), 1))
        painter.drawRoundedRect(QRectF(0.5, 0.5, 42, 42), 10, 10)
        painter.setPen(QPen(QColor("#e6cff5"), 1.5, cap=Qt.RoundCap))
        for x in (8, 12):
            painter.drawLine(QPointF(x, 13), QPointF(x, 30))
        for y in (16, 27):
            for r in (7, 13):
                painter.drawArc(QRectF(18-r, y-r, 2*r, 2*r), -43*16, 86*16)


class StarterButton(QPushButton):
    def __init__(self, text):
        super().__init__(text)
        self.setObjectName("starter")
        self.setCursor(Qt.PointingHandCursor)
        self.setAutoDefault(False)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor("#d8b9e9"), 1.5, cap=Qt.RoundCap))
        x, y = self.width()-19, self.height()/2
        painter.drawLine(QPointF(x-3, y-3), QPointF(x, y))
        painter.drawLine(QPointF(x, y), QPointF(x-3, y+3))


class QuestionEdit(QPlainTextEdit):
    submitted = pyqtSignal()
    editing = pyqtSignal(bool)

    def __init__(self):
        super().__init__()
        self.setAccessibleName("实验问题")
        self.setPlaceholderText("输入实验问题，或描述想搭建的光路…")
        self.setTabChangesFocus(True)
        self.document().setDocumentMargin(2)
        self.setFixedHeight(45)
        self._composing = False

    def inputMethodEvent(self, event):
        self._composing = bool(event.preeditString())
        super().inputMethodEvent(event)

    # Preserve the original single-line composer's public draft accessors.
    def setText(self, text):
        self.setPlainText(text)

    def text(self):
        return self.toPlainText()

    def keyPressEvent(self, event):
        if (event.key() in (Qt.Key_Return, Qt.Key_Enter)
                and not self._composing and not (event.modifiers() & Qt.ShiftModifier)):
            self.submitted.emit()
            event.accept()
        else:
            super().keyPressEvent(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.editing.emit(True)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.editing.emit(False)


class Transcript(QTextBrowser):
    def __init__(self):
        super().__init__()
        self.setAccessibleName("实验对话")
        self.setOpenLinks(False)
        self.document().setDocumentMargin(3)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

    def add_message(self, author, text):
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.End)
        head = QTextBlockFormat()
        head.setTopMargin(0 if self.document().isEmpty() else 12)
        head.setBottomMargin(3)
        if not self.document().isEmpty():
            cursor.insertBlock()
        cursor.setBlockFormat(head)
        marker = QTextCharFormat()
        marker.setFontWeight(QFont.DemiBold)
        marker.setForeground(QColor("#cda9e1" if author != "你" else "#d0cdd3"))
        cursor.insertText(author, marker)
        cursor.insertBlock(QTextBlockFormat(), QTextCharFormat())
        body = QTextCharFormat()
        body.setForeground(QColor("#ffffff"))
        cursor.insertText(text, body)
        self.setTextCursor(cursor)
        self.ensureCursorVisible()
