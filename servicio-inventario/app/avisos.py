"""Avisos al servicio de alertas (CU-10, RNF-07) con una "bandeja de salida" (outbox).

1. Cada movimiento (o cambio de nivel mínimo) anota el aviso en la tabla
   aviso_pendiente dentro de su misma transacción (anotar_aviso). Si el movimiento
   se guarda, el aviso también; si se deshace, el aviso tampoco queda.
2. Después de guardar, se intenta enviar el aviso (enviar_aviso). Si alertas
   responde, el aviso se borra de la tabla; si no, se queda ahí.
3. Una tarea en segundo plano (ciclo_de_reenvio) reenvía cada cierto tiempo los
   avisos que siguen en la tabla, hasta que alertas vuelva a responder.

Así un aviso no se pierde aunque alertas esté caído o el inventario se reinicie
justo después de guardar el movimiento.
"""

import asyncio
import logging

from decouple import config
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.clientes import alertas
from app.database import database
from app.models.inventario import avisos_pendientes, existencias

logger = logging.getLogger(__name__)

SEGUNDOS_ENTRE_REINTENTOS = config("SEGUNDOS_ENTRE_REINTENTOS", default=30, cast=int)

# Los envíos se hacen de uno en uno. Así un aviso con datos viejos nunca llega
# a alertas después de uno con datos más nuevos.
_candados: dict = {}


def _candado() -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    return _candados.setdefault(loop, asyncio.Lock())


async def anotar_aviso(tipo_sanguineo: str) -> None:
    """Anota el aviso de un tipo. Debe llamarse dentro de la transacción del movimiento.

    Basta un aviso por tipo: al enviarlo se mandan las existencias actuales. Si ya
    había uno, solo se sube su versión.
    """
    query = (
        insert(avisos_pendientes)
        .values(tipo_sanguineo=tipo_sanguineo)
        .on_conflict_do_update(
            index_elements=["tipo_sanguineo"],
            set_={"version": avisos_pendientes.c.version + 1},
        )
    )
    await database.execute(query)


async def enviar_aviso(tipo_sanguineo: str) -> bool:
    """Envía el aviso pendiente de un tipo, si lo hay.

    Devuelve False si alertas no respondió (el aviso se queda para reenviarlo).
    """
    async with _candado():
        aviso = await database.fetch_one(
            select(avisos_pendientes.c.id_aviso, avisos_pendientes.c.version,
                   existencias.c.cantidad_disponible, existencias.c.nivel_minimo)
            .join(existencias, existencias.c.tipo_sanguineo == avisos_pendientes.c.tipo_sanguineo)
            .where(avisos_pendientes.c.tipo_sanguineo == tipo_sanguineo)
        )
        if aviso is None:
            return True     # ya lo envió otro proceso

        llego = await alertas.notificar(
            tipo_sanguineo, aviso["cantidad_disponible"], aviso["nivel_minimo"]
        )
        if not llego:
            return False

        # Se borra solo si nadie lo volvió a anotar mientras se enviaba (misma versión).
        # Si cambió, se queda y se envía otra vez con las existencias nuevas.
        await database.execute(
            avisos_pendientes.delete().where(
                avisos_pendientes.c.id_aviso == aviso["id_aviso"],
                avisos_pendientes.c.version == aviso["version"],
            )
        )
        return True


async def enviar_aviso_seguro(tipo_sanguineo: str) -> None:
    """Para usar después de responder la petición: un error no debe afectar al cliente."""
    try:
        if not await enviar_aviso(tipo_sanguineo):
            logger.warning("Alertas no respondió; el aviso de %s queda pendiente", tipo_sanguineo)
    except Exception as error:
        logger.error("Error al enviar el aviso de %s: %s", tipo_sanguineo, error)


async def reenviar_avisos_pendientes() -> int:
    """Intenta enviar todos los avisos pendientes. Devuelve cuántos se enviaron."""
    pendientes = await database.fetch_all(
        select(avisos_pendientes.c.tipo_sanguineo).order_by(avisos_pendientes.c.fecha_aviso,
                                                            avisos_pendientes.c.id_aviso)
    )
    enviados = 0
    for aviso in pendientes:
        if not await enviar_aviso(aviso["tipo_sanguineo"]):
            break  # el servicio sigue caído; se intenta en la próxima vuelta
        enviados += 1
    if enviados:
        logger.info("Se enviaron %s aviso(s) pendiente(s) al servicio de alertas", enviados)
    return enviados


async def ciclo_de_reenvio() -> None:
    """Tarea en segundo plano: envía los avisos pendientes al arrancar y luego cada N segundos.

    Al arrancar por primera vez envía los avisos iniciales de los 8 tipos (RN-16).
    """
    while True:
        try:
            await reenviar_avisos_pendientes()
        except Exception as error:  # que un error no detenga el ciclo
            logger.error("Error al reenviar avisos pendientes: %s", error)
        await asyncio.sleep(SEGUNDOS_ENTRE_REINTENTOS)
