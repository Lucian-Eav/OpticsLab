"""Black instrument surfaces, white typography and deep-purple push buttons."""

from functools import lru_cache
from PyQt5.QtGui import QColor, QFont, QFontDatabase, QPalette


# Match the same CJK family in native widgets and the painter-based chart surface.
_FONT_FAMILIES = ("Noto Sans SC", "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI")


@lru_cache(maxsize=1)
def _family():
    installed = set(QFontDatabase().families())
    return next((name for name in _FONT_FAMILIES if name in installed), "Sans Serif")


def ui_font(size, weight=QFont.Normal):
    f = QFont(_family())
    f.setPixelSize(size)
    f.setWeight(weight)
    f.setStyleStrategy(QFont.PreferAntialias)
    return f


def apply_palette(app):
    app.setFont(ui_font(14))
    pal = QPalette()
    roles = {
        QPalette.Window: "#000000",
        QPalette.Base: "#000000",
        QPalette.AlternateBase: "#101010",
        QPalette.ToolTipBase: "#141414",
        QPalette.Button: "#252525",
        QPalette.Light: "#7a7a7a",
        QPalette.Midlight: "#4c4c4c",
        QPalette.Mid: "#383838",
        QPalette.Dark: "#161616",
        QPalette.Shadow: "#000000",
        QPalette.Highlight: "#494949",
    }
    text_roles = (QPalette.WindowText, QPalette.ToolTipText, QPalette.Text,
                  QPalette.ButtonText, QPalette.BrightText, QPalette.HighlightedText,
                  QPalette.Link, QPalette.LinkVisited, QPalette.PlaceholderText)
    for role in text_roles:
        roles[role] = "#ffffff"
    for role, value in roles.items():
        pal.setColor(QPalette.All, role, QColor(value))
    app.setPalette(pal)


STYLE = """
QWidget { color:#fff; font-family:'Noto Sans SC','Microsoft YaHei UI','Microsoft YaHei','Segoe UI'; font-size:14px; }
QMainWindow, QWidget#desk, QDialog, QMessageBox, QWidget#rail,
QScrollArea#lessonScroll, QWidget#lessonBodyArea { background:#000; }
QWidget#rail { border-right:1px solid #343434; }
QLabel { border:0; background:transparent; }
QLabel#brand { font:600 24px 'Segoe UI'; }
QLabel#brandSub,QLabel#railcap,QLabel#crumb,QLabel#source,QLabel#lessonSource,
QLabel#metricLabel,QLabel#scale,QLabel#status,QLabel#railFoot { font-size:12px; }
QLabel#railcap { padding-bottom:4px; }
QLabel#title { font-size:31px; font-weight:600; }
QLabel#description, QLabel#muted, QLabel#choiceTag { font-size:14px; }
QLabel#section { font-size:17px; font-weight:600; }
QLabel#accent,QLabel#param { font-size:13px; font-weight:500; }
QLabel#metricValue { font-family:'Segoe UI','Noto Sans SC','Microsoft YaHei UI'; font-size:22px; font-weight:600; }
QLabel#lessonTitle { font-size:25px; font-weight:600; }
QLabel#lessonLead { font-size:14px; font-weight:500; }
QLabel#lessonBody { font-size:13px; }
QLabel#lessonHeading { font-size:16px; font-weight:600; }
QLabel#formulaCaption,QLabel#lessonReadings { font-size:12px; }
QLabel#lessonSource { font-size:11px; }
QWidget#homePage { background:#000; }
QFrame#homeHero { background:#000; border:1px solid #343434; border-radius:10px; }
QLabel#homeKicker { font-family:'Segoe UI','Microsoft YaHei UI'; font-weight:600; font-size:12px; }
QLabel#homeSmall { font-size:12px; }
QLabel#homeTitle { font-size:44px; font-weight:600; }
QLabel#homeLead { font-size:14px; }
QLabel#homeSection { font-size:21px; font-weight:600; }
QPushButton#homeTheme { background:#170f20; border:1px solid #47334e; border-radius:7px; }
QPushButton#homeTheme:hover,QPushButton#homeTheme:focus { background:#2e1a40; border-color:#ac8bbc; }
QPushButton#homeWave { padding:3px 8px; font:12px 'Segoe UI'; }
QPushButton#lessonContents { padding-right:20px; }
QFrame#railLine,QFrame#rule,QFrame#lessonRule { background:#343434; max-height:1px; border:none; }
QFrame#card,QFrame#equationBox { background:#080808; border:1px solid #333; border-radius:8px; }
QWidget#parameterArea { background:#080808; }
QDoubleSpinBox,QComboBox,QListWidget,QPlainTextEdit,QLineEdit {
    background:#101010; border:1px solid #444; border-radius:4px;
    selection-background-color:#4a4a4a; selection-color:#fff; padding:4px 7px;
}
QDoubleSpinBox { font-family:'Segoe UI','Noto Sans SC','Microsoft YaHei UI'; font-size:14px; font-weight:500; }
QDoubleSpinBox:hover,QComboBox:hover { border-color:#888; }
QComboBox { min-height:22px; }
QComboBox QAbstractItemView, QMenu { background:#101010; border:1px solid #555; selection-background-color:#444; selection-color:#fff; outline:0; }
QListWidget::item { padding:7px; }
QListWidget::item:selected,QMenu::item:selected { background:#414141; color:#fff; }
QSlider::groove:horizontal { height:3px; background:#373737; border-radius:1px; }
QSlider::sub-page:horizontal { background:#999; border-radius:1px; }
QSlider::handle:horizontal { background:#fff; border:1px solid #fff; width:11px; height:11px; margin:-5px 0; border-radius:6px; }
QPushButton { color:#fff; background:#28183c; border:1px solid #53366b; border-radius:5px; padding:5px 11px; font-size:13px; }
QPushButton:hover { background:#39234e; border-color:#79578e; }
QPushButton:pressed, QPushButton:checked { background:#4a2a66; border-color:#9b77af; }
QPushButton:disabled { color:#fff; background:#201b24; border-color:#37313c; }
QPushButton#nav { text-align:left; padding-left:12px; font-size:14px; }
QPushButton#tab,QPushButton#viewTab { padding:5px 10px; }
QPushButton#primary { font-size:14px; font-weight:600; background:#42235e; border:1px solid #81559c; padding:8px 12px; }
QPushButton#primary:hover { background:#512c6e; }
QPushButton#more { text-align:left; }
QPushButton:focus,QPushButton#primary:focus,QComboBox:focus,QDoubleSpinBox:focus,QPlainTextEdit:focus,QListWidget:focus { border:1px solid #fff; }
QScrollArea { border:0; background:transparent; }
QScrollBar:vertical, QScrollBar:horizontal { border:0; background:#080808; margin:0; }
QScrollBar:vertical { width:8px; } QScrollBar:horizontal { height:8px; }
QScrollBar::handle { background:#505050; border-radius:3px; min-width:24px; min-height:24px; }
QScrollBar::handle:hover { background:#707070; }
QScrollBar::add-line,QScrollBar::sub-line { height:0; width:0; }
QScrollBar::add-page,QScrollBar::sub-page { background:transparent; }
QToolTip { background:#161616; color:#fff; border:1px solid #707070; padding:6px; }
"""
