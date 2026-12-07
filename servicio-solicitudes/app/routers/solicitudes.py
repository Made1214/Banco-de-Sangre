# Rutas /solicitudes. El hospital registra la solicitud y queda Pendiente.
# Quien maneja el inventario la aprueba o la rechaza a mano:
#   - aprobar: se consulta el inventario y se reparten las unidades. Si no alcanzan
#     o el inventario no responde, sigue Pendiente (en espera) con una observacion.
#   - rechazar: el banco decide no atenderla, con un motivo.
# El hospital puede cancelarla mientras siga Pendiente (ya no la necesita).

from datetime import date, timedelta
from typing import Annotated

from asyncpg.exceptions import LockNotAvailableError
from fastapi import APIRouter, HTTPException, Path, Query
from sqlalchemy import func, select, tuple_

from app.clientes import inventario
from app.database import database
from app.models.solicitud import compatibilidad, detalles_solicitud, solicitudes
from app.reglas import apartar_para_urgentes, asignar_unidades
from app.security.jwt import requiere_roles
from app.schemas.solicitud import (EstadoSolicitud, Prioridad, Rechazo, Solicitud,
                                   SolicitudCreate)

# todos los que trabajan con solicitudes las pueden ver; el hospital (SOLICITANTE)
# las registra y cancela, y el personal del inventario (REGISTRO) las aprueba o rechaza.
# el administrador entra a todo
router = APIRouter(prefix="/solicitudes", tags=["solicitudes"],
                   dependencies=[requiere_roles("SOLICITANTE", "REGISTRO", "ADMIN")])
HOSPITAL = [requiere_roles("SOLICITANTE", "ADMIN")]
INVENTARIO = [requiere_roles("REGISTRO", "ADMIN")]
IdSolicitud = Annotated[int, Path(gt=0, description="ID positivo de la solicitud")]

# si el inventario responde 409 se evalua una vez mas (CU-12, 5a)
INTENTOS = 2


async def obtener_solicitud(id: int) -> dict:
    solicitud = await database.fetch_one(solicitudes.select().where(solicitudes.c.id_solicitud == id))
    if solicitud is None:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    detalles = await database.fetch_all(
        detalles_solicitud.select()
        .where(detalles_solicitud.c.id_solicitud == id)
        .order_by(detalles_solicitud.c.id_detalle)
    )
    return {**dict(solicitud._mapping), "detalles": detalles}


# RF-14: tipos que puede recibir el receptor, en orden de preferencia
async def tipos_compatibles(tipo_receptor: str) -> list[str]:
    filas = await database.fetch_all(
        select(compatibilidad.c.tipo_donante)
        .where(compatibilidad.c.tipo_receptor == tipo_receptor)
        .order_by(compatibilidad.c.orden_preferencia)
    )
    return [fila["tipo_donante"] for fila in filas]


# sigue Pendiente, pero se guarda por que no se pudo aprobar
async def dejar_en_espera(id: int, observacion: str) -> None:
    await database.execute(
        solicitudes.update()
        .where(solicitudes.c.id_solicitud == id)
        .values(observacion=observacion)
    )


async def aprobar(id: int, salidas: list[dict]) -> None:
    async with database.transaction():
        for salida in salidas:
            await database.execute(
                detalles_solicitud.insert().values(
                    id_solicitud=id,
                    tipo_sanguineo_asignado=salida["tipo_sanguineo"],
                    cantidad_asignada=salida["cantidad"],
                    id_movimiento=salida["id_movimiento"],
                )
            )
        await database.execute(
            solicitudes.update()
            .where(solicitudes.c.id_solicitud == id)
            .values(estado="Aprobada", observacion=None, fecha_resolucion=func.now())
        )


# RN-13: urgentes pendientes que van antes que esta solicitud, en orden de llegada.
# una Normal va despues de todas las urgentes; una Urgente, despues de las urgentes mas antiguas
async def urgentes_anteriores(solicitud) -> list[tuple[int, list[str]]]:
    query = solicitudes.select().where(
        solicitudes.c.estado == "Pendiente",
        solicitudes.c.prioridad == "Urgente",
        solicitudes.c.id_solicitud != solicitud["id_solicitud"],
    )
    if solicitud["prioridad"] == "Urgente":
        query = query.where(tuple_(solicitudes.c.fecha_solicitud, solicitudes.c.id_solicitud)
                            < tuple_(solicitud["fecha_solicitud"], solicitud["id_solicitud"]))
    filas = await database.fetch_all(
        query.order_by(solicitudes.c.fecha_solicitud, solicitudes.c.id_solicitud)
    )
    return [(f["cantidad_unidades"], await tipos_compatibles(f["tipo_sanguineo_receptor"])) for f in filas]


def unidades(n: int) -> str:
    return f"{n} {'unidad' if n == 1 else 'unidades'}"


INVENTARIO_CAIDO = "El inventario no respondió; la solicitud sigue pendiente. Intente aprobarla de nuevo."


