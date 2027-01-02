"""Pantallas de consulta y edición de órdenes de servicio."""

import logging
from datetime import date
from decimal import Decimal
from pathlib import Path

from PySide6.QtCore import QDate, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
    QFormLayout, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QScrollArea, QSpinBox, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)
from sqlalchemy import select

from taller_bicicletas.models.entities import Mantenimiento, Tecnico
from taller_bicicletas.services.maintenance_service import MaintenanceService, MaintenanceValidationError
from taller_bicicletas.pdf.pdf_service import PDFExportError, PDFService

logger = logging.getLogger(__name__)


def _qdate(value):
    return QDate(value.year, value.month, value.day)


def _python_date(widget):
    value = widget.date()
    return date(value.year(), value.month(), value.day())


def _optional_date_edit(placeholder):
    control = QDateEdit()
    control.setCalendarPopup(True)
    control.setDisplayFormat("dd/MM/yyyy")
    control.setMinimumDate(QDate(1900, 1, 1))
    control.setMaximumDate(QDate(2999, 12, 31))
    control.setSpecialValueText(placeholder)
    control.setDate(control.minimumDate())
    control.calendarWidget().setCurrentPage(QDate.currentDate().year(), QDate.currentDate().month())
    return control


class PartDialog(QDialog):
    def __init__(self, parts, parent=None, current=None):
        super().__init__(parent)
        self.setWindowTitle("Repuesto utilizado")
        form = QFormLayout(self)
        self.part = QComboBox()
        for item in parts:
            self.part.addItem(item.nom_repuesto, item.id_repuesto)
        self.quantity = QSpinBox()
        self.quantity.setRange(1, 1000000)
        self.price = QDoubleSpinBox()
        self.price.setDecimals(2)
        self.price.setRange(0, 99999999.99)
        self.price.setPrefix("$ ")
        form.addRow("Repuesto", self.part)
        form.addRow("Cantidad", self.quantity)
        form.addRow("Precio cobrado por unidad", self.price)
        if current:
            self.part.setCurrentIndex(max(0, self.part.findData(current["id_repuesto"])))
            self.quantity.setValue(current["cantidad"])
            self.price.setValue(float(current["precio_cobrado"]))
        elif parts:
            self.price.setValue(float(parts[0].precio_unitario))
            self.part.currentIndexChanged.connect(lambda i: self.price.setValue(float(parts[i].precio_unitario)) if i >= 0 else None)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("Agregar")
        buttons.button(QDialogButtonBox.Cancel).setText("Cancelar")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def values(self):
        return {"id_repuesto": self.part.currentData(), "cantidad": self.quantity.value(), "precio_cobrado": Decimal(str(self.price.value()))}


