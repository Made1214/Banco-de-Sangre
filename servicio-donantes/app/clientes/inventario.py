"""Comunicación con el servicio de inventario (HTTP REST + JSON, RNF-05).

Al registrar una donación, el servicio de donantes le pide al inventario
que sume una unidad del tipo sanguíneo del donante (RN-07).
"""

import asyncio
import logging

import httpx
from decouple import config

logger = logging.getLogger(__name__)

# Dentro de Docker el inventario se encuentra por su nombre de servicio
INVENTARIO_URL = config("INVENTARIO_URL", default="http://inventario:8002")
TIEMPO_MAXIMO = 5  # segundos
INTENTOS = 2       # si no hay respuesta, se repite una vez la misma petición
ESPERA_ENTRE_INTENTOS = 0.5  # segundos


class InventarioNoDisponible(Exception):
    """El inventario no respondió o respondió con error."""


async def registrar_entrada(tipo_sanguineo: str, id_donacion: int) -> int:
    """Registra la entrada de 1 unidad y devuelve el id del movimiento creado.

    Si el inventario no responde (o responde con un error 5xx), se repite la misma
    petición una vez. Es seguro repetirla porque el id de la donación identifica la
    operación: si el inventario ya la había registrado, devuelve el mismo
    movimiento y no suma otra unidad (idempotencia).
    """
    datos = {
        "tipo_sanguineo": tipo_sanguineo,
        "cantidad": 1,
        "motivo": "Donacion",
        "referencia_origen": id_donacion,
    }
    ultimo_error: Exception | None = None
    for intento in range(1, INTENTOS + 1):
        try:
            async with httpx.AsyncClient(timeout=TIEMPO_MAXIMO) as cliente:
                respuesta = await cliente.post(f"{INVENTARIO_URL}/inventario/entradas", json=datos)
            if respuesta.status_code >= 500:
                raise httpx.HTTPStatusError("error del inventario", request=respuesta.request,
                                            response=respuesta)
            respuesta.raise_for_status()          # 4xx: datos rechazados, no se reintenta
            return respuesta.json()["id_movimiento"]
        except (httpx.TransportError, httpx.HTTPStatusError) as error:
            ultimo_error = error
            no_reintentable = (isinstance(error, httpx.HTTPStatusError)
                               and error.response.status_code < 500)
            if no_reintentable or intento == INTENTOS:
                break
            logger.warning("El inventario no respondió (intento %s); se repite la petición", intento)
            await asyncio.sleep(ESPERA_ENTRE_INTENTOS)
        except (KeyError, ValueError) as error:
            ultimo_error = error
            break
    logger.error("No se pudo registrar la entrada en el inventario: %s", ultimo_error)
    raise InventarioNoDisponible() from ultimo_error
