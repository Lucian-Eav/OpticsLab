"""Edit a sampled binary transmission mask; white cells transmit light."""

import numpy as np
from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QColor, QImage, QPainter
from PyQt5.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QPushButton,
                             QSpinBox, QVBoxLayout, QWidget)


class MaskCanvas(QWidget):
    def __init__(self, mask):
        super().__init__()
        self.mask = np.array(mask, dtype=np.uint8, copy=True)
        self.brush = 5
        self.transmit = True
        self.last = None
        self.setMinimumSize(260, 260)
        self.setCursor(Qt.CrossCursor)
        self.setAccessibleName("孔径画板，白色表示透光")

    def frame(self):
        side = min(self.width(), self.height())-8
        return QRectF((self.width()-side)/2,(self.height()-side)/2,side,side)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#111111"))
        frame = self.frame()
        pixels = np.ascontiguousarray(self.mask*255)
        h,w = pixels.shape
        image = QImage(pixels.data, w, h, pixels.strides[0], QImage.Format_Grayscale8)
        painter.drawImage(frame, image)
        painter.setPen(QColor("#777777"))
        painter.drawRect(frame)

    def stroke(self, pos):
        frame = self.frame()
        if not frame.contains(pos):
            self.last = None
            return
        h,w = self.mask.shape
        at = np.array([(pos.x()-frame.left())*w/frame.width()-.5,
                       (pos.y()-frame.top())*h/frame.height()-.5])
        start = at if self.last is None else self.last
        y,x = np.ogrid[:h,:w]
        n = max(2, int(np.linalg.norm(at-start)*2)+1)
        for px,py in np.linspace(start, at, n):
            self.mask[(x-px)**2+(y-py)**2 <= (self.brush/2)**2] = self.transmit
        self.last = at
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.last = None
            self.stroke(event.localPos())

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self.stroke(event.localPos())

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.stroke(event.localPos())
        self.last = None


class MaskEditor(QDialog):
    def __init__(self, mask, parent=None):
        super().__init__(parent)
        self.setWindowTitle("绘制衍射孔径")
        self.resize(460, 480)
        layout = QVBoxLayout(self)
        self.canvas = MaskCanvas(mask)
        tools = QHBoxLayout()
        action = QComboBox()
        action.addItems(("画透光区", "画遮光区"))
        action.setAccessibleName("画笔模式")
        action.currentIndexChanged.connect(lambda i: setattr(self.canvas,"transmit",not i))
        size = QSpinBox()
        size.setRange(2,32)
        size.setValue(self.canvas.brush)
        size.setSuffix(" px")
        size.setAccessibleName("笔刷直径")
        size.valueChanged.connect(lambda v: setattr(self.canvas, "brush", v))
        clear = QPushButton("全部遮光")
        clear.clicked.connect(self.clear)
        for item in (action, QLabel("笔刷"), size, clear):
            tools.addWidget(item)
        layout.addLayout(tools)
        layout.addWidget(self.canvas,1)
        row = QHBoxLayout()
        row.addWidget(QLabel("白色透光，黑色遮光"))
        row.addStretch()
        for name, slot in (("取消", self.reject), ("放入光路", self.accept)):
            button = QPushButton(name)
            button.setObjectName("tool")
            button.clicked.connect(slot)
            row.addWidget(button)
        layout.addLayout(row)

    def clear(self):
        self.canvas.mask.fill(0)
        self.canvas.update()
