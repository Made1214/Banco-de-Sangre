"""Comunicación con el servicio de inventario (HTTP REST + JSON, RNF-05).

El servicio de solicitudes consulta las existencias y, si aprueba una
solicitud, le pide al inventario que registre la salida (sección 5.2).
"""

import logging

import httpx
from decouple import config

logger = logging.getLogger(__name__)

INVENTARIO_URL = config("INVENTARIO_URL", default="http://inventario:8002")
TIEMPO_MAXIMO = 5  # segundos


class InventarioNoDisponible(Exception):
    """El inventario no respondió o respondió con un error inesperado."""


class ExistenciasInsuficientes(Exception):
    """El inventario rechazó la salida (409): las existencias cambiaron."""


async def obtener_existencias() -> dict[str, int]:
    """Devuelve {tipo_sanguineo: cantidad_disponible} de los 8 tipos."""
    try:
        async with httpx.AsyncClient(timeout=TIEMPO_MAXIMO) as cliente:
            respuesta = await cliente.get(f"{INVENTARIO_URL}/inventario")
            respuesta.raise_for_status()
            return {e["tipo_sanguineo"]: e["cantidad_disponible"] for e in respuesta.json()}
    except (httpx.HTTPError, KeyError, ValueError, TypeError) as error:
        logger.error("No se pudieron consultar las existencias: %s", error)
        raise InventarioNoDisponible() from error


async def registrar_salida(id_solicitud: int, asignacion: list[tuple[str, int]]) -> list[int]:
    """Registra la salida de todas las unidades asignadas (todo o nada).

    Devuelve los id_movimiento en el mismo orden de la asignación.
    """
    datos = {
        "motivo": "Solicitud",
        "referencia_origen": id_solicitud,
        "detalles": [{"tipo_sanguineo": tipo, "cantidad": cantidad} for tipo, cantidad in asignacion],
    }
    try:
        async with httpx.AsyncClient(timeout=TIEMPO_MAXIMO) as cliente:
            respuesta = await cliente.post(f"{INVENTARIO_URL}/inventario/salidas", json=datos)
    except httpx.HTTPError as error:
        logger.error("El inventario no respondió al registrar la salida: %s", error)
        raise InventarioNoDisponible() from error

    if respuesta.status_code == 409:
        raise ExistenciasInsuficientes(respuesta.json().get("detail", ""))
    if respuesta.status_code != 201:
        logger.error("Respuesta inesperada del inventario: %s %s", respuesta.status_code, respuesta.text)
        raise InventarioNoDisponible()
    return [movimiento["id_movimiento"] for movimiento in respuesta.json()]
