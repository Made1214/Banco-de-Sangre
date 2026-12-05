import asyncio
import logging

from decouple import config
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.clientes import alertas
from app.database import database
from app.models.inventario import avisos_pendientes, existencias

logger = logging.getLogger(__name__)

# avisos para el servicio de alertas guardados en la tabla aviso_pendiente.
# si alertas esta caido el aviso no se pierde y se reenvia despues (RNF-07)
SEGUNDOS_ENTRE_REINTENTOS = config("SEGUNDOS_ENTRE_REINTENTOS", default=30, cast=int)

# candado para no enviar dos veces el mismo aviso al mismo tiempo
_candados: dict = {}


def _candado() -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    return _candados.setdefault(loop, asyncio.Lock())


# hay un solo aviso por tipo; si ya existia se le sube la version
async def anotar_aviso(tipo_sanguineo: str) -> None:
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
    async with _candado():
        aviso = await database.fetch_one(
            select(avisos_pendientes.c.id_aviso, avisos_pendientes.c.version,
                   existencias.c.cantidad_disponible, existencias.c.nivel_minimo)
            .join(existencias, existencias.c.tipo_sanguineo == avisos_pendientes.c.tipo_sanguineo)
            .where(avisos_pendientes.c.tipo_sanguineo == tipo_sanguineo)
        )
        if aviso is None:
            return True

        # se envian la cantidad y el minimo de ahora, no los del momento del movimiento
        llego = await alertas.notificar(
            tipo_sanguineo, aviso["cantidad_disponible"], aviso["nivel_minimo"]
        )
        if not llego:
            return False

        # solo se borra si nadie lo volvio a anotar mientras se enviaba
        await database.execute(
            avisos_pendientes.delete().where(
                avisos_pendientes.c.id_aviso == aviso["id_aviso"],
                avisos_pendientes.c.version == aviso["version"],
            )
        )
        return True


async def enviar_aviso_seguro(tipo_sanguineo: str) -> None:
    try:
        if not await enviar_aviso(tipo_sanguineo):
            logger.warning("Alertas no respondió; el aviso de %s queda pendiente", tipo_sanguineo)
    except Exception as error:
        logger.error("Error al enviar el aviso de %s: %s", tipo_sanguineo, error)


async def reenviar_avisos_pendientes() -> int:
    pendientes = await database.fetch_all(
        select(avisos_pendientes.c.tipo_sanguineo).order_by(avisos_pendientes.c.fecha_aviso,
                                                            avisos_pendientes.c.id_aviso)
    )
    enviados = 0
    for aviso in pendientes:
        if not await enviar_aviso(aviso["tipo_sanguineo"]):
            break
        enviados += 1
    if enviados:
        logger.info("Se enviaron %s aviso(s) pendiente(s) al servicio de alertas", enviados)
    return enviados


# corre mientras el servicio esta arriba
async def ciclo_de_reenvio() -> None:
    while True:
        try:
            await reenviar_avisos_pendientes()
        except Exception as error:
            logger.error("Error al reenviar avisos pendientes: %s", error)
        await asyncio.sleep(SEGUNDOS_ENTRE_REINTENTOS)
