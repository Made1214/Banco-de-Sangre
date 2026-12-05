"""Avisos al servicio de alertas y reenvío de los avisos pendientes (CU-10, RNF-07).

Si el servicio de alertas no responde, el movimiento se guarda de todas formas y
se anota un aviso en la tabla aviso_pendiente. Una tarea en segundo plano lo
reenvía cada cierto tiempo hasta que el servicio de alertas vuelva a responder.
"""

import asyncio
import logging

from decouple import config
from sqlalchemy import select

from app.clientes import alertas
from app.database import database
from app.models.inventario import avisos_pendientes, existencias

logger = logging.getLogger(__name__)

SEGUNDOS_ENTRE_REINTENTOS = config("SEGUNDOS_ENTRE_REINTENTOS", default=30, cast=int)


async def avisar_alertas(tipo_sanguineo: str) -> None:
    """Envía al servicio de alertas el estado actual de un tipo sanguíneo."""
    existencia = await database.fetch_one(
        existencias.select().where(existencias.c.tipo_sanguineo == tipo_sanguineo)
    )
    enviado = await alertas.notificar(
        tipo_sanguineo, existencia["cantidad_disponible"], existencia["nivel_minimo"]
    )
    if not enviado:
        await guardar_aviso_pendiente(tipo_sanguineo)


async def guardar_aviso_pendiente(tipo_sanguineo: str) -> None:
    """Anota el aviso para reenviarlo después.

    Basta un aviso por tipo: al reenviarlo se mandan las existencias actuales,
    no las del momento en que falló.
    """
    ya_existe = await database.fetch_val(
        select(avisos_pendientes.c.id_aviso)
        .where(avisos_pendientes.c.tipo_sanguineo == tipo_sanguineo)
    )
    if ya_existe is None:
        await database.execute(avisos_pendientes.insert().values(tipo_sanguineo=tipo_sanguineo))


async def reenviar_avisos_pendientes() -> int:
    """Intenta reenviar todos los avisos pendientes. Devuelve cuántos se enviaron."""
    pendientes = await database.fetch_all(
        select(avisos_pendientes.c.id_aviso, existencias)
        .join(existencias, existencias.c.tipo_sanguineo == avisos_pendientes.c.tipo_sanguineo)
        .order_by(avisos_pendientes.c.fecha_aviso)
    )
    enviados = 0
    for aviso in pendientes:
        llego = await alertas.notificar(
            aviso["tipo_sanguineo"], aviso["cantidad_disponible"], aviso["nivel_minimo"]
        )
        if not llego:
            break  # el servicio sigue caído; se intenta en la próxima vuelta
        await database.execute(
            avisos_pendientes.delete().where(avisos_pendientes.c.id_aviso == aviso["id_aviso"])
        )
        enviados += 1
    if enviados:
        logger.info("Se reenviaron %s aviso(s) pendiente(s) al servicio de alertas", enviados)
    return enviados


async def ciclo_de_reenvio() -> None:
    """Tarea en segundo plano: cada N segundos reintenta los avisos pendientes."""
    while True:
        await asyncio.sleep(SEGUNDOS_ENTRE_REINTENTOS)
        try:
            await reenviar_avisos_pendientes()
        except Exception as error:  # que un error no detenga el ciclo
            logger.error("Error al reenviar avisos pendientes: %s", error)
