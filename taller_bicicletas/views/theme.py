"""Estilos compartidos para una interfaz clara y legible."""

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
