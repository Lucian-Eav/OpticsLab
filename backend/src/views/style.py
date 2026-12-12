"""Shared visual tokens for the OpticsLab desktop instruments."""

from functools import lru_cache
from string import Template
from types import MappingProxyType

from PyQt5.QtGui import QColor, QFont, QFontDatabase, QPalette


TOKENS = MappingProxyType({
    'app_bg': '#0D0E14', 'surface_1': '#141620', 'surface_2': '#1C1F2D',
    'surface_elevated': '#242838', 'canvas_bg': '#10121A',
    'border_subtle': '#2A2E40', 'border_strong': '#3E445E',
    'text_primary': '#F2F4F8', 'text_secondary': '#A6AFC4', 'text_muted': '#727B91',
    'brand_primary': '#8154D9', 'brand_hover': '#946CE5', 'brand_active': '#6B3FC4',
    'brand_soft': '#241C3B', 'brand_border': '#5E3FA8',
    'status_success': '#34C789', 'status_warning': '#E6A23C',
    'status_error': '#E55353', 'status_info': '#4DA3FF',
})

_FONT_FAMILIES = ('Noto Sans SC', 'Microsoft YaHei UI', 'Segoe UI')
DISPLAY_SERIF = "'Noto Serif SC','Palatino Linotype','Cambria','Georgia',serif"
UI_SANS = "'Noto Sans SC','Microsoft YaHei UI','Segoe UI',sans-serif"
PRECISION_NUMERIC = "'Bahnschrift','Segoe UI','Consolas',sans-serif"


@lru_cache(maxsize=1)
def _family():
    installed = set(QFontDatabase().families())
    return next((name for name in _FONT_FAMILIES if name in installed), 'Sans Serif')


def ui_font(size, weight=QFont.Normal):
    font = QFont(_family())
    font.setPixelSize(size)
    font.setWeight(weight)
    font.setStyleStrategy(QFont.PreferAntialias)
    return font


def apply_palette(app):
    app.setFont(ui_font(14))
    palette = QPalette()
    roles = {
        'app_bg': (QPalette.Window, QPalette.Shadow),
        'surface_1': (QPalette.AlternateBase, QPalette.Dark),
        'surface_2': (QPalette.Base, QPalette.Button),
        'surface_elevated': (QPalette.ToolTipBase,),
        'border_subtle': (QPalette.Mid,), 'border_strong': (QPalette.Light, QPalette.Midlight),
        'text_primary': (QPalette.Text, QPalette.WindowText, QPalette.ButtonText, QPalette.ToolTipText,
                         QPalette.BrightText, QPalette.HighlightedText),
        'brand_primary': (QPalette.Highlight,), 'brand_hover': (QPalette.Link, QPalette.LinkVisited),
        'text_muted': (QPalette.PlaceholderText,),
    }
    for token, group in roles.items():
        for role in group:
            palette.setColor(QPalette.All, role, QColor(TOKENS[token]))
    app.setPalette(palette)


