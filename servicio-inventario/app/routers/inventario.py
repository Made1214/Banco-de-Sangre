"""Rutas del servicio de inventario."""

from datetime import date, timedelta
from typing import Annotated

from asyncpg.exceptions import UniqueViolationError
from fastapi import APIRouter, BackgroundTasks, HTTPException, Path, Query
from sqlalchemy import select

from app.avisos import anotar_aviso, enviar_aviso_seguro
from app.database import database
from app.models.inventario import existencias, movimientos
from app.schemas.inventario import (
    EntradaCreate, Existencia, Motivo, Movimiento, NivelMinimoUpdate, SalidaCreate, TipoSanguineo,
)

router = APIRouter(prefix="/inventario", tags=["inventario"])


# Idempotencia: el motivo y la referencia de origen (id de la donación o de la solicitud)
# identifican la operación. Si el otro servicio reintenta la misma petición
# porque no recibió la respuesta, se devuelven los movimientos ya registrados
# en lugar de sumar o descontar otra vez.

async def movimientos_registrados(tipo_movimiento: str, motivo: str, referencia: int | None):
    if referencia is None:
        return []
    return await database.fetch_all(
        movimientos.select()
        .where(
            movimientos.c.tipo_movimiento == tipo_movimiento,
            movimientos.c.motivo == motivo,
            movimientos.c.referencia_origen == referencia,
        )
        .order_by(movimientos.c.id_movimiento)
    )


# RF-07 / RF-10: consultar existencias

@router.get(
    "",
    response_model=list[Existencia],
    summary="Consultar existencias",
    description="**Actor:** Personal de registro y administrador<br>**Caso de uso:** CU-05 · **Requerimiento:** RF-07, RF-10<br>También la usa el servicio de solicitudes al evaluar una solicitud (CU-08).",
)
async def consultar_existencias():
    query = existencias.select().order_by(existencias.c.tipo_sanguineo)
    return await database.fetch_all(query)


# RF-08: registrar entrada
@router.post(
    "/entradas",
    response_model=Movimiento,
    status_code=201,
    summary="Registrar entrada",
    description="**Actor:** Sistema: la llama el servicio de donantes<br>**Caso de uso:** CU-04 · **Requerimiento:** RF-08",
)
async def registrar_entrada(datos: EntradaCreate, tareas: BackgroundTasks):
    previos = await movimientos_registrados("Entrada", datos.motivo, datos.referencia_origen)
    if previos:
        return previos[0]       # petición repetida: no se suma otra vez

    try:
        movimiento = await guardar_entrada(datos)
    except UniqueViolationError:
        # Llegó la misma petición dos veces al mismo tiempo y la otra ganó
        previos = await movimientos_registrados("Entrada", datos.motivo, datos.referencia_origen)
        return previos[0]

    # Ya guardado (COMMIT): se envía el aviso a alertas después de responder
    tareas.add_task(enviar_aviso_seguro, datos.tipo_sanguineo)
    return movimiento


async def guardar_entrada(datos: EntradaCreate):
    # Transacción: existencia, movimiento y aviso se guardan juntos, o nada (RNF-09)
    async with database.transaction():
        cantidad_resultante = await database.fetch_val(
            existencias.update()
            .where(existencias.c.tipo_sanguineo == datos.tipo_sanguineo)
            .values(cantidad_disponible=existencias.c.cantidad_disponible + datos.cantidad)
            .returning(existencias.c.cantidad_disponible)
        )
        movimiento = await database.fetch_one(
            movimientos.insert()
            .values(
                tipo_sanguineo=datos.tipo_sanguineo,
                tipo_movimiento="Entrada",
                motivo=datos.motivo,
                cantidad=datos.cantidad,
                cantidad_resultante=cantidad_resultante,
                referencia_origen=datos.referencia_origen,
            )
            .returning(*movimientos.c)
        )
        await anotar_aviso(datos.tipo_sanguineo)
    return movimiento


# RF-09: registrar salida (uno o varios tipos)
@router.post(
    "/salidas",
    response_model=list[Movimiento],
    status_code=201,
    summary="Registrar salida",
    description="**Actor:** Personal de registro (descarte) y servicio de solicitudes<br>**Caso de uso:** CU-06 y CU-08 · **Requerimiento:** RF-09",
)
async def registrar_salida(datos: SalidaCreate, tareas: BackgroundTasks):
    previos = await movimientos_registrados("Salida", datos.motivo, datos.referencia_origen)
    if previos:
        return previos          # petición repetida: no se descuenta otra vez

    try:
        registrados = await guardar_salida(datos)
    except UniqueViolationError:
        return await movimientos_registrados("Salida", datos.motivo, datos.referencia_origen)

    # Se avisa a alertas una vez por cada tipo afectado, después de responder
    for tipo in dict.fromkeys(d.tipo_sanguineo for d in datos.detalles):
        tareas.add_task(enviar_aviso_seguro, tipo)
    return registrados


