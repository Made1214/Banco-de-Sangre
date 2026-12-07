# Llamadas HTTP al inventario: consultar existencias, ver salidas ya hechas y registrar la salida.

import logging

import httpx
from decouple import config

from app.security.jwt import encabezado_de_servicio

logger = logging.getLogger(__name__)

INVENTARIO_URL = config("INVENTARIO_URL", default="http://inventario:8002")
TIEMPO_MAXIMO = 5


class InventarioNoDisponible(Exception):
    pass


class ExistenciasInsuficientes(Exception):
    pass


async def obtener_existencias() -> dict[str, int]:
    try:
        async with httpx.AsyncClient(timeout=TIEMPO_MAXIMO) as cliente:
            respuesta = await cliente.get(f"{INVENTARIO_URL}/inventario",
                                         headers=encabezado_de_servicio("solicitudes"))
            respuesta.raise_for_status()
            return {e["tipo_sanguineo"]: e["cantidad_disponible"] for e in respuesta.json()}
    except (httpx.HTTPError, KeyError, ValueError, TypeError) as error:
        logger.error("No se pudieron consultar las existencias: %s", error)
        raise InventarioNoDisponible() from error


# salidas que el inventario ya registro para esta solicitud
async def salidas_registradas(id_solicitud: int) -> list[dict]:
    try:
        async with httpx.AsyncClient(timeout=TIEMPO_MAXIMO) as cliente:
            respuesta = await cliente.get(
                f"{INVENTARIO_URL}/inventario/movimientos",
                params={"motivo": "Solicitud", "referencia_origen": id_solicitud},
                headers=encabezado_de_servicio("solicitudes"),
            )
            respuesta.raise_for_status()
            return [_movimiento(m) for m in respuesta.json() if m["tipo_movimiento"] == "Salida"]
    except (httpx.HTTPError, KeyError, ValueError, TypeError) as error:
        logger.error("No se pudieron consultar las salidas de la solicitud %s: %s", id_solicitud, error)
        raise InventarioNoDisponible() from error


def _movimiento(m: dict) -> dict:
    return {"tipo_sanguineo": m["tipo_sanguineo"], "cantidad": m["cantidad"],
            "id_movimiento": m["id_movimiento"]}


async def registrar_salida(id_solicitud: int, asignacion: list[tuple[str, int]]) -> list[dict]:
    datos = {
        "motivo": "Solicitud",
        "referencia_origen": id_solicitud,
        "detalles": [{"tipo_sanguineo": tipo, "cantidad": cantidad} for tipo, cantidad in asignacion],
    }
    try:
        async with httpx.AsyncClient(timeout=TIEMPO_MAXIMO) as cliente:
            respuesta = await cliente.post(f"{INVENTARIO_URL}/inventario/salidas", json=datos,
                                          headers=encabezado_de_servicio("solicitudes"))
    except httpx.HTTPError as error:
        logger.error("El inventario no respondió al registrar la salida: %s", error)
        raise InventarioNoDisponible() from error

    # 409: las existencias cambiaron desde que se consultaron
    if respuesta.status_code == 409:
        raise ExistenciasInsuficientes(respuesta.json().get("detail", ""))
    if respuesta.status_code != 201:
        logger.error("Respuesta inesperada del inventario: %s %s", respuesta.status_code, respuesta.text)
        raise InventarioNoDisponible()
    try:
        return [_movimiento(m) for m in respuesta.json()]
    except (KeyError, ValueError, TypeError) as error:
        raise InventarioNoDisponible() from error
