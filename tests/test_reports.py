from datetime import date
from decimal import Decimal

import pytest
from openpyxl import load_workbook
from sqlalchemy import func, select

from taller_bicicletas.exports.excel_export_service import ExcelExportService
from taller_bicicletas.models.entities import (
    Bicicleta, Cliente, DetalleMantenimiento, MarcaBicicleta, Mantenimiento,
    Repuesto, Tecnico, TipoBicicleta,
)
from taller_bicicletas.reports.report_service import ReportService, ReportValidationError


@pytest.fixture
def report_data(session_factory):
    with session_factory() as s:
        c1 = Cliente(ced_cliente="101", nom_cliente="Ana Rueda", cel_cliente="300", email_cliente="ana@ejemplo.co")
        c2 = Cliente(ced_cliente="102", nom_cliente="Beto", email_cliente="beto@ejemplo.co")
        t1 = Tecnico(ced_tecnico="201", consecutivo=1, nom_tecnico="Luis")
        t2 = Tecnico(ced_tecnico="202", consecutivo=2, nom_tecnico="Sin órdenes")
        brand = MarcaBicicleta(nom_marca="KM")
        kind = TipoBicicleta(nom_tipo="Montaña")
        part = Repuesto(nom_repuesto="Cadena", precio_unitario=Decimal("12500.50"), stock=7)
        s.add_all([c1, c2, t1, t2, brand, kind, part]); s.flush()
        b1 = Bicicleta(ced_cliente="101", id_tipo=kind.id_tipo, id_marca=brand.id_marca, col_bici="Azul")
        b2 = Bicicleta(ced_cliente="102", id_tipo=kind.id_tipo, id_marca=brand.id_marca)
        s.add_all([b1, b2]); s.flush()
        o1 = Mantenimiento(id_bici=b1.id_bici, ced_tecnico="201", tipo_mante="Ajuste", fecha_entrada=date(2026, 1, 10), fecha_salida=date(2026, 1, 11), se_realizo=True, valor_mano_obra=Decimal("30000.00"), valor_total=Decimal("55001.00"))
        o2 = Mantenimiento(id_bici=b1.id_bici, ced_tecnico="201", tipo_mante="Frenos", fecha_entrada=date(2026, 2, 3), se_realizo=False, valor_mano_obra=Decimal("10000.00"), valor_total=Decimal("10000.00"))
        s.add_all([o1, o2]); s.flush()
        s.add_all([DetalleMantenimiento(num_orden=o1.num_orden, id_repuesto=part.id_repuesto, cantidad=2, precio_cobrado=Decimal("12500.50")), DetalleMantenimiento(num_orden=o1.num_orden, id_repuesto=part.id_repuesto, cantidad=1, precio_cobrado=Decimal("10000.00"))])
        s.commit()
    return session_factory


def test_client_report_counts_bikes_and_orders_without_duplication(report_data):
    with report_data() as s:
        rows, _ = ReportService(s).run("clientes", {"busqueda": "101"})
    assert rows == [("101", "Ana Rueda", "300", "ana@ejemplo.co", 1, 2)]


def test_bike_report_filters_and_counts_maintenance(report_data):
    with report_data() as s:
        rows, _ = ReportService(s).run("bicicletas", {"cliente": "101", "marca": 1, "tipo": 1})
    assert rows[0][1:] == ("Ana Rueda", "Montaña", "KM", "Azul", 2)


def test_maintenance_filters_by_dates_client_technician_status_and_kind(report_data):
    with report_data() as s:
        rows, _ = ReportService(s).run("mantenimientos", {"fecha_desde": date(2026, 2, 1), "fecha_hasta": date(2026, 2, 28), "cliente": "101", "tecnico": "201", "estado": "pendiente", "tipo_mante": "Frenos"})
    assert len(rows) == 1 and rows[0][4] == "Frenos" and rows[0][7] == "Pendiente"


def test_invalid_date_range_is_rejected(report_data):
    with report_data() as s, pytest.raises(ReportValidationError):
        ReportService(s).run("mantenimientos", {"fecha_desde": date(2026, 3, 1), "fecha_hasta": date(2026, 2, 1)})


def test_technician_activity_includes_idle_technician_and_decimal_labor(report_data):
    with report_data() as s:
        rows, _ = ReportService(s).run("tecnicos", {"fecha_desde": date(2026, 1, 1), "fecha_hasta": date(2026, 1, 31)})
    assert rows[0][2:] == (1, 1, 0, Decimal("30000.00"))
    assert rows[1][2:] == (0, 0, 0, Decimal("0.00"))


def test_parts_distinguish_current_stock_from_historical_details(report_data):
    with report_data() as s:
        rows, _ = ReportService(s).run("repuestos")
    assert rows == [("Cadena", Decimal("12500.50"), 7, 3, Decimal("35001.00"))]


def test_financial_values_are_decimal_and_not_duplicated_by_multiple_details(report_data):
    with report_data() as s:
        rows, _ = ReportService(s).run("financiero")
    assert rows == [(2, Decimal("40000.00"), Decimal("65001.00"), Decimal("32500.50"), Decimal("55001.00"), Decimal("10000.00"))]


def test_empty_reports_and_read_only_behavior(session_factory):
    with session_factory() as s:
        for report in ReportService.REPORTS:
            rows, _ = ReportService(s).run(report)
            assert rows == [] or (report == "financiero" and rows[0][0] == 0)
        assert ReportService(s).overview()["ordenes"] == 0


def test_report_export_uses_provided_filtered_rows_and_filter_reference(report_data, tmp_path):
    with report_data() as s:
        rows, _ = ReportService(s).run("mantenimientos", {"estado": "pendiente"})
    path = ExcelExportService.export_report(tmp_path / "filtrado.xlsx", "Mantenimientos", ("Orden", "Cliente", "Bicicleta", "Técnico", "Tipo", "Entrada", "Salida", "Estado", "Mano", "Total"), rows, filters={"estado": "Pendiente"}, money_columns=(9, 10), date_columns=(6, 7))
    book = load_workbook(path, data_only=True)
    assert book.sheetnames == ["Mantenimientos", "Filtros"]
    assert book["Mantenimientos"].max_row == 2 and book["Mantenimientos"]["H2"].value == "Pendiente"
    assert book["Filtros"]["B2"].value == "Pendiente"


def test_reports_do_not_modify_database(report_data):
    models = (Cliente, Tecnico, MarcaBicicleta, TipoBicicleta, Repuesto, Bicicleta, Mantenimiento, DetalleMantenimiento)
    with report_data() as s:
        before = [s.scalar(select(func.count()).select_from(model)) for model in models]
        for report in ReportService.REPORTS: ReportService(s).run(report)
        after = [s.scalar(select(func.count()).select_from(model)) for model in models]
    assert after == before

