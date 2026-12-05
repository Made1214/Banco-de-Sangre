# Usuarios que el servicio crea al arrancar, uno por cada actor de los casos de uso.
# Las contraseñas vienen del archivo .env, asi no quedan escritas en el codigo.

import logging

from decouple import config
from sqlalchemy.dialects.postgresql import insert

from app.database import database
from app.models.usuario import usuarios
from app.seguridad import cifrar_clave

logger = logging.getLogger(__name__)

USUARIOS_INICIALES = [
    ("registro", "Personal de registro", "registro", "CLAVE_REGISTRO"),
    ("admin", "Administrador", "admin", "CLAVE_ADMIN"),
    ("solicitante", "Personal solicitante", "solicitante", "CLAVE_SOLICITANTE"),
]


async def crear_usuarios_iniciales() -> None:
    for nombre_usuario, nombre, rol, variable in USUARIOS_INICIALES:
        # on_conflict_do_nothing: si el usuario ya existe no se toca su contraseña
        query = insert(usuarios).values(
            nombre_usuario=nombre_usuario,
            nombre=nombre,
            clave_hash=cifrar_clave(config(variable)),
            rol=rol,
        ).on_conflict_do_nothing(index_elements=["nombre_usuario"])
        await database.execute(query)
    logger.info("Usuarios iniciales listos (registro, admin, solicitante)")
