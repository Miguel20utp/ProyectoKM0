"""Reglas de negocio y operaciones transaccionales para órdenes de servicio."""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy import String, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from taller_bicicletas.models.entities import (
    Bicicleta, Cliente, DetalleMantenimiento, Mantenimiento, Repuesto, Tecnico,
)


class MaintenanceValidationError(ValueError):
    """La orden contiene datos incompletos o inválidos."""


class MaintenanceService:
    def __init__(self, session: Session):
        self.session = session

    @staticmethod
    def _money(value, label):
        try:
            amount = Decimal(str(value))
        except (InvalidOperation, ValueError, TypeError):
            raise MaintenanceValidationError(f"El valor de {label} no es válido.")
        if not amount.is_finite() or amount < 0 or amount > Decimal("99999999.99") or amount.as_tuple().exponent < -2:
            raise MaintenanceValidationError(f"El valor de {label} debe ser no negativo y tener máximo dos decimales.")
        return amount

    @staticmethod
    def _quantity(value):
        """Accept whole quantities without silently truncating fractional values."""
        if isinstance(value, bool):
            raise MaintenanceValidationError("La cantidad de cada repuesto debe ser un entero positivo.")
        try:
            if isinstance(value, int):
                quantity = value
            elif isinstance(value, str) and value.strip().lstrip("+-").isdigit():
                quantity = int(value.strip())
            elif isinstance(value, Decimal) and value.is_finite() and value == value.to_integral_value():
                quantity = int(value)
            else:
                raise ValueError
        except (ValueError, TypeError, OverflowError):
            raise MaintenanceValidationError("La cantidad de cada repuesto debe ser un entero positivo.")
        if quantity <= 0:
            raise MaintenanceValidationError("La cantidad de cada repuesto debe ser un entero positivo.")
        return quantity

    def find_client(self, cedula):
        return self.session.get(Cliente, str(cedula).strip())

    def bikes_for_client(self, cedula):
        stmt = (select(Bicicleta).options(selectinload(Bicicleta.marca), selectinload(Bicicleta.tipo))
                .where(Bicicleta.ced_cliente == str(cedula).strip()).order_by(Bicicleta.id_bici))
        return list(self.session.scalars(stmt))

    def list_parts(self):
        return list(self.session.scalars(select(Repuesto).order_by(Repuesto.nom_repuesto)))

    def list(self, search="", status="Todos", date_from=None, date_to=None):
        stmt = (select(Mantenimiento).join(Mantenimiento.bicicleta).join(Bicicleta.cliente)
                .options(selectinload(Mantenimiento.bicicleta).selectinload(Bicicleta.cliente),
                         selectinload(Mantenimiento.bicicleta).selectinload(Bicicleta.marca),
                         selectinload(Mantenimiento.bicicleta).selectinload(Bicicleta.tipo),
                         selectinload(Mantenimiento.tecnico), selectinload(Mantenimiento.detalles).selectinload(DetalleMantenimiento.repuesto)))
        query = str(search or "").strip()
        if query:
            conditions = [Mantenimiento.num_orden.cast(String).ilike(f"%{query}%"), Cliente.ced_cliente.ilike(f"%{query}%"), Cliente.nom_cliente.ilike(f"%{query}%")]
            if query.isdigit():
                conditions.append(Cliente.ced_cliente == query)
            stmt = stmt.where(or_(*conditions))
        if status == "Pendiente":
            stmt = stmt.where(Mantenimiento.se_realizo.is_(False))
        elif status == "Realizado":
            stmt = stmt.where(Mantenimiento.se_realizo.is_(True))
        if date_from:
            stmt = stmt.where(Mantenimiento.fecha_entrada >= date_from)
        if date_to:
            stmt = stmt.where(Mantenimiento.fecha_entrada <= date_to)
        return list(self.session.scalars(stmt.order_by(Mantenimiento.num_orden.desc())))

    def save(self, values, parts, record=None):
        required = ("ced_cliente", "id_bici", "ced_tecnico", "tipo_mante", "fecha_entrada")
        if any(values.get(key) in (None, "") for key in required):
            raise MaintenanceValidationError("Completa cliente, bicicleta, técnico, tipo y fecha de entrada.")
        client = self.session.get(Cliente, str(values["ced_cliente"]).strip())
        bike = self.session.get(Bicicleta, values["id_bici"])
        technician = self.session.get(Tecnico, str(values["ced_tecnico"]).strip())
        if not client:
            raise MaintenanceValidationError("El cliente no existe. Regístralo primero en el módulo Clientes.")
        if not bike or bike.ced_cliente != client.ced_cliente:
            raise MaintenanceValidationError("Selecciona una bicicleta perteneciente al cliente.")
        if not technician:
            raise MaintenanceValidationError("Selecciona un técnico registrado.")
        start, end = values["fecha_entrada"], values.get("fecha_salida")
        if (not isinstance(start, date) or isinstance(start, datetime)
                or (end is not None and (not isinstance(end, date) or isinstance(end, datetime)))):
            raise MaintenanceValidationError("Ingresa fechas válidas.")
        done = values.get("se_realizo", False)
        if not isinstance(done, bool):
            raise MaintenanceValidationError("El estado de la orden no es válido.")
        if done and end is None:
            raise MaintenanceValidationError("Una orden realizada debe tener fecha de salida.")
        if not done and end is not None:
            raise MaintenanceValidationError("Una orden pendiente no debe tener fecha de salida.")
        if end is not None and end < start:
            raise MaintenanceValidationError("La fecha de salida no puede ser anterior a la fecha de entrada.")
        kind = str(values["tipo_mante"]).strip()
        if not kind:
            raise MaintenanceValidationError("El tipo de mantenimiento es obligatorio.")
        labor = self._money(values.get("valor_mano_obra", 0), "mano de obra")
        normalized = []
        seen_parts = set()
        for part in parts:
            try:
                raw_id = part["id_repuesto"]
                if isinstance(raw_id, bool):
                    raise ValueError
                part_id = int(raw_id)
            except (KeyError, TypeError, ValueError):
                raise MaintenanceValidationError("Revisa los repuestos y sus cantidades.")
            quantity = self._quantity(part.get("cantidad"))
            if part_id in seen_parts:
                raise MaintenanceValidationError("No repitas un repuesto en la misma orden.")
            seen_parts.add(part_id)
            if not self.session.get(Repuesto, part_id):
                raise MaintenanceValidationError("Uno de los repuestos ya no está registrado.")
            price = self._money(part.get("precio_cobrado"), "precio cobrado")
            normalized.append((part_id, quantity, price))
        total = labor + sum((qty * price for _, qty, price in normalized), Decimal("0.00"))
        if total > Decimal("99999999.99"):
            raise MaintenanceValidationError("El valor total excede el límite permitido de 99999999.99.")
        target = record or Mantenimiento()
        try:
            target.id_bici = bike.id_bici
            target.ced_tecnico = technician.ced_tecnico
            target.tipo_mante = kind
            target.observaciones = str(values.get("observaciones") or "").strip() or None
            target.fecha_entrada, target.fecha_salida = start, end
            target.se_realizo = done
            target.valor_mano_obra, target.valor_total = labor, total
            if record is None:
                self.session.add(target)
                self.session.flush()
            else:
                target.detalles.clear()
                self.session.flush()
            for part_id, quantity, price in normalized:
                target.detalles.append(DetalleMantenimiento(id_repuesto=part_id, cantidad=quantity, precio_cobrado=price))
            self.session.commit()
            return target
        except IntegrityError as exc:
            self.session.rollback()
            raise MaintenanceValidationError("No se pudo guardar la orden por un dato relacionado inválido.") from exc
        except Exception:
            self.session.rollback()
            raise

    def delete(self, record):
        try:
            self.session.delete(record)
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
