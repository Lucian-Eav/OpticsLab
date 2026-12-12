"""Experiment library artwork and captions."""
from functools import lru_cache

from PyQt5.QtCore import QEasingCurve, QRect, Qt, QVariantAnimation
from PyQt5.QtGui import QColor, QPainter, QPixmap
from PyQt5.QtWidgets import QWidget

from .brand import ASSETS
from .style import TOKENS


DOMAIN_ARTWORKS = {
    '几何光学': 'geometric.png', '波动光学': 'wave.png',
    '高斯光束与激光': 'gaussian.png', '傅里叶光学': 'fourier.png',
    '偏振光学': 'polarization.png', '光与物质相互作用': 'matter.png',
    '色散与光谱': 'dispersion.png', '光学仪器与系统': 'instruments.png',
}


@lru_cache(maxsize=8)
def _pixmap(filename):
    return QPixmap(str(ASSETS / 'domains' / filename))


class DomainArtCanvas(QWidget):
    def __init__(self):
        super().__init__()
        self.domain = None
        self.title = self.subtitle = ''
        self._curr_pixmap = _pixmap(DOMAIN_ARTWORKS['偏振光学'])
        self._prev_pixmap = None
        self._blend = self._caption_blend = 1.0
        self._art_anim = self._animation(260, self._set_blend)
        self._caption_anim = self._animation(200, self._set_caption_blend)
        self.setAccessibleName('偏振光学')

    def _animation(self, duration, changed):
        anim = QVariantAnimation(self)
        anim.setDuration(duration)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.valueChanged.connect(changed)
        return anim

    def _set_blend(self, value):
        self._blend = value
        if value == 1.0:
            self._prev_pixmap = None
        self.update()

    def _set_caption_blend(self, value):
        self._caption_blend = value
        self.update()

    def set_domain(self, domain: str | None):
        self.domain = domain
        self.setAccessibleName(domain or '偏振光学')
        image = _pixmap(DOMAIN_ARTWORKS.get(domain, DOMAIN_ARTWORKS['偏振光学']))
        if image.isNull():
            image = _pixmap(DOMAIN_ARTWORKS['偏振光学'])
        if image is self._curr_pixmap:
            return
        self._art_anim.stop()
        self._prev_pixmap, self._curr_pixmap = self._curr_pixmap, image
        self._set_blend(0.0)
        self._art_anim.start()

    def set_caption(self, title='', subtitle=''):
        if (title, subtitle) == (self.title, self.subtitle):
            return
        self.title, self.subtitle = title, subtitle
        self._caption_anim.stop()
        self._set_caption_blend(0.0)
        self._caption_anim.start()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(TOKENS['app_bg']))
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        has_caption = bool(self.title or self.subtitle)
        caption_top = int(self.height() * (.82 if has_caption else .94))
        art = QRect(18, 22, self.width() - 36, caption_top - 28)
        if art.isValid():
            for image, opacity in ((self._prev_pixmap, 1 - self._blend),
                                   (self._curr_pixmap, self._blend)):
                if image is None or image.isNull() or opacity <= 0:
                    continue
                target = QRect(art)
                target.setSize(image.size().scaled(art.size(), Qt.KeepAspectRatio))
                target.moveCenter(art.center())
                painter.setOpacity(opacity)
                painter.drawPixmap(target, image)
        if self.title or self.subtitle:
            caption = self.rect().adjusted(18, caption_top, -18, -12)
            painter.setOpacity(self._caption_blend)
            painter.setPen(QColor(TOKENS['text_secondary']))
            painter.drawText(caption, Qt.AlignCenter | Qt.TextWordWrap,
                             '\n'.join(filter(None, (self.title, self.subtitle))))
