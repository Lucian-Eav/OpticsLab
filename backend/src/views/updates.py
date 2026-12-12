"""Non-blocking release check, interactive download and restart."""
import os
from pathlib import Path
import sys
import time

from PyQt5.QtCore import QObject, QSettings, Qt, QThreadPool, QTimer
from PyQt5.QtWidgets import QMessageBox, QProgressDialog

from .. import portable_update as update
from ..desktop_shortcut import create_desktop_shortcut
from .assistant import Job


class Updates(QObject):
    def __init__(self, window, menu):
        super().__init__(window)
        self.window = window
        self.install = Path(sys.executable).resolve().parent
        self.settings = QSettings('OpticsLab', 'DesktopUpdates')
        self.action = menu.addAction('检查更新…', lambda: self.check(True))
        self.auto = menu.addAction('启动时检查更新')
        self.auto.setCheckable(True)
        self.auto.setChecked(self.settings.value('enabled', True, type=bool))
        self.auto.toggled.connect(lambda enabled: self.settings.setValue('enabled', enabled))
        self.job = self.stage = self.progress = None
        self.restarting = False
        self.frozen = getattr(sys, 'frozen', False)
        if self.frozen:
            QTimer.singleShot(1800, self.startup)

    def startup(self):
        notice = self.install/'.optics-update-error.txt'
        if notice.is_file():
            try:
                details = notice.read_text(encoding='utf8')[:1200]
                notice.unlink()
            except OSError:
                details = str(notice)
            QMessageBox.warning(self.window, '上次更新未完成', details)
        if self.auto.isChecked() and time.time()-self.settings.value('last_check', 0., type=float) > 86400:
            self.check(False)

    def run(self, action, done):
        self.job = Job(action)
        self.action.setEnabled(False)
        self.job.signals.finished.connect(done, Qt.QueuedConnection)
        if self.progress:
            self.job.signals.status.connect(lambda n: self.progress and self.progress.setValue(int(n)), Qt.QueuedConnection)
        QThreadPool.globalInstance().start(self.job)

    def check(self, manual):
        if self.job:
            return
        if self.stage:
            self.ask_restart()
            return
        def checked(release, error):
            self.job = None
            self.action.setEnabled(True)
            self.action.setText('检查更新…')
            if error:
                if manual:
                    QMessageBox.warning(self.window, '无法检查更新', '请检查网络连接后重试。\n' + error)
                return
            self.settings.setValue('last_check', time.time())
            if release is None:
                if manual:
                    QMessageBox.information(self.window, '软件更新', '当前没有更新的稳定版。')
                return
            if not self.frozen:
                QMessageBox.information(self.window, '软件更新', '发现新版。请从 Windows 发行版启动以使用自动更新。')
                return
            if QMessageBox.question(self.window, '发现更新', f'下载 OpticsLab 更新（{release.size/1024**2:.1f} MB）？\n下载期间可以继续实验。',
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
                self.download(release)
        self.action.setText('正在检查更新…')
        self.run(lambda _: update.check(), checked)

    def download(self, release):
        from threading import Event
        cancel = Event()
        self.progress = QProgressDialog('正在下载并校验更新…', '取消', 0, 100, self.window)
        self.progress.setWindowTitle('软件更新')
        self.progress.setAutoClose(False)
        self.progress.setAutoReset(False)
        self.progress.canceled.connect(cancel.set)
        self.progress.show()
        def work(emit):
            def progress(n):
                if cancel.is_set():
                    raise InterruptedError('已取消下载。')
                emit(str(n))
            return update.prepare(self.install, release, progress=progress)
        def downloaded(stage, error):
            self.job = None
            self.progress.reset(); self.progress.deleteLater(); self.progress = None
            self.action.setEnabled(True)
            if cancel.is_set():
                if stage:
                    update.discard(stage)
                return
            if error:
                QMessageBox.warning(self.window, '更新未安装', error)
                return
            self.stage = stage
            self.action.setText('重启并安装更新…')
            self.ask_restart()
        self.run(work, downloaded)

    def ask_restart(self):
        if QMessageBox.question(self.window, '更新已就绪', '现在保存实验并重启安装？也可以继续实验，稍后从「更多」重启。',
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            self.restarting = True
            try:
                self.window.close()
            finally:
                self.restarting = False

    def can_close(self):
        if self.progress:
            self.progress.cancel()
            # QProgressDialog.cancel() does not emit canceled when called directly.
            self.progress.canceled.emit()
            return False
        return True

    def on_accepted_close(self):
        if self.stage:
            try:
                if self.restarting:
                    update.handoff(self.stage, os.getpid())
                else:
                    update.discard(self.stage)
            except (ValueError, OSError) as exc:
                QMessageBox.warning(self.window, '更新未安装', str(exc))
                return False
            self.stage = None
        return True


def acknowledge(window):
    stage = Path(os.environ.pop('OPTICSLAB_UPDATE_STAGE', '')).absolute()
    if (not getattr(sys, 'frozen', False) or stage.parent != Path(sys.executable).resolve().parent
            or not stage.name.startswith('.optics-update-') or stage.resolve() != stage):
        return
    (stage/'started').touch()
    try:
        create_desktop_shortcut(existing_only=True)
    except OSError as exc:
        QMessageBox.warning(window, '已更新，快捷方式未刷新', str(exc))
