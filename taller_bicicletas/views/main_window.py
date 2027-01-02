"""Ventana principal, navegación y accesos directos del taller."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QMainWindow, QPushButton,
    QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from taller_bicicletas.controllers.navigation import SECTIONS
from taller_bicicletas.views.admin_pages import AdminPage
from taller_bicicletas.views.maintenance_pages import MaintenancePage
from taller_bicicletas.views.import_pages import ImportPage
from taller_bicicletas.views.export_pages import ExportPage
from taller_bicicletas.views.report_pages import ReportPage
from taller_bicicletas.views.backup_pages import BackupPage
from taller_bicicletas import __version__

ICON_PATH = Path(__file__).resolve().parents[1] / "resources" / "km0.ico"

MODULES = {
    "Clientes": "clientes", "Técnicos": "tecnicos", "Bicicletas": "bicicletas",
    "Repuestos": "repuestos", "Marcas": "marcas", "Tipos de bicicleta": "tipos",
}
DESCRIPTIONS = {
    "Inicio": "Accede rápidamente a las tareas más frecuentes del taller.",
    "Mantenimientos": "Registra y consulta las órdenes de servicio del taller.",
    "Reportes": "Consulta clientes, bicicletas, órdenes, actividad técnica, repuestos y valores registrados.",
    "Respaldos": "Crea copias de seguridad y restaura la información del taller.",
}


class MainWindow(QMainWindow):
    def __init__(self, session_factory=None, engine=None, backup_dir=None):
        super().__init__()
        self.session_factory = session_factory
        if engine is None and session_factory is not None:
            engine = session_factory.kw.get("bind")
        self.setWindowTitle(f"Taller Bicicletas | KM0 {__version__}")
        self.setWindowIcon(QIcon(str(ICON_PATH)))
        self.setMinimumSize(860, 560)
        screen = QApplication.primaryScreen()
        available = screen.availableGeometry() if screen else None
        if available and available.width() >= 1000 and available.height() >= 600:
            self.resize(min(1366, available.width()), min(768, available.height()))
        else:
            self.resize(1366, 768)
        shell = QWidget()
        layout = QHBoxLayout(shell)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(238)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(12, 10, 12, 16)
        side_layout.setSpacing(3)
        brand = QLabel("KM0")
        brand.setObjectName("brand")
        side_layout.addWidget(brand)
        caption = QLabel("MENÚ PRINCIPAL")
        caption.setObjectName("nav_caption")
        side_layout.addWidget(caption)

        nav_scroll = QScrollArea()
        nav_scroll.setWidgetResizable(True)
        nav_scroll.setFrameShape(QFrame.NoFrame)
        nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        nav_scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: #202124; }")
        nav_content = QWidget()
        nav_content.setObjectName("sidebar")
        nav_layout = QVBoxLayout(nav_content)
        nav_layout.setContentsMargins(0, 2, 0, 2)
        nav_layout.setSpacing(4)
        self.stack = QStackedWidget()
        self.buttons = []
        self.admin_pages = {}
        for index, (name, _icon) in enumerate(SECTIONS):
            enabled = name != "Respaldos" or engine is not None
            button = QPushButton(name)
            button.setObjectName("nav")
            button.setProperty("active", index == 0)
            button.setEnabled(enabled)
            if not enabled:
                button.setToolTip("Próximamente")
            button.clicked.connect(lambda _checked=False, i=index: self.navigate(i))
            nav_layout.addWidget(button)
            self.buttons.append(button)

            module = MODULES.get(name)
            if index == 0:
                page = self.dashboard()
            elif name == "Mantenimientos" and session_factory is not None:
                page = MaintenancePage(session_factory)
            elif name == "Exportar a Excel" and session_factory is not None:
                page = ExportPage(session_factory)
            elif name == "Reportes" and session_factory is not None:
                page = ReportPage(session_factory)
            elif name == "Respaldos" and engine is not None:
                page = BackupPage(engine, backup_dir or Path(engine.url.database).parent / "Respaldos")
            elif module and session_factory is not None:
                page = AdminPage(module, session_factory)
                self.admin_pages[module] = page
            else:
                page = self.placeholder(name)
            self.stack.addWidget(page)
        nav_layout.addStretch(1)
        nav_scroll.setWidget(nav_content)
        side_layout.addWidget(nav_scroll, 1)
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
        layout.setContentsMargins(38, 32, 38, 32)
        title = QLabel(name)
        title.setObjectName("title")
        description = QLabel(DESCRIPTIONS.get(name, "Consulta la información de esta sección."))
        description.setObjectName("subtitle")
        description.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(description)
        layout.addStretch(1)
        return page

    def dashboard(self) -> QWidget:
        page = QWidget()
        page.setObjectName("content")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(38, 32, 38, 30)
        layout.setSpacing(18)
        title = QLabel("Bienvenido a KM0")
        title.setObjectName("title")
        subtitle = QLabel("Elige una tarea para comenzar.")
        subtitle.setObjectName("subtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        panel = QFrame()
        panel.setObjectName("panel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(22, 20, 22, 22)
        panel_layout.setSpacing(16)
        heading = QLabel("Tareas frecuentes")
        heading.setStyleSheet("font-size: 19px; font-weight: 700; color: #303238;")
        panel_layout.addWidget(heading)
        shortcuts = QGridLayout()
        shortcuts.setSpacing(12)
        actions = (
            ("Registrar cliente", "clientes", True),
            ("Registrar bicicleta", "bicicletas", True),
            ("Registrar repuesto", "repuestos", True),
            ("Consultar clientes", "clientes", False),
            ("Consultar bicicletas", "bicicletas", False),
            ("Consultar inventario", "repuestos", False),
        )
        for position, (label, module, create) in enumerate(actions):
            button = QPushButton(label)
            button.setObjectName("shortcut" if create else "secondary")
            button.setMinimumHeight(64)
            button.clicked.connect(lambda _checked=False, m=module, c=create: self._open_module(m, c))
            shortcuts.addWidget(button, position // 3, position % 3)
        panel_layout.addLayout(shortcuts)
        layout.addWidget(panel)

        if self.session_factory is not None:
            import_button = QPushButton("Importar datos desde Excel")
            import_button.setObjectName("secondary")
            import_button.setMinimumHeight(56)
            import_button.clicked.connect(self.open_import)
            layout.addWidget(import_button)
            export_button = QPushButton("Exportar datos a Excel")
            export_button.setObjectName("primary")
            export_button.setMinimumHeight(56)
            export_button.clicked.connect(self.open_export)
            layout.addWidget(export_button)

        note = QFrame()
        note.setObjectName("card")
        note_layout = QVBoxLayout(note)
        note_layout.setContentsMargins(20, 16, 20, 16)
        note_title = QLabel("¿Qué puedes hacer?")
        note_title.setStyleSheet("font-size: 16px; font-weight: 700;")
        note_text = QLabel("Usa el menú de la izquierda para consultar y administrar clientes, bicicletas, repuestos y catálogos del taller.")
        note_text.setObjectName("subtitle")
        note_text.setWordWrap(True)
        note_layout.addWidget(note_title)
        note_layout.addWidget(note_text)
        layout.addWidget(note)
        layout.addStretch(1)
        return page

    def _open_module(self, module: str, create: bool) -> None:
        page = self.admin_pages.get(module)
        if page is None:
            return
        for index in range(self.stack.count()):
            if self.stack.widget(index) is page:
                self.navigate(index)
                break
        if create:
            page.create_record()

    def open_import(self) -> None:
        if self.session_factory is not None:
            ImportPage(self.session_factory, self).exec()

    def open_export(self) -> None:
        if self.session_factory is not None:
            for index in range(self.stack.count()):
                if isinstance(self.stack.widget(index), ExportPage):
                    self.navigate(index)
                    return
