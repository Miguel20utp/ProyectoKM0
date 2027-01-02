# Plan de desarrollo — Taller Bicicletas

## Arquitectura aprobada

Aplicación de escritorio PySide6, SQLAlchemy 2 y SQLite local. SQLite se adapta al despliegue independiente sin internet: no exige servidor ni credenciales, guarda la información en un archivo y permite copiarlo para respaldos. No se mantienen dos motores como destinos de producción. Una URL SQLAlchemy configurable queda disponible para pruebas e instalaciones técnicas, pero la aplicación usa SQLite por defecto.

### Módulos

- `core`: configuración por entorno, rutas de usuario y logging.
- `database`: base declarativa, motor, claves foráneas y sesiones.
- `models`: cliente, técnico, tipos, marcas, bicicletas, repuestos, mantenimientos y detalles.
- `repositories`, `services`, `controllers`: límites de acceso a datos, reglas de aplicación y coordinación de interfaz; se completarán con los casos de uso.
- `views`: ventana, dashboard y navegación PySide6.
- `resources`, `imports`, `exports`, `reports`, `backups`: espacios para recursos y futuras funciones.
- `tests`: pruebas de inicialización, rutas, configuración, persistencia y navegación.

Los datos de usuario se guardan en `Documentos/TallerBicicletas`, detectando la ubicación de Documentos de Windows o usando `~/Documents` en otros sistemas. `TALLER_DOCUMENTS_DIR` permite inyectar la ubicación. Los datos no dependen del directorio de instalación.

### Adaptación del SQL PostgreSQL a SQLite/SQLAlchemy

- `SERIAL` pasa a claves enteras autoincrementales (`INTEGER PRIMARY KEY` en SQLite); las columnas y relaciones mantienen los nombres del esquema suministrado.
- La cédula de cliente y técnico sigue siendo clave primaria manual. `tecnico.consecutivo`, al ser único pero no PK, se asigna con un evento SQLAlchemy que calcula el máximo más uno; esto conserva la regla de consecutivo en la instalación individual de escritorio.
- `VARCHAR(n)`, `TEXT`, `DATE`, `BOOLEAN` y `NUMERIC(10,2)` se expresan con los tipos SQLAlchemy equivalentes. Se mantienen unicidad, no nulidad y restricciones de cantidades/precios.
- Se materializan como claves foráneas las relaciones descritas en la documentación, que en el SQL entregado aparecen como sentencias `ALTER TABLE`. Se conserva `ON UPDATE CASCADE` en las cédulas de cliente y técnico y `ON DELETE CASCADE` únicamente entre mantenimiento y detalle; las dependencias maestras restringen el borrado.
- SQLAlchemy activa `PRAGMA foreign_keys=ON` en cada conexión SQLite. No se altera el archivo PostgreSQL original.

## Fases

| Fase | Alcance | Estado |
|---|---|---|
| 1 | Auditoría, arquitectura, infraestructura, almacenamiento, ventana inicial, documentación y pruebas base | **Completada** |
| 2 | CRUD administrativo: clientes, técnicos, tipos, marcas, repuestos y bicicletas | **Implementada; pruebas automatizadas aprobadas** |
| 2.5 | Rediseño visual y experiencia de uso, navegación y componentes comunes | **Implementada; pruebas automatizadas aprobadas** |
| 3 | Órdenes de mantenimiento, consulta y detalles de repuestos | **Implementada y verificada** |
| 4.1 | Importación desde Excel | **Completada; pruebas automatizadas** |
| 4.2 | Exportación a Excel | **Completada; pruebas automatizadas** |
| 4.3 | Reportes | **Implementada; pruebas automatizadas** |
| 4.4 | Impresión y generación de PDF | **Implementada; pruebas automatizadas** |
| 5.1 | Respaldos manuales, validación y restauración segura de SQLite | **Implementada; pruebas automatizadas** |
| 5.2 | Endurecimiento, empaquetado, validación y entrega | **Implementada; validada en el equipo de desarrollo; falta probar en un equipo sin Python** |

