"""Componentes reutilizables para los módulos administrativos."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLineEdit,
                               QMessageBox, QPushButton, QSpinBox, QDoubleSpinBox, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget, QLabel)
from sqlalchemy import select

from taller_bicicletas.models.entities import Cliente, MarcaBicicleta, TipoBicicleta
from taller_bicicletas.services.admin_service import AdminService, ValidationError


CONFIG = {
    "clientes": ("Clientes", ("Cédula", "Nombre", "Celular", "Correo")),
    "tecnicos": ("Técnicos", ("Cédula", "Consecutivo", "Nombre")),
    "marcas": ("Marcas de bicicletas", ("Identificador", "Nombre")),
    "tipos": ("Tipos de bicicleta", ("Identificador", "Nombre")),
    "repuestos": ("Repuestos", ("Identificador", "Nombre", "Precio unitario", "Stock")),
    "bicicletas": ("Bicicletas", ("Identificador", "Cédula cliente", "Cliente", "Tipo", "Marca", "Color")),
}


class RecordDialog(QDialog):
    def __init__(self, module, session, record=None, parent=None):
        super().__init__(parent)
        self.module, self.session, self.record = module, session, record
        self.setWindowTitle(("Editar " if record else "Nuevo registro · ") + CONFIG[module][0])
        self.setMinimumWidth(420)
        form = QFormLayout(self)
        self.fields = {}
        specs = {
            "clientes": [("ced_cliente", "Cédula"), ("nom_cliente", "Nombre"), ("cel_cliente", "Celular"), ("email_cliente", "Correo electrónico")],
            "tecnicos": [("ced_tecnico", "Cédula"), ("nom_tecnico", "Nombre")],
            "marcas": [("nom_marca", "Nombre de marca")], "tipos": [("nom_tipo", "Nombre del tipo")],
            "repuestos": [("nom_repuesto", "Nombre"), ("precio_unitario", "Precio unitario"), ("stock", "Existencias")],
            "bicicletas": [("ced_cliente", "Cliente"), ("id_tipo", "Tipo de bicicleta"), ("id_marca", "Marca"), ("col_bici", "Color")],
        }
        for key, label in specs[module]:
            if module == "bicicletas" and key in ("ced_cliente", "id_tipo", "id_marca"):
                combo = QComboBox()
                model, id_field, name_field = {"ced_cliente": (Cliente, "ced_cliente", "nom_cliente"), "id_tipo": (TipoBicicleta, "id_tipo", "nom_tipo"), "id_marca": (MarcaBicicleta, "id_marca", "nom_marca")}[key]
                for item in session.scalars(select(model).order_by(getattr(model, name_field))):
                    combo.addItem(getattr(item, name_field) + (f" · {item.ced_cliente}" if key == "ced_cliente" else ""), getattr(item, id_field))
                combo.setCurrentIndex(max(0, combo.findData(getattr(record, key))) if record else 0)
                widget = combo
            elif key == "precio_unitario":
                widget = QDoubleSpinBox(); widget.setDecimals(2); widget.setMaximum(99999999.99); widget.setPrefix("$ ")
                if record: widget.setValue(float(record.precio_unitario))
            elif key == "stock":
                widget = QSpinBox(); widget.setMaximum(2147483647)
                if record: widget.setValue(record.stock)
            else:
                widget = QLineEdit()
                if record: widget.setText(str(getattr(record, key) or ""))
                if module == "clientes" and key == "ced_cliente" and record: widget.setReadOnly(True)
                if module == "tecnicos" and key == "ced_tecnico" and record: widget.setReadOnly(True)
            self.fields[key] = widget
            form.addRow(label, widget)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def values(self):
        return {key: (widget.currentData() if isinstance(widget, QComboBox) else widget.value() if isinstance(widget, (QSpinBox, QDoubleSpinBox)) else widget.text()) for key, widget in self.fields.items()}


class AdminPage(QWidget):
    def __init__(self, module, session_factory, parent=None):
        super().__init__(parent)
        self.module, self.session_factory = module, session_factory
        self.setObjectName("content")
        root = QVBoxLayout(self); root.setContentsMargins(42, 32, 42, 32); root.setSpacing(14)
        header = QHBoxLayout(); title = QLabel(CONFIG[module][0]); title.setObjectName("title")
        self.new_button = QPushButton("＋  Nuevo registro"); self.new_button.setObjectName("primary")
        header.addWidget(title); header.addStretch(); header.addWidget(self.new_button); root.addLayout(header)
        toolbar = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText("Buscar por nombre, cédula o consecutivo…" if module != "bicicletas" else "Buscar por cédula del cliente…")
        toolbar.addWidget(self.search, 1)
        self.filters = {}
        if module == "bicicletas":
            with session_factory() as session:
                service = AdminService(session)
                for key, label, model, field, name in (("cliente", "Todos los clientes", Cliente, "ced_cliente", "nom_cliente"), ("marca", "Todas las marcas", MarcaBicicleta, "id_marca", "nom_marca"), ("tipo", "Todos los tipos", TipoBicicleta, "id_tipo", "nom_tipo")):
                    combo = QComboBox(); combo.addItem(label, None)
                    for item in session.scalars(select(model).order_by(getattr(model, name))): combo.addItem(getattr(item, name), getattr(item, field))
                    self.filters[key] = combo; toolbar.addWidget(combo)
        root.addLayout(toolbar)
        self.table = QTableWidget(0, len(CONFIG[module][1])); self.table.setHorizontalHeaderLabels(CONFIG[module][1]); self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectRows); self.table.setSelectionMode(QTableWidget.SingleSelection); self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True); root.addWidget(self.table, 1)
        actions = QHBoxLayout(); actions.addStretch(); self.edit_button = QPushButton("Editar"); self.delete_button = QPushButton("Eliminar")
        actions.addWidget(self.edit_button); actions.addWidget(self.delete_button); root.addLayout(actions)
        self.new_button.clicked.connect(self.create_record); self.edit_button.clicked.connect(self.edit_record); self.delete_button.clicked.connect(self.delete_record)
        self.search.textChanged.connect(self.refresh)
        for combo in self.filters.values(): combo.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        filters = {key: combo.currentData() for key, combo in self.filters.items()}
        self.table.setRowCount(0)
        with self.session_factory() as session:
            records = AdminService(session).list(self.module, self.search.text(), filters)
            self._records = records
            for row, item in enumerate(records):
                values = self._row_values(item)
                if self.module == "repuestos" and item.stock <= 3:
                    values[-1] = f"⚠ {item.stock} · bajo"
                self.table.insertRow(row)
                for col, value in enumerate(values):
                    cell = QTableWidgetItem(str(value if value is not None else "—")); cell.setData(Qt.UserRole, item)
                    self.table.setItem(row, col, cell)
            self.table.resizeColumnsToContents()

    def _row_values(self, item):
        if self.module == "clientes": return (item.ced_cliente, item.nom_cliente, item.cel_cliente, item.email_cliente)
        if self.module == "tecnicos": return (item.ced_tecnico, item.consecutivo, item.nom_tecnico)
        if self.module == "marcas": return (item.id_marca, item.nom_marca)
        if self.module == "tipos": return (item.id_tipo, item.nom_tipo)
        if self.module == "repuestos": return (item.id_repuesto, item.nom_repuesto, f"${item.precio_unitario:.2f}", item.stock)
        with self.session_factory() as session:
            item = session.merge(item)
            return (item.id_bici, item.ced_cliente, f"{item.cliente.nom_cliente} · {item.ced_cliente}", item.tipo.nom_tipo, item.marca.nom_marca, item.col_bici)

    def _selected(self):
        row = self.table.currentRow()
        return self._records[row] if row >= 0 and row < len(self._records) else None

    def create_record(self): self._open_dialog()
    def edit_record(self):
        if self._selected() is None: QMessageBox.information(self, "Selecciona un registro", "Selecciona una fila para editar."); return
        self._open_dialog(self._selected())

    def _open_dialog(self, record=None):
        with self.session_factory() as session:
            managed = session.merge(record) if record else None
            dialog = RecordDialog(self.module, session, managed, self)
            if dialog.exec() != QDialog.Accepted: return
            try:
                AdminService(session).save(self.module, dialog.values(), managed)
                QMessageBox.information(self, "Guardado", "El registro se guardó correctamente.")
            except ValidationError as exc:
                QMessageBox.warning(self, "No se pudo guardar", str(exc)); return
        self.refresh()

    def delete_record(self):
        record = self._selected()
        if record is None: QMessageBox.information(self, "Selecciona un registro", "Selecciona una fila para eliminar."); return
        answer = QMessageBox.question(self, "Confirmar eliminación", "¿Eliminar el registro seleccionado? Esta acción no se puede deshacer.", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes: return
        with self.session_factory() as session:
            try: AdminService(session).delete(session.merge(record))
            except ValidationError as exc: QMessageBox.warning(self, "No se pudo eliminar", str(exc)); return
        self.refresh(); QMessageBox.information(self, "Eliminado", "El registro se eliminó correctamente.")
