"""Capa de almacenamiento: la app no sabe si los datos viven en Google Sheets o en un archivo local."""
import json, os, threading

COLUMNAS = ["N° DOCUMENTO", "NOMBRE", "TELEFONO"]


class ErrorCliente(Exception):
    def __init__(self, mensaje, codigo=400):
        super().__init__(mensaje)
        self.mensaje, self.codigo = mensaje, codigo


def limpiar(datos):
    doc = str(datos.get("documento", "")).strip()
    nombre = " ".join(str(datos.get("nombre", "")).split()).upper()
    tel = str(datos.get("telefono", "")).strip()
    if not doc:
        raise ErrorCliente("El N° de documento es obligatorio.")
    if not doc.isdigit():
        raise ErrorCliente("El documento solo puede tener números.")
    if not nombre:
        raise ErrorCliente("El nombre es obligatorio.")
    if tel and not tel.replace(" ", "").replace("+", "").isdigit():
        raise ErrorCliente("El teléfono solo puede tener números.")
    return {"documento": doc, "nombre": nombre, "telefono": tel}


class BaseStorage:
    def listar(self): raise NotImplementedError
    def crear(self, c): raise NotImplementedError
    def actualizar(self, doc, c): raise NotImplementedError
    def borrar(self, doc): raise NotImplementedError


class LocalStorage(BaseStorage):
    def __init__(self, ruta="clientes_local.json"):
        self.ruta, self.lock = ruta, threading.Lock()

    def _leer(self):
        if not os.path.exists(self.ruta):
            return []
        with open(self.ruta, encoding="utf-8") as f:
            return json.load(f)

    def _guardar(self, filas):
        with open(self.ruta, "w", encoding="utf-8") as f:
            json.dump(filas, f, ensure_ascii=False, indent=2)

    def listar(self):
        return sorted(self._leer(), key=lambda c: c["nombre"])

    def crear(self, c):
        with self.lock:
            filas = self._leer()
            if any(f["documento"] == c["documento"] for f in filas):
                raise ErrorCliente("Ya existe un cliente con ese documento.", 409)
            filas.append(c); self._guardar(filas)
        return c

    def actualizar(self, doc, c):
        with self.lock:
            filas = self._leer()
            for i, f in enumerate(filas):
                if f["documento"] == doc:
                    if c["documento"] != doc and any(x["documento"] == c["documento"] for x in filas):
                        raise ErrorCliente("Ya existe un cliente con ese documento.", 409)
                    filas[i] = c; self._guardar(filas); return c
        raise ErrorCliente("Cliente no encontrado.", 404)

    def borrar(self, doc):
        with self.lock:
            filas = self._leer()
            nuevas = [f for f in filas if f["documento"] != doc]
            if len(nuevas) == len(filas):
                raise ErrorCliente("Cliente no encontrado.", 404)
            self._guardar(nuevas)


class SheetsStorage(BaseStorage):
    def __init__(self, credenciales, sheet_id, hoja):
        import gspread
        gc = gspread.service_account(filename=credenciales)
        libro = gc.open_by_key(sheet_id)
        try:
            self.ws = libro.worksheet(hoja)
        except gspread.WorksheetNotFound:
            self.ws = libro.add_worksheet(hoja, rows=1000, cols=len(COLUMNAS))
        if self.ws.row_values(1) != COLUMNAS:
            self.ws.update(range_name="A1:C1", values=[COLUMNAS])
            self.ws.format("A1:C1", {"textFormat": {"bold": True}})
        self.ws.format("A:C", {"numberFormat": {"type": "TEXT"}})  # evita que Sheets borre ceros a la izquierda
        self.lock = threading.Lock()

    def _filas(self):
        return self.ws.get_all_values()[1:]

    def _buscar(self, doc):
        for i, f in enumerate(self._filas(), start=2):
            if f and f[0] == doc:
                return i
        return None

    def listar(self):
        out = [{"documento": f[0], "nombre": f[1], "telefono": f[2]}
               for f in (r + [""] * 3 for r in self._filas()) if f[0]]
        return sorted(out, key=lambda c: c["nombre"])

    def crear(self, c):
        with self.lock:
            if self._buscar(c["documento"]):
                raise ErrorCliente("Ya existe un cliente con ese documento.", 409)
            self.ws.append_row([c["documento"], c["nombre"], c["telefono"]], value_input_option="RAW")
        return c

    def actualizar(self, doc, c):
        with self.lock:
            fila = self._buscar(doc)
            if not fila:
                raise ErrorCliente("Cliente no encontrado.", 404)
            if c["documento"] != doc and self._buscar(c["documento"]):
                raise ErrorCliente("Ya existe un cliente con ese documento.", 409)
            self.ws.update(range_name=f"A{fila}:C{fila}",
                           values=[[c["documento"], c["nombre"], c["telefono"]]], value_input_option="RAW")
        return c

    def borrar(self, doc):
        with self.lock:
            fila = self._buscar(doc)
            if not fila:
                raise ErrorCliente("Cliente no encontrado.", 404)
            self.ws.delete_rows(fila)


def crear_storage():
    from dotenv import load_dotenv
    load_dotenv()
    if os.getenv("MODO", "local") == "sheets":
        return SheetsStorage(os.getenv("GOOGLE_CREDENCIALES", "credenciales.json"),
                             os.environ["GOOGLE_SHEET_ID"], os.getenv("GOOGLE_HOJA", "Clientes"))
    return LocalStorage()
