"""Punto de entrada del microservicio de solicitudes."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from asyncpg.exceptions import PostgresError
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.database import database
from app.datos_iniciales import cargar_compatibilidad
from app.routers import solicitudes, salud

# ---------- Logs: se guardan en logs/app.log y también se muestran en consola ----------
Path("logs").mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.FileHandler("logs/app.log"), logging.StreamHandler()],
)
logger = logging.getLogger(__name__)


# ---------- Ciclo de vida: abrir y cerrar la conexión a la BD ----------
@asynccontextmanager
async def lifespan(app: FastAPI):
    await database.connect()
    logger.info("Conectado a la base de datos")
    # Al iniciar se carga la tabla de compatibilidad (Tarea 2, sección 7)
    await cargar_compatibilidad()
    try:
        yield
    finally:
        await database.disconnect()


# La documentación queda en /solicitudes/docs para que funcione a través del gateway (RNF-10)
app = FastAPI(
    title="Servicio de solicitudes",
    description="Solicitudes de sangre: compatibilidad, asignación de unidades y seguimiento",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/solicitudes/docs",
    openapi_url="/solicitudes/openapi.json",
    redoc_url=None,
)


# ---------- Manejo de errores de PostgreSQL ----------
@app.exception_handler(PostgresError)
async def database_error_handler(request: Request, exc: PostgresError):
    logger.error("Error en PostgreSQL: %s", type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content={"detail": "No se pudo completar la operación en la base de datos"},
    )


# ---------- La base de datos no responde (apagada o reiniciándose) ----------
# Si no se puede abrir la conexión, Python lanza un OSError (error de red).
@app.exception_handler(OSError)
async def database_unavailable_handler(request: Request, exc: OSError):
    logger.error("No se pudo conectar a la base de datos: %s", exc)
    return JSONResponse(
        status_code=503,
        content={"detail": "La base de datos no está disponible en este momento. Intente más tarde."},
    )


# ---------- Errores de validación en español (RNF-10) ----------
# Pydantic genera los mensajes en inglés; aquí se traducen y se indica el campo con error.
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


# ---------- Rutas ----------
app.include_router(salud.router)
app.include_router(solicitudes.router)
