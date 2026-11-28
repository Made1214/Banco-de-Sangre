"""Punto de entrada del microservicio de inventario."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from asyncpg.exceptions import PostgresError
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.database import database
from app.routers import salud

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
    try:
        yield
    finally:
        await database.disconnect()


# La documentación queda en /inventario/docs para que funcione a través del gateway (RNF-10)
app = FastAPI(
    title="Servicio de inventario",
    description="Existencias por tipo sanguíneo, entradas, salidas y nivel mínimo",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/inventario/docs",
    openapi_url="/inventario/openapi.json",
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


# ---------- Rutas ----------
app.include_router(salud.router)
