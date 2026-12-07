"""Comunicación con el servicio de inventario (HTTP REST + JSON, RNF-05).

Al registrar una donación, el servicio de donantes le pide al inventario
que sume una unidad del tipo sanguíneo del donante (RN-07).
"""

import logging

import httpx
from decouple import config

logger = logging.getLogger(__name__)

# Dentro de Docker el inventario se encuentra por su nombre de servicio
INVENTARIO_URL = config("INVENTARIO_URL", default="http://inventario:8002")
TIEMPO_MAXIMO = 5  # segundos que se espera la respuesta (sección 5.2)


class InventarioNoDisponible(Exception):
    """El inventario no respondió o respondió con error."""


async def registrar_entrada(tipo_sanguineo: str, id_donacion: int) -> int:
    """Registra la entrada de 1 unidad y devuelve el id del movimiento creado."""
    datos = {
        "tipo_sanguineo": tipo_sanguineo,
        "cantidad": 1,
        "motivo": "Donacion",
        "referencia_origen": id_donacion,
    }
    try:
        async with httpx.AsyncClient(timeout=TIEMPO_MAXIMO) as cliente:
            respuesta = await cliente.post(f"{INVENTARIO_URL}/inventario/entradas", json=datos)
            respuesta.raise_for_status()          # error si el código no es 2xx
            return respuesta.json()["id_movimiento"]
    except (httpx.HTTPError, KeyError, ValueError) as error:
        logger.error("No se pudo registrar la entrada en el inventario: %s", error)
        raise InventarioNoDisponible() from error
