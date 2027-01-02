"""Pantalla de consultas y exportación de reportes."""

import logging
from pathlib import Path

from PySide6.QtCore import QDate, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QComboBox, QDateEdit, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QProgressBar, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget, QFileDialog,
)
from pathlib import Path

from taller_bicicletas.exports.excel_export_service import ExcelExportError, ExcelExportService
from taller_bicicletas.reports.report_service import ReportService, ReportValidationError
from taller_bicicletas.pdf.pdf_service import PDFExportError, PDFService

logger = logging.getLogger(__name__)

HEADERS = {
    "clientes": ("Cédula", "Nombre", "Celular", "Correo electrónico", "Bicicletas", "Órdenes"),
    "bicicletas": ("ID bicicleta", "Cliente", "Tipo", "Marca", "Color", "Mantenimientos"),
    "mantenimientos": ("N.º orden", "Cliente", "Bicicleta", "Técnico", "Tipo de mantenimiento", "Entrada", "Salida", "Estado", "Mano de obra", "Valor total"),
    "tecnicos": ("Técnico", "Consecutivo", "Órdenes asignadas", "Realizadas", "Pendientes", "Mano de obra registrada"),
    "repuestos": ("Repuesto", "Precio unitario actual", "Existencias actuales", "Cantidad en detalles históricos", "Valor en detalles históricos"),
    "financiero": ("Cantidad de órdenes", "Mano de obra registrada", "Valor registrado", "Promedio por orden", "Órdenes realizadas", "Órdenes pendientes"),
}