## Auditoría de la base recibida

- `documentacion_taller_bicicletas_final.md`: fuente funcional de entidades, campos y reglas; se conserva.
- `taller_bicicletas_final.sql`: referencia PostgreSQL; se conserva sin alteraciones. El mapeo SQLite está implementado en `models/entities.py`.
- `ProyectoKM0.py`: el arranque provisional se sustituye por la entrada de la aplicación modular.
- `almacenamiento.py`: se retiró porque creaba `InformesActividad` y un esquema de registros/jornadas ajeno al modelo final; su flujo queda reemplazado por `core/paths.py` y `database/`.
- `README.md` y `.gitignore`: actualizados para ejecución, arquitectura y exclusión de datos locales.
- Excel, ZIP de clientes, `.venv`, cachés y archivos de IDE: no forman parte del producto y permanecen fuera del commit.

## Ejecución y verificación

Instalar con `python -m pip install -r requirements-dev.txt` y ejecutar `python ProyectoKM0.py`. Las pruebas se ejecutan con `python -m pytest`. PySide6 y SQLAlchemy son dependencias declaradas; se requiere instalarlas en el entorno de trabajo.

### Avance de Fase 2

- Las seis páginas administrativas están conectadas a sesiones SQLAlchemy y a SQLite. Se implementaron altas, consultas, búsqueda, edición y eliminación con confirmaciones y manejo de integridad referencial.
- Clientes validan cédula, campos requeridos y correo único; técnicos reciben consecutivo único; marcas y tipos mantienen nombres únicos; repuestos validan precio/stock y señalan existencias de tres unidades o menos.
- Bicicletas permiten elegir cliente, tipo y marca por nombre descriptivo y filtrar por cada relación. Las eliminaciones con dependencias se rechazan por la base de datos.
- Estado histórico al cierre de Fase 2: la Fase 3 aún no se había iniciado.
- Verificación histórica: `python -m pytest -q` — 8 pruebas aprobadas.

### Fase 2.5 — Rediseño visual y experiencia de uso

- Se incorporó una identidad visual gris, blanca y carbón mediante una hoja de estilos compartida en `views/theme.py`.
- La ventana principal presenta navegación lateral con etiquetas, selección visible y secciones futuras deshabilitadas. La portada prioriza seis accesos para registrar y consultar clientes, bicicletas y repuestos; no muestra estadísticas inventadas.
- Las seis páginas administrativas conservan sus operaciones y validaciones. Incluyen descripción, búsqueda visible, tablas legibles, acciones explícitas y formularios con etiquetas cotidianas. Las tablas ocultan identificadores de marca, tipo, repuesto y bicicleta, y mantienen la cédula cuando es útil para identificar personas.
- Los selectores de bicicleta siguen presentando nombres de cliente, tipo y marca. Los errores inesperados se registran con el sistema de logs y la interfaz muestra un mensaje sencillo.
- La ventana inicia con tamaño de 1366 × 820 y permite reducirla hasta 1040 × 680; el menú lateral puede desplazarse. Los controles y la tabla se expanden con el área disponible en resoluciones mayores.
- La base SQLite y los datos existentes no se modificaron en esta fase.
- Verificación: `python -m pytest -q` — 9 pruebas aprobadas; inicio de la ventana con seis módulos en modo Qt sin pantalla; módulos compilados con `py_compile`; `git diff --check` sin errores.

### Fase 3 — Mantenimientos y órdenes de servicio