# RF-15 y RF-16. se aprueba solo si alcanzan las unidades; si no, sigue Pendiente
async def evaluar_solicitud(solicitud) -> None:
    id = solicitud["id_solicitud"]
    cantidad = solicitud["cantidad_unidades"]
    compatibles = await tipos_compatibles(solicitud["tipo_sanguineo_receptor"])
    # RN-13: solo se usa la sangre que no necesiten las urgentes que van antes
    urgentes = await urgentes_anteriores(solicitud)

    try:
        # si el inventario ya registro la salida (por ejemplo, se perdio la respuesta) se aprueba con esa
        previas = await inventario.salidas_registradas(id)
    except inventario.InventarioNoDisponible:
        await dejar_en_espera(id, INVENTARIO_CAIDO)
        return
    if previas:
        await aprobar(id, previas)
        return

    for _ in range(INTENTOS):
        try:
            existencias = await inventario.obtener_existencias()
        except inventario.InventarioNoDisponible:
            await dejar_en_espera(id, INVENTARIO_CAIDO)
            return

        libres = apartar_para_urgentes(existencias, urgentes)
        asignacion = asignar_unidades(cantidad, compatibles, libres)
        # RN-10: no hay aprobaciones parciales; queda en espera de que haya sangre
        if asignacion is None:
            total = sum(existencias.get(tipo, 0) for tipo in compatibles)
            disponibles = sum(libres.get(tipo, 0) for tipo in compatibles)
            apartadas = total - disponibles
            await dejar_en_espera(
                id, f"En espera de existencias: se necesitan {unidades(cantidad)} compatibles con "
                    f"{solicitud['tipo_sanguineo_receptor']}, hay {total}"
                    + (f" ({apartadas} apartadas para urgentes anteriores)" if apartadas else "")
                    + f" y faltan {unidades(cantidad - disponibles)}.")
            return

        try:
            salidas = await inventario.registrar_salida(id, asignacion)
        except inventario.InventarioNoDisponible:
            await dejar_en_espera(id, INVENTARIO_CAIDO)
            return
        except inventario.ExistenciasInsuficientes:
            continue  # alguien saco unidades antes, se vuelve a evaluar

        await aprobar(id, salidas)
        return

    await dejar_en_espera(id, "Las existencias cambiaron mientras se aprobaba. Intente de nuevo.")


@router.post(
    "",
    response_model=Solicitud,
    status_code=201,
    summary="Registrar solicitud de sangre (Personal solicitante y administrador)",
    description="CU-08, RF-13. Queda Pendiente hasta que el personal del inventario la apruebe o la rechace.",
    dependencies=HOSPITAL,
)
async def registrar_solicitud(datos: SolicitudCreate):
    solicitud = await database.fetch_one(
        solicitudes.insert().values(**datos.model_dump()).returning(*solicitudes.c)
    )
    return await obtener_solicitud(solicitud["id_solicitud"])


@router.get(
    "",
    response_model=list[Solicitud],
    summary="Listar solicitudes (Personal solicitante, de registro y administrador)",
    description="CU-09, RF-17.",
)
async def listar_solicitudes(
    estado: EstadoSolicitud | None = Query(None),
    prioridad: Prioridad | None = Query(None),
    desde: date | None = Query(None, description="Fecha inicial AAAA-MM-DD (incluida)"),
    hasta: date | None = Query(None, description="Fecha final AAAA-MM-DD (incluida)"),
    limit: int = Query(100, ge=1, le=1000, description="Máximo de registros por página"),
    offset: int = Query(0, ge=0, description="Registros que se omiten"),
):
    if desde and hasta and desde > hasta:
        raise HTTPException(status_code=400, detail="La fecha «Desde» no puede ser posterior a la fecha «Hasta».")

    query = solicitudes.select()
    if estado:
        query = query.where(solicitudes.c.estado == estado)
    if prioridad:
        query = query.where(solicitudes.c.prioridad == prioridad)
    if desde:
        query = query.where(solicitudes.c.fecha_solicitud >= desde)
    if hasta:
        # se suma un dia para incluir todo el dia final
        query = query.where(solicitudes.c.fecha_solicitud < hasta + timedelta(days=1))

    # RN-13: en las pendientes van primero las urgentes y luego por fecha
    if estado == "Pendiente":
        query = query.order_by(solicitudes.c.prioridad != "Urgente",
                               solicitudes.c.fecha_solicitud, solicitudes.c.id_solicitud)
    else:
        query = query.order_by(solicitudes.c.fecha_solicitud.desc())

    filas = await database.fetch_all(query.limit(limit).offset(offset))

    # los detalles de todas las solicitudes en una sola consulta
    ids = [fila["id_solicitud"] for fila in filas]
    detalles = await database.fetch_all(
        detalles_solicitud.select()
        .where(detalles_solicitud.c.id_solicitud.in_(ids))
        .order_by(detalles_solicitud.c.id_detalle)
    ) if ids else []

    return [
        {**dict(fila._mapping),
         "detalles": [d for d in detalles if d["id_solicitud"] == fila["id_solicitud"]]}
        for fila in filas
    ]


