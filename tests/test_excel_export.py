from datetime import date
from decimal import Decimal

import pytest
from openpyxl import load_workbook
from sqlalchemy import func, select

from taller_bicicletas.exports.excel_export_service import ExcelExportError, ExcelExportService
from taller_bicicletas.models.entities import (
    Bicicleta, Cliente, DetalleMantenimiento, MarcaBicicleta, Mantenimiento,
    Repuesto, Tecnico, TipoBicicleta,
)


@pytest.fixture
def populated_factory(session_factory):
    with session_factory() as session:
        customer = Cliente(ced_cliente="100", nom_cliente="Ana Rueda", cel_cliente="300123", email_cliente="ana@example.com")
        mechanic = Tecnico(ced_tecnico="200", nom_tecnico="Luis Técnico")
        brand = MarcaBicicleta(nom_marca="KM Marca")
        kind = TipoBicicleta(nom_tipo="Montaña")
        part = Repuesto(nom_repuesto="Cadena", precio_unitario=Decimal("12500.50"), stock=7)
        session.add_all([customer, mechanic, brand, kind, part])
        session.flush()
        bike = Bicicleta(ced_cliente=customer.ced_cliente, id_tipo=kind.id_tipo, id_marca=brand.id_marca, col_bici="Azul")
        session.add(bike)
        session.flush()
        order = Mantenimiento(id_bici=bike.id_bici, ced_tecnico=mechanic.ced_tecnico, tipo_mante="Ajuste", observaciones="Revisión general", fecha_entrada=date(2026, 2, 3), fecha_salida=date(2026, 2, 4), se_realizo=True, valor_mano_obra=Decimal("30000.00"), valor_total=Decimal("42500.50"))
        session.add(order)
        session.flush()
        session.add(DetalleMantenimiento(num_orden=order.num_orden, id_repuesto=part.id_repuesto, cantidad=2, precio_cobrado=Decimal("12500.50")))
        session.commit()
    return session_factory


@pytest.mark.parametrize("module,sheet,headers", [
    ("clientes", "Clientes", ["Cédula", "Nombre", "Celular", "Correo electrónico"]),
    ("tecnicos", "Técnicos", ["Cédula", "Consecutivo", "Nombre"]),
    ("marcas", "Marcas", ["ID", "Nombre de la marca"]),
    ("tipos", "Tipos de bicicleta", ["ID", "Nombre del tipo"]),
    ("repuestos", "Repuestos", ["ID", "Nombre", "Precio unitario", "Existencias"]),
    ("bicicletas", "Bicicletas", ["ID de bicicleta", "Cédula del cliente", "Nombre del cliente", "Tipo de bicicleta", "Marca", "Color"]),
    ("mantenimientos", "Órdenes de mantenimiento", ["Número de orden", "Bicicleta", "Cliente", "Técnico", "Tipo de mantenimiento", "Observaciones", "Fecha de entrada", "Fecha de salida", "Estado de realización", "Valor de mano de obra", "Valor total"]),
    ("detalles", "Detalles de mantenimiento", ["ID del detalle", "Número de orden", "Bicicleta", "Cliente", "Repuesto", "Cantidad", "Precio cobrado"]),
])
def test_exports_each_entity_with_expected_headers_and_record(populated_factory, tmp_path, module, sheet, headers):
    path = ExcelExportService.export(populated_factory(), tmp_path / f"{module}.xlsx", module)
    ws = load_workbook(path, data_only=True).active
    assert ws.title == sheet
    assert [cell.value for cell in ws[1]] == headers
    assert ws.max_row == 2
    assert ws.freeze_panes == "A2"
    assert ws.auto_filter.ref
    assert len(ws.tables) == 1


def test_descriptive_relations_dates_money_and_general_workbook(populated_factory, tmp_path):
    path = ExcelExportService.export(populated_factory(), tmp_path / "general.xlsx")
    wb = load_workbook(path, data_only=True)
    assert wb.sheetnames == list(ExcelExportService.MODULES.values())
    bike = wb["Bicicletas"].cell(2, 3).value
    assert bike == "Ana Rueda"
    orders = wb["Órdenes de mantenimiento"]
    assert orders.cell(2, 3).value == "Ana Rueda"
    assert orders.cell(2, 4).value == "Luis Técnico"
    assert orders.cell(2, 7).number_format == "dd/mm/yyyy"
    assert orders.cell(2, 10).number_format == "#,##0.00"
    detail = wb["Detalles de mantenimiento"]
    assert detail.cell(2, 5).value == "Cadena"
    assert detail.cell(2, 4).value == "Ana Rueda"
    assert detail.cell(2, 7).number_format == "#,##0.00"


def test_empty_database_exports_all_sheets_with_headers(session_factory, tmp_path):
    path = ExcelExportService.export(session_factory(), tmp_path / "vacio.xlsx")
    wb = load_workbook(path)
    assert len(wb.sheetnames) == 8
    for ws in wb:
        assert ws.max_row == 1
        assert ws.freeze_panes == "A2"
        assert ws.auto_filter.ref
        assert not ws.tables


def test_existing_destination_requires_explicit_overwrite(populated_factory, tmp_path):
    path = tmp_path / "datos.xlsx"
    path.write_bytes(b"contenido previo")
    with pytest.raises(ExcelExportError, match="ya existe"):
        ExcelExportService.export(populated_factory(), path, "clientes")
    ExcelExportService.export(populated_factory(), path, "clientes", overwrite=True)
    assert load_workbook(path).sheetnames == ["Clientes"]


def test_write_error_is_readable(populated_factory, tmp_path):
    blocker = tmp_path / "archivo"
    blocker.write_text("no es una carpeta")
    with pytest.raises(ExcelExportError, match="No se pudo guardar"):
        ExcelExportService.export(populated_factory(), blocker / "datos.xlsx", "clientes")


def test_export_does_not_modify_database(populated_factory, tmp_path):
    # Compare persisted entity counts before and after the read-only export.
    with populated_factory() as session:
        before = [session.scalar(select(func.count()).select_from(model)) for model in (Cliente, Tecnico, MarcaBicicleta, TipoBicicleta, Repuesto, Bicicleta, Mantenimiento, DetalleMantenimiento)]
    ExcelExportService.export(populated_factory(), tmp_path / "lectura.xlsx")
    with populated_factory() as session:
        after = [session.scalar(select(func.count()).select_from(model)) for model in (Cliente, Tecnico, MarcaBicicleta, TipoBicicleta, Repuesto, Bicicleta, Mantenimiento, DetalleMantenimiento)]
    assert after == before
