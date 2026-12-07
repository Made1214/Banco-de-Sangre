# Usuarios que el servicio crea al arrancar, uno por cada actor de los casos de uso.
# Los roles ya los inserta usuarios_db.sql. Las contraseñas vienen del .env,
# asi no quedan escritas en el codigo ni en el repositorio.

import logging

from decouple import config
from sqlalchemy import select

from app.database import database
from app.models import roles, usuario_roles, usuarios
from app.security.password import hash_password

logger = logging.getLogger(__name__)

USUARIOS_INICIALES = [
    ("registro", "registro@banco.local", "REGISTRO", "CLAVE_REGISTRO"),
    ("admin", "admin@banco.local", "ADMIN", "CLAVE_ADMIN"),
    ("solicitante", "solicitante@banco.local", "SOLICITANTE", "CLAVE_SOLICITANTE"),
]


async def crear_usuarios_iniciales() -> None:
    for username, email, rol, variable in USUARIOS_INICIALES:
        # si ya existe no se toca, para no cambiarle la contraseña
        existe = await database.fetch_val(select(usuarios.c.id).where(usuarios.c.username == username))
        if existe is not None:
            continue
        async with database.transaction():
            usuario_id = await database.fetch_val(
                usuarios.insert()
                .values(username=username, email=email, password_hash=hash_password(config(variable)))
                .returning(usuarios.c.id)
            )
            rol_id = await database.fetch_val(select(roles.c.id).where(roles.c.nombre == rol))
            await database.execute(usuario_roles.insert().values(usuario_id=usuario_id, rol_id=rol_id))
        logger.info("Usuario inicial '%s' creado con el rol %s", username, rol)
