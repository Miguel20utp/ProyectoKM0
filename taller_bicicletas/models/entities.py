"""Entidades correspondientes al modelo relacional aprobado."""

from datetime import date
from decimal import Decimal
from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Integer, Numeric, String, Text, event, select, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from taller_bicicletas.database.base import Base


class Cliente(Base):
    __tablename__ = "cliente"
    ced_cliente: Mapped[str] = mapped_column(String(20), primary_key=True)
    nom_cliente: Mapped[str] = mapped_column(String(100), nullable=False)
    cel_cliente: Mapped[str | None] = mapped_column(String(20))
    email_cliente: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    bicicletas: Mapped[list["Bicicleta"]] = relationship(back_populates="cliente")


class Tecnico(Base):
    __tablename__ = "tecnico"
    ced_tecnico: Mapped[str] = mapped_column(String(20), primary_key=True)
    consecutivo: Mapped[int] = mapped_column(Integer, nullable=False, unique=True, autoincrement=True)
    nom_tecnico: Mapped[str] = mapped_column(String(100), nullable=False)
    mantenimientos: Mapped[list["Mantenimiento"]] = relationship(back_populates="tecnico")


@event.listens_for(Tecnico, "before_insert")
def asignar_consecutivo_tecnico(_mapper, connection, tecnico: Tecnico) -> None:
    """Emula SERIAL para el consecutivo único que no es clave primaria en SQLite."""
    if tecnico.consecutivo is None:
        siguiente = connection.execute(select(func.coalesce(func.max(Tecnico.consecutivo), 0) + 1)).scalar_one()
        tecnico.consecutivo = siguiente


class TipoBicicleta(Base):
    __tablename__ = "tipo_bicicleta"
    id_tipo: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nom_tipo: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)


class MarcaBicicleta(Base):
    __tablename__ = "marca_bicicleta"
    id_marca: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nom_marca: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)


class Bicicleta(Base):
    __tablename__ = "bicicleta"
    id_bici: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ced_cliente: Mapped[str] = mapped_column(ForeignKey("cliente.ced_cliente", onupdate="CASCADE", ondelete="RESTRICT"), nullable=False)
    id_tipo: Mapped[int] = mapped_column(ForeignKey("tipo_bicicleta.id_tipo", ondelete="RESTRICT"), nullable=False)
    id_marca: Mapped[int] = mapped_column(ForeignKey("marca_bicicleta.id_marca", ondelete="RESTRICT"), nullable=False)
    col_bici: Mapped[str | None] = mapped_column(String(30))
    cliente: Mapped[Cliente] = relationship(back_populates="bicicletas")
    tipo: Mapped["TipoBicicleta"] = relationship()
    marca: Mapped["MarcaBicicleta"] = relationship()
    mantenimientos: Mapped[list["Mantenimiento"]] = relationship(back_populates="bicicleta")


class Repuesto(Base):
    __tablename__ = "repuesto"
    __table_args__ = (CheckConstraint("precio_unitario >= 0", name="precio_no_negativo"), CheckConstraint("stock >= 0", name="stock_no_negativo"))
    id_repuesto: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nom_repuesto: Mapped[str] = mapped_column(String(100), nullable=False)
    precio_unitario: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    stock: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Mantenimiento(Base):
    __tablename__ = "mantenimiento"
    __table_args__ = (CheckConstraint("valor_mano_obra >= 0", name="mano_obra_no_negativa"), CheckConstraint("valor_total >= 0", name="total_no_negativo"))
    num_orden: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_bici: Mapped[int] = mapped_column(ForeignKey("bicicleta.id_bici", ondelete="RESTRICT"), nullable=False)
    ced_tecnico: Mapped[str] = mapped_column(ForeignKey("tecnico.ced_tecnico", onupdate="CASCADE", ondelete="RESTRICT"), nullable=False)
    tipo_mante: Mapped[str] = mapped_column(String(50), nullable=False)
    observaciones: Mapped[str | None] = mapped_column(Text)
    fecha_entrada: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    fecha_salida: Mapped[date | None] = mapped_column(Date)
    se_realizo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    valor_mano_obra: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0"))
    valor_total: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0"))
    bicicleta: Mapped[Bicicleta] = relationship(back_populates="mantenimientos")
    tecnico: Mapped[Tecnico] = relationship(back_populates="mantenimientos")
    detalles: Mapped[list["DetalleMantenimiento"]] = relationship(back_populates="mantenimiento", cascade="all, delete-orphan")


class DetalleMantenimiento(Base):
    __tablename__ = "detalle_mantenimiento"
    __table_args__ = (CheckConstraint("cantidad > 0", name="cantidad_positiva"), CheckConstraint("precio_cobrado >= 0", name="precio_no_negativo"))
    id_detalle: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    num_orden: Mapped[int] = mapped_column(ForeignKey("mantenimiento.num_orden", ondelete="CASCADE"), nullable=False)
    id_repuesto: Mapped[int] = mapped_column(ForeignKey("repuesto.id_repuesto", ondelete="RESTRICT"), nullable=False)
    cantidad: Mapped[int] = mapped_column(Integer, nullable=False)
    precio_cobrado: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    mantenimiento: Mapped[Mantenimiento] = relationship(back_populates="detalles")
    repuesto: Mapped[Repuesto] = relationship()
