from datetime import date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy import event

from taller_bicicletas.models.entities import Bicicleta, Cliente, DetalleMantenimiento, Mantenimiento, Repuesto, Tecnico, TipoBicicleta, MarcaBicicleta
from taller_bicicletas.services.maintenance_service import MaintenanceService, MaintenanceValidationError


@pytest.fixture
def workshop(session_factory):
    with session_factory() as session:
        client = Cliente(ced_cliente="101", nom_cliente="Ana Rojas", cel_cliente="3001112233", email_cliente="ana@test.co")
        other = Cliente(ced_cliente="202", nom_cliente="Luis Díaz", email_cliente="luis@test.co")
        tech = Tecnico(ced_tecnico="T-1", nom_tecnico="Marta Técnico")
        kind = TipoBicicleta(nom_tipo="Montaña")
        brand = MarcaBicicleta(nom_marca="KM0")
        session.add_all((client, other, tech, kind, brand)); session.flush()
        bike = Bicicleta(ced_cliente=client.ced_cliente, id_tipo=kind.id_tipo, id_marca=brand.id_marca, col_bici="Roja")
        wrong_bike = Bicicleta(ced_cliente=other.ced_cliente, id_tipo=kind.id_tipo, id_marca=brand.id_marca)
        parts = [Repuesto(nom_repuesto="Cadena", precio_unitario=Decimal("40.00"), stock=8), Repuesto(nom_repuesto="Pastillas", precio_unitario=Decimal("12.50"), stock=3)]
        session.add_all((bike, wrong_bike, *parts)); session.commit()
        yield {"client": client.ced_cliente, "other": other.ced_cliente, "tech": tech.ced_tecnico, "bike": bike.id_bici, "wrong_bike": wrong_bike.id_bici, "parts": [p.id_repuesto for p in parts]}


def values(data, **changes):
    result = {"ced_cliente": data["client"], "id_bici": data["bike"], "ced_tecnico": data["tech"], "tipo_mante": "Preventivo", "observaciones": "Ajuste general", "fecha_entrada": date(2026, 2, 1), "fecha_salida": None, "se_realizo": False, "valor_mano_obra": Decimal("25.00")}
    result.update(changes)
    return result


def test_register_order_details_total_and_stock_unchanged(session_factory, workshop):
    with session_factory() as session:
        service = MaintenanceService(session)
        order = service.save(values(workshop), [{"id_repuesto": workshop["parts"][0], "cantidad": 2, "precio_cobrado": "50.00"}, {"id_repuesto": workshop["parts"][1], "cantidad": 1, "precio_cobrado": "15.25"}])
        assert order.bicicleta.ced_cliente == workshop["client"]
        assert order.ced_tecnico == workshop["tech"]
        assert order.se_realizo is False
        assert [detail.cantidad for detail in order.detalles] == [2, 1]
        assert order.valor_total == Decimal("140.25")
        assert session.get(Repuesto, workshop["parts"][0]).stock == 8


def test_edit_replaces_details_recalculates_and_delete_cascades(session_factory, workshop):
    with session_factory() as session:
        service = MaintenanceService(session)
        order = service.save(values(workshop), [{"id_repuesto": workshop["parts"][0], "cantidad": 1, "precio_cobrado": 10}])
        updated = service.save(values(workshop, valor_mano_obra="30.00", se_realizo=True, fecha_salida=date(2026, 2, 2)), [{"id_repuesto": workshop["parts"][1], "cantidad": 3, "precio_cobrado": "11.00"}], order)
        assert updated.valor_total == Decimal("63.00")
        assert updated.se_realizo is True
        assert len(updated.detalles) == 1 and updated.detalles[0].id_repuesto == workshop["parts"][1]
        order_id = updated.num_orden
        service.delete(updated)
        assert session.scalar(select(func.count()).select_from(DetalleMantenimiento).where(DetalleMantenimiento.num_orden == order_id)) == 0
        assert all(session.get(Repuesto, part_id) is not None for part_id in workshop["parts"])


@pytest.mark.parametrize("parts", [[{"id_repuesto": 1, "cantidad": 0, "precio_cobrado": 1}], [{"id_repuesto": 1, "cantidad": 1, "precio_cobrado": -1}]])
def test_reject_invalid_quantity_and_price(session_factory, workshop, parts):
    with session_factory() as session, pytest.raises(MaintenanceValidationError):
        MaintenanceService(session).save(values(workshop), parts)
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Mantenimiento)) == 0


@pytest.mark.parametrize("quantity", [1.5, Decimal("1.5"), "1.5", 0, -1, "0", "-2"])
def test_reject_non_integer_zero_and_negative_quantities(session_factory, workshop, quantity):
    with session_factory() as session, pytest.raises(MaintenanceValidationError):
        MaintenanceService(session).save(values(workshop), [
            {"id_repuesto": workshop["parts"][0], "cantidad": quantity, "precio_cobrado": "10.00"}
        ])
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Mantenimiento)) == 0
        assert session.scalar(select(func.count()).select_from(DetalleMantenimiento)) == 0


def test_reject_duplicate_parts_without_partial_order(session_factory, workshop):
    repeated = {"id_repuesto": workshop["parts"][0], "cantidad": 1, "precio_cobrado": "10.00"}
    with session_factory() as session, pytest.raises(MaintenanceValidationError, match="repitas"):
        MaintenanceService(session).save(values(workshop), [repeated, dict(repeated, cantidad=2)])
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Mantenimiento)) == 0
        assert session.scalar(select(func.count()).select_from(DetalleMantenimiento)) == 0