- Se integró `MaintenanceService` con validación de cliente, bicicleta perteneciente al cliente, técnico, fechas coherentes con el estado, cantidades enteras positivas, repuestos no repetidos y dinero compatible con `Numeric(10,2)`. El guardado de orden y detalles usa una única transacción y actualiza `valor_total` con mano de obra más repuestos; no modifica existencias.
- La pantalla de mantenimiento habilita la navegación y ofrece búsqueda por orden, cédula o nombre, filtro de estado y fechas, detalle de repuestos, edición y eliminación confirmada.
- El formulario organiza la búsqueda del cliente, bicicletas filtradas, asignación del técnico, campos del mantenimiento, detalles de repuestos y resumen calculado.
- Se reutilizan las tablas existentes `mantenimiento` y `detalle_mantenimiento`; no se agregaron columnas. La relación de cascada del modelo gestiona los detalles al eliminar una orden.
- Las pruebas de Fase 3 comprueban registro, asociación cliente-bicicleta, técnico, múltiples repuestos, totales, edición, eliminación en cascada sin borrar repuestos, cantidades fraccionarias/cero/negativas, duplicados, fechas, límite monetario, rollback, filtros y navegación.
- La Fase 3 quedó implementada y verificada. Al cierre de esa fase, reportes e impresión permanecían pendientes.
- Verificación: `python -m pytest -v` desde `.venv` — 33 pruebas aprobadas.

### Fase 4.1 — Importación desde Excel

- Se agregaron plantillas `.xlsx` para clientes, técnicos, marcas, tipos, repuestos y bicicletas, con encabezados en español e instrucciones. No solicitan IDs autogenerados ni el consecutivo de técnicos.
- `ExcelImportService` lista hojas, valida encabezados y filas, informa número y causa, omite duplicados internos y existentes (incluido correo único), y comprueba relaciones de bicicletas por nombres y cédula.
- La pantalla accesible desde Inicio permite descargar plantilla, seleccionar archivo y hoja, revisar vista previa, validar y confirmar. Los seis accesos directos anteriores se conservan; Reportes y Respaldos siguen deshabilitados.
- Los registros válidos se guardan en una operación SQLAlchemy transaccional. En error se hace rollback completo; la importación no actualiza registros ni existencias.
- Al cierre de Fase 4.1, exportación, reportes e impresión permanecían pendientes.

### Fase 4.2 — Exportación a Excel

- `ExcelExportService` genera archivos `.xlsx` desde una sesión SQLAlchemy de solo lectura para clientes, técnicos, marcas, tipos, repuestos, bicicletas, órdenes y detalles de mantenimiento. La opción general carga las ocho colecciones en una sola lectura por entidad y crea un libro con una hoja por entidad.
- Bicicletas, órdenes y detalles incorporan nombres relacionados para facilitar la lectura. Los libros incluyen encabezados en español, filtros, primera fila congelada, anchos acotados, tablas de Excel cuando hay registros, fechas legibles y valores monetarios con dos decimales. Las hojas vacías conservan encabezados y filtros.
- La pantalla “Exportar a Excel” está en el menú lateral y en Inicio. Permite seleccionar una entidad o toda la información y guardar con el diálogo nativo; pregunta antes de reemplazar un archivo existente.
- Las pruebas usan bases SQLite temporales y cubren ocho exportaciones individuales, exportación general, encabezados, relaciones, formatos, tablas vacías, errores de escritura y conservación de registros.
- Al cierre de Fase 4.2, reportes, impresión y respaldos permanecían pendientes.

### Fase 4.3 — Reportes

- `ReportService` consulta directamente las entidades existentes con SQLAlchemy y SQLite. Los conteos se agregan por clave foránea sin unir detalles en consultas de órdenes; el reporte de repuestos agrega detalles por repuesto y mantiene separadas las existencias actuales.
- La pantalla Reportes ofrece clientes (búsqueda por nombre o cédula), bicicletas (cliente, marca y tipo), mantenimientos (rango por fecha de entrada, cliente, técnico, estado y tipo), actividad por técnico (período), repuestos (búsqueda) y resumen financiero (período y técnico). El rango de fechas se valida y los filtros se pueden limpiar o actualizar.
- El resumen muestra órdenes, estados, valor registrado, clientes y bicicletas. Las visualizaciones Qt presentan estados, órdenes por mes, tipos frecuentes y actividad técnica solo cuando hay registros. No se agregan dependencias de gráficas.
- Los importes provienen de `valor_mano_obra` y `valor_total`; no significan pagos recibidos, ganancias ni utilidad. La suma histórica de repuestos en detalles no implica salida real de inventario. No se cambian existencias, creación de órdenes ni esquema.
- La exportación recibe las filas ya consultadas en pantalla y añade los filtros como referencia en una hoja aparte. No altera las exportaciones individuales ni generales de Fase 4.2.
- Pruebas con SQLite temporal cubren reportes, filtros, importes decimales, duplicaciones, ausencia de datos, exportación, navegación y solo lectura.
- La Fase 4.3 queda implementada. Impresión (4.4) y respaldos (5) permanecen pendientes.

