CREATE TABLE existencia (
    tipo_sanguineo      VARCHAR(3)   PRIMARY KEY,
    cantidad_disponible INT          NOT NULL DEFAULT 0,
    nivel_minimo        INT          NOT NULL DEFAULT 10,
    fecha_actualizacion TIMESTAMPTZ  NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT chk_existencia_tipo     CHECK (tipo_sanguineo IN
                                       ('A+','A-','B+','B-','AB+','AB-','O+','O-')),
    CONSTRAINT chk_existencia_cantidad CHECK (cantidad_disponible >= 0),
    CONSTRAINT chk_existencia_minimo   CHECK (nivel_minimo >= 0)
);

INSERT INTO existencia (tipo_sanguineo) VALUES
    ('A+'), ('A-'), ('B+'), ('B-'), ('AB+'), ('AB-'), ('O+'), ('O-');

CREATE TABLE movimiento (
    id_movimiento       SERIAL       PRIMARY KEY,
    tipo_sanguineo      VARCHAR(3)   NOT NULL,
    tipo_movimiento     VARCHAR(10)  NOT NULL,
    motivo              VARCHAR(15)  NOT NULL,
    cantidad            INT          NOT NULL,
    cantidad_resultante INT          NOT NULL,
    referencia_origen   INT,
    fecha_movimiento    TIMESTAMPTZ  NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_movimiento_existencia FOREIGN KEY (tipo_sanguineo)
        REFERENCES existencia (tipo_sanguineo),
    CONSTRAINT chk_movimiento_tipo      CHECK (tipo_movimiento IN ('Entrada','Salida')),
    CONSTRAINT chk_movimiento_motivo    CHECK (motivo IN ('Donacion','Solicitud','Descarte')),
    CONSTRAINT chk_movimiento_cantidad  CHECK (cantidad > 0),
    CONSTRAINT chk_movimiento_resultante CHECK (cantidad_resultante >= 0)
);

CREATE INDEX idx_movimiento_tipo_fecha ON movimiento (tipo_sanguineo, fecha_movimiento DESC);

CREATE UNIQUE INDEX uq_movimiento_operacion
    ON movimiento (tipo_movimiento, motivo, referencia_origen, tipo_sanguineo)
    WHERE referencia_origen IS NOT NULL;

CREATE TABLE aviso_pendiente (
    id_aviso        SERIAL       PRIMARY KEY,
    tipo_sanguineo  VARCHAR(3)   NOT NULL,
    version         INT          NOT NULL DEFAULT 1,
    fecha_aviso     TIMESTAMPTZ  NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_aviso_existencia FOREIGN KEY (tipo_sanguineo)
        REFERENCES existencia (tipo_sanguineo),
    CONSTRAINT uq_aviso_tipo UNIQUE (tipo_sanguineo)
);

INSERT INTO aviso_pendiente (tipo_sanguineo)
    SELECT tipo_sanguineo FROM existencia;

CREATE FUNCTION fn_actualizar_fecha_modificacion() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    NEW.fecha_actualizacion = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_existencia_actualizada
    BEFORE UPDATE ON existencia
    FOR EACH ROW EXECUTE FUNCTION fn_actualizar_fecha_modificacion();
