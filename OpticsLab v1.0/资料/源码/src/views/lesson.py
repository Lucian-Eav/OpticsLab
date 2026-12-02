"""Offline reading view for a single experiment, including typeset equations."""

from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QKeySequence, QPainter
from PyQt5.QtSvg import QSvgRenderer
from PyQt5.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QScrollArea, QShortcut,
    QSizePolicy, QVBoxLayout, QWidget,
)

from ..lesson_notes import SECTIONS
from ..lessons import LESSONS


@lru_cache(maxsize=64)
def formula_svg(expression):
    resource = Path(__file__).resolve().parents[1] / "assets" / "formulas.zip"
    with ZipFile(resource) as archive:
        return archive.read(sha256(expression.encode("utf-8")).hexdigest())


class Formula(QWidget):
    def __init__(self, expression, caption):
        super().__init__()
        self.svg = QSvgRenderer(formula_svg(expression), self)
        self.natural = self.svg.viewBoxF().size() * 0.82
        self.setAccessibleName("公式 · " + caption)
        self.setAccessibleDescription(expression)
        self.setFixedHeight(round(self.natural.height()) + 8)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, event):
        width = min(self.natural.width(), self.width() - 4)
        height = width * self.natural.height() / self.natural.width()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        self.svg.render(painter, QRectF(1, (self.height()-height)/2, width, height))


def text(value, name):
    item = QLabel(value)
    item.setObjectName(name)
    item.setTextFormat(Qt.PlainText)
    item.setWordWrap(True)
    item.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return item


class LessonPage(QWidget):
    def __init__(self, experiment, readings, go_back):
        super().__init__()
        content = LESSONS[experiment.key]
        derivation, parameters, example, limits = SECTIONS[experiment.key]
        page = QVBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(14)
        top = QHBoxLayout()
        self.back = QPushButton("返回实验")
        self.back.setObjectName("plain")
        self.back.setCursor(Qt.PointingHandCursor)
        self.back.clicked.connect(go_back)
        top.addWidget(self.back)
        contents = QPushButton("讲解目录")
        contents.setObjectName("lessonContents")
        contents.setAccessibleName("讲解目录，跳至指定章节")
        contents.setCursor(Qt.PointingHandCursor)
        menu = QMenu(contents)
        contents.setMenu(menu)
        top.addWidget(contents)
        top.addStretch()
        source = text(experiment.source, "lessonSource")
        source.setWordWrap(False)
        top.addWidget(source)
        page.addLayout(top)
        scroll = QScrollArea()
        scroll.setObjectName("lessonScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        page.addWidget(scroll)

        body = QWidget()
        body.setObjectName("lessonBodyArea")
        shell = QHBoxLayout(body)
        shell.setContentsMargins(8, 6, 8, 16)
        article = QWidget()
        article.setMaximumWidth(810)
        shell.addWidget(article)
        flow = QVBoxLayout(article)
        flow.setContentsMargins(0, 0, 0, 0)
        flow.setSpacing(7)
        flow.addWidget(text("现象讲解", "lessonSource"))
        flow.addWidget(text(experiment.name, "lessonTitle"))
        flow.addWidget(text(content.lead, "lessonLead"))
        flow.addWidget(text(content.mechanism, "lessonBody"))
        if readings:
            values = "　·　".join(f"{key}  {value}" for key, value in readings)
            flow.addWidget(text("当前读数　" + values, "lessonReadings"))
        menu.addAction("现象与当前读数", lambda: scroll.verticalScrollBar().setValue(0))

        def add_heading(title):
            flow.addSpacing(8)
            line = QFrame()
            line.setObjectName("lessonRule")
            line.setFixedHeight(1)
            flow.addWidget(line)
            heading = text(title, "lessonHeading")
            flow.addWidget(heading)
            menu.addAction(title, lambda: scroll.verticalScrollBar().setValue(
                heading.mapTo(body, heading.rect().topLeft()).y() - 5
            ))

        def add_section(section):
            title, paragraphs = section
            add_heading(title)
            for paragraph in paragraphs:
                flow.addWidget(text(paragraph, "lessonBody"))

        add_section(derivation)
        add_heading("公式与符号")

        equations = QFrame()
        equations.setObjectName("equationBox")
        eq_layout = QVBoxLayout(equations)
        eq_layout.setContentsMargins(16, 8, 16, 12)
        eq_layout.setSpacing(6)
        for index, (expression, caption) in enumerate(content.formulas):
            if index:
                eq_layout.addSpacing(5)
            eq_layout.addWidget(Formula(expression, caption))
            eq_layout.addWidget(text(caption, "formulaCaption"))
        flow.addWidget(equations)
        add_section(parameters)
        add_section(example)
        add_section(limits)
        add_heading("回到光学台验证")
        flow.addWidget(text(content.takeaway, "lessonBody"))
        flow.setAlignment(Qt.AlignTop)
        scroll.setWidget(body)
        shortcut = QShortcut(QKeySequence(Qt.Key_Escape), self)
        shortcut.setContext(Qt.WidgetWithChildrenShortcut)
        shortcut.activated.connect(go_back)
