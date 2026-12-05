-- RF-01: datos del donante. no se borran, se marcan Inactivo (RN-05)
CREATE TABLE donante (
    id_donante          SERIAL        PRIMARY KEY,
    cedula              VARCHAR(20)   NOT NULL,
    nombre              VARCHAR(60)   NOT NULL,
    apellido            VARCHAR(60)   NOT NULL,
    fecha_nacimiento    DATE          NOT NULL,
    sexo                CHAR(1)       NOT NULL,
    tipo_sanguineo      VARCHAR(3)    NOT NULL,
    telefono            VARCHAR(15)   NOT NULL,
    correo              VARCHAR(100)  NOT NULL,
    direccion           VARCHAR(150)  NOT NULL,
    estado              VARCHAR(10)   NOT NULL DEFAULT 'Activo',
    fecha_registro      TIMESTAMPTZ   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fecha_actualizacion TIMESTAMPTZ   NOT NULL DEFAULT CURRENT_TIMESTAMP,

    -- RN-02
    CONSTRAINT uq_donante_cedula   UNIQUE (cedula),
    -- RN-01
    CONSTRAINT chk_donante_tipo    CHECK (tipo_sanguineo IN
                                   ('A+','A-','B+','B-','AB+','AB-','O+','O-')),
    CONSTRAINT chk_donante_sexo    CHECK (sexo IN ('M','F')),
    CONSTRAINT chk_donante_estado  CHECK (estado IN ('Activo','Inactivo')),
    CONSTRAINT chk_donante_nombre  CHECK (btrim(nombre) <> ''),
    CONSTRAINT chk_donante_apellido CHECK (btrim(apellido) <> '')
);

CREATE INDEX idx_donante_tipo_estado ON donante (tipo_sanguineo, estado);

-- cada donacion es una unidad (RN-07)
CREATE TABLE donacion (
    id_donacion       SERIAL       PRIMARY KEY,
    id_donante        INT          NOT NULL,
    fecha_donacion    DATE         NOT NULL DEFAULT CURRENT_DATE,
    numero_constancia VARCHAR(20)  NOT NULL,
    observaciones     VARCHAR(200),
    -- movimiento del inventario (otra base, sin llave foranea)
    id_movimiento     INT,

    CONSTRAINT fk_donacion_donante FOREIGN KEY (id_donante)
        REFERENCES donante (id_donante) ON DELETE RESTRICT,
    -- RN-18
    CONSTRAINT chk_donacion_constancia CHECK (btrim(numero_constancia) <> '')
);

CREATE INDEX idx_donacion_donante_fecha ON donacion (id_donante, fecha_donacion DESC);

-- guarda la fecha de cada actualizacion del donante (CU-03)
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
