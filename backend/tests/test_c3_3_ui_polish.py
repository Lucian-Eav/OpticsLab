import ast
import inspect
import unittest
from PyQt5.QtCore import QAbstractAnimation, QEvent, Qt, QThreadPool
from PyQt5.QtGui import QPixmap, QTextDocumentFragment
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QWidget
from src import param_hints
from src.catalog_index import DOMAINS
from src.desktop import Window
from src.experiments import THEMES
from src.views.brand import ASSETS, app_icon
from src.views.domain_art import DOMAIN_ARTWORKS, DomainArtCanvas
from src.views.transitions import fade_in


class Polish(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.w = Window(); self.w.show(); self.app.processEvents()

    def tearDown(self):
        self.w.close(); QThreadPool.globalInstance().waitForDone(10000); self.w.deleteLater(); self.app.processEvents()

    def test_hints_and_labels(self):
        imports = [ast.unparse(n) for n in ast.walk(ast.parse(inspect.getsource(param_hints))) if isinstance(n,(ast.Import,ast.ImportFrom))]
        self.assertFalse(any('PyQt' in s or 'views' in s for s in imports))
        experiments = [e for t in THEMES for e in t.experiments]
        self.assertEqual((len(experiments),sum(len(e.knobs) for e in experiments)),(104,617))
        for t in THEMES:
            for e in t.experiments:
                opened = e.key in {'oscillator','double','wedge','hologram','polarimeter'}
                if opened: self.w.select(t,e)
                for k in e.knobs:
                    hint = param_hints.hint_for(e.key,k)
                    self.assertGreaterEqual(len(hint),12); self.assertRegex(hint,'[一-龥]')
                    if opened: self.assertEqual(self.w.controls[k.key].findChild(QLabel,'paramLabel').toolTip(),hint)

    def test_mast_home_and_geometry_routes(self):
        w=self.w; mast=w.findChild(QWidget,'appMast'); h=w.home_page
        self.assertEqual(h.brand_label.objectName(), 'homeBrand')
        self.assertEqual(QTextDocumentFragment.fromHtml(h.brand_label.text()).toPlainText(), 'OpticsLab')
        labels = ' '.join(label.text() for label in h.findChildren(QLabel))
        for obsolete in ('PHYSICS LAB', '光学仿真实验室', '2.0'):
            self.assertNotIn(obsolete, labels)
        self.assertIsInstance(mast.layout(),QHBoxLayout)
        self.assertEqual(list(w.hub_buttons),['实验中心','自由光路','数据与分析','学习与实验指南','项目与实验管理'])
        self.assertGreater(mast.layout().indexOf(w.assistant_button),mast.layout().indexOf(w.hub_buttons['项目与实验管理']))
        self.assertFalse({'物理光学','应用光学'} & {b.text() for b in mast.findChildren(QPushButton)})
        self.assertFalse(hasattr(w,'physical_picker')); self.assertNotIsInstance(h,QScrollArea); self.assertFalse(h.findChildren(QLineEdit))
        self.assertEqual(tuple(b.text() for b in h.domain_buttons.values()),DOMAINS)
        for d,b in h.domain_buttons.items():
            QApplication.sendEvent(b,QEvent(QEvent.Enter)); self.assertEqual(h.art_canvas.domain,d)
            b.click(); self.assertEqual(h.left_stack.currentIndex(),1); h.back_domains_button.click(); self.assertEqual(h.left_stack.currentIndex(),0)
        for route, key in [(None,'pinhole'), ('open_ray','ray'), ('open_abcd','abcd'), ('open_external_lens','zemax')]:
            w.show_library(); h.open_domain('几何光学')
            role = Qt.UserRole if route else Qt.UserRole + 1
            h.open_result(next(item for item in map(h.results.item, range(h.results.count()))
                               if item.data(role) == (route or key)))
            self.assertEqual(w.applied_page.tools.currentData() if route else w.current.key,key)
        for file in ('brand-app-rounded.png','opticslab-desktop.ico'): self.assertTrue((ASSETS/file).is_file())
        self.assertFalse(app_icon().pixmap(40,40).isNull())

    def test_domain_art_crossfade(self):
        canvas = DomainArtCanvas()
        self.assertEqual(set(DOMAIN_ARTWORKS), set(DOMAINS))
        default = canvas._curr_pixmap
        for domain in DOMAINS:
            with self.subTest(domain=domain):
                self.assertTrue((ASSETS / 'domains' / DOMAIN_ARTWORKS[domain]).is_file())
                previous = canvas._curr_pixmap
                canvas.set_domain(domain)
                self.assertIs(canvas._prev_pixmap, previous)
                self.assertIsInstance(canvas._curr_pixmap, QPixmap)
                self.assertFalse(canvas._curr_pixmap.isNull())
                self.assertEqual(canvas._art_anim.state(), QAbstractAnimation.Running)
                canvas._art_anim.setCurrentTime(130)
                self.assertTrue(0 < canvas._blend < 1)
                canvas._art_anim.setCurrentTime(260)
                self.assertEqual(canvas._blend, 1)
                if domain == '偏振光学':
                    self.assertIs(canvas._curr_pixmap, default)

    def test_fade_cleanup(self):
        widget = QWidget()
        self.assertIsNone(fade_in(None))
        self.assertIsNone(fade_in(widget, 0))
        first = fade_in(widget)
        second = fade_in(widget, 40)
        self.assertEqual(first.state(), QAbstractAnimation.Stopped)
        self.assertIs(widget._fade_anim, second)
        self.assertIsNotNone(widget._fade_veil)
        self.assertIsNone(widget.graphicsEffect())
        for _ in range(15):
            if widget._fade_veil is None:
                break
            QTest.qWait(20)
        self.assertIsNone(widget._fade_veil)
        self.assertIsNone(widget._fade_anim)
        self.assertIsNone(widget.graphicsEffect())

    def test_navigation_revision(self):
        w = self.w
        revision = w.session.revision
        w.show_library()
        w.show_space()
        w.show_axis()
        w.show_applied_tool('ray')
        w.show_library()
        self.assertEqual(w.session.revision, revision)
        theme = THEMES[0]
        w.select(theme, theme.experiments[0])
        self.assertEqual(w.session.revision, revision + 1)
        w.open_lesson()
        w.back_to_experiment()
        w.show_library()
        w.select(theme)
        QTest.qWait(300)
        self.assertEqual(w.session.revision, revision + 1)
        self.assertIsNone(w.page.graphicsEffect())

    def test_shortcut_and_enter(self):
        for query,key in [('条纹间距','double'),('环径测曲率','wedge'),('电磁脉冲反射','fdtd')]:
            self.w.activateWindow(); self.app.processEvents(); QTest.keyClick(self.w,Qt.Key_K,Qt.ControlModifier)
            dlg=self.w.quick_search; self.assertTrue(dlg.isVisible()); dlg.search.setText(query)
            self.assertEqual(dlg.results.count(),1); QTest.keyClick(dlg.search,Qt.Key_Return); self.assertEqual(self.w.current.key,key)
