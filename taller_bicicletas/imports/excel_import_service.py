"""Lectura, validación y guardado transaccional de plantillas Excel KM0."""

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
import unicodedata
from zipfile import BadZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import select
from sqlalchemy.orm import Session

from taller_bicicletas.models.entities import Bicicleta, Cliente, MarcaBicicleta, Repuesto, Tecnico, TipoBicicleta


TEMPLATES = {
    "clientes": ("Clientes", ("Cédula", "Nombre", "Celular", "Correo")),
    "tecnicos": ("Técnicos", ("Cédula", "Nombre")),
    "marcas": ("Marcas", ("Nombre de la marca",)),
    "tipos": ("Tipos de bicicleta", ("Nombre del tipo",)),
    "repuestos": ("Repuestos", ("Nombre del repuesto", "Precio unitario", "Stock")),
    "bicicletas": ("Bicicletas", ("Cédula del cliente", "Nombre de la marca", "Nombre del tipo", "Color")),
}


class ExcelImportError(ValueError):
    """Archivo, hoja o encabezados que no se pueden procesar."""


@dataclass
class RowIssue:
    row: int
    reason: str
    kind: str  # "duplicado" o "invalido"


@dataclass
class ImportAnalysis:
    module: str
    headers: tuple[str, ...]
    preview: list[tuple]
    valid_rows: list[tuple[int, dict]] = field(default_factory=list)
    duplicates: list[RowIssue] = field(default_factory=list)
    invalid: list[RowIssue] = field(default_factory=list)

    @property
    def valid_count(self):
        return len(self.valid_rows)


