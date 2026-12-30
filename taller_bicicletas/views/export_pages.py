"""Pantalla sencilla para exportar información real a Excel."""

import logging
from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QComboBox, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget

from taller_bicicletas.exports.excel_export_service import ExcelExportError, ExcelExportService

logger = logging.getLogger(__name__)


class ExportPage(QWidget):
    def __init__(self, session_factory, parent=None):
        super().__init__(parent)
        self.session_factory = session_factory
        self.setObjectName("content")
        root = QVBoxLayout(self)
        root.setContentsMargins(38, 32, 38, 30)
        root.setSpacing(16)
        title = QLabel("Exportar a Excel")
        title.setObjectName("title")
        subtitle = QLabel("Guarda una copia de la información actual del taller en un archivo .xlsx.")
        subtitle.setObjectName("subtitle")
        subtitle.setWordWrap(True)
        root.addWidget(title)
        root.addWidget(subtitle)
        self.module = QComboBox()
        self.module.addItem("Toda la información (8 hojas)", None)
        for key, name in ExcelExportService.MODULES.items():
            self.module.addItem(name, key)
        root.addWidget(QLabel("Información que deseas exportar"))
        root.addWidget(self.module)
        self.export_button = QPushButton("Elegir carpeta y exportar")
        self.export_button.setObjectName("primary")
        self.export_button.setMinimumHeight(58)
        self.export_button.clicked.connect(self.export_file)
        root.addWidget(self.export_button)
        root.addStretch(1)

    def export_file(self):
        module = self.module.currentData()
        label = "Toda_la_informacion" if module is None else ExcelExportService.MODULES[module].replace(" ", "_")
        default = str(Path.home() / f"KM0_{label}.xlsx")
        filename, _ = QFileDialog.getSaveFileName(self, "Guardar exportación", default, "Libro de Excel (*.xlsx)")
        if not filename:
            return
        path = Path(filename)
        if path.suffix.lower() != ".xlsx":
            path = path.with_suffix(".xlsx")
        overwrite = False
        if path.exists():
            answer = QMessageBox.question(self, "El archivo ya existe", "¿Deseas reemplazar el archivo existente?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                return
            overwrite = True
        try:
            with self.session_factory() as session:
                saved = ExcelExportService.export(session, path, module, overwrite=overwrite)
            QMessageBox.information(self, "Exportación terminada", f"Se guardó el archivo:\n{saved}")
        except ExcelExportError as exc:
            logger.warning("No se pudo escribir la exportación Excel en %s", path, exc_info=True)
            QMessageBox.warning(self, "No se pudo exportar", str(exc))
        except Exception:
            logger.exception("Falló la exportación Excel")
            QMessageBox.critical(self, "No se pudo exportar", "Ocurrió un problema al consultar los datos. Intenta de nuevo.")
