"""Componentes reutilizables para los módulos administrativos."""

import logging

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPushButton, QSpinBox, QDoubleSpinBox,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)
from sqlalchemy import select

from taller_bicicletas.models.entities import Cliente, MarcaBicicleta, TipoBicicleta
from taller_bicicletas.services.admin_service import AdminService, ValidationError

logger = logging.getLogger(__name__)

CONFIG = {
    "clientes": ("Clientes", "Guarda los datos de contacto de las personas del taller.", ("Cédula", "Nombre completo", "Celular", "Correo electrónico")),
    "tecnicos": ("Técnicos", "Consulta y administra el equipo de trabajo.", ("Cédula", "Nombre completo")),
    "marcas": ("Marcas", "Administra las marcas de bicicletas registradas.", ("Nombre de la marca",)),
    "tipos": ("Tipos de bicicleta", "Administra las clases de bicicleta disponibles.", ("Tipo de bicicleta",)),
    "repuestos": ("Repuestos", "Consulta precios y cantidades disponibles en el inventario.", ("Nombre del repuesto", "Precio unitario", "Cantidad disponible")),
    "bicicletas": ("Bicicletas", "Consulta las bicicletas y las personas a quienes pertenecen.", ("Cliente", "Tipo de bicicleta", "Marca", "Color")),
}


class RecordDialog(QDialog):
    def __init__(self, module, session, record=None, parent=None):
        super().__init__(parent)
        self.module, self.session, self.record = module, session, record
        title = CONFIG[module][0]
        self.setWindowTitle(f"Editar {title.lower()}" if record else f"Registrar {title.lower()}")
        specs = {
            "clientes": [("ced_cliente", "Cédula del cliente"), ("nom_cliente", "Nombre completo"), ("cel_cliente", "Número de celular"), ("email_cliente", "Correo electrónico")],
            "tecnicos": [("ced_tecnico", "Cédula del técnico"), ("nom_tecnico", "Nombre completo")],
            "marcas": [("nom_marca", "Nombre de la marca")],
            "tipos": [("nom_tipo", "Tipo de bicicleta")],
            "repuestos": [("nom_repuesto", "Nombre del repuesto"), ("precio_unitario", "Precio unitario"), ("stock", "Cantidad disponible")],
            "bicicletas": [("ced_cliente", "Cliente"), ("id_tipo", "Tipo de bicicleta"), ("id_marca", "Marca"), ("col_bici", "Color")],
        }
        # All administrative modules use this dialog. Reserve enough room for
        # the longest label and a useful input width before Qt lays it out.
        labels = [label for _, label in specs[module]]
        label_width = max(QFontMetrics(self.font()).horizontalAdvance(label) for label in labels) + 12
        field_min_width = 280
        self.setMinimumWidth(max(560, label_width + field_min_width + 24 + 48))
        form = QFormLayout(self)
        form.setContentsMargins(24, 22, 24, 20)
        form.setSpacing(13)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        self.fields = {}
        for key, label in specs[module]:
            if module == "bicicletas" and key in ("ced_cliente", "id_tipo", "id_marca"):
                combo = QComboBox()
                model, id_field, name_field = {
                    "ced_cliente": (Cliente, "ced_cliente", "nom_cliente"),
                    "id_tipo": (TipoBicicleta, "id_tipo", "nom_tipo"),
                    "id_marca": (MarcaBicicleta, "id_marca", "nom_marca"),
                }[key]
                for item in session.scalars(select(model).order_by(getattr(model, name_field))):
                    combo.addItem(getattr(item, name_field), getattr(item, id_field))
                combo.setCurrentIndex(max(0, combo.findData(getattr(record, key))) if record else 0)
                widget = combo
            elif key == "precio_unitario":
                widget = QDoubleSpinBox()
                widget.setDecimals(2)
                widget.setMaximum(99999999.99)
                widget.setPrefix("$ ")
                if record:
                    widget.setValue(float(record.precio_unitario))
            elif key == "stock":
                widget = QSpinBox()
                widget.setMaximum(2147483647)
                if record:
                    widget.setValue(record.stock)
            else:
                widget = QLineEdit()
                if record:
                    widget.setText(str(getattr(record, key) or ""))
                if module == "clientes" and key == "ced_cliente" and record:
                    widget.setReadOnly(True)
                if module == "tecnicos" and key == "ced_tecnico" and record:
                    widget.setReadOnly(True)
            self.fields[key] = widget
            label_widget = QLabel(label)
            label_widget.setObjectName("form_label")
            label_widget.setMinimumWidth(label_width)
            widget.setMinimumWidth(field_min_width)
            form.addRow(label_widget, widget)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("Guardar")
        buttons.button(QDialogButtonBox.Cancel).setText("Cancelar")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def values(self):
        return {
            key: (widget.currentData() if isinstance(widget, QComboBox)
                  else widget.value() if isinstance(widget, (QSpinBox, QDoubleSpinBox))
                  else widget.text())
            for key, widget in self.fields.items()
        }


