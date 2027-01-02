import sys
from datetime import date

import pytest
from PySide6.QtCore import QDate, QTimer, Qt
from PySide6.QtGui import QColor, QDesktopServices, QPalette
from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QFileDialog, QMessageBox, QPushButton, QScrollArea
from sqlalchemy import select

from taller_bicicletas.models.entities import Bicicleta, Cliente, MarcaBicicleta, Mantenimiento, Tecnico, TipoBicicleta
from taller_bicicletas.pdf.pdf_service import PDFService
from taller_bicicletas.views.maintenance_pages import MaintenanceDialog, MaintenancePage
from taller_bicicletas.views.main_window import MainWindow
from taller_bicicletas.views.theme import APP_STYLESHEET, configure_application


def test_application_theme_overrides_dark_system_palette():
    app = QApplication.instance() or QApplication([])
    dark = QPalette()
    dark.setColor(QPalette.Window, QColor("#101010"))
    dark.setColor(QPalette.WindowText, QColor("#FFFFFF"))
    app.setPalette(dark)

    configure_application(app)

    assert app.palette().color(QPalette.Window).name() == "#f1f2f4"
    assert app.palette().color(QPalette.WindowText).name() == "#25272b"
    assert "QCheckBox::indicator:checked" in app.styleSheet()
    assert "image: url(" in app.styleSheet()
    assert 'image: url("' in app.styleSheet()
    assert "QDateEdit" in app.styleSheet()
    assert "QMessageBox" in app.styleSheet()
    assert not app.testAttribute(Qt.AA_DontUseNativeDialogs)
    message = QMessageBox()
    message.setStandardButtons(QMessageBox.Yes | QMessageBox.No | QMessageBox.Ok | QMessageBox.Cancel)
    assert {button.text().replace("&", "") for button in message.buttons()} == {"Sí", "No", "Aceptar", "Cancelar"}


def test_main_window_dialog_keeps_application_stylesheet(session_factory):
    app = QApplication.instance() or QApplication([])
    configure_application(app)
    window = MainWindow(session_factory)
    page = window.admin_pages["clientes"]

    def inspect_dialog():
        dialog = app.activeModalWidget()
        assert isinstance(dialog, QDialog)
        assert "__CHECKBOX_CHECKED_ICON__" not in app.styleSheet()
        assert "QCheckBox::indicator:checked" in app.styleSheet()
        dialog.reject()

    QTimer.singleShot(0, inspect_dialog)
    page.create_record()
    window.close()
    app.processEvents()


def test_maintenance_dialog_keeps_actions_outside_scroll_and_has_compact_size(session_factory):
    app = QApplication.instance() or QApplication([])
    configure_application(app)
    dialog = MaintenanceDialog(session_factory)

    assert dialog.findChild(QScrollArea, "maintenanceFormScroll") is dialog.form_scroll
    assert dialog.form_scroll.widget() is not dialog.button_box
    assert dialog.button_box.parentWidget() is dialog
    assert dialog.height() <= 590
    assert dialog.minimumHeight() <= 420
    assert dialog.entry.palette().color(QPalette.Base).name() == "#ffffff"
    dialog.close()
    app.processEvents()


def test_optional_date_filters_open_on_current_month_and_can_be_cleared(session_factory):
    app = QApplication.instance() or QApplication([])
    page = MaintenancePage(session_factory)
    report = MainWindow(session_factory).stack.widget(9)
    today = QDate.currentDate()
    for control in (page.from_date, page.to_date, report.start, report.end):
        assert control.date() == control.minimumDate()
        calendar = control.calendarWidget()
        assert (calendar.yearShown(), calendar.monthShown()) == (today.year(), today.month())
        control.setDate(today)
        control.setDate(control.minimumDate())
        assert control.date() == control.minimumDate()
    page.from_date.setDate(today)
    page.to_date.setDate(today)
    page.clear_dates_button.click()
    assert page.from_date.date() == page.from_date.minimumDate()
    assert page.to_date.date() == page.to_date.minimumDate()
    report.start.setDate(today)
    report.end.setDate(today)
    report.clear_filters()
    assert report.start.date() == report.start.minimumDate()
    assert report.end.date() == report.end.minimumDate()
    page.close()
    app.processEvents()


