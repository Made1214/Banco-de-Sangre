from fastapi import APIRouter

from app.database import database

router = APIRouter(prefix="/inventario", tags=["salud"])


@router.get(
    "/salud",
    summary="Estado del servicio",
    description="Indica si el servicio y su base de datos están funcionando.",
)
async def verificar_salud():
    base_actual = await database.fetch_val("SELECT current_database()")
    return {"servicio": "inventario", "estado": "activo", "base_datos": base_actual}