STYLE = Template("""
QWidget { color:$text_primary; font-family:$sans; font-size:14px; }
QToolTip { font-family:$sans; }
QLabel#domainTitle,QPushButton#domainNavCard,QPushButton#experimentTitle,QLabel#section,QLabel#lessonTitle,QLabel#lessonHeading { font-family:$serif; }
QLabel#domainTitle { font-size:16px; font-weight:600; }
QPushButton#experimentTitle { font-size:19px; font-weight:600; background:transparent; border:none; text-align:left; padding:2px 20px 2px 2px; }
QLabel#metricValue,QAbstractSpinBox { font-family:$numeric; }
QMainWindow,QWidget#desk,QDialog,QMessageBox,QWidget#homePage,QScrollArea#lessonScroll,QWidget#lessonBodyArea { background:$app_bg; }
QWidget#appMast { background:$surface_1; border-bottom:1px solid $border_subtle; }
QWidget#rail { background:$surface_1; border-right:1px solid $border_subtle; }
QLabel { border:0; background:transparent; }
QLabel#brand { font:600 24px 'Segoe UI'; }
QLabel#metricLabel,QLabel#scale,QLabel#status,QLabel#formulaCaption,QLabel#lessonReadings { font-size:12px; color:$text_secondary; }
QLabel#muted,QLabel#homeSubject { color:$text_secondary; }
QLabel#section,QLabel#lessonHeading { font-size:17px; font-weight:600; }
QLabel#param,QLabel#lessonBody { font-size:13px; }
QLabel#metricValue { font-size:22px; font-weight:600; }
QLabel#lessonTitle { font-size:25px; font-weight:600; }
QLabel#homeBrand { font-family:'Palatino Linotype','Cambria','Georgia','Times New Roman',serif; font-size:42px; letter-spacing:2px; padding:4px 0 12px 2px; }
QFrame#railLine,QFrame#rule,QFrame#lessonRule { background:$border_subtle; max-height:1px; border:none; }
QFrame#card,QFrame#equationBox,QFrame#hubBar,QFrame#hubNotice { background:$surface_1; border:1px solid $border_subtle; border-radius:8px; }
QFrame#hubNotice { border-left:3px solid $brand_primary; }
QFrame#classicCanvas { background:$canvas_bg; border:0; }
QFrame#classicInspector,QWidget#parameterArea { background:$surface_2; border:0; }
QFrame#workbenchNavigator { background:$surface_1; border-right:1px solid $border_subtle; }
QLabel#navigatorDomain { color:$text_secondary; font-size:12px; font-weight:600; }
QPushButton#navigatorMode { padding:5px 4px; }
QPushButton#navigatorMode:checked { background:$brand_primary; border-color:$brand_primary; color:$text_primary; }
QLabel#guidedHeading { color:$brand_hover; font-size:12px; font-weight:600; padding-top:7px; }
QLabel#guidedText { color:$text_secondary; font-size:12px; }
QLabel#inspectorGroup { color:$brand_hover; font-size:11px; font-weight:600; padding-top:4px; }
QFrame#acquisitionCard { background:$surface_1; border:1px solid $border_subtle; border-left:3px solid $brand_primary; border-radius:6px; }
QLabel#acquisitionTitle { color:$text_primary; font-size:12px; font-weight:600; }
QLabel#acquisitionDetail { color:$text_secondary; font-size:11px; }
QPushButton#guidedOpenLesson { background:$brand_soft; border-color:$brand_border; }
QLabel#domainBadge { color:$brand_hover; background:$brand_soft; border:1px solid $brand_border; border-radius:5px; padding:3px 8px; font-size:11px; }
QAbstractSpinBox,QComboBox,QListWidget,QPlainTextEdit,QLineEdit { background:$surface_2; border:1px solid $border_subtle; border-radius:6px; padding:4px 7px; selection-background-color:$brand_primary; }
QComboBox { min-height:22px; }
QComboBox QAbstractItemView,QMenu,QToolTip { background:$surface_elevated; border:1px solid $border_strong; selection-background-color:$brand_soft; }
QToolTip { background:$surface_elevated; color:$text_primary; border:1px solid $brand_border; border-radius:5px; padding:7px 10px; }
QLabel#paramLabel:hover { color:$brand_hover; }
QPushButton#domainNavCard,QPushButton#domainBack,QPushButton#mastNav { background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 $surface_elevated,stop:1 $surface_1); border-top:1px solid $border_strong; border-bottom:2px solid $canvas_bg; border-radius:7px; }
QPushButton#domainNavCard { text-align:left; padding-left:20px; font-size:17px; letter-spacing:1.2px; font-weight:500; }
QPushButton#domainNavCard:hover,QPushButton#domainBack:hover,QPushButton#mastNav:hover { border-color:$brand_border; color:$text_primary; }
QPushButton#domainNavCard:pressed,QPushButton#domainBack:pressed,QPushButton#mastNav:checked { background:$brand_soft; border-top-color:$canvas_bg; border-bottom-color:$brand_primary; }
QListWidget::item { padding:7px; } QListWidget#experimentResults::item { padding:10px 12px; }
QListWidget::item:hover { background:$surface_elevated; } QListWidget::item:selected,QMenu::item:selected { background:$brand_soft; }
QSlider::groove:horizontal { height:4px; background:$border_subtle; border-radius:2px; }
QSlider::sub-page:horizontal { background:$brand_primary; }
QSlider::handle:horizontal { background:$brand_hover; width:12px; margin:-4px 0; border-radius:6px; }
QPushButton { background:$surface_2; border:1px solid $border_subtle; border-radius:6px; padding:5px 11px; font-size:13px; }
QPushButton:hover { background:$surface_elevated; border-color:$brand_border; }
QPushButton:checked,QPushButton:pressed { background:$brand_soft; border-color:$brand_primary; }
QPushButton:disabled { color:$text_muted; background:$surface_1; }
QPushButton#primary { background:$brand_primary; font-weight:600; padding:8px 12px; }
QPushButton#primary:hover { background:$brand_hover; } QPushButton#primary:pressed { background:$brand_active; }
QPushButton#nav { text-align:left; } QPushButton#discipline { font-weight:600; }
QPushButton#assistantEntry { background:$surface_2; color:$brand_hover; }
QFrame#hubBar QPushButton { background:transparent; border:0; border-bottom:2px solid transparent; }
QFrame#hubBar QPushButton:hover { background:$surface_elevated; }
QFrame#hubBar QPushButton:checked { color:$brand_primary; background:$brand_soft; border-bottom-color:$brand_primary; }
QPushButton#domainCard { text-align:left; padding:8px 12px; background:$surface_1; border-radius:8px; }
QPushButton#domainCard:hover { background:$surface_elevated; border-color:$brand_border; }
QPushButton#domainCard:checked { background:$brand_soft; border-color:$brand_primary; }
QPushButton:focus,QAbstractSpinBox:focus,QComboBox:focus,QListWidget:focus,QPlainTextEdit:focus,QLineEdit:focus { border-color:$brand_hover; }
QLineEdit#phenomenonSearch:focus { border-color:$brand_primary; }
QScrollArea { border:0; background:transparent; }
QScrollBar:vertical,QScrollBar:horizontal { background:$surface_1; border:0; margin:0; }
QScrollBar:vertical { width:8px; } QScrollBar:horizontal { height:8px; }
QScrollBar::handle { background:$border_strong; border-radius:4px; min-width:24px; min-height:24px; }
QScrollBar::handle:hover { background:$text_muted; }
QScrollBar::add-line,QScrollBar::sub-line { height:0; width:0; }
QScrollBar::add-page,QScrollBar::sub-page { background:transparent; }
""").substitute(TOKENS, serif=DISPLAY_SERIF, sans=UI_SANS, numeric=PRECISION_NUMERIC)
