from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QListWidget,
                             QListWidgetItem, QPushButton, QScrollArea, QStackedWidget,
                             QVBoxLayout, QWidget)

from ..catalog_index import CATALOG, experiments_by_domain
from ..experiments import THEMES
from ..lessons import LESSONS


class WorkbenchNavigator(QFrame):
    def __init__(self, on_select, on_back_center, on_open_lesson, on_mode_changed, parent=None):
        super().__init__(parent)
        self.setObjectName("workbenchNavigator")
        self.setMinimumWidth(220)
        self.setMaximumWidth(260)
        self.on_select = on_select
        self.on_back_center = on_back_center
        self.on_open_lesson = on_open_lesson
        self.on_mode_changed = on_mode_changed
        self.theme = self.exp = None
        self._loading = False
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)
        back = QPushButton("← 实验中心")
        back.setObjectName("navigatorBack")
        back.clicked.connect(on_back_center)
        root.addWidget(back)
        self.domain_label = QLabel()
        self.domain_label.setObjectName("navigatorDomain")
        root.addWidget(self.domain_label)
        modes = QHBoxLayout()
        modes.setSpacing(4)
        self.mode_buttons = {"explore": QPushButton("自由探索"), "guided": QPushButton("引导实验")}
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        for mode, button in self.mode_buttons.items():
            button.setCheckable(True)
            button.setObjectName("navigatorMode")
            self.mode_group.addButton(button)
            modes.addWidget(button)
            button.clicked.connect(lambda checked, m=mode: checked and self._choose_mode(m))
        self.mode_buttons["explore"].setChecked(True)
        root.addLayout(modes)
        self.acquisition_card = QFrame()
        self.acquisition_card.setObjectName("acquisitionCard")
        acquisition = QVBoxLayout(self.acquisition_card)
        acquisition.setContentsMargins(8, 6, 8, 6)
        acquisition.setSpacing(2)
        self.acquisition_title = QLabel()
        self.acquisition_title.setObjectName("acquisitionTitle")
        self.acquisition_detail = QLabel()
        self.acquisition_detail.setObjectName("acquisitionDetail")
        self.acquisition_detail.setWordWrap(True)
        acquisition.addWidget(self.acquisition_title)
        acquisition.addWidget(self.acquisition_detail)
        self.acquisition_card.hide()
        root.addWidget(self.acquisition_card)
        self.pages = QStackedWidget()
        self.explore_view = QWidget()
        explore_layout = QVBoxLayout(self.explore_view)
        explore_layout.setContentsMargins(0, 0, 0, 0)
        self.domain_list = QListWidget()
        self.domain_list.setObjectName("domainExperimentList")
        self.domain_list.itemClicked.connect(self._activate_item)
        explore_layout.addWidget(self.domain_list)
        self.pages.addWidget(self.explore_view)
        self.guided_view = QWidget()
        guided = QVBoxLayout(self.guided_view)
        guided.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        sections = QVBoxLayout(body)
        self.guided_lead = self._section(sections, "观察目标")
        self.guided_steps = self._section(sections, "动手引导步骤")
        self.guided_mechanism = self._section(sections, "物理机理")
        self.guided_readings = self._section(sections, "当前实测读数")
        sections.addStretch()
        scroll.setWidget(body)
        guided.addWidget(scroll, 1)
        self.open_full_guide = QPushButton("打开完整公式与推导")
        self.open_full_guide.setObjectName("guidedOpenLesson")
        self.open_full_guide.clicked.connect(on_open_lesson)
        guided.addWidget(self.open_full_guide)
        self.pages.addWidget(self.guided_view)
        root.addWidget(self.pages, 1)

    @staticmethod
    def _section(layout, title):
        heading = QLabel(title)
        heading.setObjectName("guidedHeading")
        text = QLabel()
        text.setObjectName("guidedText")
        text.setWordWrap(True)
        layout.addWidget(heading)
        layout.addWidget(text)
        return text

    def _choose_mode(self, mode):
        self.set_mode(mode)
        self.on_mode_changed(mode)

    def set_experiment(self, theme, exp, mode="explore"):
        self.theme, self.exp = theme, exp
        entry = CATALOG[exp.key]
        items = experiments_by_domain(THEMES, entry.domain)
        self._loading = True
        self.domain_label.setText(f"{entry.domain} · {len(items)} 项")
        self.domain_list.clear()
        current_row = 0
        for row, (ti, ei, item_theme, item_exp, _) in enumerate(items):
            item = QListWidgetItem(item_exp.name)
            item.setData(Qt.UserRole, (ti, ei))
            item.setData(Qt.UserRole + 1, item_exp.key)
            self.domain_list.addItem(item)
            if item_exp.key == exp.key:
                current_row = row
        self.domain_list.setCurrentRow(current_row)
        lesson = LESSONS.get(exp.key)
        if lesson:
            self.guided_lead.setText(lesson.lead)
            self.guided_steps.setText(lesson.takeaway)
            self.guided_mechanism.setText(lesson.mechanism)
            self.open_full_guide.setEnabled(True)
        else:
            self.guided_lead.setText("暂无该专题的引导内容。")
            self.guided_steps.clear()
            self.guided_mechanism.clear()
            self.open_full_guide.setEnabled(False)
        self._loading = False
        self.set_mode(mode)

    def _activate_item(self, item):
        if self._loading or item.data(Qt.UserRole + 1) == getattr(self.exp, "key", None):
            return
        ti, ei = item.data(Qt.UserRole)
        self.on_select(THEMES[ti], THEMES[ti].experiments[ei])

    def set_mode(self, mode):
        if mode not in ("explore", "guided"):
            raise ValueError("mode must be 'explore' or 'guided'")
        self.mode_buttons[mode].setChecked(True)
        self.pages.setCurrentWidget(self.explore_view if mode == "explore" else self.guided_view)

    def update_readings(self, readings):
        self.guided_readings.setText("\n".join(f"{name}：{value}" for name, value in readings))

    def update_acquisition(self, status):
        if status is None:
            self.acquisition_card.hide()
            return
        title, detail = status
        self.acquisition_title.setText(title)
        self.acquisition_detail.setText(detail)
        self.acquisition_card.show()