@router.get(
    "/{id}",
    response_model=Solicitud,
    summary="Consultar una solicitud (Personal solicitante, de registro y administrador)",
    description="CU-09, RF-17.",
)
async def consultar_solicitud(id: IdSolicitud):
    return await obtener_solicitud(id)


# FOR UPDATE NOWAIT: si otra peticion ya esta evaluando la solicitud se responde 409
# en vez de evaluarla dos veces
async def bloquear_pendiente(id: int):
    try:
        solicitud = await database.fetch_one(
            solicitudes.select()
            .where(solicitudes.c.id_solicitud == id)
            .with_for_update(nowait=True)
        )
    except LockNotAvailableError:
        raise HTTPException(
            status_code=409,
            detail="La solicitud se está procesando en este momento. Intente de nuevo en unos segundos.",
        )
    if solicitud is None:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    # RN-12
    if solicitud["estado"] != "Pendiente":
        raise HTTPException(
            status_code=400,
            detail=f"La solicitud está {solicitud['estado']}: solo las pendientes "
                   f"se pueden aprobar, rechazar o cancelar.",
        )
    return solicitud


# antes de rechazar o cancelar se pregunta al inventario si ya registro la salida de esta
# solicitud (por ejemplo, al aprobar se perdio su respuesta). Si la registro, la solicitud
# queda Aprobada con esas unidades, para que no queden unidades descontadas sin una
# solicitud que las explique. Devuelve True si quedo Aprobada
async def aprobar_si_ya_tiene_salida(id: int) -> bool:
    try:
        previas = await inventario.salidas_registradas(id)
    except inventario.InventarioNoDisponible:
        raise HTTPException(
            status_code=503,
            detail="No se pudo confirmar con el inventario si ya se descontaron unidades "
                   "para esta solicitud. Sigue pendiente; intente más tarde.",
        )
    if previas:
        await aprobar(id, previas)
    return bool(previas)


YA_APROBADA = ("No se cambió: el inventario ya había descontado las unidades de esta "
               "solicitud, así que quedó Aprobada.")


@router.post(
    "/{id}/aprobar",
    response_model=Solicitud,
    summary="Aprobar solicitud pendiente (Personal de registro y administrador)",
    description="CU-12, RF-14 a RF-16 y RF-18. Si hay unidades compatibles se descuentan del "
                "inventario y queda Aprobada. Si faltan unidades o el inventario no responde "
                "sigue Pendiente y en «observacion» se indica por qué.",
    dependencies=INVENTARIO,
)
async def aprobar_solicitud(id: IdSolicitud):
    async with database.transaction():
        solicitud = await bloquear_pendiente(id)
        await evaluar_solicitud(solicitud)
    return await obtener_solicitud(id)


@router.post(
    "/{id}/rechazar",
    response_model=Solicitud,
    summary="Rechazar solicitud pendiente (Personal de registro y administrador)",
    description="CU-12, RF-18. El banco decide no atenderla; el motivo es obligatorio. "
                "Si el inventario ya había descontado sus unidades, queda Aprobada (409).",
    dependencies=INVENTARIO,
)
async def rechazar_solicitud(id: IdSolicitud, datos: Rechazo):
    async with database.transaction():
        await bloquear_pendiente(id)
        ya_aprobada = await aprobar_si_ya_tiene_salida(id)
        if not ya_aprobada:
            await database.execute(
                solicitudes.update()
                .where(solicitudes.c.id_solicitud == id)
                .values(estado="Rechazada", motivo_rechazo=datos.motivo, observacion=None,
                        fecha_resolucion=func.now())
            )
    if ya_aprobada:
        raise HTTPException(status_code=409, detail=YA_APROBADA)
    return await obtener_solicitud(id)


@router.patch(
    "/{id}/cancelar",
    response_model=Solicitud,
    summary="Cancelar solicitud pendiente (Personal solicitante y administrador)",
    description="CU-09, RF-18. El hospital la retira porque ya no la necesita. "
                "Si el inventario ya había descontado sus unidades, queda Aprobada (409).",
    dependencies=HOSPITAL,
)
async def cancelar_solicitud(id: IdSolicitud):
    async with database.transaction():
        await bloquear_pendiente(id)
        ya_aprobada = await aprobar_si_ya_tiene_salida(id)
        if not ya_aprobada:
            await database.execute(
                solicitudes.update()
                .where(solicitudes.c.id_solicitud == id)
                .values(estado="Cancelada", observacion=None, fecha_resolucion=func.now())
            )
    if ya_aprobada:
        raise HTTPException(status_code=409, detail=YA_APROBADA)
    return await obtener_solicitud(id)
