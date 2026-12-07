-- RF-13
CREATE TABLE solicitud (
    id_solicitud            SERIAL        PRIMARY KEY,
    nombre_receptor         VARCHAR(120)  NOT NULL,
    tipo_sanguineo_receptor VARCHAR(3)    NOT NULL,
    cantidad_unidades       SMALLINT      NOT NULL,
    prioridad               VARCHAR(10)   NOT NULL DEFAULT 'Normal',
    solicitante             VARCHAR(120)  NOT NULL,
    estado                  VARCHAR(12)   NOT NULL DEFAULT 'Pendiente',
    motivo_rechazo          VARCHAR(200),
    -- por que sigue Pendiente: faltan unidades o el inventario no respondio
    observacion             VARCHAR(200),
    fecha_solicitud         TIMESTAMPTZ   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fecha_resolucion        TIMESTAMPTZ,

    CONSTRAINT chk_solicitud_tipo      CHECK (tipo_sanguineo_receptor IN
                                       ('A+','A-','B+','B-','AB+','AB-','O+','O-')),
    CONSTRAINT chk_solicitud_cantidad  CHECK (cantidad_unidades > 0),
    CONSTRAINT chk_solicitud_prioridad CHECK (prioridad IN ('Normal','Urgente')),
    -- RN-12
    CONSTRAINT chk_solicitud_estado    CHECK (estado IN
                                       ('Pendiente','Aprobada','Rechazada','Cancelada')),
    CONSTRAINT chk_solicitud_receptor  CHECK (btrim(nombre_receptor) <> ''),
    CONSTRAINT chk_solicitud_solicitante CHECK (btrim(solicitante) <> '')
);

-- para listar las pendientes por prioridad y fecha (RN-13)
CREATE INDEX idx_solicitud_estado_fecha ON solicitud (estado, prioridad, fecha_solicitud);

-- unidades asignadas por tipo cuando se aprueba
CREATE TABLE detalle_solicitud (
    id_detalle              SERIAL      PRIMARY KEY,
    id_solicitud            INT         NOT NULL,
    tipo_sanguineo_asignado VARCHAR(3)  NOT NULL,
    cantidad_asignada       SMALLINT    NOT NULL,
    id_movimiento           INT,

    CONSTRAINT fk_detalle_solicitud FOREIGN KEY (id_solicitud)
        REFERENCES solicitud (id_solicitud) ON DELETE CASCADE,
    CONSTRAINT chk_detalle_cantidad CHECK (cantidad_asignada > 0)
);

CREATE INDEX idx_detalle_solicitud ON detalle_solicitud (id_solicitud);

-- se llena al iniciar el servicio (app/datos_iniciales.py)
CREATE TABLE compatibilidad (
    tipo_receptor     VARCHAR(3)  NOT NULL,
    tipo_donante      VARCHAR(3)  NOT NULL,
    orden_preferencia SMALLINT    NOT NULL,

    CONSTRAINT pk_compatibilidad PRIMARY KEY (tipo_receptor, tipo_donante)
);