class MaintenanceDialog(QDialog):
    def __init__(self, session_factory, record=None, parent=None):
        super().__init__(parent)
        self.session_factory, self.record = session_factory, record
        self.parts = []
        self.detail_values = []
        self.setWindowTitle("Editar orden de servicio" if record else "Registrar orden de servicio")
        screen = QApplication.primaryScreen()
        available = screen.availableGeometry() if screen else None
        self.setMinimumSize(620, 420)
        self.resize(min(860, available.width()) if available else 860,
                    min(540, available.height()) if available else 540)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 14, 18, 14)
        outer.setSpacing(8)
        scroll = QScrollArea()
        scroll.setObjectName("maintenanceFormScroll")
        scroll.setWidgetResizable(True)
        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(4, 4, 8, 8)
        root.setSpacing(10)
        outer.addWidget(scroll, 1)
        scroll.setWidget(content)

        client_box = QFrame(); client_box.setObjectName("panel")
        client_layout = QGridLayout(client_box)
        client_layout.addWidget(QLabel("1. Datos del cliente"), 0, 0, 1, 3)
        self.client_id = QLineEdit(); self.client_id.setPlaceholderText("Escribe la cédula")
        self.lookup = QPushButton("Buscar cliente"); self.lookup.setObjectName("secondary")
        self.client_info = QLabel("Busca al cliente por su cédula."); self.client_info.setWordWrap(True)
        client_layout.addWidget(QLabel("Cédula"), 1, 0); client_layout.addWidget(self.client_id, 1, 1); client_layout.addWidget(self.lookup, 1, 2)
        client_layout.addWidget(self.client_info, 2, 0, 1, 3)
        root.addWidget(client_box)

        bike_box = QFrame(); bike_box.setObjectName("panel")
        bike_form = QFormLayout(bike_box)
        bike_form.addRow(QLabel("2. Bicicleta del cliente"))
        self.bike = QComboBox(); bike_form.addRow("Bicicleta", self.bike)
        root.addWidget(bike_box)

        info_box = QFrame(); info_box.setObjectName("panel")
        info_form = QFormLayout(info_box)
        info_form.addRow(QLabel("3. Técnico responsable e información del mantenimiento"))
        self.technician = QComboBox()
        self.kind = QLineEdit(); self.kind.setPlaceholderText("Ejemplo: mantenimiento preventivo")
        self.observations = QLineEdit()
        self.entry = QDateEdit(); self.entry.setCalendarPopup(True); self.entry.setDisplayFormat("dd/MM/yyyy"); self.entry.setDate(QDate.currentDate())
        self.has_exit = QCheckBox("Registrar fecha de salida")
        self.exit_date = QDateEdit(); self.exit_date.setCalendarPopup(True); self.exit_date.setDisplayFormat("dd/MM/yyyy"); self.exit_date.setDate(QDate.currentDate()); self.exit_date.setEnabled(False)
        self.done_check = QCheckBox("Mantenimiento realizado")
        self.labor = QDoubleSpinBox(); self.labor.setDecimals(2); self.labor.setRange(0, 99999999.99); self.labor.setPrefix("$ ")
        for label, widget in (("Técnico", self.technician), ("Tipo de mantenimiento", self.kind), ("Observaciones", self.observations), ("Fecha de entrada", self.entry)):
            info_form.addRow(label, widget)
        info_form.addRow("Registrar fecha de salida", self.has_exit)
        info_form.addRow("Fecha de salida", self.exit_date)
        info_form.addRow("Mano de obra", self.labor)
        info_form.addRow("Estado", self.done_check)
        root.addWidget(info_box)

        part_box = QFrame(); part_box.setObjectName("panel")
        part_layout = QVBoxLayout(part_box)
        part_layout.addWidget(QLabel("4. Repuestos utilizados"))
        self.part_table = QTableWidget(0, 4); self.part_table.setHorizontalHeaderLabels(("Repuesto", "Cantidad", "Precio unitario", "Subtotal"))
        self.part_table.setSelectionBehavior(QTableWidget.SelectRows); self.part_table.setSelectionMode(QTableWidget.SingleSelection); self.part_table.setEditTriggers(QTableWidget.NoEditTriggers); self.part_table.setMinimumHeight(120); self.part_table.horizontalHeader().setStretchLastSection(True)
        part_layout.addWidget(self.part_table)
        part_actions = QHBoxLayout(); self.add_part = QPushButton("Agregar repuesto"); self.add_part.setObjectName("secondary"); self.edit_part = QPushButton("Modificar seleccionado"); self.edit_part.setObjectName("secondary"); self.remove_part = QPushButton("Quitar seleccionado"); self.remove_part.setObjectName("danger")
        for button in (self.add_part, self.edit_part, self.remove_part): part_actions.addWidget(button)
        part_layout.addLayout(part_actions); root.addWidget(part_box, 1)

        self.summary = QLabel("Repuestos: $ 0.00   |   Mano de obra: $ 0.00   |   Total: $ 0.00")
        self.summary.setStyleSheet("font-size: 16px; font-weight: 700; padding: 8px;")
        root.addWidget(self.summary)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("Guardar orden")
        buttons.button(QDialogButtonBox.Cancel).setText("Cancelar")
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); outer.addWidget(buttons)
        self.button_box = buttons
        self.form_scroll = scroll

        with session_factory() as session:
            self.parts = MaintenanceService(session).list_parts()
            for technician in session.scalars(select(Tecnico).order_by(Tecnico.nom_tecnico)):
                self.technician.addItem(technician.nom_tecnico, technician.ced_tecnico)
        self.lookup.clicked.connect(self.find_client)
        self.has_exit.toggled.connect(self.exit_date.setEnabled)
        self.add_part.clicked.connect(self.add_part_row); self.edit_part.clicked.connect(self.edit_part_row); self.remove_part.clicked.connect(self.remove_part_row)
        self.labor.valueChanged.connect(self.update_summary)
        if record:
            with session_factory() as session:
                managed = session.get(Mantenimiento, record.num_orden)
                bike = managed.bicicleta
                self.client_id.setText(bike.ced_cliente); self.find_client()
                self.bike.setCurrentIndex(max(0, self.bike.findData(managed.id_bici)))
                self.technician.setCurrentIndex(max(0, self.technician.findData(managed.ced_tecnico)))
                self.kind.setText(managed.tipo_mante); self.observations.setText(managed.observaciones or "")
                self.entry.setDate(_qdate(managed.fecha_entrada)); self.done_check.setChecked(managed.se_realizo)
                self.labor.setValue(float(managed.valor_mano_obra))
                if managed.fecha_salida:
                    self.has_exit.setChecked(True); self.exit_date.setDate(_qdate(managed.fecha_salida))
                for detail in managed.detalles:
                    self.detail_values.append({"id_repuesto": detail.id_repuesto, "cantidad": detail.cantidad, "precio_cobrado": detail.precio_cobrado})
                self.render_parts()
        else:
            self.client_id.textChanged.connect(self.clear_client)

    def clear_client(self):
        self.bike.clear(); self.client_info.setText("Busca al cliente por su cédula.")

    def find_client(self):
        with self.session_factory() as session:
            service = MaintenanceService(session)
            client = service.find_client(self.client_id.text())
            if not client:
                self.clear_client(); self.client_info.setText("No existe un cliente con esa cédula. Regístralo primero en el módulo Clientes."); return
            self.client_info.setText(f"Cédula: {client.ced_cliente}   |   Nombre: {client.nom_cliente}   |   Teléfono: {client.cel_cliente or '—'}   |   Correo: {client.email_cliente}")
            bikes = service.bikes_for_client(client.ced_cliente)
            self.bike.clear()
            for bike in bikes:
                self.bike.addItem(f"Bicicleta #{bike.id_bici} · {bike.marca.nom_marca} · {bike.tipo.nom_tipo} · {bike.col_bici or 'Sin color'}", bike.id_bici)
            self.bike.setEnabled(bool(bikes))
            if not bikes: self.client_info.setText(self.client_info.text() + "  Este cliente no tiene bicicletas registradas.")

    def add_part_row(self):
        if not self.parts:
            QMessageBox.information(self, "Sin repuestos", "Primero registra repuestos en el módulo Repuestos."); return
        dialog = PartDialog(self.parts, self)
        if dialog.exec() == QDialog.Accepted:
            self.detail_values.append(dialog.values()); self.render_parts()

    def edit_part_row(self):
        row = self.part_table.currentRow()
        if not 0 <= row < len(self.detail_values): return
        dialog = PartDialog(self.parts, self, self.detail_values[row])
        if dialog.exec() == QDialog.Accepted:
            self.detail_values[row] = dialog.values(); self.render_parts()

    def remove_part_row(self):
        row = self.part_table.currentRow()
        if 0 <= row < len(self.detail_values):
            self.detail_values.pop(row); self.render_parts()

    def render_parts(self):
        names = {part.id_repuesto: part.nom_repuesto for part in self.parts}
        self.part_table.setRowCount(len(self.detail_values))
        for row, part in enumerate(self.detail_values):
            subtotal = Decimal(part["cantidad"]) * Decimal(part["precio_cobrado"])
            values = (names.get(part["id_repuesto"], "Repuesto no disponible"), part["cantidad"], f"$ {Decimal(part['precio_cobrado']):.2f}", f"$ {subtotal:.2f}")
            for column, value in enumerate(values): self.part_table.setItem(row, column, QTableWidgetItem(str(value)))
        self.part_table.resizeColumnsToContents(); self.update_summary()

    def update_summary(self):
        subtotal = sum((Decimal(p["cantidad"]) * Decimal(p["precio_cobrado"]) for p in self.detail_values), Decimal("0.00"))
        labor = Decimal(str(self.labor.value())); self.summary.setText(f"Repuestos: $ {subtotal:.2f}   |   Mano de obra: $ {labor:.2f}   |   Total: $ {subtotal + labor:.2f}")

    def values(self):
        return ({"ced_cliente": self.client_id.text().strip(), "id_bici": self.bike.currentData(), "ced_tecnico": self.technician.currentData(), "tipo_mante": self.kind.text(), "observaciones": self.observations.text(), "fecha_entrada": _python_date(self.entry), "fecha_salida": _python_date(self.exit_date) if self.has_exit.isChecked() else None, "se_realizo": self.done_check.isChecked(), "valor_mano_obra": Decimal(str(self.labor.value()))}, self.detail_values)


