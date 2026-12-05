# Llamada HTTP del servicio de donantes al inventario.

import asyncio
import logging

import httpx
from decouple import config

from app.security.jwt import encabezado_de_servicio

logger = logging.getLogger(__name__)

# dentro de la red de docker el servicio se encuentra por su nombre
INVENTARIO_URL = config("INVENTARIO_URL", default="http://inventario:8002")
TIEMPO_MAXIMO = 5
INTENTOS = 2
ESPERA_ENTRE_INTENTOS = 0.5


class InventarioNoDisponible(Exception):
    pass


# pide al inventario sumar 1 unidad y devuelve el id del movimiento.
# se envia el id de la donacion para que una peticion repetida no sume dos veces
async def registrar_entrada(tipo_sanguineo: str, id_donacion: int) -> int:
    datos = {
        "tipo_sanguineo": tipo_sanguineo,
        "cantidad": 1,
        "motivo": "Donacion",
        "referencia_origen": id_donacion,
    }
    ultimo_error: Exception | None = None
    # si no responde se intenta una segunda vez antes de rendirse
    for intento in range(1, INTENTOS + 1):
        try:
            async with httpx.AsyncClient(timeout=TIEMPO_MAXIMO) as cliente:
                respuesta = await cliente.post(f"{INVENTARIO_URL}/inventario/entradas", json=datos,
                                                 headers=encabezado_de_servicio("donantes"))
            if respuesta.status_code >= 500:
                raise httpx.HTTPStatusError("error del inventario", request=respuesta.request,
                                            response=respuesta)
            respuesta.raise_for_status()
            return respuesta.json()["id_movimiento"]
        except (httpx.TransportError, httpx.HTTPStatusError) as error:
            ultimo_error = error
            # un error 4xx no se repite porque fallaria igual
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
