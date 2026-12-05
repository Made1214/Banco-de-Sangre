"""Ruta de verificación: confirma que el servicio está vivo y conectado a su BD."""

from fastapi import APIRouter

from app.database import database

router = APIRouter(prefix="/solicitudes", tags=["salud"])


@router.get(
    "/salud",
    summary="Estado del servicio",
    description="Verificación técnica, no corresponde a un caso de uso. La web de apoyo la usa para mostrar si el servicio responde.",
)
async def verificar_salud():
    # Le preguntamos a PostgreSQL a qué base estamos conectados
    base_actual = await database.fetch_val("SELECT current_database()")
    return {"servicio": "solicitudes", "estado": "activo", "base_datos": base_actual}
