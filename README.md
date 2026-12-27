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

La primera ejecución crea `Documentos/TallerBicicletas/`, con la base `taller_bicicletas.sqlite3` y las carpetas `Exportaciones`, `Importaciones`, `Respaldos`, `Reportes` y `Logs`. En Windows se consulta la ubicación conocida de Documentos, incluso si está redirigida. `TALLER_DOCUMENTS_DIR` permite indicar una carpeta alternativa para pruebas o instalaciones administradas.

## Funcionalidades administrativas

- Crear, consultar, buscar, editar y eliminar clientes y técnicos, con consecutivo de técnico generado automáticamente.
- Administrar marcas y tipos únicos, y repuestos con precios y existencias no negativas e indicador visual de stock bajo (3 unidades o menos).
- Registrar y editar bicicletas vinculadas a cliente, marca y tipo con selectores descriptivos; buscar por cédula y filtrar por sus relaciones.
- Las restricciones de SQLite protegen unicidad e integridad referencial. Si otro registro depende de una entidad, el borrado se informa y se rechaza.

Mantenimientos permite registrar, consultar, editar y eliminar órdenes de servicio con sus repuestos y valores asociados. Reportes y respaldos permanecen preparadas para fases posteriores.

## Interfaz de KM0

La ventana usa un menú lateral oscuro y pantallas claras con controles amplios y etiquetas en español. El inicio ofrece accesos directos para registrar y consultar clientes, bicicletas y repuestos. Las páginas administrativas mantienen sus operaciones de crear, buscar, editar y eliminar; las bicicletas muestran listas con nombres de clientes, marcas y tipos. Mantenimientos permite buscar por orden, cédula o nombre, filtrar por estado y fecha, y abrir el detalle completo con repuestos.

## Órdenes de mantenimiento

- Busca al cliente por cédula y muestra sus datos de contacto. Solo se listan las bicicletas asociadas a esa persona.
- Asigna un técnico registrado y captura tipo, observaciones, fechas, estado y mano de obra. El estado inicia pendiente; al marcar la orden como realizada, la fecha de salida es obligatoria.
- Agrega, modifica y quita repuestos; se guarda el identificador del repuesto, cantidad y precio cobrado. El sistema calcula subtotales y total de la orden con precisión decimal.
- La orden y sus detalles se guardan en una transacción. Las cantidades deben ser enteros positivos y no se admiten repuestos repetidos. Las fechas deben ser válidas y coherentes con el estado; los valores monetarios respetan `Numeric(10,2)`. El stock se conserva sin cambios.
- Eliminar una orden confirma la acción y la relación configurada elimina sus detalles asociados.

Para ejecutar la aplicación: `python ProyectoKM0.py`. Para verificar la interfaz y la lógica: `python -m pytest`.

## Arquitectura

El paquete `taller_bicicletas` separa `core` (configuración, rutas y logging), `database` (motor y sesiones SQLAlchemy), `models`, `repositories`, `services`, `controllers`, `views`, `resources`, `imports`, `exports`, `reports` y `backups`. `services/admin_service.py` implementa reglas y operaciones de catálogos; `views/admin_pages.py` aporta tablas y formularios reutilizables. `ProyectoKM0.py` conserva el punto de entrada.

SQLite fue elegido porque cada instalación de escritorio necesita trabajar sin internet y sin administrar un servidor. Es un único archivo local, relacional y fácil de respaldar. SQLAlchemy permite mantener un único modelo de entidades. La conversión de tipos y secuencias del SQL original se describe en `PLAN_DESARROLLO.md`; el archivo PostgreSQL recibido queda preservado como referencia.

Variables opcionales: `TALLER_DATABASE_URL` (URL SQLAlchemy, normalmente no necesaria) y `TALLER_LOG_LEVEL` (`INFO` por defecto). Los registros se escriben en `Documentos/TallerBicicletas/Logs/taller.log`.

## Pruebas

```powershell
python -m pytest
```

Las pruebas cubren configuración, rutas, esquema y persistencia, CRUD administrativo, órdenes, detalles, totales, filtros, validaciones, integridad referencial y navegación con Qt en modo offscreen. La suite completa se ejecutó con `python -m pytest -v` desde `.venv`.

## Estado

Consulta `PLAN_DESARROLLO.md` para el alcance y avance de las fases. La Fase 3 de mantenimientos y órdenes de servicio está implementada y verificada. Reportes e impresión y respaldos siguen pendientes. Los archivos Excel y el ZIP heredados están excluidos del control de versiones por contener potencialmente información personal.