async def guardar_salida(datos: SalidaCreate):
    registrados = []

    # Todo o nada: si un tipo no alcanza, se deshacen también los anteriores (ROLLBACK)
    async with database.transaction():
        for detalle in datos.detalles:
            # Se descuenta solo si hay suficiente (RN-14). Si no alcanza, no se
            # actualiza ninguna fila y la consulta devuelve None.
            cantidad_resultante = await database.fetch_val(
                existencias.update()
                .where(
                    existencias.c.tipo_sanguineo == detalle.tipo_sanguineo,
                    existencias.c.cantidad_disponible >= detalle.cantidad,
                )
                .values(cantidad_disponible=existencias.c.cantidad_disponible - detalle.cantidad)
                .returning(existencias.c.cantidad_disponible)
            )
            if cantidad_resultante is None:
                disponible = await database.fetch_val(
                    select(existencias.c.cantidad_disponible)
                    .where(existencias.c.tipo_sanguineo == detalle.tipo_sanguineo)
                )
                raise HTTPException(
                    status_code=409,
                    detail=f"Existencias insuficientes de {detalle.tipo_sanguineo}: "
                           f"disponibles {disponible}, solicitadas {detalle.cantidad}. "
                           f"No se registró ninguna salida.",
                )

            movimiento = await database.fetch_one(
                movimientos.insert()
                .values(
                    tipo_sanguineo=detalle.tipo_sanguineo,
                    tipo_movimiento="Salida",
                    motivo=datos.motivo,
                    cantidad=detalle.cantidad,
                    cantidad_resultante=cantidad_resultante,
                    referencia_origen=datos.referencia_origen,
                )
                .returning(*movimientos.c)
            )
            registrados.append(movimiento)
            await anotar_aviso(detalle.tipo_sanguineo)
    return registrados


# RF-11: historial de movimientos
@router.get(
    "/movimientos",
    response_model=list[Movimiento],
    summary="Historial de movimientos",
    description="**Actor:** Personal de registro y administrador<br>**Caso de uso:** CU-05 · **Requerimiento:** RF-11",
)
async def listar_movimientos(
    tipo_sanguineo: TipoSanguineo | None = Query(None, description="Ej. O+ (en la URL: O%2B)"),
    motivo: Motivo | None = Query(None),
    referencia_origen: int | None = Query(None, ge=1, description="ID de la donación o solicitud"),
    desde: date | None = Query(None, description="Fecha inicial AAAA-MM-DD (incluida)"),
    hasta: date | None = Query(None, description="Fecha final AAAA-MM-DD (incluida)"),
    limit: int = Query(100, ge=1, le=1000, description="Máximo de registros por página"),
    offset: int = Query(0, ge=0, description="Registros que se omiten"),
):
    if desde and hasta and desde > hasta:
        raise HTTPException(status_code=400, detail="La fecha 'desde' no puede ser mayor que 'hasta'.")

    query = movimientos.select()
    if tipo_sanguineo:
        query = query.where(movimientos.c.tipo_sanguineo == tipo_sanguineo)
    if motivo:
        query = query.where(movimientos.c.motivo == motivo)
    if referencia_origen:
        query = query.where(movimientos.c.referencia_origen == referencia_origen)
    if desde:
        query = query.where(movimientos.c.fecha_movimiento >= desde)
    if hasta:
        # Se incluye todo el día "hasta": menor que el día siguiente
        query = query.where(movimientos.c.fecha_movimiento < hasta + timedelta(days=1))

    query = query.order_by(movimientos.c.fecha_movimiento.desc()).limit(limit).offset(offset)
    return await database.fetch_all(query)


# RF-12: configurar nivel mínimo
@router.put(
    "/{tipo}/nivel-minimo",
    response_model=Existencia,
    summary="Configurar nivel mínimo",
    description="**Actor:** Administrador<br>**Caso de uso:** CU-07 · **Requerimiento:** RF-12",
)
async def cambiar_nivel_minimo(
    tipo: Annotated[TipoSanguineo, Path(description="Tipo sanguíneo, ej. O+ (en la URL: O%2B)")],
    datos: NivelMinimoUpdate,
    tareas: BackgroundTasks,
):
    async with database.transaction():
        existencia = await database.fetch_one(
            existencias.update()
            .where(existencias.c.tipo_sanguineo == tipo)
            .values(nivel_minimo=datos.nivel_minimo)
            .returning(*existencias.c)
        )
        await anotar_aviso(tipo)
    # CU-07: al cambiar el mínimo también se avisa a alertas
    tareas.add_task(enviar_aviso_seguro, tipo)
    return existencia