### Fase 4.4 — Impresión y generación de PDF

- `PDFService` genera órdenes de servicio y comprobantes informativos con consultas SQLAlchemy de solo lectura y relaciones existentes. Incluye datos de cliente, bicicleta, técnico, mantenimiento y repuestos; deja líneas de firma vacías y usa A4.
- `valor_total` almacenado se presenta como total oficial. El desglose muestra cantidad por precio cobrado de cada detalle y el total de esos repuestos. Si los valores históricos no concilian, el documento señala la diferencia de forma visible; no reescribe ni recalcula los valores almacenados.
- Los seis reportes producen PDF a partir de las filas y filtros ya usados para la consulta de pantalla. Las tablas repiten encabezados al cambiar de página; orientación horizontal se usa en resultados con muchas columnas. Se incluyen fechas de generación y páginas.
- Mantenimientos ofrece guardar la orden, generar un comprobante informativo y abrir una copia temporal para vista previa e impresión. Reportes ofrece guardar PDF y abrir una copia temporal. La apertura usa el lector predeterminado del sistema operativo; la impresión se inicia desde ese lector.
- Se añadió ReportLab (`reportlab>=4.2,<5`) como dependencia de ejecución y pypdf como dependencia de desarrollo para inspección automatizada. Los documentos usan fuentes estándar PDF con caracteres españoles y dólares.
- Limitaciones: el comprobante no es una factura ni constancia de pago; no hay firma digital, impuestos ni reglas de facturación. La aplicación depende de que el sistema operativo tenga un lector PDF predeterminado para vista previa e impresión.
- Pruebas con bases y archivos temporales comprueban órdenes, comprobante, relaciones, texto español, importes históricos, ausencia de repuestos, reportes, filtros, documentos de varias páginas, errores de escritura, integridad y navegación.
- La Fase 4.4 queda implementada; la Fase 5 se continúa en las subfases siguientes.

### Fase 5.1 — Respaldos y restauración