class MaintenancePage(QWidget):
    def __init__(self, session_factory, parent=None):
        super().__init__(parent)
        self.session_factory = session_factory
        self.setObjectName("content")
        root = QVBoxLayout(self); root.setContentsMargins(34, 26, 34, 26); root.setSpacing(14)
        heading = QHBoxLayout(); text = QVBoxLayout()
        title = QLabel("Mantenimientos"); title.setObjectName("title")
        subtitle = QLabel("Registra, consulta y actualiza las órdenes de servicio del taller."); subtitle.setObjectName("subtitle")
        text.addWidget(title); text.addWidget(subtitle); heading.addLayout(text, 1)
        self.new_button = QPushButton("Registrar orden"); self.new_button.setObjectName("primary"); heading.addWidget(self.new_button); root.addLayout(heading)
        filters = QHBoxLayout(); self.search = QLineEdit(); self.search.setPlaceholderText("Buscar por orden, cédula o nombre del cliente"); self.search.setClearButtonEnabled(True)
        self.status = QComboBox(); self.status.addItems(("Todos", "Pendiente", "Realizado"))
        self.from_date = _optional_date_edit("Desde")
        self.to_date = _optional_date_edit("Hasta")
        self.clear_dates_button = QPushButton("Limpiar fechas")
        self.clear_dates_button.setObjectName("secondary")
        for widget in (self.search, self.status, self.from_date, self.to_date, self.clear_dates_button): filters.addWidget(widget)
        root.addLayout(filters)
        self.table = QTableWidget(0, 8); self.table.setHorizontalHeaderLabels(("Orden", "Cliente", "Bicicleta", "Técnico", "Entrada", "Salida", "Estado", "Total")); self.table.setAlternatingRowColors(True); self.table.setSelectionBehavior(QTableWidget.SelectRows); self.table.setSelectionMode(QTableWidget.SingleSelection); self.table.setEditTriggers(QTableWidget.NoEditTriggers); self.table.verticalHeader().setVisible(False); self.table.horizontalHeader().setStretchLastSection(True); root.addWidget(self.table, 1)
        actions = QGridLayout(); actions.setHorizontalSpacing(8); actions.setVerticalSpacing(8); self.preview_pdf_button = QPushButton("Vista previa / imprimir PDF"); self.preview_pdf_button.setObjectName("secondary"); self.save_pdf_button = QPushButton("Guardar orden PDF"); self.save_pdf_button.setObjectName("secondary"); self.summary_pdf_button = QPushButton("Comprobante informativo"); self.summary_pdf_button.setObjectName("secondary"); self.view_button = QPushButton("Ver detalles"); self.view_button.setObjectName("secondary"); self.edit_button = QPushButton("Editar orden"); self.edit_button.setObjectName("secondary"); self.delete_button = QPushButton("Eliminar orden"); self.delete_button.setObjectName("danger")
        for position, button in enumerate((self.preview_pdf_button, self.save_pdf_button, self.summary_pdf_button, self.view_button, self.edit_button, self.delete_button)): actions.addWidget(button, position // 3, position % 3)
        root.addLayout(actions)
        self.new_button.clicked.connect(self.create_record); self.edit_button.clicked.connect(self.edit_record); self.view_button.clicked.connect(self.view_record); self.delete_button.clicked.connect(self.delete_record); self.table.cellDoubleClicked.connect(lambda *_: self.view_record())
        self.preview_pdf_button.clicked.connect(self.preview_pdf); self.save_pdf_button.clicked.connect(self.save_pdf); self.summary_pdf_button.clicked.connect(self.save_summary_pdf)
        self.clear_dates_button.clicked.connect(self.clear_dates)
        self.search.textChanged.connect(self.refresh); self.status.currentTextChanged.connect(self.refresh); self.from_date.dateChanged.connect(self.refresh); self.to_date.dateChanged.connect(self.refresh)
        self.refresh()

    def clear_dates(self):
        self.from_date.setDate(self.from_date.minimumDate())
        self.to_date.setDate(self.to_date.minimumDate())

    def refresh(self):
        start = None if self.from_date.date() == QDate(1900, 1, 1) else _python_date(self.from_date)
        end = None if self.to_date.date() == QDate(1900, 1, 1) else _python_date(self.to_date)
        with self.session_factory() as session:
            self._records = MaintenanceService(session).list(self.search.text(), self.status.currentText(), start, end)
            self.table.setRowCount(len(self._records))
            for row, item in enumerate(self._records):
                vals = (item.num_orden, item.bicicleta.cliente.nom_cliente, f"#{item.id_bici} · {item.bicicleta.marca.nom_marca} · {item.bicicleta.tipo.nom_tipo}", item.tecnico.nom_tecnico, item.fecha_entrada.isoformat(), item.fecha_salida.isoformat() if item.fecha_salida else "—", "Realizado" if item.se_realizo else "Pendiente", f"$ {item.valor_total:.2f}")
                for col, val in enumerate(vals): self.table.setItem(row, col, QTableWidgetItem(str(val)))
            self.table.resizeColumnsToContents()

    def selected(self):
        row = self.table.currentRow()
        return self._records[row] if 0 <= row < len(self._records) else None

    def _generate_pdf(self, summary=False, destination=None, open_after=False):
        record = self.selected()
        if not record:
            QMessageBox.information(self, "Selecciona una orden", "Selecciona una fila para generar su documento.")
            return
        if destination is None:
            label = "Comprobante_informativo" if summary else "Orden_de_servicio"
            name = f"KM0_{label}_{record.num_orden}.pdf"
            filename, _ = QFileDialog.getSaveFileName(self, "Guardar documento PDF", str(Path.home() / name), "Documento PDF (*.pdf)")
            if not filename: return
            destination = Path(filename)
            if destination.suffix.lower() != ".pdf": destination = destination.with_suffix(".pdf")
            if destination.exists():
                if QMessageBox.question(self, "El archivo ya existe", "¿Deseas reemplazarlo?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes: return
                try: destination.unlink()
                except OSError:
                    QMessageBox.warning(self, "No se pudo guardar", "No se pudo reemplazar el archivo elegido."); return
        try:
            with self.session_factory() as session:
                saved = PDFService(session).order_pdf(record.num_orden, destination, summary=summary)
            if open_after:
                if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(saved))):
                    QMessageBox.warning(self, "No se pudo abrir", f"El documento se guardó en:\n{saved}\nAbre el PDF desde el explorador de archivos.")
                else:
                    QMessageBox.information(self, "Documento listo", "Se abrió el PDF con la aplicación predeterminada. Desde allí puedes revisarlo o imprimirlo.")
            else:
                QMessageBox.information(self, "PDF guardado", f"Se guardó el documento:\n{saved}")
        except PDFExportError as exc:
            logger.warning("No se pudo escribir el PDF de la orden %s", record.num_orden, exc_info=True)
            QMessageBox.warning(self, "No se pudo generar el PDF", str(exc))

    def save_pdf(self): self._generate_pdf()
    def save_summary_pdf(self): self._generate_pdf(summary=True)
    def preview_pdf(self):
        record = self.selected()
        if record:
            self._generate_pdf(destination=PDFService.temporary_path(f"km0_orden_{record.num_orden}_"), open_after=True)

    def create_record(self): self._open()
    def edit_record(self):
        if self.selected() is None: QMessageBox.information(self, "Selecciona una orden", "Selecciona una fila para editar."); return
        self._open(self.selected())

    def _open(self, record=None):
        dialog = MaintenanceDialog(self.session_factory, record, self)
        while dialog.exec() == QDialog.Accepted:
            values, parts = dialog.values()
            try:
                with self.session_factory() as session:
                    managed = session.get(Mantenimiento, record.num_orden) if record else None
                    MaintenanceService(session).save(values, parts, managed)
            except MaintenanceValidationError as exc:
                QMessageBox.warning(dialog, "Revisa la información", str(exc))
                continue
            except Exception:
                logger.exception("Error al guardar una orden de mantenimiento")
                QMessageBox.critical(dialog, "No se pudo guardar", "Ocurrió un problema al guardar la orden. Revisa el registro de la aplicación.")
                continue
            self.refresh(); QMessageBox.information(self, "Guardado", "La orden se guardó correctamente.")
            return

    def view_record(self):
        record = self.selected()
        if not record: QMessageBox.information(self, "Selecciona una orden", "Selecciona una fila para ver sus detalles."); return
        with self.session_factory() as session:
            item = session.get(Mantenimiento, record.num_orden)
            lines = [f"Orden #{item.num_orden}", f"Cliente: {item.bicicleta.cliente.nom_cliente} ({item.bicicleta.ced_cliente})", f"Bicicleta: #{item.id_bici} · {item.bicicleta.marca.nom_marca} · {item.bicicleta.tipo.nom_tipo} · {item.bicicleta.col_bici or 'Sin color'}", f"Técnico: {item.tecnico.nom_tecnico}", f"Tipo: {item.tipo_mante}", f"Observaciones: {item.observaciones or '—'}", f"Entrada: {item.fecha_entrada} · Salida: {item.fecha_salida or '—'}", f"Estado: {'Realizado' if item.se_realizo else 'Pendiente'}", "Repuestos:"]
            for detail in item.detalles: lines.append(f"• {detail.repuesto.nom_repuesto}: {detail.cantidad} × $ {detail.precio_cobrado:.2f} = $ {detail.cantidad * detail.precio_cobrado:.2f}")
            lines.extend((f"Mano de obra: $ {item.valor_mano_obra:.2f}", f"Total: $ {item.valor_total:.2f}"))
        QMessageBox.information(self, "Detalle de la orden", "\n".join(lines))

    def delete_record(self):
        record = self.selected()
        if not record: QMessageBox.information(self, "Selecciona una orden", "Selecciona una fila para eliminar."); return
        if QMessageBox.question(self, "Confirmar eliminación", f"¿Eliminar la orden #{record.num_orden} y sus detalles?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes: return
        try:
            with self.session_factory() as session: MaintenanceService(session).delete(session.get(Mantenimiento, record.num_orden))
        except Exception:
            logger.exception("Error al eliminar una orden")
            QMessageBox.critical(self, "No se pudo eliminar", "Ocurrió un problema al eliminar la orden."); return
        self.refresh()

