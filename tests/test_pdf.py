from datetime import date
from decimal import Decimal

import pytest
from pypdf import PdfReader
from sqlalchemy import func, select
from PySide6.QtWidgets import QApplication

from taller_bicicletas.models.entities import (
    Bicicleta, Cliente, DetalleMantenimiento, MarcaBicicleta, Mantenimiento,
    Repuesto, Tecnico, TipoBicicleta,
)
from taller_bicicletas.pdf.pdf_service import PDFExportError, PDFService
from taller_bicicletas.views.main_window import MainWindow
from taller_bicicletas.views.maintenance_pages import MaintenancePage
from taller_bicicletas.views.report_pages import HEADERS, ReportPage
from taller_bicicletas.reports.report_service import ReportService


@pytest.fixture
def pdf_order(session_factory):
    with session_factory() as session:
        client = Cliente(ced_cliente="9001", nom_cliente="Lucía Muñoz", cel_cliente="3001234567", email_cliente="lucia@example.co")
        technician = Tecnico(ced_tecnico="T-9", nom_tecnico="Ángela Peña")
        brand = MarcaBicicleta(nom_marca="Bicicletas Ñandú")
        kind = TipoBicicleta(nom_tipo="Montaña")
        part1 = Repuesto(nom_repuesto="Cadena de transmisión", precio_unitario=Decimal("20000.00"), stock=4)
        part2 = Repuesto(nom_repuesto="Pastillas", precio_unitario=Decimal("9500.00"), stock=2)
        session.add_all((client, technician, brand, kind, part1, part2)); session.flush()
        bike = Bicicleta(ced_cliente=client.ced_cliente, id_tipo=kind.id_tipo, id_marca=brand.id_marca, col_bici="Azul añil")
        session.add(bike); session.flush()
        order = Mantenimiento(id_bici=bike.id_bici, ced_tecnico=technician.ced_tecnico,
                              tipo_mante="Revisión y ajuste", observaciones="Piñón y freno: revisión; dueño pidió ñapa no incluida.",
                              fecha_entrada=date(2026, 12, 1), fecha_salida=date(2026, 12, 2), se_realizo=True,
                              valor_mano_obra=Decimal("30000.00"), valor_total=Decimal("89500.00"))
        session.add(order); session.flush()
        session.add_all((DetalleMantenimiento(num_orden=order.num_orden, id_repuesto=part1.id_repuesto, cantidad=2, precio_cobrado=Decimal("20000.00")),
                         DetalleMantenimiento(num_orden=order.num_orden, id_repuesto=part2.id_repuesto, cantidad=2, precio_cobrado=Decimal("9500.00"))))
        session.commit()
        return order.num_orden


def pdf_text(path):
    return "\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)


def test_order_pdf_contains_real_relationships_parts_signatures_and_official_total(session_factory, pdf_order, tmp_path):
    path = tmp_path / "orden.pdf"
    with session_factory() as session:
        before = {model.__tablename__: session.scalar(select(func.count()).select_from(model)) for model in (Cliente, Tecnico, Bicicleta, Repuesto, Mantenimiento, DetalleMantenimiento)}
        snapshot = session.execute(select(Mantenimiento.valor_mano_obra, Mantenimiento.valor_total, Mantenimiento.fecha_entrada, Mantenimiento.se_realizo).where(Mantenimiento.num_orden == pdf_order)).one()
        stock_before = list(session.scalars(select(Repuesto.stock).order_by(Repuesto.id_repuesto)))
        result = PDFService(session).order_pdf(pdf_order, path)
        after = {model.__tablename__: session.scalar(select(func.count()).select_from(model)) for model in (Cliente, Tecnico, Bicicleta, Repuesto, Mantenimiento, DetalleMantenimiento)}
        assert session.execute(select(Mantenimiento.valor_mano_obra, Mantenimiento.valor_total, Mantenimiento.fecha_entrada, Mantenimiento.se_realizo).where(Mantenimiento.num_orden == pdf_order)).one() == snapshot
        assert list(session.scalars(select(Repuesto.stock).order_by(Repuesto.id_repuesto))) == stock_before
    text = pdf_text(result)
    assert before == after
    for value in ("ORDEN DE SERVICIO", "Lucía Muñoz", "9001", "3001234567", "lucia@example.co", "Bicicletas Ñandú", "Montaña", "Azul añil", "Ángela Peña", "Revisión y ajuste", "Cadena de transmisión", "Pastillas", "$ 40,000.00", "$ 19,000.00", "$ 30,000.00", "$ 59,000.00", "$ 89,500.00", "Firma del cliente", "Firma del técnico", "Página 1"):
        assert value in text