@pytest.fixture
def maintenance_data(session_factory):
    with session_factory() as session:
        client = Cliente(ced_cliente="101", nom_cliente="Ana Rojas", email_cliente="ana@test.co")
        technician = Tecnico(ced_tecnico="T-1", nom_tecnico="Marta Técnico")
        brand = MarcaBicicleta(nom_marca="KM0")
        kind = TipoBicicleta(nom_tipo="Montaña")
        session.add_all((client, technician, brand, kind))
        session.flush()
        bike = Bicicleta(ced_cliente=client.ced_cliente, id_tipo=kind.id_tipo, id_marca=brand.id_marca)
        session.add(bike)
        session.commit()
        return {"client": client.ced_cliente, "technician": technician.ced_tecnico, "bike": bike.id_bici}


def _capture_qt_slot_exceptions(monkeypatch):
    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda kind, value, tb: errors.append(value))
    return errors


def _fill_order(dialog, data, *, realized=False, invalid=False):
    dialog.client_id.setText(data["client"])
    dialog.find_client()
    dialog.bike.setCurrentIndex(dialog.bike.findData(data["bike"]))
    dialog.technician.setCurrentIndex(dialog.technician.findData(data["technician"]))
    dialog.kind.setText("" if invalid else "Preventivo")
    if realized:
        dialog.has_exit.setChecked(True)
        dialog.done_check.setChecked(True)


def _click_when_opened(app, callback):
    def poll():
        dialog = app.activeModalWidget()
        if isinstance(dialog, MaintenanceDialog):
            QTimer.singleShot(1000, dialog.reject)
            callback(dialog)
        else:
            QTimer.singleShot(10, poll)
    QTimer.singleShot(0, poll)


def test_clicking_save_persists_pending_order(session_factory, maintenance_data, monkeypatch):
    app = QApplication.instance() or QApplication([])
    errors = _capture_qt_slot_exceptions(monkeypatch)
    monkeypatch.setattr(QMessageBox, "information", lambda *_args, **_kwargs: QMessageBox.Ok)
    page = MaintenancePage(session_factory)
    _click_when_opened(app, lambda dialog: (_fill_order(dialog, maintenance_data), dialog.button_box.button(QDialogButtonBox.Save).click()))

    page._open()

    with session_factory() as session:
        order = session.scalar(select(Mantenimiento))
        assert order is not None and not order.se_realizo and order.fecha_salida is None
    assert errors == []
    page.close()


def test_clicking_save_persists_realized_order_with_exit_date(session_factory, maintenance_data, monkeypatch):
    app = QApplication.instance() or QApplication([])
    errors = _capture_qt_slot_exceptions(monkeypatch)
    monkeypatch.setattr(QMessageBox, "information", lambda *_args, **_kwargs: QMessageBox.Ok)
    page = MaintenancePage(session_factory)
    _click_when_opened(app, lambda dialog: (_fill_order(dialog, maintenance_data, realized=True), dialog.button_box.button(QDialogButtonBox.Save).click()))

    page._open()

    with session_factory() as session:
        order = session.scalar(select(Mantenimiento))
        assert order is not None and order.se_realizo
        assert order.fecha_salida == date.today()
    assert errors == []
    page.close()


def test_validation_error_keeps_dialog_open_and_cancel_button_closes_it(session_factory, maintenance_data, monkeypatch):
    app = QApplication.instance() or QApplication([])
    errors = _capture_qt_slot_exceptions(monkeypatch)
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *_args, **_kwargs: warnings.append(True))

    def save_invalid_then_cancel(dialog):
        _fill_order(dialog, maintenance_data, invalid=True)
        QTimer.singleShot(0, lambda: dialog.button_box.button(QDialogButtonBox.Cancel).click())
        dialog.button_box.button(QDialogButtonBox.Save).click()

    page = MaintenancePage(session_factory)
    _click_when_opened(app, save_invalid_then_cancel)

    page._open()

    with session_factory() as session:
        assert session.scalar(select(Mantenimiento)) is None
    assert warnings == [True]
    assert errors == []
    page.close()


