from databases import Database
from decouple import config
from sqlalchemy import MetaData, URL

# cada servicio entra con su propio usuario; los datos vienen de variables de entorno (RNF-08)
DATABASE_URL = URL.create(
    "postgresql+asyncpg",
    username=config("DATABASE_USER"),
    password=config("DATABASE_PASSWORD"),
    host=config("DATABASE_HOST"),
    port=config("DATABASE_PORT", cast=int),
    database=config("DATABASE_NAME"),
)

database = Database(
    DATABASE_URL.render_as_string(hide_password=False),
    # en las pruebas todo se deshace al final
    force_rollback=config("PRUEBAS", default=False, cast=bool),
)

metadata = MetaData()
