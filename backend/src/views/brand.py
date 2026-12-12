"""OpticsLab's supplied artwork; scale from the source at display density."""
from pathlib import Path
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QIcon, QPainter, QPixmap
from PyQt5.QtWidgets import QLabel


import sys

ASSETS = (Path(sys._MEIPASS) / 'src' if getattr(sys, 'frozen', False)
          else Path(__file__).resolve().parents[1]) / 'assets'


def _brand_image():
    rounded = ASSETS / 'brand-app-rounded.png'
    return rounded if rounded.is_file() else ASSETS / 'brand-app.png'


def app_icon():
    return QIcon(str(_brand_image()))


class BrandMark(QLabel):
    def __init__(self, width, height, image=None):
        super().__init__()
        self.setAccessibleName('OpticsLab')
        self.art = QPixmap(str(ASSETS / image if image else _brand_image()))
        self.setFixedSize(width, height)

    def paintEvent(self, event):
        rect = self.rect()
        size = self.art.size().scaled(rect.size(), Qt.KeepAspectRatio)
        rect.setSize(size)
        rect.moveCenter(self.rect().center())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.drawPixmap(rect, self.art, self.art.rect())


def identity_preview():
    return BrandMark(320, 320, 'brand-identity.png')
