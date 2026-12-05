CREATE TABLE usuario (
    id_usuario     SERIAL        PRIMARY KEY,
    nombre_usuario VARCHAR(30)   NOT NULL UNIQUE,
    nombre         VARCHAR(80)   NOT NULL,
    -- la contraseña nunca se guarda, solo su hash de Argon2
    clave_hash     VARCHAR(200)  NOT NULL,
    rol            VARCHAR(15)   NOT NULL,
    activo         BOOLEAN       NOT NULL DEFAULT TRUE,
    fecha_registro TIMESTAMPTZ   NOT NULL DEFAULT CURRENT_TIMESTAMP,

    -- los tres actores humanos de los casos de uso
    CONSTRAINT chk_usuario_rol CHECK (rol IN ('registro', 'admin', 'solicitante'))
);
