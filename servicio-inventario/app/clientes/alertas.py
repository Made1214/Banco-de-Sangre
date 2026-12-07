"""Comunicación con el servicio de alertas (HTTP REST + JSON, RNF-05).

Después de cada movimiento o cambio de nivel mínimo, el inventario le envía
al servicio de alertas el estado del tipo sanguíneo afectado (CU-10).
"""

import logging

import httpx
from decouple import config

logger = logging.getLogger(__name__)

ALERTAS_URL = config("ALERTAS_URL", default="http://alertas:8004")
TIEMPO_MAXIMO = 3  # segundos


async def notificar(tipo_sanguineo: str, cantidad_disponible: int, nivel_minimo: int) -> bool:
    """Envía el aviso. Devuelve True si llegó y False si el servicio no respondió."""
    datos = {
        "tipo_sanguineo": tipo_sanguineo,
        "cantidad_disponible": cantidad_disponible,
        "nivel_minimo": nivel_minimo,
    }
    try:
        async with httpx.AsyncClient(timeout=TIEMPO_MAXIMO) as cliente:
            respuesta = await cliente.post(f"{ALERTAS_URL}/alertas/evaluar", json=datos)
            respuesta.raise_for_status()
            return True
    except httpx.HTTPError as error:
        logger.warning("No se pudo avisar al servicio de alertas (%s): %s", tipo_sanguineo, error)
        return False
