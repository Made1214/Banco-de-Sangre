-- Tablas del servicio de inventario (base: inventario_db)
-- Se ejecuta con el usuario inventario_user, dueño de la base.

-- Existencia: un registro por tipo sanguíneo
CREATE TABLE existencia (
    tipo_sanguineo      VARCHAR(3)   PRIMARY KEY,
    cantidad_disponible INT          NOT NULL DEFAULT 0,
    nivel_minimo        INT          NOT NULL DEFAULT 10,                    -- RN-15
    fecha_actualizacion TIMESTAMPTZ  NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT chk_existencia_tipo     CHECK (tipo_sanguineo IN
                                       ('A+','A-','B+','B-','AB+','AB-','O+','O-')),  -- RN-01
    CONSTRAINT chk_existencia_cantidad CHECK (cantidad_disponible >= 0),     -- RN-14
    CONSTRAINT chk_existencia_minimo   CHECK (nivel_minimo >= 0)             -- RN-15
);

-- Los 8 tipos empiezan con 0 unidades y nivel mínimo 10 (RN-15)
INSERT INTO existencia (tipo_sanguineo) VALUES
    ('A+'), ('A-'), ('B+'), ('B-'), ('AB+'), ('AB-'), ('O+'), ('O-');

-- Movimiento: historial de entradas y salidas
CREATE TABLE movimiento (
    id_movimiento       SERIAL       PRIMARY KEY,
    tipo_sanguineo      VARCHAR(3)   NOT NULL,
    tipo_movimiento     VARCHAR(10)  NOT NULL,
    motivo              VARCHAR(15)  NOT NULL,
    cantidad            INT          NOT NULL,
    cantidad_resultante INT          NOT NULL,   -- existencias que quedaron después
    -- Referencia lógica (RL): id de la donación o de la solicitud que lo originó
    referencia_origen   INT,
    fecha_movimiento    TIMESTAMPTZ  NOT NULL DEFAULT CURRENT_TIMESTAMP,      -- RNF-09

    CONSTRAINT fk_movimiento_existencia FOREIGN KEY (tipo_sanguineo)
        REFERENCES existencia (tipo_sanguineo),
    CONSTRAINT chk_movimiento_tipo      CHECK (tipo_movimiento IN ('Entrada','Salida')),
    CONSTRAINT chk_movimiento_motivo    CHECK (motivo IN ('Donacion','Solicitud','Descarte')),
    CONSTRAINT chk_movimiento_cantidad  CHECK (cantidad > 0),
    CONSTRAINT chk_movimiento_resultante CHECK (cantidad_resultante >= 0)
);

-- Para el historial filtrado por tipo y fecha (RF-11)
CREATE INDEX idx_movimiento_tipo_fecha ON movimiento (tipo_sanguineo, fecha_movimiento DESC);

-- Idempotencia: una misma operación (motivo + referencia de origen) no se puede
-- registrar dos veces para el mismo tipo. Si el servicio que llama reintenta la
-- petición (por ejemplo, porque no recibió la respuesta), no se duplica el movimiento.
CREATE UNIQUE INDEX uq_movimiento_operacion
    ON movimiento (tipo_movimiento, motivo, referencia_origen, tipo_sanguineo)
    WHERE referencia_origen IS NOT NULL;

-- Aviso pendiente: avisos por enviar al servicio de alertas.
-- Funciona como bandeja de salida (patrón outbox): cada movimiento anota aquí
-- el aviso en su misma transacción y después se envía a alertas. Si alertas
-- no responde, o el inventario se cae antes de enviarlo, el aviso no se pierde:
-- la tarea en segundo plano lo reenvía.
CREATE TABLE aviso_pendiente (
    id_aviso        SERIAL       PRIMARY KEY,
    tipo_sanguineo  VARCHAR(3)   NOT NULL,
    -- Sube cada vez que otro movimiento del mismo tipo anota el aviso. Así, si
    -- llega un movimiento mientras se envía el aviso anterior, no se borra el nuevo.
    version         INT          NOT NULL DEFAULT 1,
    fecha_aviso     TIMESTAMPTZ  NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_aviso_existencia FOREIGN KEY (tipo_sanguineo)
        REFERENCES existencia (tipo_sanguineo),
    CONSTRAINT uq_aviso_tipo UNIQUE (tipo_sanguineo)      -- basta un aviso por tipo
);

-- Evaluación inicial (RN-16): los 8 tipos empiezan con 0 unidades y mínimo 10,
-- es decir, por debajo del mínimo. Se deja un aviso por tipo para que, al
-- arrancar, el inventario los envíe y el servicio de alertas cree las alertas.
INSERT INTO aviso_pendiente (tipo_sanguineo)
    SELECT tipo_sanguineo FROM existencia;

-- Trigger: actualiza la fecha de modificación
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
