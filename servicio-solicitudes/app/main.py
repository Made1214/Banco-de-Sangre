# Servicio de solicitudes (puerto 8003, base solicitudes_db)
# Registra las solicitudes de sangre; el personal del inventario las aprueba o rechaza
# (RF-13 a RF-18). Al aprobar consulta las existencias al inventario, reparte las unidades con la tabla de
# compatibilidad (reglas.py y datos_iniciales.py) y pide al inventario la salida.
# El codigo esta separado por capas: routers/ tiene las rutas, schemas/ valida
# los datos que entran y salen, y models/ describe las tablas de la base.

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from asyncpg.exceptions import PostgresError
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.database import database
from app.security.jwt import get_jwt_settings
from app.datos_iniciales import actualizar_tablas, cargar_compatibilidad
from app.routers import solicitudes, salud

# logs en consola y en logs/app.log
Path("logs").mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.FileHandler("logs/app.log"), logging.StreamHandler()],
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # revisa JWT_SECRET_KEY antes de aceptar peticiones
    get_jwt_settings()
    await database.connect()
    logger.info("Conectado a la base de datos")
    await actualizar_tablas()
    # llena la tabla de compatibilidad si todavia esta vacia
    await cargar_compatibilidad()
    try:
        yield
    finally:
        await database.disconnect()


# docs con el prefijo del servicio para abrirlas desde el gateway (RNF-10)
app = FastAPI(
    title="Servicio de solicitudes",
    description="Solicitudes de sangre: compatibilidad, asignación de unidades y seguimiento",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/solicitudes/docs",
    openapi_url="/solicitudes/openapi.json",
    redoc_url=None,
)


# error de postgres: se guarda en el log y al cliente no se le muestran detalles
@app.exception_handler(PostgresError)
async def database_error_handler(request: Request, exc: PostgresError):
    logger.error("Error en PostgreSQL: %s", type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content={"detail": "No se pudo completar la operación en la base de datos"},
    )


# si postgres esta apagado se responde 503 en vez de un error 500
@app.exception_handler(OSError)
async def database_unavailable_handler(request: Request, exc: OSError):
    logger.error("No se pudo conectar a la base de datos: %s", exc)
    return JSONResponse(
        status_code=503,
        content={"detail": "La base de datos no está disponible en este momento. Intente más tarde."},
    )


# pydantic da los errores en ingles; aqui se pasan a mensajes en español (RNF-10)
EJEMPLOS = {"tipo_sanguineo_receptor": "O+"}


def traducir_error(error: dict) -> str:
    tipo = error["type"]
    campo = error["loc"][-1]
    if tipo == "missing":
        return "Campo obligatorio."
    if tipo == "string_pattern_mismatch":
        return f"Formato inválido. Ejemplo: {EJEMPLOS.get(campo, '')}".strip()
    if tipo == "literal_error":
        opciones = error["ctx"]["expected"].replace(" or ", " o ")
        return f"Valor no permitido. Opciones: {opciones}."
    if tipo == "string_too_short":
        return f"Debe tener al menos {error['ctx']['min_length']} caracteres."
    if tipo == "string_too_long":
        return f"Debe tener como máximo {error['ctx']['max_length']} caracteres."
    if tipo.startswith("date"):
        return "Fecha inválida. Use el formato AAAA-MM-DD."
    if tipo == "greater_than_equal":
        return f"Debe ser un número mayor o igual a {error['ctx']['ge']}."
    if tipo == "less_than_equal":
        return f"Debe ser un número menor o igual a {error['ctx']['le']}."
    if tipo.startswith("int") or tipo.startswith("greater_than"):
        return "Debe ser un número entero positivo."
    return "Valor inválido."


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    errores = [
        {"campo": str(error["loc"][-1]), "mensaje": traducir_error(error)}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": "Datos inválidos", "errores": errores})


app.include_router(salud.router)
app.include_router(solicitudes.router)
