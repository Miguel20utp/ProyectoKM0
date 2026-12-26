"""Ventana principal, navegación y dashboard inicial."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from taller_bicicletas.controllers.navigation import SECTIONS
from taller_bicicletas.views.admin_pages import AdminPage


class MainWindow(QMainWindow):
    def __init__(self, session_factory=None):
        super().__init__()
        self.setWindowTitle("Taller Bicicletas | Gestión")
        self.resize(1200, 760)
        self.setMinimumSize(880, 580)
        self.setStyleSheet("""
            QMainWindow, QWidget#content { background: #f4f6f8; color: #18212b; }
            QWidget#sidebar { background: #142b3b; }
            QLabel#brand { color: white; font-size: 19px; font-weight: 700; padding: 18px 12px; }
            QPushButton#nav { color: #d9e5ec; background: transparent; border: 0; text-align: left;
                              padding: 12px 14px; border-radius: 7px; font-size: 14px; }
            QPushButton#nav:hover, QPushButton#nav[active="true"] { background: #25495d; color: white; }
            QPushButton#primary { background: #23836c; color: white; border: 0; border-radius: 7px; padding: 10px 14px; font-weight: 650; }
            QPushButton#primary:hover { background: #176b58; }
            QLabel#title { font-size: 26px; font-weight: 700; }
            QFrame#card { background: white; border: 1px solid #e1e7ec; border-radius: 10px; }
        """)
        shell = QWidget()
        layout = QHBoxLayout(shell)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(248)
        nav_layout = QVBoxLayout(sidebar)
        nav_layout.setContentsMargins(14, 12, 14, 18)
        nav_layout.setSpacing(4)
        brand = QLabel("🚲  TALLER KM0")
        brand.setObjectName("brand")
        nav_layout.addWidget(brand)
        self.stack = QStackedWidget()
        self.buttons = []
        for index, (name, icon) in enumerate(SECTIONS):
            button = QPushButton(f"{icon}   {name}")
            button.setObjectName("nav")
            button.setProperty("active", index == 0)
            button.clicked.connect(lambda _checked=False, i=index: self.navigate(i))
            nav_layout.addWidget(button)
            self.buttons.append(button)
            modules = {"Clientes": "clientes", "Bicicletas": "bicicletas", "Técnicos": "tecnicos",
                       "Repuestos": "repuestos", "Marcas": "marcas", "Tipos de bicicleta": "tipos"}
            if index == 0:
                page = self.dashboard()
            elif name in modules and session_factory is not None:
                page = AdminPage(modules[name], session_factory)
            else:
                page = self.placeholder(name)
            self.stack.addWidget(page)
        nav_layout.addStretch(1)
        layout.addWidget(sidebar)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(shell)

    def navigate(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for position, button in enumerate(self.buttons):
            button.setProperty("active", position == index)
            button.style().unpolish(button)
            button.style().polish(button)

    @staticmethod
    def placeholder(name: str) -> QWidget:
        page = QWidget()
        page.setObjectName("content")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(42, 36, 42, 36)
        title = QLabel(name)
        title.setObjectName("title")
        layout.addWidget(title)
        hint = QLabel("Módulo preparado para las siguientes fases de desarrollo.")
        hint.setStyleSheet("color: #647481; font-size: 15px; margin-top: 8px")
        layout.addWidget(hint)
        layout.addStretch(1)
        return page

    @staticmethod
    def dashboard() -> QWidget:
        page = QWidget()
        page.setObjectName("content")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(42, 36, 42, 36)
        layout.setSpacing(18)
        eyebrow = QLabel("PANEL DE CONTROL")
        eyebrow.setStyleSheet("color: #23836c; font-size: 11px; font-weight: 700; letter-spacing: 1px")
        title = QLabel("Resumen del taller")
        title.setObjectName("title")
        subtitle = QLabel("Bienvenido. Desde aquí podrás acceder a la operación diaria del taller.")
        subtitle.setStyleSheet("color: #647481; font-size: 14px")
        layout.addWidget(eyebrow)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        cards = QHBoxLayout()
        for heading, detail in (("Órdenes activas", "Seguimiento de servicios"),
                                ("Clientes", "Directorio del taller"),
                                ("Repuestos", "Inventario disponible")):
            card = QFrame()
            card.setObjectName("card")
            box = QVBoxLayout(card)
            box.setContentsMargins(20, 18, 20, 18)
            label = QLabel(heading)
            label.setStyleSheet("font-size: 16px; font-weight: 650")
            description = QLabel(detail)
            description.setStyleSheet("color: #71808c")
            value = QLabel("—")
            value.setStyleSheet("font-size: 28px; font-weight: 700; color: #23836c")
            box.addWidget(label)
            box.addWidget(value)
            box.addWidget(description)
            cards.addWidget(card)
        layout.addLayout(cards)
        summary = QFrame()
        summary.setObjectName("card")
        summary_layout = QVBoxLayout(summary)
        summary_layout.setContentsMargins(22, 20, 22, 20)
        section = QLabel("Actividad reciente")
        section.setStyleSheet("font-size: 17px; font-weight: 650")
        summary_layout.addWidget(section)
        empty = QLabel("Aquí aparecerán las órdenes y novedades recientes cuando se habiliten los módulos.")
        empty.setStyleSheet("color: #71808c; padding: 18px 0")
        summary_layout.addWidget(empty)
        layout.addWidget(summary)
        layout.addStretch(1)
        return page
