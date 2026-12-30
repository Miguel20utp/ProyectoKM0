"""Interfaz de usuario para crear, revisar y restaurar respaldos."""

import logging
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from taller_bicicletas.backups.backup_service import BackupError, BackupService

logger = logging.getLogger(__name__)


class BackupPage(QWidget):
    def __init__(self, engine, backup_dir: Path, parent=None):
        super().__init__(parent)
        self.service = BackupService(engine, backup_dir)
        self.backup_dir = Path(backup_dir)
        self.setObjectName("content")
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(12)
        title = QLabel("Respaldos de KM0"); title.setObjectName("title"); root.addWidget(title)
        subtitle = QLabel("Crea copias de seguridad y recupera la información guardada del taller."); subtitle.setObjectName("subtitle"); root.addWidget(subtitle)

        panel = QFrame(); panel.setObjectName("panel")
        panel_layout = QVBoxLayout(panel); panel_layout.setContentsMargins(16, 12, 16, 12)
        self.database_status = QLabel(f"Base de datos: {self.service.database_path}")
        self.folder_status = QLabel(f"Carpeta de respaldos: {self.backup_dir.resolve()}")
        self.latest_status = QLabel("Último respaldo: todavía no hay respaldos")
        self.count_status = QLabel("Respaldos disponibles: 0")
        for label in (self.database_status, self.folder_status, self.latest_status, self.count_status):
            label.setWordWrap(True); panel_layout.addWidget(label)
        root.addWidget(panel)

        actions = QHBoxLayout()
        self.create_button = QPushButton("Crear respaldo"); self.create_button.setObjectName("primary"); self.create_button.clicked.connect(self.create_backup)
        self.restore_button = QPushButton("Restaurar respaldo seleccionado"); self.restore_button.setObjectName("danger"); self.restore_button.clicked.connect(self.restore_selected)
        self.refresh_button = QPushButton("Actualizar listado"); self.refresh_button.setObjectName("secondary"); self.refresh_button.clicked.connect(self.refresh)
        self.open_button = QPushButton("Abrir carpeta de respaldos"); self.open_button.setObjectName("secondary"); self.open_button.clicked.connect(self.open_folder)
        for button in (self.create_button, self.restore_button, self.refresh_button, self.open_button): actions.addWidget(button)
        actions.addStretch(1); root.addLayout(actions)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(("Nombre", "Fecha", "Tamaño", "Estado"))
        self.table.setAlternatingRowColors(True); self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows); self.table.setSelectionMode(QTableWidget.SingleSelection)
        root.addWidget(self.table, 1)
        self.refresh()

    def _set_busy(self, busy: bool) -> None:
        for button in (self.create_button, self.restore_button, self.refresh_button, self.open_button):
            button.setEnabled(not busy)

    def refresh(self) -> None:
        try:
            backups = self.service.list_backups()
        except Exception:
            logger.exception("No se pudo consultar la carpeta de respaldos")
            QMessageBox.warning(self, "No se pudo actualizar", "No fue posible consultar los respaldos. Revisa los permisos de la carpeta.")
            return
        self.table.setRowCount(len(backups))
        for row, item in enumerate(backups):
            values = (item.path.name, item.created_at.strftime("%d/%m/%Y %H:%M:%S"),
                      f"{item.size / (1024 * 1024):.2f} MB", "Listo para restaurar")
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if column == 0: cell.setData(32, str(item.path))
                self.table.setItem(row, column, cell)
        self.table.resizeColumnsToContents()
        self.count_status.setText(f"Respaldos disponibles: {len(backups)}")
        self.latest_status.setText(
            f"Último respaldo: {backups[0].created_at.strftime('%d/%m/%Y %H:%M:%S')}" if backups
            else "Último respaldo: todavía no hay respaldos"
        )

    def create_backup(self) -> None:
        self._set_busy(True)
        try:
            self.service.create_backup()
            self.refresh()
            QMessageBox.information(self, "Respaldo creado", "El respaldo se creó correctamente.")
        except BackupError as exc:
            logger.warning("No se pudo crear el respaldo en %s", self.backup_dir, exc_info=True)
            QMessageBox.warning(self, "No se pudo crear el respaldo", str(exc))
        finally:
            self._set_busy(False)

    def restore_selected(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Selecciona un respaldo", "Selecciona primero el respaldo que deseas restaurar.")
            return
        path = Path(self.table.item(row, 0).data(32))
        try:
            self.service.validate(path)
        except BackupError as exc:
            QMessageBox.warning(self, "Respaldo no disponible", str(exc))
            self.refresh()
            return
        answer = QMessageBox.question(
            self, "Confirmar restauración",
            "Esta operación reemplazará la información actual del taller por la información guardada en el respaldo seleccionado. Antes de continuar se creará una copia de seguridad de los datos actuales.\n\n"
            "Cierra antes cualquier otra aplicación o script que tenga abierta la base de datos. KM0 no puede bloquear herramientas externas; una escritura externa durante la restauración podría no quedar ni en la base restaurada ni en la copia de seguridad. ¿Deseas continuar?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        self._set_busy(True)
        try:
            self.service.restore(path, confirmed=True)
            self.refresh()
            QMessageBox.information(self, "Restauración terminada", "La información del taller se restauró correctamente.")
        except BackupError as exc:
            logger.exception("No se pudo restaurar la base de datos")
            QMessageBox.critical(self, "No se pudo restaurar", str(exc))
        finally:
            self._set_busy(False)

    def open_folder(self) -> None:
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.backup_dir.resolve()))):
            QMessageBox.warning(self, "No se pudo abrir la carpeta", f"Puedes encontrar los respaldos en:\n{self.backup_dir.resolve()}")
