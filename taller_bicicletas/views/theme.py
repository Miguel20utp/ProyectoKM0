"""Paleta clara y estilos compartidos, sin depender del tema de Windows."""

import sys
from pathlib import Path

import PySide6
from PySide6.QtCore import QTranslator, Qt
from PySide6.QtGui import QColor, QPalette


def configure_application(app):
    """Configura estilo y traducciones antes de crear ventanas o mensajes."""
    app.setStyle("Fusion")
    translations = Path(getattr(sys, "_MEIPASS", Path(PySide6.__file__).resolve().parent)) / "translations"
    translator = QTranslator(app)
    if translator.load(str(translations / "qtbase_es.qm")):
        app.installTranslator(translator)
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor("#F1F2F4"))
    palette.setColor(QPalette.WindowText, QColor("#25272B"))
    palette.setColor(QPalette.Base, QColor("#FFFFFF"))
    palette.setColor(QPalette.AlternateBase, QColor("#F7F8F9"))
    palette.setColor(QPalette.ToolTipBase, QColor("#FFFFFF"))
    palette.setColor(QPalette.ToolTipText, QColor("#25272B"))
    palette.setColor(QPalette.Text, QColor("#25272B"))
    palette.setColor(QPalette.Button, QColor("#FFFFFF"))
    palette.setColor(QPalette.ButtonText, QColor("#303238"))
    palette.setColor(QPalette.BrightText, QColor("#FFFFFF"))
    palette.setColor(QPalette.Highlight, QColor("#DDE3EA"))
    palette.setColor(QPalette.HighlightedText, QColor("#202124"))
    palette.setColor(QPalette.PlaceholderText, QColor("#737780"))
    palette.setColor(QPalette.Disabled, QPalette.Text, QColor("#85888E"))
    palette.setColor(QPalette.Disabled, QPalette.ButtonText, QColor("#85888E"))
    app.setPalette(palette)
    resource_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    checked_icon = (resource_root / "taller_bicicletas" / "views" / "checkbox_checked.svg").as_posix()
    app.setStyleSheet(APP_STYLESHEET.replace("__CHECKBOX_CHECKED_ICON__", checked_icon))

APP_STYLESHEET = """
QMainWindow, QWidget#content { background: #F1F2F4; color: #25272B; }
QWidget#sidebar { background: #202124; }
QLabel#brand { color: #FFFFFF; font-size: 22px; font-weight: 700; padding: 17px 12px; }
QLabel#nav_caption { color: #AEB1B7; font-size: 11px; font-weight: 700; padding: 12px 12px 4px; }
QPushButton#nav { color: #E5E6E8; background: transparent; border: 0; text-align: left;
    padding: 12px 14px; border-radius: 7px; font-size: 15px; min-height: 25px; }
QPushButton#nav:hover { background: #34363A; }
QPushButton#nav[active="true"] { background: #FFFFFF; color: #202124; font-weight: 700; }
QPushButton#nav:disabled { color: #85888E; }
QLabel#title { color: #303238; font-size: 27px; font-weight: 700; }
QLabel#subtitle { color: #737780; font-size: 15px; }
QFrame#card, QFrame#panel { background: #FFFFFF; border: 1px solid #D9DCE1; border-radius: 9px; }
QPushButton#primary, QPushButton#shortcut { background: #303238; color: #FFFFFF; border: 0;
    border-radius: 7px; padding: 12px 18px; font-size: 15px; font-weight: 650; min-height: 26px; }
QPushButton#primary:hover, QPushButton#shortcut:hover { background: #45474D; }
QPushButton#secondary { background: #FFFFFF; color: #303238; border: 1px solid #BFC3CA;
    border-radius: 7px; padding: 10px 16px; font-size: 14px; min-height: 24px; }
QPushButton#secondary:hover { background: #F1F2F4; }
QPushButton#danger { background: #FFFFFF; color: #B42318; border: 1px solid #E5B8B4;
    border-radius: 7px; padding: 10px 16px; font-size: 14px; min-height: 24px; }
QPushButton#danger:hover { background: #FFF2F0; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox { background: #FFFFFF; color: #25272B;
    border: 1px solid #BFC3CA; border-radius: 6px; padding: 9px 10px; min-height: 24px; font-size: 14px; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus { border: 2px solid #60646D; }
QDateEdit { background: #FFFFFF; color: #25272B; border: 1px solid #BFC3CA; border-radius: 6px;
    padding: 7px 8px; min-height: 24px; font-size: 14px; }
QDateEdit:focus { border: 2px solid #60646D; }
QDateEdit::drop-down, QComboBox::drop-down { background: #F7F8F9; border: 0; border-left: 1px solid #D9DCE1; width: 24px; }
QDateEdit::down-arrow, QComboBox::down-arrow { width: 9px; height: 9px; }
QCalendarWidget { background: #FFFFFF; color: #25272B; }
QCalendarWidget QWidget { alternate-background-color: #F7F8F9; }
QCalendarWidget QToolButton { background: #FFFFFF; color: #25272B; border: 0; padding: 5px; }
QCalendarWidget QMenu { background: #FFFFFF; color: #25272B; }
QCalendarWidget QAbstractItemView { background: #FFFFFF; color: #25272B; selection-background-color: #303238; selection-color: #FFFFFF; }
QCheckBox { color: #25272B; spacing: 8px; }
QCheckBox::indicator { width: 17px; height: 17px; background: #FFFFFF; border: 1px solid #85888E; border-radius: 3px; }
QCheckBox::indicator:hover { border-color: #303238; }
QCheckBox::indicator:checked { background: #303238; border-color: #303238; image: url("__CHECKBOX_CHECKED_ICON__"); }
QComboBox QAbstractItemView { background: #FFFFFF; color: #25272B; selection-background-color: #E4E6E9; selection-color: #25272B; border: 1px solid #BFC3CA; }
QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button { background: #F7F8F9; border: 0; width: 18px; }
QScrollArea { background: transparent; border: 0; }
QScrollBar:vertical { background: #E9EAED; width: 12px; margin: 0; }
QScrollBar::handle:vertical { background: #BFC3CA; border-radius: 5px; min-height: 28px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: #E9EAED; height: 12px; margin: 0; }
QScrollBar::handle:horizontal { background: #BFC3CA; border-radius: 5px; min-width: 28px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QMenu { background: #FFFFFF; color: #25272B; border: 1px solid #D9DCE1; }
QMenu::item:selected { background: #E4E6E9; color: #25272B; }
QToolTip { background: #FFFFFF; color: #25272B; border: 1px solid #BFC3CA; padding: 4px; }
QMessageBox { background: #F1F2F4; color: #25272B; }
QProgressBar { background: #FFFFFF; color: #25272B; border: 1px solid #BFC3CA; border-radius: 5px; text-align: center; }
QProgressBar::chunk { background: #303238; border-radius: 4px; }
QTableWidget { background: #FFFFFF; alternate-background-color: #F7F8F9; gridline-color: #E5E7EA;
    border: 1px solid #D9DCE1; border-radius: 7px; font-size: 14px; selection-background-color: #E4E6E9;
    selection-color: #25272B; }
QHeaderView::section { background: #E9EAED; color: #303238; border: 0; border-bottom: 1px solid #D9DCE1;
    padding: 11px 9px; font-size: 13px; font-weight: 700; }
QTableWidget::item { padding: 7px; }
QDialog { background: #F1F2F4; }
QLabel#form_hint { color: #737780; }
QLabel#form_label { color: #25272B; padding: 0; }
"""
