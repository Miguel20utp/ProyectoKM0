from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from taller_bicicletas.models.entities import Bicicleta, Cliente, MarcaBicicleta, Mantenimiento, Repuesto, Tecnico, TipoBicicleta
from taller_bicicletas.services.admin_service import AdminService, ValidationError
from taller_bicicletas.services.database_service import initialize_storage


@pytest.fixture
def session_factory(tmp_path):
    engine = initialize_storage(tmp_path / "admin.sqlite3")
    from taller_bicicletas.database.session import make_session_factory
    factory = make_session_factory(engine)
    yield factory
    engine.dispose()


def test_all_modules_create_query_search_edit_and_delete(session_factory):
    with session_factory() as session:
        service = AdminService(session)
        client = service.save("clientes", {"ced_cliente": "1001", "nom_cliente": "Ana Rojas", "cel_cliente": "3001234567", "email_cliente": "ana@example.com"})
        technician = service.save("tecnicos", {"ced_tecnico": "T-1", "nom_tecnico": "Luis Pérez"})
        brand = service.save("marcas", {"nom_marca": "Rueda Azul"})
        kind = service.save("tipos", {"nom_tipo": "Montaña"})
        part = service.save("repuestos", {"nom_repuesto": "Cadena", "precio_unitario": "45.90", "stock": 4})
        bike = service.save("bicicletas", {"ced_cliente": client.ced_cliente, "id_tipo": kind.id_tipo, "id_marca": brand.id_marca, "col_bici": "Verde"})
        assert [x.ced_cliente for x in service.list("clientes", "Ana")] == ["1001"]
        assert [x.ced_tecnico for x in service.list("tecnicos", str(technician.consecutivo))] == ["T-1"]
        assert service.list("marcas", "azul")[0].id_marca == brand.id_marca
        assert service.list("tipos", "mont")[0].id_tipo == kind.id_tipo
        assert service.list("repuestos", "cadena")[0].precio_unitario == Decimal("45.90")
        assert service.list("bicicletas", "1001", {"marca": brand.id_marca})[0].id_bici == bike.id_bici
        service.save("clientes", {"ced_cliente": "1001", "nom_cliente": "Ana María Rojas", "cel_cliente": "3001234567", "email_cliente": "ana@example.com"}, client)
        service.save("tecnicos", {"ced_tecnico": "T-1", "nom_tecnico": "Luis M."}, technician)
        service.save("marcas", {"nom_marca": "Rueda Verde"}, brand)
        service.save("tipos", {"nom_tipo": "Ruta"}, kind)
        service.save("repuestos", {"nom_repuesto": "Cadena", "precio_unitario": "48.25", "stock": 10}, part)
        service.save("bicicletas", {"ced_cliente": "1001", "id_tipo": kind.id_tipo, "id_marca": brand.id_marca, "col_bici": "Rojo"}, bike)
        assert session.get(Cliente, "1001").nom_cliente == "Ana María Rojas"
        assert session.get(Repuesto, part.id_repuesto).stock == 10
        for record in (bike, part, kind, brand, technician, session.get(Cliente, "1001")):
            service.delete(record)
        assert session.scalar(select(Cliente)) is None


def test_validation_duplicates_and_relationship_restrictions(session_factory):
    with session_factory() as session:
        service = AdminService(session)
        with pytest.raises(ValidationError):
            service.save("clientes", {"ced_cliente": "1", "nom_cliente": "Test", "email_cliente": "correo-invalido"})
        client = service.save("clientes", {"ced_cliente": "1", "nom_cliente": "Test", "email_cliente": "test@example.com"})
        with pytest.raises(ValidationError):
            service.save("clientes", {"ced_cliente": "2", "nom_cliente": "Test 2", "email_cliente": "test@example.com"})
        brand = service.save("marcas", {"nom_marca": "Única"})
        with pytest.raises(ValidationError):
            service.save("marcas", {"nom_marca": "Única"})
        kind = service.save("tipos", {"nom_tipo": "Ciudad"})
        bike = service.save("bicicletas", {"ced_cliente": client.ced_cliente, "id_tipo": kind.id_tipo, "id_marca": brand.id_marca})
        with pytest.raises(ValidationError): service.delete(client)
        with pytest.raises(ValidationError): service.delete(brand)
        with pytest.raises(ValidationError): service.save("repuestos", {"nom_repuesto": "Freno", "precio_unitario": "-1", "stock": 1})
        with pytest.raises(ValidationError): service.save("repuestos", {"nom_repuesto": "Freno", "precio_unitario": "10", "stock": -1})
        service.delete(bike)
        service.delete(kind); service.delete(brand); service.delete(client)


def test_database_constraints_and_persistence_after_reopen(session_factory, tmp_path):
    with session_factory() as session:
        session.add(Cliente(ced_cliente="77", nom_cliente="Persistente", email_cliente="p@example.com")); session.commit()
    with session_factory() as session:
        assert session.get(Cliente, "77").nom_cliente == "Persistente"
        session.add(Repuesto(nom_repuesto="Inválido", precio_unitario=Decimal("-1"), stock=2))
        with pytest.raises(IntegrityError): session.commit()
        session.rollback()
