# Llamada HTTP al servicio de alertas.

import logging

import httpx
from decouple import config

from app.security.jwt import encabezado_de_servicio

logger = logging.getLogger(__name__)

ALERTAS_URL = config("ALERTAS_URL", default="http://alertas:8004")
TIEMPO_MAXIMO = 3


# devuelve False si alertas no responde, asi el aviso se queda pendiente
async def notificar(tipo_sanguineo: str, cantidad_disponible: int, nivel_minimo: int) -> bool:
    datos = {
        "tipo_sanguineo": tipo_sanguineo,
        "cantidad_disponible": cantidad_disponible,
        "nivel_minimo": nivel_minimo,
    }
    try:
        async with httpx.AsyncClient(timeout=TIEMPO_MAXIMO) as cliente:
            respuesta = await cliente.post(f"{ALERTAS_URL}/alertas/evaluar", json=datos,
                                          headers=encabezado_de_servicio("inventario"))
            respuesta.raise_for_status()
            return True
    except httpx.HTTPError as error:
        logger.warning("No se pudo avisar al servicio de alertas (%s): %s", tipo_sanguineo, error)
        return False
