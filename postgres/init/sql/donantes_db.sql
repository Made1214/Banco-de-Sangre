-- ============================================================
-- Tablas del servicio de donantes (base: donantes_db)
-- Se ejecuta con el usuario donantes_user, dueño de la base.
-- ============================================================

-- ---------- Donante ----------
CREATE TABLE donante (
    id_donante          SERIAL        PRIMARY KEY,
    cedula              VARCHAR(20)   NOT NULL,
    nombre              VARCHAR(60)   NOT NULL,
    apellido            VARCHAR(60)   NOT NULL,
    fecha_nacimiento    DATE          NOT NULL,
    sexo                CHAR(1)       NOT NULL,
    tipo_sanguineo      VARCHAR(3)    NOT NULL,
    telefono            VARCHAR(15)   NOT NULL,                                          -- RF-01 / RF-02:
    correo              VARCHAR(100)  NOT NULL,                                          -- datos de contacto
    direccion           VARCHAR(150)  NOT NULL,                                          -- obligatorios
    estado              VARCHAR(10)   NOT NULL DEFAULT 'Activo',
    fecha_registro      TIMESTAMPTZ   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fecha_actualizacion TIMESTAMPTZ   NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_donante_cedula   UNIQUE (cedula),                                   -- RN-02
    CONSTRAINT chk_donante_tipo    CHECK (tipo_sanguineo IN
                                   ('A+','A-','B+','B-','AB+','AB-','O+','O-')),     -- RN-01
    CONSTRAINT chk_donante_sexo    CHECK (sexo IN ('M','F')),
    CONSTRAINT chk_donante_estado  CHECK (estado IN ('Activo','Inactivo')),           -- RN-05
    CONSTRAINT chk_donante_nombre  CHECK (btrim(nombre) <> ''),
    CONSTRAINT chk_donante_apellido CHECK (btrim(apellido) <> '')
);

-- Para filtrar rápido por tipo sanguíneo y estado (RF-03)
CREATE INDEX idx_donante_tipo_estado ON donante (tipo_sanguineo, estado);

-- ---------- Donación ----------
CREATE TABLE donacion (
    id_donacion       SERIAL       PRIMARY KEY,
    id_donante        INT          NOT NULL,
    fecha_donacion    DATE         NOT NULL DEFAULT CURRENT_DATE,
    numero_constancia VARCHAR(20)  NOT NULL,                                          -- RN-18
    observaciones     VARCHAR(200),
    -- Referencia lógica (RL) al movimiento creado en el servicio de inventario.
    -- No tiene llave foránea porque esa tabla vive en otra base de datos.
    id_movimiento     INT,

    CONSTRAINT fk_donacion_donante FOREIGN KEY (id_donante)
        REFERENCES donante (id_donante) ON DELETE RESTRICT,
    CONSTRAINT chk_donacion_constancia CHECK (btrim(numero_constancia) <> '')
);

-- Para el historial de un donante ordenado por fecha (RF-06)
CREATE INDEX idx_donacion_donante_fecha ON donacion (id_donante, fecha_donacion DESC);

-- ---------- Trigger: actualiza la fecha de modificación ----------
-- (mismo patrón que el profesor usa en medicosdb)
CREATE FUNCTION fn_actualizar_fecha_modificacion() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    NEW.fecha_actualizacion = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_donante_actualizado
    BEFORE UPDATE ON donante
    FOR EACH ROW EXECUTE FUNCTION fn_actualizar_fecha_modificacion();
