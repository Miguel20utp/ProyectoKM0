from PySide6.QtWidgets import QApplication

from taller_bicicletas.controllers.navigation import SECTIONS
from taller_bicicletas.views.main_window import MainWindow


def test_navigation_covers_all_sections_and_switches_page():
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    assert window.stack.count() == len(SECTIONS)
    window.navigate(3)
    assert window.stack.currentIndex() == 3
    assert window.windowTitle() == "Taller Bicicletas | Gestión"
    window.close()
    app.processEvents()