def test_invalid_order_save_keeps_same_dialog_and_user_input(session_factory, monkeypatch):
    app = QApplication.instance() or QApplication([])
    page = MaintenancePage(session_factory)
    opened = []

    def fake_exec(dialog):
        opened.append(dialog)
        if len(opened) == 1:
            dialog.client_id.setText("entrada que debe conservarse")
            return QDialog.Accepted
        assert dialog.client_id.text() == "entrada que debe conservarse"
        return QDialog.Rejected

    monkeypatch.setattr(MaintenanceDialog, "exec", fake_exec)
    monkeypatch.setattr(QMessageBox, "warning", lambda *_args, **_kwargs: None)

    page._open()

    assert len(opened) == 2
    assert opened[0] is opened[1]
    assert opened[0].client_id.text() == "entrada que debe conservarse"
    page.close()
    app.processEvents()


@pytest.mark.parametrize("button_name,summary,preview", [
    ("save_pdf_button", False, False),
    ("summary_pdf_button", True, False),
    ("preview_pdf_button", False, True),
])
def test_clicking_each_maintenance_pdf_button(session_factory, maintenance_data, tmp_path, monkeypatch,
                                             button_name, summary, preview):
    app = QApplication.instance() or QApplication([])
    errors = _capture_qt_slot_exceptions(monkeypatch)
    monkeypatch.setattr(QMessageBox, "information", lambda *_args, **_kwargs: QMessageBox.Ok)
    monkeypatch.setattr(QMessageBox, "warning", lambda *_args, **_kwargs: QMessageBox.Ok)
    if preview:
        monkeypatch.setattr(QDesktopServices, "openUrl", lambda *_args, **_kwargs: True)
        monkeypatch.setattr(PDFService, "temporary_path", staticmethod(lambda _prefix: tmp_path / "preview.pdf"))
    else:
        path = tmp_path / ("informativo.pdf" if summary else "orden.pdf")
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_args, **_kwargs: (str(path), "Documento PDF (*.pdf)"))

    page = MaintenancePage(session_factory)
    _click_when_opened(app, lambda dialog: (_fill_order(dialog, maintenance_data), dialog.button_box.button(QDialogButtonBox.Save).click()))
    page._open()
    page.table.setCurrentCell(0, 0)

    getattr(page, button_name).click()

    expected = tmp_path / ("preview.pdf" if preview else "informativo.pdf" if summary else "orden.pdf")
    assert expected.is_file()
    assert errors == []
    page.close()


def test_clicking_available_buttons_across_all_screens_has_no_slot_exceptions(
    session_factory, tmp_path, monkeypatch
):
    app = QApplication.instance() or QApplication([])
    errors = _capture_qt_slot_exceptions(monkeypatch)
    monkeypatch.setattr(QDialog, "exec", lambda _dialog: QDialog.Rejected)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_args, **_kwargs: ("", ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_args, **_kwargs: ("", ""))
    monkeypatch.setattr(QMessageBox, "information", lambda *_args, **_kwargs: QMessageBox.Ok)
    monkeypatch.setattr(QMessageBox, "warning", lambda *_args, **_kwargs: QMessageBox.Ok)
    monkeypatch.setattr(QMessageBox, "critical", lambda *_args, **_kwargs: QMessageBox.Ok)
    monkeypatch.setattr(QMessageBox, "question", lambda *_args, **_kwargs: QMessageBox.No)
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda *_args, **_kwargs: True)

    engine = session_factory.kw["bind"]
    window = MainWindow(session_factory, engine, tmp_path / "backups")
    buttons = window.findChildren(QPushButton)
    assert buttons
    for button in buttons:
        if button.isEnabled():
            button.click()
    app.processEvents()

    assert errors == []
    window.close()
