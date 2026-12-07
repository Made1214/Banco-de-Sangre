CREATE TABLE alerta (
    id_alerta          SERIAL        PRIMARY KEY,
    tipo_sanguineo     VARCHAR(3)    NOT NULL,
    cantidad_detectada INT           NOT NULL,
    nivel_minimo       INT           NOT NULL,
    estado             VARCHAR(10)   NOT NULL DEFAULT 'Activa',
    mensaje            VARCHAR(200)  NOT NULL,
    fecha_generacion   TIMESTAMPTZ   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fecha_cierre       TIMESTAMPTZ,
    observacion        VARCHAR(200),

    CONSTRAINT chk_alerta_tipo   CHECK (tipo_sanguineo IN
                                 ('A+','A-','B+','B-','AB+','AB-','O+','O-')),
    CONSTRAINT chk_alerta_estado CHECK (estado IN ('Activa','Atendida','Resuelta')),
    -- solo una alerta resuelta tiene fecha de cierre
    CONSTRAINT chk_alerta_cierre CHECK ((estado = 'Resuelta') = (fecha_cierre IS NOT NULL))
);

-- RN-16: una sola alerta abierta por tipo
CREATE UNIQUE INDEX uq_alerta_abierta_por_tipo
    ON alerta (tipo_sanguineo)
    WHERE estado IN ('Activa', 'Atendida');

CREATE INDEX idx_alerta_fecha ON alerta (fecha_generacion DESC);
