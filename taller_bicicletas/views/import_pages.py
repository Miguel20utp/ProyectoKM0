"""Pantalla guiada para importar catálogos desde archivos Excel."""

import logging
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from taller_bicicletas.imports.excel_import_service import ExcelImportError, ExcelImportService, TEMPLATES

logger = logging.getLogger(__name__)


class ImportPage(QDialog):
    def __init__(self, session_factory, parent=None):
        super().__init__(parent)
        self.session_factory = session_factory
        self.setWindowTitle("Importar desde Excel")
        screen = QApplication.primaryScreen()
        available = screen.availableGeometry() if screen else None
        self.resize(min(1060, available.width()) if available else 1060,
                    min(760, available.height()) if available else 760)
        self.path = None
        self.analysis = None
        self.setObjectName("content")
        root = QVBoxLayout(self)
        root.setContentsMargins(34, 26, 34, 26)
        root.setSpacing(12)
        title = QLabel("Importar desde Excel")
        title.setObjectName("title")
        subtitle = QLabel("Agrega registros nuevos sin cambiar la información que ya está guardada.")
        subtitle.setObjectName("subtitle")
        root.addWidget(title)
        root.addWidget(subtitle)

        controls = QHBoxLayout()
        self.module = QComboBox()
        for key, (name, _headers) in TEMPLATES.items():
            self.module.addItem(name, key)
        self.template_button = QPushButton("Descargar plantilla")
        self.template_button.setObjectName("secondary")
        self.file_button = QPushButton("Seleccionar archivo Excel")
        self.file_button.setObjectName("primary")
        self.sheet = QComboBox()
        self.sheet.setMinimumWidth(180)
        self.sheet.setEnabled(False)
        self.validate_button = QPushButton("Validar registros")
        self.validate_button.setObjectName("secondary")
        for widget in (self.module, self.template_button, self.file_button, self.sheet, self.validate_button):
            controls.addWidget(widget)
        root.addLayout(controls)

        self.file_label = QLabel("Primero selecciona el tipo de información y un archivo .xlsx.")
        self.file_label.setObjectName("subtitle")
        root.addWidget(self.file_label)
        root.addWidget(QLabel("Vista previa (primeras 20 filas)"))
        self.preview = QTableWidget(0, 0)
        self.preview.setAlternatingRowColors(True)
        self.preview.setEditTriggers(QTableWidget.NoEditTriggers)
        self.preview.horizontalHeader().setStretchLastSection(True)
        root.addWidget(self.preview, 1)
        self.summary = QLabel("Aún no se han validado registros.")
        self.summary.setWordWrap(True)
        self.summary.setStyleSheet("font-size: 15px; font-weight: 650; padding: 6px;")
        root.addWidget(self.summary)
        root.addWidget(QLabel("Filas que se omitirán o requieren corrección"))
        self.issues = QTableWidget(0, 3)
        self.issues.setHorizontalHeaderLabels(("Fila", "Resultado", "Motivo"))
        self.issues.setAlternatingRowColors(True)
        self.issues.setEditTriggers(QTableWidget.NoEditTriggers)
        self.issues.horizontalHeader().setStretchLastSection(True)
        self.issues.setMaximumHeight(170)
        root.addWidget(self.issues)
        self.import_button = QPushButton("Confirmar e importar registros válidos")
        self.import_button.setObjectName("primary")
        self.import_button.setEnabled(False)
        root.addWidget(self.import_button)

        self.module.currentIndexChanged.connect(self.reset_file)
        self.template_button.clicked.connect(self.download_template)
        self.file_button.clicked.connect(self.select_file)
        self.sheet.currentIndexChanged.connect(self.clear_analysis)
        self.validate_button.clicked.connect(self.validate_file)
        self.import_button.clicked.connect(self.confirm_import)

    def reset_file(self):
        self.path = None
        self.analysis = None
        self.sheet.clear()
        self.sheet.setEnabled(False)
        self.file_label.setText("Primero selecciona el tipo de información y un archivo .xlsx.")
        self.preview.clear(); self.preview.setRowCount(0); self.preview.setColumnCount(0)
        self.issues.setRowCount(0)
        self.summary.setText("Aún no se han validado registros.")
        self.import_button.setEnabled(False)

    def clear_analysis(self):
        self.analysis = None
        self.preview.clear()
        self.preview.setRowCount(0)
        self.preview.setColumnCount(0)
        self.issues.setRowCount(0)
        self.summary.setText("Selecciona Validar registros para revisar esta hoja.")
        self.import_button.setEnabled(False)

    def download_template(self):
        module = self.module.currentData()
        default = f"Plantilla_{TEMPLATES[module][0].replace(' ', '_')}.xlsx"
        filename, _ = QFileDialog.getSaveFileName(self, "Guardar plantilla", str(Path.home() / default), "Libro de Excel (*.xlsx)")
        if not filename:
            return
        if not filename.lower().endswith(".xlsx"):
            filename += ".xlsx"
        try:
            ExcelImportService.create_template(module, filename)
            QMessageBox.information(self, "Plantilla lista", "La plantilla se guardó correctamente.")
        except (OSError, ExcelImportError):
            logger.exception("No se pudo escribir la plantilla Excel en %s", filename)
            QMessageBox.warning(self, "No se pudo guardar", "No fue posible guardar la plantilla en esa ubicación.")

    def select_file(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Seleccionar archivo Excel", "", "Archivos Excel (*.xlsx)")
        if not filename:
            return
        self.path = None
        self.analysis = None
        self.preview.clear(); self.preview.setRowCount(0); self.preview.setColumnCount(0)
        self.issues.setRowCount(0)
        self.summary.setText("Aún no se han validado registros.")
        self.import_button.setEnabled(False)
        try:
            with self.session_factory() as session:
                sheets = ExcelImportService.list_sheets(filename)
            self.path = filename
            self.sheet.clear()
            self.sheet.addItems(sheets)
            self.sheet.setEnabled(bool(sheets))
            self.file_label.setText(f"Archivo: {Path(filename).name}")
            self.clear_analysis()
            if sheets:
                self.validate_file()
        except ExcelImportError as exc:
            logger.warning("No se pudo abrir el archivo Excel %s", filename, exc_info=True)
            self.analysis = None
            self.import_button.setEnabled(False)
            QMessageBox.warning(self, "No se pudo abrir el archivo", str(exc))

    def validate_file(self):
        if not self.path or not self.sheet.currentText():
            QMessageBox.information(self, "Falta seleccionar", "Selecciona un archivo y una hoja de Excel.")
            return
        try:
            with self.session_factory() as session:
                self.analysis = ExcelImportService(session).analyze(self.path, self.module.currentData(), self.sheet.currentText())
            self.show_analysis()
        except ExcelImportError as exc:
            logger.warning("No se pudo validar el archivo Excel %s", self.path, exc_info=True)
            self.analysis = None
            self.preview.clear()
            self.preview.setRowCount(0)
            self.preview.setColumnCount(0)
            self.issues.setRowCount(0)
            self.summary.setText("No se pudo validar esta hoja. Corrige el archivo y vuelve a validar.")
            self.import_button.setEnabled(False)
            QMessageBox.warning(self, "Revisa el archivo", str(exc))

    def show_analysis(self):
        result = self.analysis
        headers = TEMPLATES[result.module][1]
        self.preview.setColumnCount(len(headers))
        self.preview.setHorizontalHeaderLabels(headers)
        self.preview.setRowCount(len(result.preview))
        for row, values in enumerate(result.preview):
            for column, value in enumerate(values):
                self.preview.setItem(row, column, QTableWidgetItem("" if value is None else str(value)))
        issues = result.duplicates + result.invalid
        issues.sort(key=lambda item: item.row)
        self.issues.setRowCount(len(issues))
        for row, issue in enumerate(issues):
            kind = "Duplicado: se omitirá" if issue.kind == "duplicado" else "Inválido: corregir"
            for column, value in enumerate((issue.row, kind, issue.reason)):
                self.issues.setItem(row, column, QTableWidgetItem(str(value)))
        self.summary.setText(f"Nuevos válidos: {result.valid_count}   |   Duplicados que se omitirán: {len(result.duplicates)}   |   Inválidos: {len(result.invalid)}")
        self.import_button.setEnabled(result.valid_count > 0)

    def confirm_import(self):
        if not self.analysis or not self.analysis.valid_rows:
            return
        count = self.analysis.valid_count
        answer = QMessageBox.question(self, "Confirmar importación", f"Se agregarán {count} registros nuevos. Los duplicados se omitirán y los registros existentes no cambiarán. ¿Deseas continuar?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        try:
            with self.session_factory() as session:
                saved = ExcelImportService(session).save(self.analysis)
            QMessageBox.information(self, "Importación terminada", f"Se agregaron {saved} registros. Duplicados omitidos: {len(self.analysis.duplicates)}. Registros inválidos: {len(self.analysis.invalid)}.")
            self.import_button.setEnabled(False)
        except Exception:
            logger.exception("Falló la importación Excel")
            QMessageBox.critical(self, "No se importaron los datos", "Ocurrió un problema al guardar. No se aplicó ningún cambio; vuelve a validar el archivo.")
