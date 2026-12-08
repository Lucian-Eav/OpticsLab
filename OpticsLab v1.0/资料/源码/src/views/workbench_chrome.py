"""Shared controls for the optical workbenches."""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QHBoxLayout, QMenu, QPushButton, QSplitter, QWidget


INSPECTOR_WIDTH = 222


def inspector_width(span):
    return min(408, max(234, 234 + (span - 885) * .31))


def tool_row():
    row = QWidget()
    row.setObjectName("workbenchTools")
    tools = QHBoxLayout(row)
    tools.setContentsMargins(9, 4, 9, 4)
    tools.setSpacing(5)
    return row, tools


def file_button(parent, new, open_, save):
    button = QPushButton("文件", parent)
    button.setCursor(Qt.PointingHandCursor)
    menu = QMenu(button)
    for title, action in (("新建", new), ("打开…", open_), ("保存", save)):
        menu.addAction(title, lambda checked=False, callback=action: callback())
    button.setMenu(menu)
    return button


def shell_styles(root_object_name):
    root = f"QWidget#{root_object_name}"
    return f"""
    {root}, {root} QWidget#workbenchTools {{ background:#101014; }}
    {root} QPushButton {{ color:#f3edf8; background:#241c2d; border:1px solid #44344f;
        border-radius:4px; padding:3px 8px; min-height:17px; font-size:12px; }}
    {root} QPushButton:hover {{ background:#3b284b; border-color:#8f70a4; }}
    {root} QPushButton:checked {{ background:#503566; border-color:#b899d3; }}
    {root} QPushButton:focus {{ border-color:#ccb0dc; }}
    {root} QPushButton:disabled {{ color:#918a95; background:#1b181d; border-color:#322c36; }}
    {root} QPushButton::menu-indicator {{ subcontrol-position:right center; right:3px; }}
    {root} QComboBox, {root} QDoubleSpinBox, {root} QSpinBox, {root} QLineEdit {{
        background:#100f14; color:#f4eff8; border:1px solid #45414b;
        border-radius:3px; font-size:12px; padding:2px 4px; min-height:20px; }}
    """


class BenchSplit(QSplitter):
    """Give both panes useful space on resize, retaining a hand-set proportion."""

    def __init__(self, orientation, default_size, tip):
        super().__init__(orientation)
        self.default_size = default_size
        self.share = None
        self.setHandleWidth(5)
        self.setChildrenCollapsible(False)
        self.tip = tip
        self.splitterMoved.connect(self._remember)

    def _remember(self, *_):
        first, second = self.sizes()
        if first and second:
            self.share = second / (first + second)

    def rebalance(self):
        if self.count() != 2 or any(self.widget(i).isHidden() for i in (0, 1)):
            return
        span = (self.width() if self.orientation() == Qt.Horizontal else self.height()) - self.handleWidth()
        if span > 0:
            tail = round(span * self.share if self.share is not None else self.default_size(span))
            self.setSizes([max(1, span - tail), max(1, tail)])

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.rebalance()

    def createHandle(self):
        handle = super().createHandle()
        handle.setToolTip(self.tip)
        return handle