class ReportPage(QWidget):
    def __init__(self, session_factory, parent=None):
        super().__init__(parent)
        self.session_factory = session_factory
        self.current_rows = []
        self.current_filters = {}
        self.setObjectName("content")
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(12)
        title = QLabel("Reportes del taller"); title.setObjectName("title"); root.addWidget(title)
        subtitle = QLabel("Consulta información registrada. Elige un reporte y actualiza los resultados."); subtitle.setObjectName("subtitle"); root.addWidget(subtitle)

        controls = QFrame(); controls.setObjectName("panel"); grid = QGridLayout(controls); grid.setContentsMargins(16, 12, 16, 12); grid.setHorizontalSpacing(10); grid.setVerticalSpacing(8)
        self.report = QComboBox()
        for key, label in ReportService.REPORTS.items(): self.report.addItem(label, key)
        self.report.currentIndexChanged.connect(self._configure)
        self.search = QLineEdit(); self.search.setPlaceholderText("Nombre o cédula")
        self.client = QComboBox(); self.client.addItem("Todos los clientes", None)
        self.technician = QComboBox(); self.technician.addItem("Todos los técnicos", None)
        self.brand = QComboBox(); self.brand.addItem("Todas las marcas", None)
        self.kind = QComboBox(); self.kind.addItem("Todos los tipos", None)
        self.status = QComboBox(); self.status.addItem("Todos los estados", "todos"); self.status.addItem("Realizado", "realizado"); self.status.addItem("Pendiente", "pendiente")
        self.maintenance_type = QComboBox(); self.maintenance_type.addItem("Todos los tipos de mantenimiento", None)
        self.start = self._date_edit(); self.end = self._date_edit()
        self.widgets = {"search": self.search, "client": self.client, "technician": self.technician, "brand": self.brand, "kind": self.kind, "status": self.status, "maintenance_type": self.maintenance_type, "start": self.start, "end": self.end}
        fields = [("Reporte", self.report), ("Búsqueda", self.search), ("Cliente", self.client), ("Técnico", self.technician), ("Marca", self.brand), ("Tipo de bicicleta", self.kind), ("Estado", self.status), ("Tipo de mantenimiento", self.maintenance_type), ("Fecha inicial", self.start), ("Fecha final", self.end)]
        self.field_rows = {}
        for i, (label, widget) in enumerate(fields):
            cell = QWidget(); cell_layout = QVBoxLayout(cell); cell_layout.setContentsMargins(0, 0, 0, 0); cell_layout.setSpacing(3)
            caption = QLabel(label); cell_layout.addWidget(caption); cell_layout.addWidget(widget)
            grid.addWidget(cell, i // 5, i % 5); self.field_rows[widget] = cell
        actions = QGridLayout(); actions.setHorizontalSpacing(8); actions.setVerticalSpacing(8)
        self.update_button = QPushButton("Consultar / actualizar"); self.update_button.setObjectName("primary"); self.update_button.clicked.connect(self.refresh)
        self.clear_button = QPushButton("Limpiar filtros"); self.clear_button.setObjectName("secondary"); self.clear_button.clicked.connect(self.clear_filters)
        self.export_button = QPushButton("Exportar resultados a Excel"); self.export_button.setObjectName("secondary"); self.export_button.clicked.connect(self.export_results)
        self.pdf_button = QPushButton("Guardar reporte en PDF"); self.pdf_button.setObjectName("secondary"); self.pdf_button.clicked.connect(self.export_pdf)
        self.print_button = QPushButton("Vista previa / imprimir PDF"); self.print_button.setObjectName("secondary"); self.print_button.clicked.connect(self.preview_pdf)
        for position, button in enumerate((self.update_button, self.clear_button, self.export_button, self.pdf_button, self.print_button)):
            actions.addWidget(button, position // 3, position % 3)
        grid.addLayout(actions, 2, 0, 2, 5); root.addWidget(controls)

        self.summary = QLabel(); self.summary.setWordWrap(True); self.summary.setObjectName("subtitle"); root.addWidget(self.summary)
        self.chart_panel = QFrame(); self.chart_panel.setObjectName("panel"); self.chart_layout = QGridLayout(self.chart_panel); self.chart_layout.setContentsMargins(14, 8, 14, 8); root.addWidget(self.chart_panel)
        self.table = QTableWidget(); self.table.setAlternatingRowColors(True); self.table.setEditTriggers(QTableWidget.NoEditTriggers); self.table.setSelectionBehavior(QTableWidget.SelectRows); root.addWidget(self.table, 1)
        self.message = QLabel(); self.message.setObjectName("subtitle"); root.addWidget(self.message)
        self._load_choices(); self._configure(); self.refresh()

    @staticmethod
    def _date_edit():
        control = QDateEdit(); control.setCalendarPopup(True); control.setDisplayFormat("dd/MM/yyyy"); control.setSpecialValueText("Sin fecha")
        control.setMinimumDate(QDate(1900, 1, 1)); control.setDate(control.minimumDate())
        control.calendarWidget().setCurrentPage(QDate.currentDate().year(), QDate.currentDate().month())
        return control

    @staticmethod
    def _date_value(control):
        value = control.date()
        return None if value == control.minimumDate() else value.toPython()

    def _load_choices(self):
        with self.session_factory() as session: choices = ReportService(session).choices()
        for item in choices["clientes"]: self.client.addItem(f"{item.nom_cliente} ({item.ced_cliente})", item.ced_cliente)
        for item in choices["tecnicos"]: self.technician.addItem(item.nom_tecnico, item.ced_tecnico)
        for item in choices["marcas"]: self.brand.addItem(item.nom_marca, item.id_marca)
        for item in choices["tipos"]: self.kind.addItem(item.nom_tipo, item.id_tipo)
        with self.session_factory() as session:
            from sqlalchemy import select
            from taller_bicicletas.models.entities import Mantenimiento
            maintenance_types = session.scalars(select(Mantenimiento.tipo_mante).distinct().order_by(Mantenimiento.tipo_mante))
            for name in maintenance_types: self.maintenance_type.addItem(name, name)

    def _configure(self):
        report = self.report.currentData()
        visible = {
            "search": report in {"clientes", "repuestos"},
            "client": report in {"bicicletas", "mantenimientos"},
            "technician": report in {"mantenimientos", "financiero"},
            "brand": report == "bicicletas", "kind": report == "bicicletas",
            "status": report == "mantenimientos", "maintenance_type": report == "mantenimientos",
            "start": report in {"mantenimientos", "tecnicos", "financiero"},
            "end": report in {"mantenimientos", "tecnicos", "financiero"},
        }
        for key, widget in self.widgets.items(): self.field_rows[widget].setVisible(visible[key])
        self.refresh()

    def _filters(self):
        return {"busqueda": self.search.text().strip(), "cliente": self.client.currentData(), "tecnico": self.technician.currentData(), "marca": self.brand.currentData(), "tipo": self.kind.currentData(), "estado": self.status.currentData(), "tipo_mante": self.maintenance_type.currentData(), "fecha_desde": self._date_value(self.start), "fecha_hasta": self._date_value(self.end)}

    def clear_filters(self):
        self.search.clear()
        for combo in (self.client, self.technician, self.brand, self.kind, self.status, self.maintenance_type): combo.setCurrentIndex(0)
        self.start.setDate(self.start.minimumDate()); self.end.setDate(self.end.minimumDate()); self.refresh()

    def refresh(self):
        try:
            filters = self._filters()
            with self.session_factory() as session:
                result = ReportService(session).run(self.report.currentData(), filters)
                overview = ReportService(session).overview()
            self.current_rows, meta = result
            self.current_filters = filters
            self._render_table(self.current_rows)
            self.message.setText(f"{len(self.current_rows)} resultado(s)." if self.current_rows else "No hay resultados para los filtros seleccionados.")
            self._render_overview(overview, self.report.currentData(), meta)
        except ReportValidationError as exc:
            QMessageBox.warning(self, "Revisa los filtros", str(exc))
        except Exception:
            logger.exception("Falló la consulta del reporte")
            QMessageBox.critical(self, "No se pudo consultar", "Ocurrió un problema al consultar la información.")

    def _render_table(self, rows):
        headers = HEADERS[self.report.currentData()]
        self.table.clear(); self.table.setColumnCount(len(headers)); self.table.setHorizontalHeaderLabels(headers); self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                if value is None: text = "—"
                elif hasattr(value, "strftime"): text = value.strftime("%d/%m/%Y")
                elif c in ({"mantenimientos": {8, 9}, "tecnicos": {5}, "repuestos": {1, 4}, "financiero": {1, 2, 3, 4, 5}}.get(self.report.currentData(), set())): text = f"${value:,.2f}"
                else: text = str(value)
                item = QTableWidgetItem(text)
                if self.report.currentData() == "repuestos" and c == 2 and isinstance(value, int) and value <= 3:
                    item.setBackground(QColor("#FFF2CC"))
                    item.setToolTip("Existencias bajas: 3 unidades o menos")
                self.table.setItem(r, c, item)
        self.table.resizeColumnsToContents()

    def _render_overview(self, overview, report, meta):
        self._done, self._pending = overview["realizadas"], overview["pendientes"]
        self.summary.setText(f"Resumen general: {overview['ordenes']} órdenes · {overview['realizadas']} realizadas · {overview['pendientes']} pendientes · valor registrado ${overview['valor']:,.2f} · {overview['clientes']} clientes · {overview['bicicletas']} bicicletas")
        while self.chart_layout.count():
            item = self.chart_layout.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        values = [("Realizados", overview["realizadas"]), ("Pendientes", overview["pendientes"])]
        for label, count in values: self._bar(label, count)
        if overview["meses"]:
            self._bar("Órdenes por mes", " · ".join(f"{month}: {count}" for month, count in overview["meses"][-6:]))
        if overview["tipos"]:
            self._bar("Tipos frecuentes", " · ".join(f"{kind}: {count}" for kind, count in overview["tipos"]))
        if report == "tecnicos" and self.current_rows:
            self._bar("Actividad por técnico", " · ".join(f"{row[0]}: {row[2]}" for row in self.current_rows))
        if report == "financiero" and meta:
            self._bar("Nota", meta.get("aclaracion", ""))
        self.chart_panel.setVisible(bool(overview["ordenes"] or report in {"clientes", "bicicletas", "repuestos"}))

    def _bar(self, label, value):
        row = self.chart_layout.rowCount(); self.chart_layout.addWidget(QLabel(label), row, 0)
        if isinstance(value, int):
            bar = QProgressBar(); bar.setRange(0, max(1, self._overview_total())); bar.setValue(value); bar.setFormat(f"{value}"); self.chart_layout.addWidget(bar, row, 1)
        else:
            text = QLabel(str(value)); text.setWordWrap(True); self.chart_layout.addWidget(text, row, 1)

    def _overview_total(self):
        return max(1, self._done + self._pending)

    def export_results(self):
        report = self.report.currentData(); label = ReportService.REPORTS[report].replace(" ", "_")
        filename, _ = QFileDialog.getSaveFileName(self, "Guardar reporte", str(Path.home() / f"KM0_{label}.xlsx"), "Libro de Excel (*.xlsx)")
        if not filename: return
        path = Path(filename)
        if path.suffix.lower() != ".xlsx": path = path.with_suffix(".xlsx")
        overwrite = False
        if path.exists():
            if QMessageBox.question(self, "El archivo ya existe", "¿Deseas reemplazarlo?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes: return
            overwrite = True
        date_cols = (5, 6) if report == "mantenimientos" else ()
        money_cols = {"mantenimientos": (8, 9), "tecnicos": (5,), "repuestos": (1, 4), "financiero": (1, 2, 3, 4, 5)}.get(report, ())
        try:
            saved = ExcelExportService.export_report(path, ReportService.REPORTS[report], HEADERS[report], self.current_rows, filters={k: v for k, v in self.current_filters.items() if v not in (None, "", "todos")}, money_columns=money_cols, date_columns=date_cols, overwrite=overwrite)
            QMessageBox.information(self, "Exportación terminada", f"Se guardó el archivo:\n{saved}")
        except ExcelExportError as exc:
            logger.warning("No se pudo escribir la exportación Excel del reporte %s", report, exc_info=True)
            QMessageBox.warning(self, "No se pudo exportar", str(exc))

    def _export_pdf(self, destination=None, open_after=False):
        report = self.report.currentData(); label = ReportService.REPORTS[report].replace(" ", "_")
        if destination is None:
            filename, _ = QFileDialog.getSaveFileName(self, "Guardar reporte PDF", str(Path.home() / f"KM0_{label}.pdf"), "Documento PDF (*.pdf)")
            if not filename: return
            destination = Path(filename)
            if destination.suffix.lower() != ".pdf": destination = destination.with_suffix(".pdf")
            if destination.exists():
                if QMessageBox.question(self, "El archivo ya existe", "¿Deseas reemplazarlo?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes: return
                try: destination.unlink()
                except OSError:
                    QMessageBox.warning(self, "No se pudo guardar", "No se pudo reemplazar el archivo elegido."); return
        filter_labels = {"busqueda": "Búsqueda", "cliente": "Cliente", "tecnico": "Técnico",
                         "marca": "Marca", "tipo": "Tipo de bicicleta", "estado": "Estado",
                         "tipo_mante": "Tipo de mantenimiento", "fecha_desde": "Fecha inicial",
                         "fecha_hasta": "Fecha final"}
        combos = {"cliente": self.client, "tecnico": self.technician, "marca": self.brand,
                  "tipo": self.kind, "estado": self.status, "tipo_mante": self.maintenance_type}
        filters = {}
        for key, value in self.current_filters.items():
            if value in (None, "", "todos"):
                continue
            if key in combos:
                combo = combos[key]
                index = combo.findData(value)
                display = combo.itemText(index) if index >= 0 else str(value)
            elif hasattr(value, "strftime"):
                display = value.strftime("%d/%m/%Y")
            else:
                display = str(value)
            filters[filter_labels.get(key, key)] = display
        date_cols = (5, 6) if report == "mantenimientos" else ()
        money_cols = {"mantenimientos": (8, 9), "tecnicos": (5,), "repuestos": (1, 4), "financiero": (1, 2, 3, 4, 5)}.get(report, ())
        try:
            saved = PDFService.report_pdf(destination, ReportService.REPORTS[report], HEADERS[report], self.current_rows,
                                          filters=filters, money_columns=money_cols, date_columns=date_cols)
            if open_after:
                if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(saved))):
                    QMessageBox.warning(self, "No se pudo abrir", f"El documento se guardó en:\n{saved}")
                else:
                    QMessageBox.information(self, "Reporte listo", "Se abrió el PDF con la aplicación predeterminada. Desde allí puedes revisarlo o imprimirlo.")
            else:
                QMessageBox.information(self, "PDF guardado", f"Se guardó el reporte:\n{saved}")
        except PDFExportError as exc:
            logger.warning("No se pudo escribir el PDF del reporte %s", report, exc_info=True)
            QMessageBox.warning(self, "No se pudo exportar", str(exc))

    def export_pdf(self): self._export_pdf()

    def preview_pdf(self):
        label = self.report.currentData()
        self._export_pdf(PDFService.temporary_path(f"km0_reporte_{label}_"), open_after=True)

