"""Operaciones y validaciones de los catálogos administrativos."""

import re
from decimal import Decimal, InvalidOperation

from sqlalchemy import String, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from taller_bicicletas.models.entities import Bicicleta, Cliente, MarcaBicicleta, Repuesto, Tecnico, TipoBicicleta


class ValidationError(ValueError):
    """Dato requerido o inválido para un registro administrativo."""


class AdminService:
    MODELS = {
        "clientes": Cliente, "tecnicos": Tecnico, "marcas": MarcaBicicleta,
        "tipos": TipoBicicleta, "repuestos": Repuesto, "bicicletas": Bicicleta,
    }

    def __init__(self, session: Session):
        self.session = session

    def list(self, module: str, search: str = "", filters: dict | None = None):
        model = self.MODELS[module]
        stmt = select(model)
        query = search.strip()
        if module == "clientes" and query:
            stmt = stmt.where((Cliente.ced_cliente.ilike(f"%{query}%")) | (Cliente.nom_cliente.ilike(f"%{query}%")))
        elif module == "tecnicos" and query:
            stmt = stmt.where((Tecnico.ced_tecnico.ilike(f"%{query}%")) | (Tecnico.nom_tecnico.ilike(f"%{query}%")) | (Tecnico.consecutivo.cast(String).ilike(f"%{query}%")))
        elif module in ("marcas", "tipos") and query:
            field = MarcaBicicleta.nom_marca if module == "marcas" else TipoBicicleta.nom_tipo
            stmt = stmt.where(field.ilike(f"%{query}%"))
        elif module == "repuestos" and query:
            stmt = stmt.where(Repuesto.nom_repuesto.ilike(f"%{query}%"))
        elif module == "bicicletas":
            stmt = stmt.join(Cliente).join(MarcaBicicleta).join(TipoBicicleta)
            if query:
                stmt = stmt.where(Cliente.ced_cliente.ilike(f"%{query}%"))
            filters = filters or {}
            for key, column in (("cliente", Bicicleta.ced_cliente), ("marca", Bicicleta.id_marca), ("tipo", Bicicleta.id_tipo)):
                if filters.get(key) is not None:
                    stmt = stmt.where(column == filters[key])
        return list(self.session.scalars(stmt.order_by(model.__table__.primary_key.columns.values()[0])))

    def choices(self, model):
        return list(self.session.scalars(select(model).order_by(next(iter(model.__table__.columns)).name)))

    def save(self, module: str, values: dict, record=None):
        model = self.MODELS[module]
        cleaned = dict(values)
        if module in ("clientes", "tecnicos", "marcas", "tipos", "repuestos"):
            required = {"clientes": ("ced_cliente", "nom_cliente", "email_cliente"), "tecnicos": ("ced_tecnico", "nom_tecnico"),
                        "marcas": ("nom_marca",), "tipos": ("nom_tipo",), "repuestos": ("nom_repuesto", "precio_unitario", "stock")}[module]
            for key in required:
                if cleaned.get(key) is None or str(cleaned[key]).strip() == "":
                    raise ValidationError("Completa todos los campos obligatorios.")
        if module == "clientes":
            email = str(cleaned["email_cliente"]).strip().lower()
            if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
                raise ValidationError("Ingresa un correo electrónico válido.")
            cleaned["email_cliente"] = email
            for key in ("ced_cliente", "nom_cliente", "cel_cliente"):
                if cleaned.get(key) is not None: cleaned[key] = str(cleaned[key]).strip() or None
        if module == "tecnicos":
            for key in ("ced_tecnico", "nom_tecnico"): cleaned[key] = str(cleaned[key]).strip()
            cleaned.pop("consecutivo", None)
        if module in ("marcas", "tipos", "repuestos"):
            key = {"marcas": "nom_marca", "tipos": "nom_tipo", "repuestos": "nom_repuesto"}[module]
            cleaned[key] = str(cleaned[key]).strip()
        if module == "repuestos":
            try:
                price = Decimal(str(cleaned["precio_unitario"]))
                stock = int(cleaned["stock"])
            except (InvalidOperation, ValueError, TypeError):
                raise ValidationError("Precio y existencias deben ser valores numéricos válidos.")
            if not price.is_finite() or price < 0 or price > Decimal("99999999.99") or price.as_tuple().exponent < -2:
                raise ValidationError("El precio debe ser no negativo y tener máximo dos decimales.")
            if stock < 0:
                raise ValidationError("Las existencias no pueden ser negativas.")
            cleaned.update(precio_unitario=price, stock=stock)
        if module == "bicicletas":
            for key in ("ced_cliente", "id_tipo", "id_marca"):
                if not cleaned.get(key): raise ValidationError("Selecciona el cliente, tipo y marca.")
            cleaned["col_bici"] = str(cleaned.get("col_bici") or "").strip() or None
        target = record or model()
        for key, value in cleaned.items():
            if key != ("consecutivo" if module == "tecnicos" else "__never__"):
                setattr(target, key, value)
        try:
            self.session.add(target)
            self.session.commit()
            return target
        except IntegrityError as exc:
            self.session.rollback()
            raise ValidationError("No se pudo guardar: el dato está duplicado o tiene registros relacionados.") from exc

    def delete(self, record):
        try:
            self.session.delete(record)
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise ValidationError("No se puede eliminar porque el registro tiene dependencias.") from exc
