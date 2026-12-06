"""Integrated chapter controls preserve blind measurements across visits."""
import unittest

from PyQt5.QtCore import QEvent, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QPushButton

from src.desktop import make_app, Window
from src.experiments import THEMES


class PolarChapterControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or make_app()
        cls.theme = next(t for t in THEMES if t.key == "polarization")

    def setUp(self):
        self.w = Window()
        self.w.resize(890,570)
        self.w.show()
        self.app.processEvents()

    def tearDown(self):
        self.w.close()
        self.w.deleteLater()
        self.app.sendPostedEvents(None,QEvent.DeferredDelete)

    def select(self,key):
        self.w.select(self.theme,next(e for e in self.theme.experiments if e.key==key))

    def test_time_step_and_scope_probe_move_independently(self):
        w = self.w
        self.select("vectorlight")
        self.app.processEvents()
        self.assertEqual(w.mode,"scope")
        w.clock_button.click()
        self.assertTrue(w.scan_timer.isActive())
        w.step_button.click()
        self.assertFalse(w.scan_timer.isActive())
        self.assertEqual(w.params["time"],.25)
        w.scope.grab()
        rail = w.scope.rail
        pos = rail.center()
        pos.setX(rail.left()+rail.width()*.75)
        QTest.mouseClick(w.scope,Qt.LeftButton,pos=pos.toPoint())
        self.assertAlmostEqual(w.params["probe"],1.5,delta=.02)
        w.controls["observe"].input.setCurrentIndex(1)
        w.render()
        self.assertEqual(w.scope.params["time"],.25)
        w.lesson_button.click()
        w.lesson_page.back.click()
        self.assertEqual(w.mode,"scope")

    def test_six_real_records_and_blind_sample_change(self):
        w=self.w
        self.select("polarimeter")
        capture=next(b for b in w.page.findChildren(QPushButton) if b.text()=="记录当前通道")
        for channel in range(1,7):
            w.controls["setting"].input.setCurrentIndex(channel)
            capture.click()
        readings=dict(w.result.readings)
        self.assertIn("圆偏振",readings["判别 · 偏振度"])
        self.assertIn("左旋",readings["判别 · 偏振度"])
        self.select("prisms")
        self.select("polarimeter")
        self.assertEqual(dict(w.result.readings)["已记录通道"],"6 / 6")
        w.controls["sample"].input.setCurrentIndex(1)
        w.render()
        self.assertEqual(dict(w.result.readings)["已记录通道"],"0 / 6")
