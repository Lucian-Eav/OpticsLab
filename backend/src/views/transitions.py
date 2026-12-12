"""Short-lived emergence veil transitions for page and panel navigation."""
import weakref

from PyQt5 import sip
from PyQt5.QtCore import QEasingCurve, QEvent, Qt, QTimer, QVariantAnimation
from PyQt5.QtGui import QColor, QPainter
from PyQt5.QtWidgets import QWidget

from .style import TOKENS


class _FadeVeil(QWidget):
    def __init__(self, parent, duration, start_alpha):
        super().__init__(parent)
        self._host = weakref.ref(parent)
        self._alpha = start_alpha
        self._color = QColor(TOKENS['app_bg'])
        self._closed = False
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setGeometry(parent.rect())
        parent.installEventFilter(self)
        self.show()
        self.raise_()

        self.anim = QVariantAnimation(self)
        self.anim.setDuration(duration)
        self.anim.setStartValue(start_alpha)
        self.anim.setEndValue(0.0)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._set_alpha)
        self.anim.finished.connect(self._on_finished)

    def _set_alpha(self, alpha):
        if self._closed or sip.isdeleted(self):
            return
        self._alpha = max(0.0, min(1.0, float(alpha)))
        self.update()

    def _on_finished(self):
        if self._closed or sip.isdeleted(self):
            return
        self._detach_from_host()
        self.hide()
        QTimer.singleShot(0, self._dispose)

    def _detach_from_host(self):
        self._closed = True
        host = self._host()
        if host is not None and not sip.isdeleted(host):
            if getattr(host, '_fade_veil', None) is self:
                host._fade_veil = None
            if getattr(host, '_fade_anim', None) is self.anim:
                host._fade_anim = None
            if not sip.isdeleted(self):
                host.removeEventFilter(self)

    def _dispose(self):
        if not sip.isdeleted(self):
            self.deleteLater()

    def abort(self):
        self._detach_from_host()
        if not sip.isdeleted(self.anim):
            try:
                self.anim.finished.disconnect(self._on_finished)
            except TypeError:
                pass
            self.anim.stop()
        if not sip.isdeleted(self):
            self.hide()
            self.deleteLater()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Resize and not self._closed and not sip.isdeleted(self):
            self.setGeometry(watched.rect())
        return False

    def paintEvent(self, event):
        if self._closed or self._alpha <= 0.004:
            return
        painter = QPainter(self)
        color = QColor(self._color)
        color.setAlphaF(self._alpha)
        painter.fillRect(self.rect(), color)


def stop_fade(widget):
    if widget is None or sip.isdeleted(widget):
        return
    old_veil = getattr(widget, '_fade_veil', None)
    widget._fade_veil = None
    widget._fade_anim = None
    if old_veil is not None and not sip.isdeleted(old_veil):
        old_veil.abort()


def fade_in(widget, duration=210, start=0.12):
    if widget is None or sip.isdeleted(widget) or duration <= 0:
        return None
    stop_fade(widget)
    start_alpha = max(0.0, min(1.0, 1.0 - float(start)))
    veil = _FadeVeil(widget, duration, start_alpha)
    widget._fade_veil = veil
    widget._fade_anim = veil.anim
    veil.anim.start()
    return veil.anim