def test_informative_receipt_is_labeled_and_contains_summary(session_factory, pdf_order, tmp_path):
    with session_factory() as session:
        path = PDFService(session).order_pdf(pdf_order, tmp_path / "resumen", summary=True)
    text = pdf_text(path)
    assert "COMPROBANTE INFORMATIVO DE" in text and "MANTENIMIENTO" in text
    assert "Trabajo registrado" in text and "Piñón y freno" in text
    assert "No constituye factura ni comprobante de pago" in text
    assert "$ 89,500.00" in text


def test_order_with_no_parts_and_optional_fields_and_historical_total(session_factory, tmp_path):
    with session_factory() as session:
        client = Cliente(ced_cliente="x", nom_cliente="Cliente sin correo", cel_cliente=None, email_cliente="")
        technician = Tecnico(ced_tecnico="t", nom_tecnico="Técnico")
        brand = MarcaBicicleta(nom_marca="Marca")
        kind = TipoBicicleta(nom_tipo="Tipo")
        session.add_all((client, technician, brand, kind)); session.flush()
        bike = Bicicleta(ced_cliente="x", id_tipo=kind.id_tipo, id_marca=brand.id_marca, col_bici=None)
        session.add(bike); session.flush()
        order = Mantenimiento(id_bici=bike.id_bici, ced_tecnico="t", tipo_mante="Ajuste", fecha_entrada=date(2026, 1, 1), se_realizo=False,
                              valor_mano_obra=Decimal("10.00"), valor_total=Decimal("12.00"))
        session.add(order); session.commit(); number = order.num_orden
        path = PDFService(session).order_pdf(number, tmp_path / "sin_repuestos.pdf")
    text = pdf_text(path)
    assert "Sin repuestos registrados" in text and "Cliente sin correo" in text
    assert "Sin observaciones" not in text and "—" in text
    assert "$ 12.00" in text and "$ 2.00" in text  # Ajuste visible; el total almacenado sigue siendo oficial.


def test_report_pdf_preserves_given_filtered_rows_formats_and_repeats_pages(tmp_path):
    rows = [(i, "José Ñúñez", "#1", "Técnico", "Servicio con texto largo " * 3,
             date(2026, 3, 4), None, "Pendiente", Decimal("12500.50"), Decimal("22500.50")) for i in range(1, 100)]
    path = PDFService.report_pdf(tmp_path / "report.pdf", "Mantenimientos", HEADERS["mantenimientos"], rows,
                                 filters={"Estado": "Pendiente", "Cliente": "José Ñúñez"}, money_columns=(8, 9), date_columns=(5, 6))
    reader = PdfReader(str(path)); text = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert len(reader.pages) >= 3
    assert all("N.º orden" in (page.extract_text() or "") for page in reader.pages)
    assert "José Ñúñez" in text and "04/03/2026" in text and "$ 12,500.50" in text
    assert "Estado: Pendiente" in text and "Cliente: José Ñúñez" in text
    assert "99" in text


def test_all_report_types_can_be_rendered_as_pdf(tmp_path):
    for report, title in ReportService.REPORTS.items():
        path = PDFService.report_pdf(tmp_path / f"{report}.pdf", title, HEADERS[report], [], filters={})
        text = pdf_text(path)
        assert title in text and "Sin resultados" in text


def test_pdf_write_errors_and_existing_file_are_reported(tmp_path):
    existing = tmp_path / "existing.pdf"; existing.write_bytes(b"original")
    with pytest.raises(PDFExportError, match="ya existe"):
        PDFService.report_pdf(existing, "Clientes", HEADERS["clientes"], [])
    assert existing.read_bytes() == b"original"
    parent = tmp_path / "file"; parent.write_text("x")
    with pytest.raises(PDFExportError, match="No se pudo guardar"):
        PDFService.report_pdf(parent / "bad.pdf", "Clientes", HEADERS["clientes"], [])


def test_pdf_actions_are_integrated_in_navigation(tmp_path):
    app = QApplication.instance() or QApplication([])
    from taller_bicicletas.database.session import make_engine, make_session_factory, initialize_database
    engine = make_engine(database_path=tmp_path / "navigation.sqlite3")
    initialize_database(engine)
    window = MainWindow(make_session_factory(engine))
    maintenance = window.stack.widget(7); reports = window.stack.widget(9)
    assert isinstance(maintenance, MaintenancePage) and isinstance(reports, ReportPage)
    assert maintenance.preview_pdf_button.text() == "Vista previa / imprimir PDF"
    assert maintenance.summary_pdf_button.text() == "Comprobante informativo"
    assert reports.pdf_button.text() == "Guardar reporte en PDF"
    assert reports.print_button.text() == "Vista previa / imprimir PDF"
    window.close(); engine.dispose(); app.processEvents()
