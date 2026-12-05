# Rutas /inventario. Las entradas y salidas se guardan en transacciones (RNF-09) y
# usan referencia_origen para que una peticion repetida no cuente dos veces.

from datetime import date, timedelta
from typing import Annotated

from asyncpg.exceptions import UniqueViolationError
from fastapi import APIRouter, BackgroundTasks, HTTPException, Path, Query
from sqlalchemy import select

from app.avisos import anotar_aviso, enviar_aviso_seguro
from app.database import database
from app.models.inventario import existencias, movimientos
from app.security.jwt import requiere_roles
from app.schemas.token import TokenClaims
from app.schemas.inventario import (
    EntradaCreate, Existencia, Motivo, Movimiento, NivelMinimoUpdate, SalidaCreate, TipoSanguineo,
)

router = APIRouter(prefix="/inventario", tags=["inventario"])

# SISTEMA es el rol de los tokens que usan los otros servicios al llamar al inventario;
# el administrador consulta todo y es el unico que cambia el nivel minimo
REGISTRO_ADMIN_SISTEMA = requiere_roles("REGISTRO", "ADMIN", "SISTEMA")
SOLO_ADMIN = requiere_roles("ADMIN")
# RN-07: las entradas solo llegan por una donacion, asi que solo las registra el servicio de donantes
SOLO_SISTEMA = requiere_roles("SISTEMA")
# CU-06: los descartes los hace el personal de registro; el sistema saca las unidades de las solicitudes
REGISTRO_SISTEMA = requiere_roles("REGISTRO", "SISTEMA")


# busca si ya hay movimientos con esa referencia, para no registrarlos dos veces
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


@router.get(
    "",
    response_model=list[Existencia],
    summary="Consultar existencias (Personal de registro y administrador)",
    description="CU-05, RF-07 y RF-10. El servicio de solicitudes también la consulta al evaluar una solicitud (CU-08).",
    dependencies=[REGISTRO_ADMIN_SISTEMA],
)
async def consultar_existencias():
    query = existencias.select().order_by(existencias.c.tipo_sanguineo)
    return await database.fetch_all(query)


@router.post(
    "/entradas",
    response_model=Movimiento,
    status_code=201,
    summary="Registrar entrada (Sistema)",
    description="La llama el servicio de donantes al registrar una donación. CU-04, RF-08 y RN-07.",
    dependencies=[SOLO_SISTEMA],
)
async def registrar_entrada(datos: EntradaCreate, tareas: BackgroundTasks):
    # si ya se registro esta entrada se devuelve la misma
    previos = await movimientos_registrados("Entrada", datos.motivo, datos.referencia_origen)
    if previos:
        return previos[0]

    try:
        movimiento = await guardar_entrada(datos)
    except UniqueViolationError:
        # llegaron dos peticiones iguales a la vez; la base dejo pasar solo una
        previos = await movimientos_registrados("Entrada", datos.motivo, datos.referencia_origen)
        return previos[0]

    # el aviso a alertas se envia despues de responder, asi el movimiento no depende de alertas (RNF-07)
    tareas.add_task(enviar_aviso_seguro, datos.tipo_sanguineo)
    return movimiento


async def guardar_entrada(datos: EntradaCreate):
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
        # el aviso se anota en la misma transaccion del movimiento
        await anotar_aviso(datos.tipo_sanguineo)
    return movimiento


@router.post(
    "/salidas",
    response_model=list[Movimiento],
    status_code=201,
    summary="Registrar salida (Personal de registro y Sistema)",
    description="El personal de registro la usa para descartes (CU-06) y el servicio de solicitudes al aprobar una solicitud (CU-08). RF-09.",
)
async def registrar_salida(
    datos: SalidaCreate,
    tareas: BackgroundTasks,
    claims: Annotated[TokenClaims, REGISTRO_SISTEMA],
):
    # el personal solo descarta; las salidas por solicitud las registra el servicio de solicitudes
    if datos.motivo == "Solicitud" and "SISTEMA" not in claims.roles:
        raise HTTPException(status_code=403,
                            detail="Las salidas por solicitud se registran solas al aprobar una solicitud.")

    # si la solicitud ya tiene su salida se devuelve la misma, no se descuenta otra vez
    previos = await movimientos_registrados("Salida", datos.motivo, datos.referencia_origen)
    if previos:
        return previos

    try:
        registrados = await guardar_salida(datos)
    except UniqueViolationError:
        return await movimientos_registrados("Salida", datos.motivo, datos.referencia_origen)

    for tipo in dict.fromkeys(d.tipo_sanguineo for d in datos.detalles):
        tareas.add_task(enviar_aviso_seguro, tipo)
    return registrados


async def guardar_salida(datos: SalidaCreate):
    registrados = []

    # si un tipo no alcanza se lanza el 409 y se deshace toda la salida (RF-09)
    async with database.transaction():
        for detalle in datos.detalles:
            cantidad_resultante = await database.fetch_val(
                existencias.update()
                .where(
                    existencias.c.tipo_sanguineo == detalle.tipo_sanguineo,
                    # RN-14: solo descuenta si alcanza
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


@router.get(
    "/movimientos",
    response_model=list[Movimiento],
    summary="Historial de movimientos (Personal de registro y administrador)",
    description="CU-05, RF-11.",
    dependencies=[REGISTRO_ADMIN_SISTEMA],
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
        raise HTTPException(status_code=400, detail="La fecha «Desde» no puede ser posterior a la fecha «Hasta».")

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
        # se suma un dia para incluir todo el dia final
        query = query.where(movimientos.c.fecha_movimiento < hasta + timedelta(days=1))

    query = query.order_by(movimientos.c.fecha_movimiento.desc()).limit(limit).offset(offset)
    return await database.fetch_all(query)


@router.put(
    "/{tipo}/nivel-minimo",
    response_model=Existencia,
    summary="Configurar nivel mínimo (Administrador)",
    description="CU-07, RF-12.",
    dependencies=[SOLO_ADMIN],
)
async def cambiar_nivel_minimo(
    tipo: Annotated[TipoSanguineo, Path(description="Tipo sanguíneo, ej. O+ (en la URL: O%2B)")],
    datos: NivelMinimoUpdate,
    tareas: BackgroundTasks,
):
    # cambiar el minimo tambien puede abrir o cerrar una alerta (RF-19)
    async with database.transaction():
        existencia = await database.fetch_one(
            existencias.update()
            .where(existencias.c.tipo_sanguineo == tipo)
            .values(nivel_minimo=datos.nivel_minimo)
            .returning(*existencias.c)
        )
        await anotar_aviso(tipo)
    tareas.add_task(enviar_aviso_seguro, tipo)
    return existencia
