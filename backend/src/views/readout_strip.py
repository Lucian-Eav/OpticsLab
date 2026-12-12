"""One fixed-height instrument strip, with the full live measurement sheet on demand."""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
                             QSizePolicy, QVBoxLayout, QWidget)
from .style import TOKENS


class ReadoutStrip(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('readoutStrip')
        self.setStyleSheet(f'''QWidget#readoutStrip {{background:{TOKENS['surface_1']}; border-top:1px solid {TOKENS['border_subtle']};}}
            QLabel#readingName {{font-size:10px;color:{TOKENS['text_secondary']};}}
            QLabel#readingValue {{font-family:'Bahnschrift','Segoe UI',sans-serif;font-size:16px;font-weight:600;letter-spacing:0.4px;color:{TOKENS['text_primary']};}}
            QPushButton#readoutMore {{background:transparent;color:{TOKENS['brand_hover']};font-size:11px;padding:2px 5px;}}''')
        row=QHBoxLayout(self); row.setContentsMargins(10,3,7,4);row.setSpacing(10)
        self.cells=[]
        for _ in range(3):
            cell=QWidget(); column=QVBoxLayout(cell);column.setContentsMargins(0,0,0,0);column.setSpacing(0)
            name,value=QLabel(),QLabel();name.setObjectName('readingName');value.setObjectName('readingValue')
            for label in (name,value):
                label.setTextFormat(Qt.PlainText);label.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
                column.addWidget(label)
            row.addWidget(cell,1);self.cells.append((cell,name,value))
        self.more=QPushButton('全部读数');self.more.setObjectName('readoutMore');row.addWidget(self.more)
        self.more.setCursor(Qt.PointingHandCursor);self.more.clicked.connect(self.open_sheet)
        self.sheet=QDialog(self);self.sheet.setWindowTitle('全部读数');self.sheet.resize(440,330)
        body=QVBoxLayout(self.sheet);self.details=QPlainTextEdit();self.details.setReadOnly(True);body.addWidget(self.details)
        self.sheet_text=''; self.rows=()

    def open_sheet(self):
        self.details.setPlainText(self.sheet_text);self.sheet.show();self.sheet.raise_();self.sheet.activateWindow()

    def hideEvent(self, event):
        self.sheet.hide()
        super().hideEvent(event)

    def set_readings(self, rows, hint):
        self.rows=tuple(rows)
        for i,(cell,name,value) in enumerate(self.cells):
            cell.setVisible(i<len(self.rows))
            if i<len(self.rows):
                k,v=self.rows[i];name.setText(k);value.setText(v);cell.setToolTip(k+'：'+v)
        text='\n'.join(f'{k}　{v}' for k,v in self.rows)
        if hint: text+='\n\n'+hint
        if text!=self.sheet_text:
            self.sheet_text=text
            if self.sheet.isVisible():
                bar=self.details.verticalScrollBar();old=bar.value();self.details.setPlainText(text);bar.setValue(old)