@pytest.mark.parametrize("changes, message", [
    ({"se_realizo": True}, "realizada"),
    ({"fecha_salida": date(2026, 2, 2)}, "pendiente"),
    ({"fecha_entrada": "2026-02-01"}, "fechas válidas"),
    ({"fecha_entrada": datetime(2026, 2, 1)}, "fechas válidas"),
])
def test_reject_incoherent_status_and_invalid_dates(session_factory, workshop, changes, message):
    with session_factory() as session, pytest.raises(MaintenanceValidationError, match=message):
        MaintenanceService(session).save(values(workshop, **changes), [])
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Mantenimiento)) == 0


@pytest.mark.parametrize("changes, parts", [
    ({"valor_mano_obra": "1.001"}, []),
    ({}, [{"id_repuesto": 1, "cantidad": 1, "precio_cobrado": "1.001"}]),
    ({"valor_mano_obra": "99999999.99"}, [{"id_repuesto": 1, "cantidad": 1, "precio_cobrado": "0.01"}]),
])
def test_reject_money_outside_numeric_10_2(session_factory, workshop, changes, parts):
    if parts:
        parts[0]["id_repuesto"] = workshop["parts"][0]
    with session_factory() as session, pytest.raises(MaintenanceValidationError):
        MaintenanceService(session).save(values(workshop, **changes), parts)
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Mantenimiento)) == 0
        assert session.scalar(select(func.count()).select_from(DetalleMantenimiento)) == 0


def test_reject_foreign_client_bike_and_invalid_dates(session_factory, workshop):
    with session_factory() as session:
        service = MaintenanceService(session)
        with pytest.raises(MaintenanceValidationError, match="perteneciente"):
            service.save(values(workshop, id_bici=workshop["wrong_bike"]), [])
        with pytest.raises(MaintenanceValidationError, match="fecha de salida"):
            service.save(values(workshop, fecha_salida=date(2026, 1, 31)), [])
        with pytest.raises(MaintenanceValidationError, match="obligatorio"):
            service.save(values(workshop, tipo_mante="  "), [])


def test_search_status_and_date_filters(session_factory, workshop):
    with session_factory() as session:
        service = MaintenanceService(session)
        pending = service.save(values(workshop), [])
        done = service.save(values(workshop, fecha_entrada=date(2026, 3, 1), fecha_salida=date(2026, 3, 1), se_realizo=True), [])
        assert [o.num_orden for o in service.list("Ana")] == [done.num_orden, pending.num_orden]
        assert [o.num_orden for o in service.list("101", "Pendiente")] == [pending.num_orden]
        assert [o.num_orden for o in service.list("", "Todos", date(2026, 3, 1), date(2026, 3, 1))] == [done.num_orden]


def test_client_lookup_and_bikes_are_scoped(session_factory, workshop):
    with session_factory() as session:
        service = MaintenanceService(session)
        assert service.find_client(workshop["client"]).nom_cliente == "Ana Rojas"
        assert [bike.id_bici for bike in service.bikes_for_client(workshop["client"])] == [workshop["bike"]]


def test_detail_failure_rolls_back_entire_order(session_factory, workshop):
    def fail_insert(_mapper, _connection, _target):
        raise RuntimeError("fallo simulado al guardar detalle")

    event.listen(DetalleMantenimiento, "before_insert", fail_insert)
    try:
        with session_factory() as session, pytest.raises(RuntimeError, match="fallo simulado"):
            MaintenanceService(session).save(values(workshop), [{"id_repuesto": workshop["parts"][0], "cantidad": 1, "precio_cobrado": 10}])
    finally:
        event.remove(DetalleMantenimiento, "before_insert", fail_insert)
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Mantenimiento)) == 0
        assert session.scalar(select(func.count()).select_from(DetalleMantenimiento)) == 0


def test_edit_detail_failure_restores_persisted_order_and_details(session_factory, workshop):
    with session_factory() as session:
        existing = MaintenanceService(session).save(values(workshop), [
            {"id_repuesto": workshop["parts"][0], "cantidad": 2, "precio_cobrado": "10.00"}
        ])
        order_id = existing.num_orden

    def fail_insert(_mapper, _connection, _target):
        raise RuntimeError("fallo simulado al reemplazar detalle")

    event.listen(DetalleMantenimiento, "before_insert", fail_insert)
    try:
        with session_factory() as session, pytest.raises(RuntimeError, match="reemplazar detalle"):
            order = session.get(Mantenimiento, order_id)
            MaintenanceService(session).save(values(workshop, valor_mano_obra="99.00"), [
                {"id_repuesto": workshop["parts"][1], "cantidad": 1, "precio_cobrado": "5.00"}
            ], order)
    finally:
        event.remove(DetalleMantenimiento, "before_insert", fail_insert)

    with session_factory() as session:
        persisted = session.get(Mantenimiento, order_id)
        assert persisted.valor_total == Decimal("45.00")
        assert len(persisted.detalles) == 1
        assert persisted.detalles[0].id_repuesto == workshop["parts"][0]
        assert persisted.detalles[0].cantidad == 2
