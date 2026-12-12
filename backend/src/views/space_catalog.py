"""Find a verified bench construction or go straight to its specialist instrument."""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QListWidget,
                             QListWidgetItem, QPushButton, QVBoxLayout)
from ..experiments import THEMES
from ..space_recipes import COVERAGE, CORE, PARTIAL, DEDICATED, FILTER, LIFT


def chapter_presets(theme):
    # Some useful bench layouts supplement the measured chapter exercises.
    extras = {'wave': (FILTER,), 'interface': ('立体折转',),
              'interference': ('双输出干涉仪', LIFT),
              'diffraction': ('折转双缝衍射', '折转成像', '单透镜成像'),
              'polarization': ('偏振片与双相机',)}
    covered = [COVERAGE[exp.key][1] for exp in theme.experiments if COVERAGE[exp.key][1]]
    return tuple(dict.fromkeys([*covered, *extras.get(theme.key, ())]))


def choose_experiment(parent, allow_classic=True, theme_key=None):
    dialog = QDialog(parent)
    dialog.setWindowTitle("专题与自由搭建")
    dialog.resize(635, 505)
    layout = QVBoxLayout(dialog)
    filters = QHBoxLayout()
    themes = QComboBox()
    themes.setAccessibleName("章节")
    for theme in THEMES:
        themes.addItem(theme.name, theme.key)
    themes.setCurrentIndex(max(0, themes.findData(theme_key)))
    statuses = QComboBox()
    statuses.setAccessibleName("核验结果")
    statuses.addItems(["全部结果", CORE, PARTIAL, DEDICATED])
    filters.addWidget(themes, 1)
    filters.addWidget(statuses, 1)
    layout.addLayout(filters)
    entries = QListWidget()
    layout.addWidget(entries, 1)
    detail = QLabel()
    detail.setWordWrap(True)
    detail.setMinimumHeight(54)
    layout.addWidget(detail)
    buttons = QHBoxLayout()
    buttons.addStretch()
    classic = QPushButton("进入专题实验")
    build = QPushButton("载入可编辑光路")
    classic.setVisible(allow_classic)
    buttons.addWidget(classic)
    buttons.addWidget(build)
    layout.addLayout(buttons)
    picked = []

    def refresh_detail():
        item = entries.currentItem()
        if not item:
            detail.setText("这一章没有符合所选结果的实验。")
            build.setEnabled(False)
            classic.setEnabled(False)
            return
        _, exp = item.data(Qt.UserRole)
        _, name, description = COVERAGE[exp.key]
        detail.setText((f"光路：{name}\n" if name else "") + description)
        build.setEnabled(name is not None)
        classic.setEnabled(True)

    def populate():
        entries.clear()
        theme = THEMES[themes.currentIndex()]
        for exp in theme.experiments:
            status = COVERAGE[exp.key][0]
            if statuses.currentIndex() and statuses.currentText() != status:
                continue
            item = QListWidgetItem(f"{exp.name}    ·    {status}")
            item.setData(Qt.UserRole, (theme, exp))
            entries.addItem(item)
        entries.setCurrentRow(0)
        refresh_detail()

    def take(mode):
        item = entries.currentItem()
        if item:
            theme, exp = item.data(Qt.UserRole)
            value = COVERAGE[exp.key][1] if mode == "build" else (theme, exp)
            if value is not None:
                picked.append((mode, value))
                dialog.accept()

    themes.currentIndexChanged.connect(populate)
    statuses.currentIndexChanged.connect(populate)
    entries.currentRowChanged.connect(refresh_detail)
    build.clicked.connect(lambda: take("build"))
    classic.clicked.connect(lambda: take("classic"))
    entries.itemDoubleClicked.connect(lambda: take("build") if build.isEnabled() else
                                      take("classic") if allow_classic else None)
    populate()
    dialog.exec_()
    return picked[0] if picked else None
