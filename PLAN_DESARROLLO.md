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
| 2 | CRUD administrativo: clientes, técnicos, tipos, marcas, repuestos y bicicletas | **Implementada; pruebas automatizadas aprobadas; commit pendiente** |
| 3 | Registro y gestión de bicicletas y relaciones con clientes | Pendiente |
| 4 | Órdenes de mantenimiento y detalles de repuestos, reglas transaccionales | Pendiente |
| 5 | Consultas, reportes, impresión, importaciones y exportaciones | Pendiente |
| 6 | Respaldos y restauración, endurecimiento, empaquetado, validación y entrega | Pendiente |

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
- La Fase 3 (mantenimientos y detalles) no se inició.
- Verificación: `python -m pytest -q` — 8 pruebas aprobadas.
