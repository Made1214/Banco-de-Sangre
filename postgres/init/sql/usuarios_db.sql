-- mismas tablas que db_usuarios del usuario-service visto en clase
CREATE TABLE usuarios (
    id                UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    username          VARCHAR(50)   NOT NULL,
    email             VARCHAR(150)  NOT NULL,
    -- solo se guarda el hash de Argon2id, nunca la contraseña
    password_hash     VARCHAR(255)  NOT NULL,
    activo            BOOLEAN       NOT NULL DEFAULT TRUE,
    bloqueado         BOOLEAN       NOT NULL DEFAULT FALSE,
    intentos_fallidos SMALLINT      NOT NULL DEFAULT 0,
    ultimo_login      TIMESTAMPTZ,
    creado_en         TIMESTAMPTZ   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    actualizado_en    TIMESTAMPTZ   NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_usuarios_username UNIQUE (username),
    CONSTRAINT uq_usuarios_email    UNIQUE (email),
    CONSTRAINT ck_usuarios_intentos_fallidos CHECK (intentos_fallidos >= 0)
);

CREATE TABLE roles (
    id          SMALLINT      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre      VARCHAR(50)   NOT NULL,
    descripcion VARCHAR(255),
    activo      BOOLEAN       NOT NULL DEFAULT TRUE,

    CONSTRAINT uq_roles_nombre UNIQUE (nombre)
);

-- un usuario puede tener uno o mas roles
CREATE TABLE usuario_roles (
    usuario_id  UUID         NOT NULL,
    rol_id      SMALLINT     NOT NULL,
    asignado_en TIMESTAMPTZ  NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (usuario_id, rol_id),
    CONSTRAINT fk_usuario_roles_usuario FOREIGN KEY (usuario_id)
        REFERENCES usuarios (id) ON DELETE CASCADE,
    CONSTRAINT fk_usuario_roles_rol FOREIGN KEY (rol_id)
        REFERENCES roles (id) ON DELETE RESTRICT
);

-- los tres actores humanos de los casos de uso
INSERT INTO roles (nombre, descripcion) VALUES
    ('REGISTRO',    'Personal de registro de donantes'),
    ('ADMIN',       'Administrador del banco de sangre'),
    ('SOLICITANTE', 'Personal que solicita unidades de sangre');