class AdminPage(QWidget):
    def __init__(self, module, session_factory, parent=None):
        super().__init__(parent)
        self.module, self.session_factory = module, session_factory
        self.setObjectName("content")
        root = QVBoxLayout(self)
        root.setContentsMargins(34, 26, 34, 26)
        root.setSpacing(15)

        title, description, columns = CONFIG[module]
        heading = QHBoxLayout()
        heading.setSpacing(18)
        text_block = QVBoxLayout()
        text_block.setSpacing(5)
        title_label = QLabel(title)
        title_label.setObjectName("title")
        description_label = QLabel(description)
        description_label.setObjectName("subtitle")
        description_label.setWordWrap(True)
        text_block.addWidget(title_label)
        text_block.addWidget(description_label)
        heading.addLayout(text_block, 1)
        self.new_button = QPushButton("＋  Registrar")
        self.new_button.setObjectName("primary")
        self.new_button.setMinimumWidth(170)
        heading.addWidget(self.new_button, 0, Qt.AlignVCenter)
        root.addLayout(heading)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(10)
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(250)
        self.search.setPlaceholderText("Buscar por nombre o cédula…" if module != "bicicletas" else "Buscar por cédula del cliente…")
        toolbar.addWidget(self.search, 1)
        self.filters = {}
        if module == "bicicletas":
            with session_factory() as session:
                for key, label, model, field, name in (
                    ("cliente", "Todos los clientes", Cliente, "ced_cliente", "nom_cliente"),
                    ("marca", "Todas las marcas", MarcaBicicleta, "id_marca", "nom_marca"),
                    ("tipo", "Todos los tipos", TipoBicicleta, "id_tipo", "nom_tipo"),
                ):
                    combo = QComboBox()
                    combo.setMinimumWidth(145)
                    combo.addItem(label, None)
                    for item in session.scalars(select(model).order_by(getattr(model, name))):
                        combo.addItem(getattr(item, name), getattr(item, field))
                    self.filters[key] = combo
                    toolbar.addWidget(combo)
        root.addLayout(toolbar)

        self.table = QTableWidget(0, len(columns))
        self.table.setHorizontalHeaderLabels(columns)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(42)
        self.table.horizontalHeader().setMinimumHeight(42)
        self.table.horizontalHeader().setStretchLastSection(True)
        root.addWidget(self.table, 1)

        actions = QHBoxLayout()
        actions.addStretch(1)
        self.edit_button = QPushButton("Editar seleccionado")
        self.edit_button.setObjectName("secondary")
        self.delete_button = QPushButton("Eliminar seleccionado")
        self.delete_button.setObjectName("danger")
        actions.addWidget(self.edit_button)
        actions.addWidget(self.delete_button)
        root.addLayout(actions)

        self.new_button.clicked.connect(self.create_record)
        self.edit_button.clicked.connect(self.edit_record)
        self.delete_button.clicked.connect(self.delete_record)
        self.table.cellDoubleClicked.connect(lambda _row, _column: self.edit_record())
        self.search.textChanged.connect(self.refresh)
        for combo in self.filters.values():
            combo.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        filters = {key: combo.currentData() for key, combo in self.filters.items()}
        with self.session_factory() as session:
            records = AdminService(session).list(self.module, self.search.text(), filters)
            self._records = records
            self.table.setRowCount(0)
            if not records:
                self.table.setRowCount(1)
                empty = QTableWidgetItem("No se encontraron resultados.")
                empty.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(0, 0, empty)
                self.table.setSpan(0, 0, 1, self.table.columnCount())
            for row, item in enumerate(records):
                values = list(self._row_values(item))
                if self.module == "repuestos" and item.stock <= 3:
                    values[-1] = f"{item.stock}  ·  Stock bajo"
                self.table.insertRow(row)
                for col, value in enumerate(values):
                    cell = QTableWidgetItem(str(value if value is not None else "—"))
                    cell.setData(Qt.UserRole, row)
                    self.table.setItem(row, col, cell)
            self.table.resizeColumnsToContents()
            self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setToolTip("")

    def _row_values(self, item):
        if self.module == "clientes":
            return item.ced_cliente, item.nom_cliente, item.cel_cliente, item.email_cliente
        if self.module == "tecnicos":
            return item.ced_tecnico, item.nom_tecnico
        if self.module == "marcas":
            return (item.nom_marca,)
        if self.module == "tipos":
            return (item.nom_tipo,)
        if self.module == "repuestos":
            return item.nom_repuesto, f"${item.precio_unitario:.2f}", item.stock
        with self.session_factory() as session:
            item = session.merge(item)
            return item.cliente.nom_cliente, item.tipo.nom_tipo, item.marca.nom_marca, item.col_bici

    def _selected(self):
        row = self.table.currentRow()
        return self._records[row] if 0 <= row < len(self._records) else None

    def create_record(self):
        self._open_dialog()

    def edit_record(self):
        record = self._selected()
        if record is None:
            QMessageBox.information(self, "Selecciona un registro", "Selecciona una fila para editar.")
            return
        self._open_dialog(record)

    def _open_dialog(self, record=None):
        with self.session_factory() as session:
            managed = session.merge(record) if record else None
            dialog = RecordDialog(self.module, session, managed, self)
            if dialog.exec() != QDialog.Accepted:
                return
            try:
                AdminService(session).save(self.module, dialog.values(), managed)
            except ValidationError as exc:
                logger.info("No se guardó %s: %s", self.module, exc)
                QMessageBox.warning(self, "Revisa la información", str(exc))
                return
            except Exception:
                logger.exception("Error inesperado al guardar en %s", self.module)
                QMessageBox.critical(self, "No se pudo guardar", "Ocurrió un problema al guardar. Revisa el registro de la aplicación.")
                return
        self.refresh()
        QMessageBox.information(self, "Guardado", "Los cambios se guardaron correctamente.")

    def delete_record(self):
        record = self._selected()
        if record is None:
            QMessageBox.information(self, "Selecciona un registro", "Selecciona una fila para eliminar.")
            return
        answer = QMessageBox.question(
            self, "Confirmar eliminación", "¿Estás seguro de que deseas eliminar este registro?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        with self.session_factory() as session:
            try:
                AdminService(session).delete(session.merge(record))
            except ValidationError:
                logger.info("No se eliminó un registro de %s por sus dependencias", self.module)
                QMessageBox.warning(self, "No se pudo eliminar", "No se puede eliminar porque este registro está siendo utilizado.")
                return
            except Exception:
                logger.exception("Error inesperado al eliminar en %s", self.module)
                QMessageBox.critical(self, "No se pudo eliminar", "Ocurrió un problema al eliminar. Revisa el registro de la aplicación.")
                return
        self.refresh()
        QMessageBox.information(self, "Eliminado", "El registro se eliminó correctamente.")
