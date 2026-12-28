"""Exportación de catálogos y mantenimientos a libros Excel de solo lectura."""

from dataclasses import dataclass
from pathlib import Path
import re
import unicodedata

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from taller_bicicletas.models.entities import (
    Bicicleta, Cliente, DetalleMantenimiento, MarcaBicicleta, Mantenimiento,
    Repuesto, Tecnico, TipoBicicleta,
)


@dataclass(frozen=True)
class SheetData:
    name: str
    headers: tuple[str, ...]
    rows: tuple[tuple, ...]
    money_columns: tuple[int, ...] = ()
    date_columns: tuple[int, ...] = ()


class ExcelExportError(Exception):
    """Error entendible al generar un archivo de exportación."""


class ExcelExportService:
    MODULES = {
        "clientes": "Clientes", "tecnicos": "Técnicos", "marcas": "Marcas",
        "tipos": "Tipos de bicicleta", "repuestos": "Repuestos",
        "bicicletas": "Bicicletas", "mantenimientos": "Órdenes de mantenimiento",
        "detalles": "Detalles de mantenimiento",
    }

    def __init__(self, session: Session):
        self.session = session

    def collect(self) -> dict[str, SheetData]:
        """Lee las ocho entidades con consultas acotadas, sin escribir en SQLite."""
        clientes = list(self.session.scalars(select(Cliente).order_by(Cliente.ced_cliente)))
        tecnicos = list(self.session.scalars(select(Tecnico).order_by(Tecnico.consecutivo)))
        marcas = list(self.session.scalars(select(MarcaBicicleta).order_by(MarcaBicicleta.id_marca)))
        tipos = list(self.session.scalars(select(TipoBicicleta).order_by(TipoBicicleta.id_tipo)))
        repuestos = list(self.session.scalars(select(Repuesto).order_by(Repuesto.id_repuesto)))
        bicicletas = list(self.session.scalars(select(Bicicleta).options(
            joinedload(Bicicleta.cliente), joinedload(Bicicleta.tipo), joinedload(Bicicleta.marca)
        ).order_by(Bicicleta.id_bici)))
        ordenes = list(self.session.scalars(select(Mantenimiento).options(
            joinedload(Mantenimiento.bicicleta).joinedload(Bicicleta.cliente),
            joinedload(Mantenimiento.tecnico),
        ).order_by(Mantenimiento.num_orden)))
        detalles = list(self.session.scalars(select(DetalleMantenimiento).options(
            joinedload(DetalleMantenimiento.repuesto),
            joinedload(DetalleMantenimiento.mantenimiento).joinedload(Mantenimiento.bicicleta).joinedload(Bicicleta.cliente),
        ).order_by(DetalleMantenimiento.id_detalle)))

        return {
            "clientes": SheetData("Clientes", ("Cédula", "Nombre", "Celular", "Correo electrónico"), tuple((x.ced_cliente, x.nom_cliente, x.cel_cliente, x.email_cliente) for x in clientes)),
            "tecnicos": SheetData("Técnicos", ("Cédula", "Consecutivo", "Nombre"), tuple((x.ced_tecnico, x.consecutivo, x.nom_tecnico) for x in tecnicos)),
            "marcas": SheetData("Marcas", ("ID", "Nombre de la marca"), tuple((x.id_marca, x.nom_marca) for x in marcas)),
            "tipos": SheetData("Tipos de bicicleta", ("ID", "Nombre del tipo"), tuple((x.id_tipo, x.nom_tipo) for x in tipos)),
            "repuestos": SheetData("Repuestos", ("ID", "Nombre", "Precio unitario", "Existencias"), tuple((x.id_repuesto, x.nom_repuesto, x.precio_unitario, x.stock) for x in repuestos), (3,)),
            "bicicletas": SheetData("Bicicletas", ("ID de bicicleta", "Cédula del cliente", "Nombre del cliente", "Tipo de bicicleta", "Marca", "Color"), tuple((x.id_bici, x.ced_cliente, x.cliente.nom_cliente, x.tipo.nom_tipo, x.marca.nom_marca, x.col_bici) for x in bicicletas)),
            "mantenimientos": SheetData("Órdenes de mantenimiento", ("Número de orden", "Bicicleta", "Cliente", "Técnico", "Tipo de mantenimiento", "Observaciones", "Fecha de entrada", "Fecha de salida", "Estado de realización", "Valor de mano de obra", "Valor total"), tuple((x.num_orden, f"#{x.bicicleta.id_bici} - {x.bicicleta.marca.nom_marca} {x.bicicleta.tipo.nom_tipo}", x.bicicleta.cliente.nom_cliente, x.tecnico.nom_tecnico, x.tipo_mante, x.observaciones, x.fecha_entrada, x.fecha_salida, "Realizada" if x.se_realizo else "Pendiente", x.valor_mano_obra, x.valor_total) for x in ordenes), (10, 11), (7, 8)),
            "detalles": SheetData("Detalles de mantenimiento", ("ID del detalle", "Número de orden", "Bicicleta", "Cliente", "Repuesto", "Cantidad", "Precio cobrado"), tuple((x.id_detalle, x.num_orden, f"#{x.mantenimiento.bicicleta.id_bici}", x.mantenimiento.bicicleta.cliente.nom_cliente, x.repuesto.nom_repuesto, x.cantidad, x.precio_cobrado) for x in detalles), (7,)),
        }

    @classmethod
    def export(cls, session: Session, path: str | Path, module: str | None = None, *, overwrite: bool = False) -> Path:
        if module is not None and module not in cls.MODULES:
            raise ExcelExportError("Selecciona un tipo de información válido.")
        destination = Path(path)
        if destination.suffix.lower() != ".xlsx":
            destination = destination.with_suffix(".xlsx")
        if destination.exists() and not overwrite:
            raise ExcelExportError("El archivo ya existe. Elige otro nombre para evitar sobrescribirlo.")
        try:
            all_data = cls(session).collect()
            selected = {module: all_data[module]} if module else all_data
            wb = Workbook()
            wb.remove(wb.active)
            for data in selected.values():
                cls._add_sheet(wb, data)
            destination.parent.mkdir(parents=True, exist_ok=True)
            wb.save(destination)
            return destination
        except ExcelExportError:
            raise
        except (OSError, PermissionError) as exc:
            raise ExcelExportError("No se pudo guardar el archivo. Revisa los permisos o cierra el archivo si está abierto en Excel.") from exc
        except Exception as exc:
            raise ExcelExportError("No se pudo generar el archivo Excel. Comprueba la base de datos y vuelve a intentarlo.") from exc

    @classmethod
    def export_report(cls, path: str | Path, name: str, headers, rows, *, filters=None, money_columns=(), date_columns=(), overwrite=False) -> Path:
        """Exporta las filas ya consultadas en pantalla sin volver a consultar SQLite."""
        destination = Path(path)
        if destination.suffix.lower() != ".xlsx":
            destination = destination.with_suffix(".xlsx")
        if destination.exists() and not overwrite:
            raise ExcelExportError("El archivo ya existe. Elige otro nombre para evitar sobrescribirlo.")
        data = SheetData(name[:31], tuple(headers), tuple(tuple(row) for row in rows), tuple(money_columns), tuple(date_columns))
        try:
            wb = Workbook()
            ws = wb.active
            ws.title = data.name
            cls._add_sheet(wb, data, active=ws)
            if filters:
                info = wb.create_sheet("Filtros")
                info.append(("Filtro", "Valor"))
                for key, value in filters.items():
                    if value not in (None, "", "Todos"):
                        info.append((str(key), value.isoformat() if hasattr(value, "isoformat") else str(value)))
                info.freeze_panes = "A2"
                info.auto_filter.ref = info.dimensions
                info.column_dimensions["A"].width = 24
                info.column_dimensions["B"].width = 40
            destination.parent.mkdir(parents=True, exist_ok=True)
            wb.save(destination)
            return destination
        except ExcelExportError:
            raise
        except (OSError, PermissionError) as exc:
            raise ExcelExportError("No se pudo guardar el archivo. Revisa los permisos o cierra el archivo si está abierto en Excel.") from exc
        except Exception as exc:
            raise ExcelExportError("No se pudo generar el archivo Excel del reporte.") from exc

    @staticmethod
    def _add_sheet(workbook, data: SheetData, active=None) -> None:
        ws = active or workbook.create_sheet(data.name[:31])
        ws.append(data.headers)
        for cell in ws[1]:
            cell.font = Font(bold=True, color="263238")
            cell.fill = PatternFill("solid", fgColor="E8EDF0")
        for row in data.rows:
            ws.append(row)
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for col in data.money_columns:
            for row in range(2, ws.max_row + 1):
                ws.cell(row, col).number_format = '#,##0.00'
        for col in data.date_columns:
            for row in range(2, ws.max_row + 1):
                ws.cell(row, col).number_format = "dd/mm/yyyy"
        for cells in ws.columns:
            letter = cells[0].column_letter
            width = max((len(str(cell.value)) if cell.value is not None else 0) for cell in cells)
            ws.column_dimensions[letter].width = min(max(width + 2, 12), 42)
        if data.rows:
            ref = f"A1:{ws.cell(ws.max_row, ws.max_column).coordinate}"
            plain_name = unicodedata.normalize("NFKD", data.name).encode("ascii", "ignore").decode("ascii")
            safe_name = re.sub(r"[^A-Za-z0-9_]", "", plain_name.title()) or "Datos"
            table = Table(displayName=f"Tabla{safe_name}", ref=ref)
            table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True, showColumnStripes=False)
            ws.add_table(table)