- `BackupService` usa la API de respaldo de SQLite para tomar una copia consistente, escribe primero un archivo temporal y solo publica el `.db` después de verificar `PRAGMA integrity_check`, tablas, columnas, afinidad SQLite, claves principales, nulabilidad, claves foráneas, índices únicos, restricciones CHECK y `PRAGMA foreign_key_check`. Los listados muestran únicamente respaldos KM0 válidos y se ordenan por fecha.
- La pantalla Respaldos muestra la ubicación de la base y de la carpeta, cantidad y fecha de la última copia, y permite crear, listar, validar, abrir carpeta y restaurar con confirmación explícita.
- La restauración solo acepta rutas resueltas dentro de la carpeta de respaldos, con nombres/extensión de respaldo KM0; las rutas externas, temporales y enlaces que salgan de la carpeta se rechazan. Valida el origen, activa la barrera de mantenimiento, espera hasta cinco segundos a que cierren todas las Sessions coordinadas y conexiones prestadas, dispone el pool ocioso, crea el respaldo de seguridad y valida una copia temporal antes del reemplazo.
- `DatabaseCoordinator` bloquea la creación de nuevas Sessions de KM0 y nuevos checkout SQLAlchemy durante el mantenimiento. `Engine.dispose()` se usa después de comprobar que no quedan conexiones prestadas; el mismo Engine y sessionmaker vuelven a operar tras liberarse la barrera. El launcher documentado `ProyectoKM0.py` usa un bloqueo de archivo del sistema operativo junto al SQLite para impedir dos procesos KM0 con la misma base.
- Antes del reemplazo se consulta el journal mode; en WAL se verifica `(busy, log, checkpointed)` de `wal_checkpoint(TRUNCATE)`, y siempre se comprueba que `journal_mode=DELETE` se haya aplicado y que no queden `-wal`/`-shm`. La restauración verifica integridad, esquema, journal mode, checkout SQLAlchemy y validación final dentro del bloque de recuperación. Si falla cualquier verificación posterior a instalar el archivo, intenta instalar y verificar el respaldo de seguridad; si esa recuperación no se confirma, conserva el respaldo e informa que se requiere recuperación manual.
- Una terminación abrupta posterior al reemplazo no activa recuperación automática al siguiente inicio. El respaldo de seguridad permanece en la carpeta de respaldos para restauración manual. Ambos puntos de entrada oficiales (`ProyectoKM0.py` y `taller_bicicletas.main`) usan el bloqueo de instancia. Ese bloqueo y `DatabaseCoordinator` no coordinan herramientas externas ni scripts independientes que abran el SQLite. La interfaz pide cerrar esos programas antes de restaurar; una escritura externa en la ventana entre la preparación y el reemplazo todavía podría perderse y no estar incluida en el respaldo de seguridad.
- La interfaz deshabilita sus controles mientras ejecuta la restauración. El límite de espera evita bloquear indefinidamente: si hay Sessions o conexiones coordinadas que no se liberan, la operación cancela antes de reemplazar la base.
- No se agrega respaldo automático al inicio: la arquitectura no registra cambios desde el último respaldo y no puede decidir de forma fiable que una copia esté obsoleta.
- Las pruebas usan SQLite temporal y cubren creación, nombres únicos, listado, estructura y datos referenciales incorrectos, rutas, sesiones activas, bloqueo de nuevas conexiones, modo DELETE/WAL, checkpoint incompleto, fallo real simulado de `os.replace`, verificación y recuperación fallidas, bloqueo interproceso y reconexión SQLAlchemy. No se cambió el esquema de la base de datos.

### Fase 5.2 — Endurecimiento, empaquetado, validación y entrega

