from PySide6.QtWidgets import QApplication, QPushButton

from taller_bicicletas.controllers.navigation import SECTIONS
from taller_bicicletas.views.main_window import MainWindow
from taller_bicicletas.views.admin_pages import AdminPage
from taller_bicicletas.views.maintenance_pages import MaintenancePage
from taller_bicicletas.views.export_pages import ExportPage
from taller_bicicletas.views.report_pages import ReportPage
from taller_bicicletas.services.database_service import initialize_storage
from taller_bicicletas.database.session import make_session_factory


def test_navigation_covers_all_sections_and_switches_page():
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    assert window.stack.count() == len(SECTIONS)
    window.navigate(3)
    assert window.stack.currentIndex() == 3
    assert window.windowTitle() == "Taller Bicicletas | Gestión"
    window.close()
    app.processEvents()


def test_navigation_integrates_all_six_administrative_pages(tmp_path):
    app = QApplication.instance() or QApplication([])
    engine = initialize_storage(tmp_path / "ui.sqlite3")
    window = MainWindow(make_session_factory(engine))
    pages = [window.stack.widget(i) for i in range(window.stack.count())]
    assert sum(isinstance(page, AdminPage) for page in pages) == 6
    assert isinstance(pages[7], MaintenancePage)
    assert isinstance(pages[8], ExportPage)
    assert window.buttons[7].isEnabled()
    assert window.buttons[8].isEnabled()
    assert window.buttons[9].isEnabled()
    assert not window.buttons[10].isEnabled()
    assert isinstance(pages[9], ReportPage)
    window.navigate(9)
    assert isinstance(window.stack.currentWidget(), ReportPage)
    window.navigate(7)
    assert isinstance(window.stack.currentWidget(), MaintenancePage)
    assert {page.module for page in pages if isinstance(page, AdminPage)} == {"clientes", "tecnicos", "marcas", "tipos", "repuestos", "bicicletas"}
    window.close(); engine.dispose(); app.processEvents()


def test_dashboard_has_six_shortcuts_and_future_sections_are_disabled():
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    dashboard = window.stack.widget(0)
    shortcuts = dashboard.findChildren(QPushButton)
    assert len(shortcuts) == 6
    assert {button.text() for button in shortcuts} == {
        "Registrar cliente", "Registrar bicicleta", "Registrar repuesto",
        "Consultar clientes", "Consultar bicicletas", "Consultar inventario",
    }
    assert window.buttons[7].isEnabled()
    assert window.buttons[8].isEnabled()
    assert window.buttons[9].isEnabled()
    window.close(); app.processEvents()