class ExcelImportService:
    def __init__(self, session: Session):
        self.session = session

    @staticmethod
    def _module(module):
        if module not in TEMPLATES:
            raise ExcelImportError("Selecciona un tipo de información válido.")

    @staticmethod
    def _key(value):
        text = unicodedata.normalize("NFKD", str(value or "").strip().casefold())
        return "".join(char for char in text if not unicodedata.combining(char))

    @staticmethod
    def list_sheets(path):
        try:
            book = load_workbook(Path(path), read_only=True, data_only=True)
            try:
                return list(book.sheetnames)
            finally:
                book.close()
        except (OSError, ValueError, KeyError, BadZipFile, InvalidFileException) as exc:
            raise ExcelImportError("No se pudo abrir el archivo. Verifica que sea un archivo .xlsx válido.") from exc

    @staticmethod
    def create_template(module, path):
        ExcelImportService._module(module)
        title, headers = TEMPLATES[module]
        book = Workbook()
        sheet = book.active
        sheet.title = title
        sheet.append(headers)
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = f"A1:{chr(64 + len(headers))}1"
        for column, header in enumerate(headers, 1):
            sheet.column_dimensions[chr(64 + column)].width = max(18, len(header) + 5)
        instructions = book.create_sheet("Instrucciones")
        instructions.append(("Cómo completar la plantilla",))
        instructions.append(("Escribe un registro por fila y conserva los encabezados.",))
        instructions.append(("No se modificarán registros existentes; los duplicados se omitirán.",))
        instructions.append(("Guarda el archivo como .xlsx antes de importarlo.",))
        instructions.column_dimensions["A"].width = 78
        book.save(Path(path))

    def analyze(self, path, module, sheet_name):
        self._module(module)
        try:
            book = load_workbook(Path(path), read_only=True, data_only=True)
        except (OSError, ValueError, KeyError, BadZipFile, InvalidFileException) as exc:
            raise ExcelImportError("No se pudo abrir el archivo. Verifica que sea un archivo .xlsx válido.") from exc
        try:
            if sheet_name not in book.sheetnames:
                raise ExcelImportError("La hoja seleccionada ya no existe en el archivo.")
            sheet = book[sheet_name]
            iterator = sheet.iter_rows(values_only=True)
            first = next(iterator, None)
            if first is None:
                raise ExcelImportError("La hoja está vacía. Debe incluir encabezados en la primera fila.")
            expected = TEMPLATES[module][1]
            headers = tuple(str(value or "").strip() for value in first)
            normalized = tuple(self._key(value) for value in headers)
            expected_normalized = tuple(self._key(value) for value in expected)
            if normalized[:len(expected)] != expected_normalized or any(value for value in normalized[len(expected):]):
                raise ExcelImportError("Los encabezados no corresponden a la plantilla. Descarga la plantilla correcta y conserva sus columnas.")
            rows = [(number, tuple(row)) for number, row in enumerate(iterator, start=2)]
            rows = [(number, values) for number, values in rows if any(value is not None and str(value).strip() for value in values)]
            analysis = ImportAnalysis(module, expected, [values for _, values in rows[:20]])
            self._validate_rows(analysis, rows)
            return analysis
        finally:
            book.close()

    def _validate_rows(self, analysis, rows):
        module = analysis.module
        seen = set()
        existing = self._existing_keys(module)
        if module == "bicicletas":
            clients = {item.ced_cliente for item in self.session.scalars(select(Cliente))}
            brands = {self._key(item.nom_marca) for item in self.session.scalars(select(MarcaBicicleta))}
            kinds = {self._key(item.nom_tipo) for item in self.session.scalars(select(TipoBicicleta))}
        for row_number, cells in rows:
            expected_count = len(TEMPLATES[module][1])
            if any(value is not None and str(value).strip() for value in cells[expected_count:]):
                analysis.invalid.append(RowIssue(
                    row_number,
                    f"La fila contiene información en columnas adicionales (desde la columna {expected_count + 1}).",
                    "invalido",
                ))
                continue
            cells = cells[:expected_count]
            values = list(cells) + [None] * (len(TEMPLATES[module][1]) - len(cells))
            try:
                record, unique_key = self._clean_row(module, values)
                if module == "bicicletas":
                    if record["ced_cliente"] not in clients:
                        raise ValueError("La cédula del cliente no está registrada.")
                    if self._key(record["marca"]) not in brands:
                        raise ValueError("La marca no está registrada.")
                    if self._key(record["tipo"]) not in kinds:
                        raise ValueError("El tipo de bicicleta no está registrado.")
                    unique_key = (record["ced_cliente"], self._key(record["marca"]), self._key(record["tipo"]), self._key(record["color"]))
                candidate_keys = unique_key if module == "clientes" else (unique_key,)
                if any(key in seen for key in candidate_keys):
                    analysis.duplicates.append(RowIssue(row_number, "Este registro ya aparece en otra fila del archivo.", "duplicado"))
                elif any(key in existing for key in candidate_keys):
                    analysis.duplicates.append(RowIssue(row_number, "Este registro ya existe en KM0 y se omitirá.", "duplicado"))
                else:
                    seen.update(candidate_keys)
                    analysis.valid_rows.append((row_number, record))
            except ValueError as exc:
                analysis.invalid.append(RowIssue(row_number, str(exc), "invalido"))

    def _existing_keys(self, module):
        if module == "clientes":
            records = self.session.scalars(select(Cliente))
            return {key for item in records for key in (("cedula", item.ced_cliente), ("correo", self._key(item.email_cliente)))}
        if module == "tecnicos":
            return {(item.ced_tecnico,) for item in self.session.scalars(select(Tecnico))}
        if module == "marcas":
            return {(self._key(item.nom_marca),) for item in self.session.scalars(select(MarcaBicicleta))}
        if module == "tipos":
            return {(self._key(item.nom_tipo),) for item in self.session.scalars(select(TipoBicicleta))}
        if module == "repuestos":
            return {(self._key(item.nom_repuesto),) for item in self.session.scalars(select(Repuesto))}
        if module == "bicicletas":
            return {(item.ced_cliente, self._key(item.marca.nom_marca), self._key(item.tipo.nom_tipo), self._key(item.col_bici))
                    for item in self.session.scalars(select(Bicicleta))}
        return set()

    @staticmethod
    def _text(value, label, required=True):
        if value is None or not str(value).strip():
            if required:
                raise ValueError(f"{label} es obligatorio.")
            return None
        result = str(value).strip()
        if len(result) > 100:
            raise ValueError(f"{label} supera la longitud permitida.")
        return result

    def _clean_row(self, module, cells):
        if module == "clientes":
            cedula = self._text(cells[0], "La cédula")
            nombre = self._text(cells[1], "El nombre")
            celular = self._text(cells[2], "El celular", False)
            correo = self._text(cells[3], "El correo")
            if len(cedula) > 20 or len(nombre) > 100 or (celular and len(celular) > 20) or len(correo) > 100:
                raise ValueError("Uno de los campos supera la longitud permitida.")
            if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", correo):
                raise ValueError("El correo no tiene un formato válido.")
            return {"ced_cliente": cedula, "nom_cliente": nombre, "cel_cliente": celular, "email_cliente": correo.lower()}, (("cedula", cedula), ("correo", correo.lower()))
        if module == "tecnicos":
            cedula = self._text(cells[0], "La cédula")
            nombre = self._text(cells[1], "El nombre")
            if len(cedula) > 20 or len(nombre) > 100:
                raise ValueError("La cédula o el nombre supera la longitud permitida.")
            return {"ced_tecnico": cedula, "nom_tecnico": nombre}, (cedula,)
        if module in ("marcas", "tipos"):
            name = self._text(cells[0], "El nombre")
            if len(name) > 50:
                raise ValueError("El nombre supera los 50 caracteres permitidos.")
            return {"nom_marca" if module == "marcas" else "nom_tipo": name}, (self._key(name),)
        if module == "repuestos":
            name = self._text(cells[0], "El nombre")
            try:
                price = Decimal(str(cells[1]).strip())
                raw_stock = cells[2]
                if isinstance(raw_stock, bool) or int(raw_stock) != float(raw_stock):
                    raise ValueError
                stock = int(raw_stock)
            except (InvalidOperation, TypeError, ValueError, OverflowError):
                raise ValueError("El precio debe ser numérico y el stock un número entero.")
            if len(name) > 100:
                raise ValueError("El nombre supera los 100 caracteres permitidos.")
            if not price.is_finite() or price < 0 or price > Decimal("99999999.99") or price.as_tuple().exponent < -2:
                raise ValueError("El precio debe ser no negativo y tener máximo dos decimales.")
            if stock < 0 or stock > 2147483647:
                raise ValueError("El stock debe ser un entero entre 0 y 2147483647.")
            return {"nom_repuesto": name, "precio_unitario": price, "stock": stock}, (self._key(name),)
        if module == "bicicletas":
            cedula = self._text(cells[0], "La cédula del cliente")
            brand = self._text(cells[1], "El nombre de la marca")
            kind = self._text(cells[2], "El nombre del tipo")
            color = self._text(cells[3], "El color")
            if len(cedula) > 20 or len(brand) > 50 or len(kind) > 50 or len(color) > 30:
                raise ValueError("Uno de los campos supera la longitud permitida.")
            return {"ced_cliente": cedula, "marca": brand, "tipo": kind, "color": color}, None
        raise ExcelImportError("Selecciona un tipo de información válido.")

    def save(self, analysis):
        """Guarda las filas en una transacción propia y completa.

        El llamador debe proporcionar una sesión sin transacción activa para
        evitar confirmar o revertir trabajo ajeno a la importación.
        """
        if self.session.in_transaction():
            raise ExcelImportError(
                "La sesión ya tiene una transacción activa. Usa una sesión nueva "
                "y sin trabajo pendiente para guardar la importación."
            )
        model_by_module = {"clientes": Cliente, "tecnicos": Tecnico, "marcas": MarcaBicicleta,
                           "tipos": TipoBicicleta, "repuestos": Repuesto, "bicicletas": Bicicleta}
        model = model_by_module[analysis.module]
        with self.session.begin():
            for _row, values in analysis.valid_rows:
                if analysis.module == "bicicletas":
                    brand = next((item for item in self.session.scalars(select(MarcaBicicleta))
                                  if self._key(item.nom_marca) == self._key(values["marca"])), None)
                    kind = next((item for item in self.session.scalars(select(TipoBicicleta))
                                 if self._key(item.nom_tipo) == self._key(values["tipo"])), None)
                    if brand is None or kind is None:
                        raise ExcelImportError("Una marca o tipo dejó de estar disponible. Vuelve a validar el archivo.")
                    record = Bicicleta(ced_cliente=values["ced_cliente"], id_marca=brand.id_marca,
                                       id_tipo=kind.id_tipo, col_bici=values["color"])
                else:
                    record = model(**values)
                self.session.add(record)
                # Mantiene el consecutivo de técnico autogenerado único en cada fila.
                self.session.flush()
        return len(analysis.valid_rows)
