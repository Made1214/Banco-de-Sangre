-- ============================================================
-- Tablas del servicio de alertas (base: alertas_db)
-- Se ejecuta con el usuario alertas_user, dueño de la base.
-- ============================================================

CREATE TABLE alerta (
    id_alerta          SERIAL        PRIMARY KEY,
    -- Referencia lógica (RL) al tipo sanguíneo del inventario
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
    -- Una alerta resuelta debe tener fecha de cierre, y una abierta no
    CONSTRAINT chk_alerta_cierre CHECK ((estado = 'Resuelta') = (fecha_cierre IS NOT NULL))
);

-- RN-16: solo puede haber UNA alerta abierta (Activa o Atendida) por tipo.
-- Índice único "parcial": solo aplica a las filas que cumplen el WHERE.
CREATE UNIQUE INDEX uq_alerta_abierta_por_tipo
    ON alerta (tipo_sanguineo)
    WHERE estado IN ('Activa', 'Atendida');

-- Para el historial ordenado por fecha (RF-20)
CREATE INDEX idx_alerta_fecha ON alerta (fecha_generacion DESC);
