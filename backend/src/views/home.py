"""Single-screen experiment library. Only the experiment list scrolls."""
from PyQt5.QtCore import Qt, QEvent
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QStackedWidget, QLabel,
                             QPushButton, QListWidget, QListWidgetItem, QSizePolicy)
from ..catalog_index import DOMAINS, experiments_by_domain
from ..experiments import THEMES
from .domain_art import DomainArtCanvas
from .transitions import fade_in


TOOLS = (('open_ray', '二维几何光学追迹台', '搭建二维光路，追踪光线经过各元件的路径。'),
         ('open_abcd', '近轴成像分析 (ABCD)', '用传递矩阵分析系统，也可导入二维同轴台的独立副本。'),
         ('open_external_lens', '外部镜头分析 (ZOS)', '连接本机镜头分析工具，读取外部镜头文件。'))


class HomePage(QWidget):
    def __init__(self, enter, back=None, routes=None):
        super().__init__()
        self.enter, self.routes = enter, routes or {}
        self.setObjectName('homePage')
        outer = QHBoxLayout(self)
        outer.setContentsMargins(30, 24, 30, 24)
        left = QWidget(); left.setFixedWidth(340)
        col = QVBoxLayout(left)
        self.brand_label = QLabel()
        self.brand_label.setObjectName('homeBrand')
        self.brand_label.setTextFormat(Qt.RichText)
        self.brand_label.setText('<span style="font-weight:600; color:#F2F4F8;">Optics</span>'
                                '<span style="font-style:italic; font-weight:400; color:#A986F5;">Lab</span>')
        col.addWidget(self.brand_label)
        self.left_stack = QStackedWidget(); col.addWidget(self.left_stack, 1)
        self.domains_panel = QWidget(); self.left_stack.addWidget(self.domains_panel)
        buttons = QVBoxLayout(self.domains_panel); buttons.setContentsMargins(0, 8, 0, 0)
        self.domain_buttons = {}
        for domain in DOMAINS:
            b = QPushButton(domain); b.setObjectName('domainNavCard')
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            b.setAttribute(Qt.WA_Hover); b.installEventFilter(self)
            b.clicked.connect(lambda _, d=domain: self.open_domain(d))
            self.domain_buttons[domain] = b; buttons.addWidget(b, 1)
        self.experiments_panel = QWidget(); self.left_stack.addWidget(self.experiments_panel)
        panel = QVBoxLayout(self.experiments_panel); panel.setContentsMargins(0, 8, 0, 0)
        head = QHBoxLayout(); panel.addLayout(head)
        self.back_domains_button = QPushButton('← 返回领域'); self.back_domains_button.setObjectName('domainBack')
        self.back_domains_button.clicked.connect(self.show_domains); head.addWidget(self.back_domains_button)
        self.domain_title = QLabel(); self.domain_title.setObjectName('domainTitle'); head.addWidget(self.domain_title, 1)
        self.results = QListWidget(); self.results.setObjectName('domainExpList'); panel.addWidget(self.results, 1)
        self.results.setMouseTracking(True); self.results.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.results.itemEntered.connect(self.preview); self.results.currentItemChanged.connect(self.preview)
        self.results.itemClicked.connect(self.open_result); self.results.itemActivated.connect(self.open_result)
        self.art_canvas = DomainArtCanvas(); outer.addWidget(left); outer.addWidget(self.art_canvas, 1)

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Enter, QEvent.HoverEnter, QEvent.FocusIn) and watched in self.domain_buttons.values():
            self.art_canvas.set_domain(watched.text())
        return super().eventFilter(watched, event)

    def show_domains(self):
        switching = self.left_stack.currentWidget() is not self.domains_panel
        self.left_stack.setCurrentIndex(0); self.art_canvas.set_domain(None); self.art_canvas.set_caption()
        if switching and self.isVisible():
            fade_in(self.domains_panel, 200)

    def open_domain(self, domain):
        self.results.clear(); self.art_canvas.set_domain(domain); self.art_canvas.set_caption()
        self.domain_title.setText(domain)
        for ti, ei, _, exp, entry in experiments_by_domain(THEMES, domain):
            item = QListWidgetItem(exp.name, self.results)
            item.setData(Qt.UserRole, (ti, ei)); item.setData(Qt.UserRole + 1, exp.key)
            item.setData(Qt.UserRole + 2, entry.summary)
        if domain == '几何光学':
            for route, title, summary in TOOLS:
                item = QListWidgetItem('工具 · ' + title, self.results)
                item.setData(Qt.UserRole, route); item.setData(Qt.UserRole + 2, summary)
                if not callable(self.routes.get(route)):
                    item.setFlags(item.flags() & ~Qt.ItemIsEnabled)
        self.left_stack.setCurrentIndex(1); self.results.setCurrentRow(0); self.results.setFocus()
        fade_in(self.experiments_panel, 200)

    def preview(self, item):
        if item: self.art_canvas.set_caption(item.text(), item.data(Qt.UserRole + 2))

    def open_result(self, item):
        if not item or not self.isVisible(): return
        target = item.data(Qt.UserRole)
        if isinstance(target, str):
            if target in self.routes: self.routes[target]()
        else:
            ti, ei = target; self.enter(THEMES[ti], THEMES[ti].experiments[ei])
