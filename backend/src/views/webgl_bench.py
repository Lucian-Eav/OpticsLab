"""Qt host for the offline Three.js bench, with a native raster fallback."""
import json
import os
from pathlib import Path

from PyQt5 import sip
from PyQt5.QtCore import QObject, QTimer, QUrl, pyqtSignal, pyqtSlot
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import QVBoxLayout, QWidget

from .bench import BenchView
from .bench_payload import BenchPayloadBuilder
from .bench_scenes import scene_for

# WebEngine needs to be imported before QApplication on Qt 5.
try:
    from PyQt5.QtWebChannel import QWebChannel
    from PyQt5.QtWebEngineWidgets import QWebEngineView
except ImportError:
    QWebEngineView = None


class _Bridge(QObject):
    @pyqtSlot()
    def onReady(self):
        self.parent()._on_ready()

    @pyqtSlot(str, float)
    def dragParameter(self, key, value):
        self.parent().parameterDragged.emit(key, value)

    @pyqtSlot(float, float, float)
    def cameraChanged(self, az, el, zoom):
        host = self.parent()
        host.azimuth, host.elevation, host.zoom = az, el, zoom

    @pyqtSlot()
    def frameApplied(self):
        host = self.parent()
        host._busy = False
        host._schedule()


class WebGLBenchView(QWidget):
    parameterDragged = pyqtSignal(str, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(215)
        self.setAccessibleName('交互式三维光学实验台')
        self.scene = {}
        self.azimuth, self.elevation, self.zoom = -117., 19., 1.
        self.playing = True
        self._builder = BenchPayloadBuilder()
        self._ready = self._busy = self._dirty = False
        self._known = set()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._send)
        self.web = QWebEngineView(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.web)
        page = self.web.page()
        page.setBackgroundColor(QColor('#0D0E14'))
        self._channel = QWebChannel(page)
        self._bridge = _Bridge(self)
        self._channel.registerObject('bridge', self._bridge)
        page.setWebChannel(self._channel)
        path = Path(__file__).resolve().parents[1] / 'assets/web/bench3d.html'
        self.web.load(QUrl.fromLocalFile(str(path)))

    def _on_ready(self):
        self._ready, self._busy = True, False
        self._known.clear()
        self._dirty = bool(self.scene)
        self.web.page().runJavaScript(f'opticsBench.setCamera({self.azimuth},{self.elevation},{self.zoom})')
        self.set_playing(self.playing)
        self._schedule()

    def set_experiment(self, key, params, result):
        self.scene = scene_for(key, params, result)
        self._key, self._params = key, dict(params)
        self._dirty = True
        self._schedule()

    def _schedule(self):
        if self._ready and self._dirty and not self._busy and not self._timer.isActive():
            self._timer.start(0)

    def _send(self):
        if sip.isdeleted(self) or sip.isdeleted(self.web):
            return
        payload = self._builder.pack(self._key, self._params, self.scene)
        live = set()
        for group in ('meshes', 'screens'):
            updates = []
            for item in payload[group]:
                uid = item['id']
                live.add(uid)
                updates.append({'id': uid} if uid in self._known else item)
            payload[group] = updates
        self._known = live
        self._busy, self._dirty = True, False
        data = json.dumps(payload, separators=(',', ':'), allow_nan=False)
        self.web.page().runJavaScript(f'opticsBench.updateScene({data})')

    def set_playing(self, playing):
        self.playing = bool(playing)
        if self._ready:
            self.web.page().runJavaScript(f'opticsBench.setPlaying({json.dumps(self.playing)})')

    def reset_camera(self):
        self.azimuth, self.elevation, self.zoom = -117., 19., 1.
        if self._ready:
            self.web.page().runJavaScript('opticsBench.resetCamera()')


def create_bench_view(parent=None):
    if (os.environ.get('QT_QPA_PLATFORM') == 'offscreen' or
            os.environ.get('OPTICSLAB_CPU_BENCH') == '1' or QWebEngineView is None):
        return BenchView(parent)
    return WebGLBenchView(parent)
