-- ============================================================
-- Tablas del servicio de solicitudes (base: solicitudes_db)
-- Se ejecuta con el usuario solicitudes_user, dueño de la base.
-- ============================================================

-- ---------- Solicitud ----------
CREATE TABLE solicitud (
    id_solicitud            SERIAL        PRIMARY KEY,
    nombre_receptor         VARCHAR(120)  NOT NULL,
    tipo_sanguineo_receptor VARCHAR(3)    NOT NULL,
    cantidad_unidades       SMALLINT      NOT NULL,
    prioridad               VARCHAR(10)   NOT NULL DEFAULT 'Normal',
    solicitante             VARCHAR(120)  NOT NULL,
    estado                  VARCHAR(12)   NOT NULL DEFAULT 'Pendiente',
    motivo_rechazo          VARCHAR(200),
    fecha_solicitud         TIMESTAMPTZ   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fecha_resolucion        TIMESTAMPTZ,

    CONSTRAINT chk_solicitud_tipo      CHECK (tipo_sanguineo_receptor IN
                                       ('A+','A-','B+','B-','AB+','AB-','O+','O-')),
    CONSTRAINT chk_solicitud_cantidad  CHECK (cantidad_unidades > 0),
    CONSTRAINT chk_solicitud_prioridad CHECK (prioridad IN ('Normal','Urgente')),
    CONSTRAINT chk_solicitud_estado    CHECK (estado IN
                                       ('Pendiente','Aprobada','Rechazada','Cancelada')),  -- RN-12
    CONSTRAINT chk_solicitud_receptor  CHECK (btrim(nombre_receptor) <> ''),
    CONSTRAINT chk_solicitud_solicitante CHECK (btrim(solicitante) <> '')
);

-- Para la lista de pendientes: urgentes primero y luego por fecha (RN-13)
CREATE INDEX idx_solicitud_estado_fecha ON solicitud (estado, prioridad, fecha_solicitud);

-- ---------- Detalle: unidades asignadas por tipo a una solicitud aprobada ----------
CREATE TABLE detalle_solicitud (
    id_detalle              SERIAL      PRIMARY KEY,
    id_solicitud            INT         NOT NULL,
    tipo_sanguineo_asignado VARCHAR(3)  NOT NULL,
    cantidad_asignada       SMALLINT    NOT NULL,
    -- Referencia lógica (RL) al movimiento de salida del inventario
    id_movimiento           INT,

    CONSTRAINT fk_detalle_solicitud FOREIGN KEY (id_solicitud)
        REFERENCES solicitud (id_solicitud) ON DELETE CASCADE,
    CONSTRAINT chk_detalle_cantidad CHECK (cantidad_asignada > 0)
);

CREATE INDEX idx_detalle_solicitud ON detalle_solicitud (id_solicitud);

-- ---------- Compatibilidad de glóbulos rojos (RN-08 y RN-09) ----------
CREATE TABLE compatibilidad (
    tipo_receptor     VARCHAR(3)  NOT NULL,
    tipo_donante      VARCHAR(3)  NOT NULL,
    orden_preferencia SMALLINT    NOT NULL,   -- 1 = se usa primero

    CONSTRAINT pk_compatibilidad PRIMARY KEY (tipo_receptor, tipo_donante)
);

-- Las 27 combinaciones válidas, en el orden de preferencia de la Tarea 2:
-- primero el mismo tipo del receptor y al final O-, por ser donante universal.
INSERT INTO compatibilidad (tipo_receptor, tipo_donante, orden_preferencia) VALUES
    ('O-',  'O-',  1),
    ('O+',  'O+',  1), ('O+',  'O-',  2),
    ('A-',  'A-',  1), ('A-',  'O-',  2),
    ('A+',  'A+',  1), ('A+',  'A-',  2), ('A+',  'O+',  3), ('A+',  'O-',  4),
    ('B-',  'B-',  1), ('B-',  'O-',  2),
    ('B+',  'B+',  1), ('B+',  'B-',  2), ('B+',  'O+',  3), ('B+',  'O-',  4),
    ('AB-', 'AB-', 1), ('AB-', 'A-',  2), ('AB-', 'B-',  3), ('AB-', 'O-',  4),
    ('AB+', 'AB+', 1), ('AB+', 'AB-', 2), ('AB+', 'A+',  3), ('AB+', 'A-',  4),
    ('AB+', 'B+',  5), ('AB+', 'B-',  6), ('AB+', 'O+',  7), ('AB+', 'O-',  8);