- `configure_logging` escribe en el archivo de Logs y tiene cobertura para `sys.stderr is None`; el inicio informa si falla la preparación de las carpetas de Documentos.
- `KM0.spec` y `construir_windows.ps1` empaquetan en modo carpeta y sin consola. El ejecutable incluye el icono KM0 y la traducción española de Qt. `build/` y `dist/` están excluidos de Git.
- La versión se define en `taller_bicicletas.__version__` y se muestra en el título de la ventana. `instalador/KM0.iss` define el instalador Inno Setup en español, por usuario, con acceso al menú Inicio y acceso opcional al escritorio. `construir_instalador.ps1` lee la versión y se detiene si no encuentra ISCC.
- `docs/MANUAL.tex` describe instalación, clientes, bicicletas, órdenes, PDF, Excel, respaldos, restauración, copia a USB y solución de problemas. Incluye recuadros pendientes para capturas.
- La suite completa ejecutada en esta revisión: **157 passed, 1 skipped**. La prueba omitida requiere enlaces simbólicos no disponibles en el entorno. Se añadieron pruebas de clic para “Vista previa / imprimir PDF”, “Guardar orden PDF” y “Comprobante informativo”; comprueban la creación del documento y fallan si se captura una excepción de slot. Otra prueba pulsa todos los botones habilitados de las pantallas y también falla ante excepciones capturadas de slots.
- Se corrigió el uso de `Path` en los diálogos de guardado PDF. El atributo interno del estado del diálogo de mantenimiento pasó de `self.done` a `self.done_check`, dejando libre `QDialog.done`; se conserva el registro opcional de fecha de salida y se valida al marcar el mantenimiento como realizado.
- Se mantiene la paleta clara y los diálogos de archivo de Qt se muestran en español mediante `qtbase_es.qm`. La ruta del icono SVG de casilla va entre comillas en `url()`.
- Se ejecutó una revisión equivalente de nombres globales sin definir mediante `symtable` porque `pyflakes` no está instalado en `.venv`; no se encontraron incidencias. También pasó `compileall`.
- El ejecutable se construye con `construir_windows.ps1` en `dist/KM0/KM0.exe`. La traducción estándar de Qt se empaqueta como `translations/qtbase_es.qm`.
- La fecha de salida de mantenimiento es opcional en órdenes pendientes y obligatoria cuando se marcan como realizadas. La documentación de uso describe este comportamiento y el tema claro.
- No se cambió el esquema de SQLite ni se agregaron funciones de facturación, pagos o descuento de existencias. La validación del instalador depende de Inno Setup 6 y de una instalación real de Windows.
- Validación actual: `python -m pytest -q` — **157 passed, 1 skipped**; la omitida requiere enlaces simbólicos, no disponibles en este entorno. Se reconstruyó `dist/KM0/KM0.exe` y se abrió durante una prueba de humo con `TALLER_DOCUMENTS_DIR` temporal; creó SQLite en esa carpeta y permaneció en ejecución hasta cerrarlo.
- Se recorrieron las pantallas y formularios con Qt a 1366 × 768 al 100 % y con un área lógica equivalente a 1093 × 614 al 125 %, usando SQLite temporal. Se reacomodaron las acciones de Mantenimientos y Reportes, se corrigieron glifos sin soporte y se muestran las fechas en formato día/mes/año. La barra lateral se desplaza para mantener accesibles todas las secciones.
- Inno Setup 7 se encontró en `C:\Program Files\Inno Setup 7\ISCC.exe`. La primera prueba halló que Windows no tenía registrada la ruta de shell `Local AppData`; el instalador ahora toma `LOCALAPPDATA` y conserva la instalación por usuario. Se instaló en una carpeta temporal, se abrió KM0, se insertó un cliente marcador, se actualizó encima, se abrió de nuevo y se desinstaló. El programa se quitó y `documents/TallerBicicletas/taller_bicicletas.sqlite3` conservó el cliente `KM0-PRUEBA-1` (`Registro de prueba Inno`).
- No se compiló `docs/MANUAL.tex` en Overleaf ni se validó el ejecutable en otro equipo sin Python.


### Correcciones de interfaz y documentación — 2027-01-01

- `MainWindow` ya no reemplaza la hoja de estilos global con una copia que deje sin sustituir `__CHECKBOX_CHECKED_ICON__`. Se añadió cobertura que abre el diálogo de cliente desde la ventana principal y comprueba el estilo activo.
- Los filtros Desde/Hasta de Mantenimientos y Reportes conservan el estado vacío, abren el calendario en el mes en curso y permiten limpiar las fechas; Mantenimientos incluye la acción “Limpiar fechas”.
- Se retiró `AA_DontUseNativeDialogs`. Los selectores de archivos vuelven a los diálogos nativos de Windows y se conserva la traducción `qtbase_es` para los botones estándar.
- El manual aclara los campos obligatorios de Clientes, Técnicos, Bicicletas, Marcas, Tipos, Repuestos y Mantenimientos. Las rutas largas se componen con `\path` para evitar desbordes.
- Verificación: `python -m pytest -q -p no:cacheprovider --basetemp .pytest-tmp` — **159 passed, 1 skipped**. La omitida requiere enlaces simbólicos no disponibles en este entorno.
- `construir_windows.ps1` reconstruyó `dist/KM0/KM0.exe`; `construir_instalador.ps1` compiló `dist/KM0-Instalador-1.0.0.exe` con Inno Setup 7.1.1.
- No se hizo una prueba de instalación y arranque del instalador nuevo, ni se compiló el manual con LaTeX/Overleaf.
