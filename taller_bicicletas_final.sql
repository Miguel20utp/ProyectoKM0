-- ============================================================================
-- BASE DE DATOS FINAL: TALLER DE BICICLETAS
-- Motor: PostgreSQL
-- ============================================================================

CREATE TABLE IF NOT EXISTS "cliente" (
	"ced_cliente" VARCHAR(20),
	"nom_cliente" VARCHAR(100) NOT NULL,
	"cel_cliente" VARCHAR(20),
	"email_cliente" VARCHAR(100) NOT NULL UNIQUE,
	PRIMARY KEY("ced_cliente")
);

CREATE TABLE IF NOT EXISTS "tecnico" (
	"ced_tecnico" VARCHAR(20),
	"consecutivo" SERIAL UNIQUE NOT NULL,
	"nom_tecnico" VARCHAR(100) NOT NULL,
	PRIMARY KEY("ced_tecnico")
);

CREATE TABLE IF NOT EXISTS "tipo_bicicleta" (
	"id_tipo" SERIAL,
	"nom_tipo" VARCHAR(50) NOT NULL UNIQUE,
	PRIMARY KEY("id_tipo")
);

CREATE TABLE IF NOT EXISTS "marca_bicicleta" (
	"id_marca" SERIAL,
	"nom_marca" VARCHAR(50) NOT NULL UNIQUE,
	PRIMARY KEY("id_marca")
);

CREATE TABLE IF NOT EXISTS "bicicleta" (
	"id_bici" SERIAL,
	"ced_cliente" VARCHAR(20) NOT NULL,
	"id_tipo" INTEGER NOT NULL,
	"id_marca" INTEGER NOT NULL,
	"col_bici" VARCHAR(30),
	PRIMARY KEY("id_bici")
);

CREATE TABLE IF NOT EXISTS "repuesto" (
	"id_repuesto" SERIAL,
	"nom_repuesto" VARCHAR(100) NOT NULL,
	"precio_unitario" NUMERIC(10,2) NOT NULL CHECK("precio_unitario" >= 0),
	"stock" INTEGER NOT NULL DEFAULT 0 CHECK("stock" >= 0),
	PRIMARY KEY("id_repuesto")
);

CREATE TABLE IF NOT EXISTS "mantenimiento" (
	"num_orden" SERIAL,
	"id_bici" INTEGER NOT NULL,
	"ced_tecnico" VARCHAR(20) NOT NULL,
	"tipo_mante" VARCHAR(50) NOT NULL,
	"observaciones" TEXT,
	"fecha_entrada" DATE NOT NULL DEFAULT CURRENT_DATE,
	"fecha_salida" DATE,
	"se_realizo" BOOLEAN NOT NULL DEFAULT FALSE,
	"valor_mano_obra" NUMERIC(10,2) NOT NULL DEFAULT 0,
	"valor_total" NUMERIC(10,2) NOT NULL DEFAULT 0,
	PRIMARY KEY("num_orden")
);

CREATE TABLE IF NOT EXISTS "detalle_mantenimiento" (
	"id_detalle" SERIAL,
	"num_orden" INTEGER NOT NULL,
	"id_repuesto" INTEGER NOT NULL,
	"cantidad" INTEGER NOT NULL CHECK("cantidad" > 0),
	"precio_cobrado" NUMERIC(10,2) NOT NULL,
	PRIMARY KEY("id_detalle")
);

-- ============================================================================
-- RELACIONES (LLAVES FORÁNEAS)
-- ============================================================================

ALTER TABLE "bicicleta"
ADD FOREIGN KEY("ced_cliente") REFERENCES "cliente"("ced_cliente")
ON UPDATE CASCADE ON DELETE NO ACTION;

ALTER TABLE "bicicleta"
ADD FOREIGN KEY("id_tipo") REFERENCES "tipo_bicicleta"("id_tipo")
ON UPDATE NO ACTION ON DELETE NO ACTION;

ALTER TABLE "bicicleta"
ADD FOREIGN KEY("id_marca") REFERENCES "marca_bicicleta"("id_marca")
ON UPDATE NO ACTION ON DELETE NO ACTION;

ALTER TABLE "mantenimiento"
ADD FOREIGN KEY("id_bici") REFERENCES "bicicleta"("id_bici")
ON UPDATE NO ACTION ON DELETE NO ACTION;

ALTER TABLE "mantenimiento"
ADD FOREIGN KEY("ced_tecnico") REFERENCES "tecnico"("ced_tecnico")
ON UPDATE CASCADE ON DELETE NO ACTION;

ALTER TABLE "detalle_mantenimiento"
ADD FOREIGN KEY("num_orden") REFERENCES "mantenimiento"("num_orden")
ON UPDATE NO ACTION ON DELETE CASCADE;

ALTER TABLE "detalle_mantenimiento"
ADD FOREIGN KEY("id_repuesto") REFERENCES "repuesto"("id_repuesto")
ON UPDATE NO ACTION ON DELETE NO ACTION;
