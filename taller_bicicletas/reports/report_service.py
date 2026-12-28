"""Consultas de solo lectura para los reportes del taller."""

from datetime import date
from decimal import Decimal

from sqlalchemy import Integer, case, func, select
from sqlalchemy.orm import Session, joinedload

from taller_bicicletas.models.entities import (
    Bicicleta, Cliente, DetalleMantenimiento, MarcaBicicleta, Mantenimiento,
    Repuesto, Tecnico, TipoBicicleta,
)


class ReportValidationError(ValueError):
    """Filtros no válidos para consultar reportes."""


class ReportService:
    REPORTS = {
        "clientes": "Clientes", "bicicletas": "Bicicletas",
        "mantenimientos": "Mantenimientos", "tecnicos": "Actividad por técnico",
        "repuestos": "Repuestos", "financiero": "Resumen financiero",
    }

    def __init__(self, session: Session):
        self.session = session

    @staticmethod
    def _dates(filters):
        start, end = filters.get("fecha_desde"), filters.get("fecha_hasta")
        if start and (not isinstance(start, date)):
            raise ReportValidationError("La fecha inicial no es válida.")
        if end and (not isinstance(end, date)):
            raise ReportValidationError("La fecha final no es válida.")
        if start and end and start > end:
            raise ReportValidationError("La fecha inicial no puede ser posterior a la fecha final.")
        return start, end

    def choices(self):
        return {
            "clientes": list(self.session.scalars(select(Cliente).order_by(Cliente.nom_cliente))),
            "tecnicos": list(self.session.scalars(select(Tecnico).order_by(Tecnico.nom_tecnico))),
            "marcas": list(self.session.scalars(select(MarcaBicicleta).order_by(MarcaBicicleta.nom_marca))),
            "tipos": list(self.session.scalars(select(TipoBicicleta).order_by(TipoBicicleta.nom_tipo))),
        }

    def run(self, report, filters=None):
        if report not in self.REPORTS:
            raise ReportValidationError("Selecciona un reporte válido.")
        filters = filters or {}
        start, end = self._dates(filters)
        if report == "clientes":
            return self._clients(filters)
        if report == "bicicletas":
            return self._bikes(filters)
        if report == "repuestos":
            return self._parts(filters)
        if report == "tecnicos":
            return self._technicians(start, end)
        orders = self._orders(filters, start, end, report == "financiero")
        return orders if report == "mantenimientos" else self._financial(orders)

    def _clients(self, filters):
        query = select(Cliente).order_by(Cliente.nom_cliente)
        text = str(filters.get("busqueda") or "").strip()
        if text:
            query = query.where((Cliente.nom_cliente.ilike(f"%{text}%")) | (Cliente.ced_cliente.ilike(f"%{text}%")))
        clients = list(self.session.scalars(query))
        if not clients:
            return [], {}
        ids = [x.ced_cliente for x in clients]
        bike_counts = dict(self.session.execute(select(Bicicleta.ced_cliente, func.count(Bicicleta.id_bici)).where(Bicicleta.ced_cliente.in_(ids)).group_by(Bicicleta.ced_cliente)).all())
        order_counts = dict(self.session.execute(select(Bicicleta.ced_cliente, func.count(Mantenimiento.num_orden)).join(Mantenimiento, Mantenimiento.id_bici == Bicicleta.id_bici).where(Bicicleta.ced_cliente.in_(ids)).group_by(Bicicleta.ced_cliente)).all())
        rows = [(x.ced_cliente, x.nom_cliente, x.cel_cliente, x.email_cliente, bike_counts.get(x.ced_cliente, 0), order_counts.get(x.ced_cliente, 0)) for x in clients]
        return rows, {}

    def _bikes(self, filters):
        query = select(Bicicleta, Cliente.nom_cliente, TipoBicicleta.nom_tipo, MarcaBicicleta.nom_marca).join(Cliente).join(TipoBicicleta).join(MarcaBicicleta).order_by(Bicicleta.id_bici)
        for key, column in (("cliente", Bicicleta.ced_cliente), ("marca", Bicicleta.id_marca), ("tipo", Bicicleta.id_tipo)):
            if filters.get(key) is not None:
                query = query.where(column == filters[key])
        records = self.session.execute(query).all()
        ids = [x[0].id_bici for x in records]
        counts = dict(self.session.execute(select(Mantenimiento.id_bici, func.count(Mantenimiento.num_orden)).where(Mantenimiento.id_bici.in_(ids)).group_by(Mantenimiento.id_bici)).all()) if ids else {}
        return [(bike.id_bici, customer, kind, brand, bike.col_bici, counts.get(bike.id_bici, 0)) for bike, customer, kind, brand in records], {}

    def _order_query(self, filters, start, end):
        query = select(Mantenimiento).options(joinedload(Mantenimiento.bicicleta).joinedload(Bicicleta.cliente), joinedload(Mantenimiento.bicicleta).joinedload(Bicicleta.marca), joinedload(Mantenimiento.bicicleta).joinedload(Bicicleta.tipo), joinedload(Mantenimiento.tecnico)).join(Mantenimiento.bicicleta).join(Bicicleta.cliente).order_by(Mantenimiento.num_orden)
        if start:
            query = query.where(Mantenimiento.fecha_entrada >= start)
        if end:
            query = query.where(Mantenimiento.fecha_entrada <= end)
        if filters.get("cliente"):
            query = query.where(Bicicleta.ced_cliente == filters["cliente"])
        if filters.get("tecnico"):
            query = query.where(Mantenimiento.ced_tecnico == filters["tecnico"])
        if filters.get("estado") == "realizado":
            query = query.where(Mantenimiento.se_realizo.is_(True))
        elif filters.get("estado") == "pendiente":
            query = query.where(Mantenimiento.se_realizo.is_(False))
        if filters.get("tipo_mante"):
            query = query.where(Mantenimiento.tipo_mante == filters["tipo_mante"])
        return query

    def _orders(self, filters, start, end, financial=False):
        orders = list(self.session.scalars(self._order_query(filters, start, end)))
        if financial:
            return orders
        return [(o.num_orden, o.bicicleta.cliente.nom_cliente, f"#{o.bicicleta.id_bici}", o.tecnico.nom_tecnico, o.tipo_mante, o.fecha_entrada, o.fecha_salida, "Realizado" if o.se_realizo else "Pendiente", o.valor_mano_obra or Decimal("0.00"), o.valor_total or Decimal("0.00")) for o in orders], {"ordenes": len(orders)}

    def _technicians(self, start, end):
        query = select(Tecnico).order_by(Tecnico.consecutivo)
        technicians = list(self.session.scalars(query))
        rows = []
        for tech in technicians:
            order_query = select(func.count(Mantenimiento.num_orden), func.coalesce(func.sum(Mantenimiento.se_realizo.cast(Integer)), 0), func.coalesce(func.sum(case((Mantenimiento.se_realizo.is_(True), Mantenimiento.valor_mano_obra), else_=0)), 0)).where(Mantenimiento.ced_tecnico == tech.ced_tecnico)
            if start:
                order_query = order_query.where(Mantenimiento.fecha_entrada >= start)
            if end:
                order_query = order_query.where(Mantenimiento.fecha_entrada <= end)
            total, done, labor = self.session.execute(order_query).one()
            rows.append((tech.nom_tecnico, tech.consecutivo, total, done, total - done, Decimal(str(labor or 0))))
        return rows, {"ordenes": sum(x[2] for x in rows)}

    def _parts(self, filters):
        query = select(Repuesto).order_by(Repuesto.nom_repuesto)
        if filters.get("busqueda"):
            query = query.where(Repuesto.nom_repuesto.ilike(f"%{filters['busqueda'].strip()}%"))
        parts = list(self.session.scalars(query))
        ids = [x.id_repuesto for x in parts]
        aggregated = {part_id: (quantity, amount) for part_id, quantity, amount in self.session.execute(select(DetalleMantenimiento.id_repuesto, func.sum(DetalleMantenimiento.cantidad), func.sum(DetalleMantenimiento.cantidad * DetalleMantenimiento.precio_cobrado)).where(DetalleMantenimiento.id_repuesto.in_(ids)).group_by(DetalleMantenimiento.id_repuesto)).all()} if ids else {}
        return [(p.nom_repuesto, p.precio_unitario, p.stock, int((aggregated.get(p.id_repuesto) or (0, 0))[0] or 0), Decimal(str((aggregated.get(p.id_repuesto) or (0, 0))[1] or 0))) for p in parts], {}

    @staticmethod
    def _financial(orders):
        labor = sum((o.valor_mano_obra or Decimal("0.00") for o in orders), Decimal("0.00"))
        total = sum((o.valor_total or Decimal("0.00") for o in orders), Decimal("0.00"))
        done = sum((o.valor_total or Decimal("0.00") for o in orders if o.se_realizo), Decimal("0.00"))
        pending = sum((o.valor_total or Decimal("0.00") for o in orders if not o.se_realizo), Decimal("0.00"))
        average = total / len(orders) if orders else Decimal("0.00")
        return [(len(orders), labor, total, average, done, pending)], {"aclaracion": "Valores registrados en órdenes; no representan pagos recibidos."}

    def overview(self):
        total, done, amount = self.session.execute(select(func.count(Mantenimiento.num_orden), func.coalesce(func.sum(Mantenimiento.se_realizo.cast(Integer)), 0), func.coalesce(func.sum(Mantenimiento.valor_total), 0))).one()
        customers = self.session.scalar(select(func.count()).select_from(Cliente)) or 0
        bikes = self.session.scalar(select(func.count()).select_from(Bicicleta)) or 0
        months = self.session.execute(select(func.strftime("%Y-%m", Mantenimiento.fecha_entrada), func.count()).group_by(func.strftime("%Y-%m", Mantenimiento.fecha_entrada)).order_by(func.strftime("%Y-%m", Mantenimiento.fecha_entrada))).all()
        kinds = self.session.execute(select(Mantenimiento.tipo_mante, func.count()).group_by(Mantenimiento.tipo_mante).order_by(func.count().desc(), Mantenimiento.tipo_mante).limit(6)).all()
        return {"ordenes": total, "realizadas": done, "pendientes": total-done, "valor": Decimal(str(amount or 0)), "clientes": customers, "bicicletas": bikes, "meses": months, "tipos": kinds}

