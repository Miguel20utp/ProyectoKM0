# Taller Bicicletas

Aplicación de escritorio para gestionar un taller pequeño, con interfaz PySide6 y base de datos SQLite local. Incluye módulos administrativos para clientes, técnicos, marcas, tipos de bicicleta, repuestos y bicicletas.

## Requisitos y ejecución

- Python 3.10 o superior.
- Windows, macOS o Linux de escritorio.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python ProyectoKM0.py
```

En macOS/Linux, activa el entorno con `source .venv/bin/activate` y ejecuta `python ProyectoKM0.py`.

### Guía rápida para el taller

1. **Instalar y abrir:** en el paquete de Windows, copia la carpeta `KM0` completa a una ubicación fija y abre `KM0.exe`. La primera apertura prepara las carpetas de trabajo dentro de Documentos. Para usar el código fuente, sigue los comandos de Python de arriba.
2. **Respaldar:** abre “Respaldos” y pulsa “Crear respaldo”. Conserva una copia de los archivos `.db` de la carpeta `Documentos/TallerBicicletas/Respaldos` en otro dispositivo o ubicación segura.
3. **Restaurar:** en “Respaldos”, selecciona una copia y pulsa “Restaurar respaldo seleccionado”. Confirma solo después de revisar la fecha. KM0 crea una copia de seguridad de los datos actuales antes de restaurar.
4. **Actualizar:** cierra KM0, conserva la carpeta `Documentos/TallerBicicletas` y reemplaza solo la carpeta del programa por la nueva versión. Abre KM0 y comprueba tus datos. No elimines la carpeta de Documentos al actualizar.

La base de datos y los respaldos están fuera de la carpeta del programa. Antes de actualizar o mover el equipo, crea y conserva un respaldo.

La primera ejecución crea `Documentos/TallerBicicletas/`, con la base `taller_bicicletas.sqlite3` y las carpetas `Exportaciones`, `Importaciones`, `Respaldos`, `Reportes` y `Logs`. En Windows se consulta la ubicación conocida de Documentos, incluso si está redirigida. `TALLER_DOCUMENTS_DIR` permite indicar una carpeta alternativa para pruebas o instalaciones administradas.

Para producir PDF se instala ReportLab (declarado en `requirements.txt`). `pypdf` está declarado en `requirements-dev.txt` y se usa en pruebas para leer y verificar los documentos.

La versión visible de la aplicación se define en `taller_bicicletas.__version__`. El manual de uso está en [`docs/MANUAL.tex`](docs/MANUAL.tex) y se puede compilar en Overleaf.

## Funcionalidades administrativas

- Crear, consultar, buscar, editar y eliminar clientes y técnicos, con consecutivo de técnico generado automáticamente.
- Administrar marcas y tipos únicos, y repuestos con precios y existencias no negativas e indicador visual de stock bajo (3 unidades o menos).
- Registrar y editar bicicletas vinculadas a cliente, marca y tipo con selectores descriptivos; buscar por cédula y filtrar por sus relaciones.
- Las restricciones de SQLite protegen unicidad e integridad referencial. Si otro registro depende de una entidad, el borrado se informa y se rechaza.

Mantenimientos permite registrar, consultar, editar y eliminar órdenes de servicio con sus repuestos y valores asociados. La importación desde Excel permite agregar clientes, técnicos, marcas, tipos, repuestos y bicicletas con plantillas y revisión previa. La exportación a Excel genera archivos `.xlsx` individuales o un libro completo con ocho hojas. La sección de reportes ofrece consultas sobre información almacenada.

### Respaldos y restauración

Desde el menú “Respaldos” puedes crear una copia manual, revisar las copias disponibles y restaurar una seleccionada. KM0 guarda los archivos `.db` en `Documentos/TallerBicicletas/Respaldos` (la ubicación de Documentos puede cambiar según Windows o `TALLER_DOCUMENTS_DIR`). Antes de restaurar, KM0 valida integridad, columnas, tipos SQLite, claves principales, nulabilidad, claves foráneas, restricciones, índices únicos y datos referenciales. Solo acepta archivos generados por KM0 dentro de esa carpeta; resuelve enlaces y rechaza destinos fuera de ella.

Los dos puntos de entrada oficiales de KM0 (`ProyectoKM0.py` y `taller_bicicletas.main`) usan un bloqueo del sistema operativo para impedir dos instancias oficiales con la misma base. La coordinación de sesiones protege el Engine del proceso actual; no es compartida por otro script que cree su propio Engine. Antes de restaurar, cierra cualquier otro programa o script que tenga abierta la base. KM0 no puede bloquearlos ni detectar de forma fiable una escritura que ocurra durante la preparación y el reemplazo. Esa escritura podría no quedar ni en la base restaurada ni en la copia de seguridad.

La sustitución se hace con un archivo preparado en la misma carpeta del archivo SQLite. Si falla una verificación posterior a la sustitución, KM0 intenta instalar y verificar la copia de seguridad previa. Si esa recuperación no puede confirmarse, el mensaje indica la ruta de la copia que debe conservarse para recuperación manual. Si el proceso se cierra abruptamente después de sustituir el archivo, no hay recuperación automática al iniciar; la copia de seguridad previa permanece disponible en `Respaldos`.

## Interfaz de KM0

La ventana usa un menú lateral oscuro y pantallas claras con controles amplios y etiquetas en español. Los selectores de archivos usan los diálogos nativos de Windows y los botones estándar de Qt conservan sus etiquetas en español. El inicio ofrece accesos directos para registrar y consultar clientes, bicicletas y repuestos, además de importar datos desde Excel. Las páginas administrativas mantienen sus operaciones de crear, buscar, editar y eliminar; las bicicletas muestran listas con nombres de clientes, marcas y tipos. Mantenimientos permite buscar por orden, cédula o nombre, filtrar por estado y fecha, y abrir el detalle completo con repuestos. Los filtros de fecha inician vacíos, abren el calendario en el mes actual y se pueden limpiar.

### Importación desde Excel

Desde Inicio, selecciona “Importar datos desde Excel”. Puedes descargar una plantilla `.xlsx` y usarla para clientes, técnicos, marcas, tipos de bicicleta, repuestos o bicicletas. La pantalla permite elegir el archivo y la hoja, revisar una vista previa y validar filas antes de confirmar. Los duplicados se omiten y se identifican por fila; los registros existentes nunca se sobrescriben. Las relaciones de bicicletas se buscan por cédula del cliente y nombres de marca y tipo. La importación guarda los registros válidos en una operación transaccional; si falla el guardado, se revierten todos los cambios.

### Exportación a Excel

Desde Inicio o el menú lateral, abre “Exportar a Excel”. Selecciona una entidad para crear un archivo individual o “Toda la información (8 hojas)” para incluir clientes, técnicos, marcas, tipos de bicicleta, repuestos, bicicletas, órdenes y detalles de mantenimiento en un solo libro. El diálogo permite elegir ubicación y nombre; si el destino ya existe, la aplicación pregunta antes de reemplazarlo.

Los libros usan encabezados en español, filtros, primera fila congelada, anchos de columna ajustados y tablas de Excel cuando hay registros. Fechas se muestran como día/mes/año y los valores monetarios con dos decimales. Bicicletas y mantenimientos incluyen nombres descriptivos de sus relaciones. Las tablas vacías se exportan con encabezados. La exportación consulta SQLite sin modificar registros ni existencias.

## Reportes

Desde el menú lateral abre “Reportes” y selecciona clientes, bicicletas, mantenimientos, actividad por técnico, repuestos o resumen financiero. Los filtros aparecen según el reporte: búsqueda por nombre o cédula; cliente, marca y tipo de bicicleta; fechas, cliente, técnico, estado y tipo de mantenimiento; o período para actividad técnica y resumen financiero. “Limpiar filtros” restaura la consulta y “Consultar / actualizar” vuelve a leer SQLite.

Los conteos de clientes y bicicletas agrupan órdenes sin multiplicar registros por sus detalles. El reporte de técnico muestra consecutivo, órdenes asignadas, realizadas, pendientes y suma de mano de obra registrada en órdenes realizadas. El reporte de repuestos separa existencias actuales de cantidades y valores históricos guardados en detalles; esos detalles no son movimientos confirmados y el sistema no descuenta existencias automáticamente.

El resumen financiero presenta cantidad de órdenes, mano de obra registrada, valor total registrado, promedio por orden y valores de órdenes realizadas y pendientes. Estos importes provienen de `valor_mano_obra` y `valor_total`; no indican pagos recibidos ni incluyen gastos, impuestos o costos, y no representan ganancias. Las gráficas muestran estados, órdenes por mes, tipos frecuentes y actividad técnica cuando hay datos.

“Exportar resultados a Excel” guarda las mismas filas visibles, con encabezados en español y formato de fechas y dinero. Añade una hoja de referencia con los filtros aplicados. Las consultas de reportes son de solo lectura.

“Guardar reporte en PDF” genera una tabla con las mismas filas ya consultadas y mostradas en pantalla, junto con el título, la fecha de generación y los filtros activos. Los informes anchos usan orientación horizontal; los demás usan vertical. “Vista previa / imprimir PDF” abre el documento temporal en el lector predeterminado del sistema, desde donde se revisa o se imprime con las opciones del sistema operativo. Los archivos elegidos para guardar no se reemplazan sin confirmación.

## Órdenes de mantenimiento

- Busca al cliente por cédula y muestra sus datos de contacto. Solo se listan las bicicletas asociadas a esa persona.
- Asigna un técnico registrado y captura tipo, observaciones, fechas, estado y mano de obra. La fecha de salida es opcional mientras no se registre; al marcar la orden como realizada, se solicita y valida antes de guardar. El control interno del estado se llama `done_check` para no interferir con `QDialog.done`.
- Agrega, modifica y quita repuestos; se guarda el identificador del repuesto, cantidad y precio cobrado. El sistema calcula subtotales y total de la orden con precisión decimal.
- La orden y sus detalles se guardan en una transacción. Las cantidades deben ser enteros positivos y no se admiten repuestos repetidos. Las fechas deben ser válidas y coherentes con el estado; los valores monetarios respetan `Numeric(10,2)`. El stock se conserva sin cambios.
- Eliminar una orden confirma la acción y la relación configurada elimina sus detalles asociados.

### Órdenes y comprobantes en PDF

En “Mantenimientos”, selecciona una orden y usa “Guardar orden PDF” para elegir dónde guardar la orden de servicio. “Comprobante informativo” crea el resumen del trabajo registrado. “Vista previa / imprimir PDF” abre una copia temporal en el lector PDF predeterminado; desde ese programa puedes revisar el documento y usar Imprimir. Los documentos incluyen datos relacionados de cliente, bicicleta, técnico y repuestos. El total mostrado es `valor_total`, tal como está guardado. Si el desglose de detalles difiere de ese dato histórico, se muestra una línea de ajuste informativa sin cambiar la base de datos. Las órdenes sin repuestos y campos opcionales vacíos se representan explícitamente.

El comprobante es solo un resumen informativo: no acredita pagos y no es factura electrónica ni factura de venta. Estos PDF no incluyen impuestos, reglas de facturación ni firmas digitales. La firma del cliente y del técnico queda como espacio en blanco. La impresión se envía desde el lector PDF asociado por el sistema operativo.

Para ejecutar la aplicación: `python ProyectoKM0.py`. Para verificar la interfaz y la lógica: `python -m pytest`.

## Arquitectura

El paquete `taller_bicicletas` separa `core` (configuración, rutas y logging), `database` (motor y sesiones SQLAlchemy), `models`, `repositories`, `services`, `controllers`, `views`, `resources`, `imports`, `exports`, `reports` y `backups`. `services/admin_service.py` implementa reglas y operaciones de catálogos; `views/admin_pages.py` aporta tablas y formularios reutilizables. `ProyectoKM0.py` conserva el punto de entrada.

SQLite fue elegido porque cada instalación de escritorio necesita trabajar sin internet y sin administrar un servidor. Es un único archivo local, relacional y fácil de respaldar. SQLAlchemy permite mantener un único modelo de entidades. La conversión de tipos y secuencias del SQL original se describe en `PLAN_DESARROLLO.md`; el archivo PostgreSQL recibido queda preservado como referencia.

Variables opcionales: `TALLER_DATABASE_URL` (URL SQLAlchemy, normalmente no necesaria) y `TALLER_LOG_LEVEL` (`INFO` por defecto). Los registros se escriben en `Documentos/TallerBicicletas/Logs/taller.log`.

## Pruebas

```powershell
python -m pytest
```

Las pruebas cubren configuración, rutas, esquema y persistencia, CRUD administrativo, órdenes, detalles, totales, filtros, validaciones, integridad referencial, respaldos y restauración con SQLite temporal, navegación con Qt en modo offscreen y documentos PDF (contenido, importes, caracteres españoles, filtros, paginación, errores de escritura y clics de los tres botones PDF de mantenimiento). También hacen clic en los botones habilitados de todas las pantallas y capturan excepciones de slots. Última ejecución registrada: **157 passed, 1 skipped**; la omitida requiere crear enlaces simbólicos, no disponible en ese entorno. Para ejecutar la suite: `python -m pytest -v` desde `.venv`.

## Construcción para Windows

Con Windows y el entorno virtual del proyecto activo, instala las dependencias de desarrollo y ejecuta `powershell -ExecutionPolicy Bypass -File .\construir_windows.ps1`. PyInstaller produce el paquete de carpeta sin consola en `dist\KM0\`; el punto de entrada es `dist\KM0\KM0.exe`. Copia la carpeta `KM0` completa para distribuirla. El archivo `KM0.spec` define el paquete; no se incluyen las carpetas de pruebas, `referencia-clientes/` ni archivos de datos del repositorio.

Con Inno Setup instalado, ejecuta `powershell -ExecutionPolicy Bypass -File .\construir_instalador.ps1` para crear el instalador por usuario en `dist\KM0-Instalador-<versión>.exe`. El instalador ofrece un acceso directo opcional en el escritorio y agrega uno al menú Inicio. Actualizar o desinstalar conserva `Documentos\TallerBicicletas`. El instalador generado dentro de `dist\` no se versiona.

## Estado

Consulta `PLAN_DESARROLLO.md` para el alcance y avance de las fases. `ACTIVIDAD DIARIA.xlsm` está versionado como archivo de referencia. Otros libros personales y `clientes-bici.zip` permanecen excluidos.
