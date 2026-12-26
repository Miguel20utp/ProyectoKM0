# Especificación de Requerimientos y Modelo de Datos Final
**Sistema:** Gestión de Taller de Bicicletas  
**Motor de Base de Datos:** PostgreSQL

---

## 1. Reglas Generales de Operación (CRUD)
Todos los módulos de las tablas maestras y transaccionales deben permitir ejecutar las siguientes operaciones estándar:
* **Crear / Digitar:** Registrar nueva información validando campos obligatorios y tipos de datos.
* **Buscar / Consultar:** Localizar registros mediante filtros de búsqueda.
* **Modificar / Actualizar:** Editar información existente manteniendo la integridad referencial.
* **Eliminar:** Borrar registros (restringido si existen dependencias activas, salvo en detalles en cascada).
* **Imprimir:** Generar reportes o comprobantes listos para impresión.

---

## 2. Estructura de Entidades y Reglas de Negocio

### 2.1. Tabla `cliente`
* **Campos:** `ced_cliente` (PK), `nom_cliente`, `cel_cliente`, `email_cliente` (Único).
* **Regla de Identificación:** El número de cédula se digita manualmente como clave primaria.
* **Operaciones:** Digitar, buscar, modificar, eliminar e imprimir.

### 2.2. Tabla `tecnico`
* **Campos:** `ced_tecnico` (PK), `consecutivo` (Autoincremental / Único), `nom_tecnico`.
* **Regla de Identificación:** La cédula es la clave primaria (se relaciona directamente con `mantenimiento`); cuenta además con un campo `consecutivo` generado automáticamente.
* **Operaciones:** Digitar, buscar, modificar, eliminar e imprimir.

### 2.3. Tabla `marca_bicicleta`
* **Campos:** `id_marca` (PK - Autoincremental), `nom_marca` (Único).
* **Regla de Identificación:** Consecutivo automático.
* **Operaciones:** Digitar, buscar, modificar, eliminar e imprimir.

### 2.4. Tabla `tipo_bicicleta`
* **Campos:** `id_tipo` (PK - Autoincremental), `nom_tipo` (Único).
* **Regla de Identificación:** Consecutivo automático.
* **Operaciones:** Digitar, buscar, modificar, eliminar e imprimir.

### 2.5. Tabla `repuesto`
* **Campos:** `id_repuesto` (PK - Autoincremental), `nom_repuesto`, `precio_unitario` (>= 0), `stock` (>= 0).
* **Regla de Identificación:** Consecutivo automático.
* **Operaciones:** Digitar, buscar, modificar, eliminar e imprimir.

### 2.6. Tabla `bicicleta`
* **Campos:** `id_bici` (PK - Autoincremental), `ced_cliente` (FK), `id_tipo` (FK), `id_marca` (FK), `col_bici`.
* **Regla de Interfaz y Almacenamiento:**
  * **Vista de usuario:** En pantalla se visualizan únicamente los nombres descriptivos (`nom_cliente`, `nom_tipo`, `nom_marca`).
  * **Base de datos:** Internamente se almacenan las llaves foráneas (`ced_cliente`, `id_tipo`, `id_marca`).
* **Operaciones:** Digitar, buscar, modificar, eliminar e imprimir.

### 2.7. Tabla `mantenimiento` y `detalle_mantenimiento`
* **Campos `mantenimiento`:** `num_orden` (PK - Autoincremental), `id_bici` (FK), `ced_tecnico` (FK), `tipo_mante`, `observaciones`, `fecha_entrada`, `fecha_salida`, `se_realizo` (Booleano: Sí/No), `valor_mano_obra`, `valor_total`.
* **Campos `detalle_mantenimiento`:** `id_detalle` (PK - Autoincremental), `num_orden` (FK), `id_repuesto` (FK), `cantidad` (> 0), `precio_cobrado`.
* **Reglas de Interfaz (Vista Maestro-Detalle):**
  * **Consecutivo:** Se genera automáticamente y se almacena en `num_orden`.
  * **Búsqueda de bicicleta:** El `id_bici` se localiza filtrando por la **cédula del cliente** (`ced_cliente`), mostrando en pantalla el **tipo de bicicleta** (`nom_tipo`) correspondiente.
  * **Selección de técnico:** Se visualiza el **nombre del técnico** (`nom_tecnico`) y se almacena su cédula (`ced_tecnico`).
  * **Estado del servicio:** Incluye el campo `se_realizo` para marcar si el mantenimiento fue completado (`Sí` o `No`).
  * **Gestión integrada de repuestos:** En la misma vista de la orden se agregan los registros de `detalle_mantenimiento`, visualizando el **nombre de cada repuesto** (`nom_repuesto`) y almacenando su `id_repuesto`.
* **Operaciones:** Digitar, buscar, modificar, eliminar e imprimir.

---

## 3. Resumen de Relaciones (Llaves Foráneas)
1. `bicicleta.ced_cliente` $ightarrow$ `cliente.ced_cliente` (`ON UPDATE CASCADE`)
2. `bicicleta.id_tipo` $ightarrow$ `tipo_bicicleta.id_tipo`
3. `bicicleta.id_marca` $ightarrow$ `marca_bicicleta.id_marca`
4. `mantenimiento.id_bici` $ightarrow$ `bicicleta.id_bici`
5. `mantenimiento.ced_tecnico` $ightarrow$ `tecnico.ced_tecnico` (`ON UPDATE CASCADE`)
6. `detalle_mantenimiento.num_orden` $ightarrow$ `mantenimiento.num_orden` (`ON DELETE CASCADE`)
7. `detalle_mantenimiento.id_repuesto` $ightarrow$ `repuesto.id_repuesto`
