"""Conexión a la base de datos del servicio (mismo patrón visto en clase)."""

from databases import Database
from decouple import config
from sqlalchemy import MetaData, URL

# En Docker, DATABASE_HOST es "postgres", el nombre del servicio en el compose
DATABASE_URL = URL.create(
    "postgresql+asyncpg",
    username=config("DATABASE_USER"),
    password=config("DATABASE_PASSWORD"),
    host=config("DATABASE_HOST"),
    port=config("DATABASE_PORT", cast=int),
    database=config("DATABASE_NAME"),
)

# Con PRUEBAS=1 todo lo que se escribe se deshace al final,
# así las pruebas no dejan datos en la base
database = Database(
    DATABASE_URL.render_as_string(hide_password=False),
    force_rollback=config("PRUEBAS", default=False, cast=bool),
)

# Aquí se registran las tablas definidas en app/models
metadata = MetaData()
