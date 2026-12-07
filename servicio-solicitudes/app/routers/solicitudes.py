# Rutas /solicitudes. El flujo es: se guarda como Pendiente, evaluar_solicitud()
# consulta el inventario y reparte las unidades, y al final aprobar() o rechazar().

from datetime import date, timedelta
from typing import Annotated

from asyncpg.exceptions import LockNotAvailableError
from fastapi import APIRouter, HTTPException, Path, Query
from sqlalchemy import func, select

from app.clientes import inventario
from app.database import database
from app.models.solicitud import compatibilidad, detalles_solicitud, solicitudes
from app.reglas import asignar_unidades
from app.security.jwt import requiere_roles
from app.schemas.solicitud import EstadoSolicitud, Prioridad, Solicitud, SolicitudCreate

# las rutas de solicitudes son del personal solicitante; el administrador entra a todo
router = APIRouter(prefix="/solicitudes", tags=["solicitudes"],
                   dependencies=[requiere_roles("SOLICITANTE", "ADMIN")])
IdSolicitud = Annotated[int, Path(gt=0, description="ID positivo de la solicitud")]

# si el inventario responde 409 se evalua una vez mas (CU-08, 6a)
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


async def rechazar(id: int, motivo: str) -> None:
    await database.execute(
        solicitudes.update()
        .where(solicitudes.c.id_solicitud == id)
        .values(estado="Rechazada", motivo_rechazo=motivo, fecha_resolucion=func.now())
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
            .values(estado="Aprobada", motivo_rechazo=None, fecha_resolucion=func.now())
        )


# RF-15 y RF-16. si el inventario no responde en algun paso, la solicitud se queda Pendiente
async def evaluar_solicitud(solicitud) -> None:
    id = solicitud["id_solicitud"]
    cantidad = solicitud["cantidad_unidades"]
    compatibles = await tipos_compatibles(solicitud["tipo_sanguineo_receptor"])

    try:
        # si el inventario ya registro la salida (por ejemplo, se perdio la respuesta) se aprueba con esa
        previas = await inventario.salidas_registradas(id)
    except inventario.InventarioNoDisponible:
        return
    if previas:
        await aprobar(id, previas)
        return

    for _ in range(INTENTOS):
        try:
            existencias = await inventario.obtener_existencias()
        except inventario.InventarioNoDisponible:
            return

        asignacion = asignar_unidades(cantidad, compatibles, existencias)
        # RN-10: si no alcanza se rechaza completa
        if asignacion is None:
            total = sum(existencias.get(tipo, 0) for tipo in compatibles)
            await rechazar(id, f"Existencias insuficientes: se necesitan {cantidad} "
                               f"{'unidad' if cantidad == 1 else 'unidades'} "
                               f"compatibles con {solicitud['tipo_sanguineo_receptor']} "
                               f"y hay {total} {'disponible' if total == 1 else 'disponibles'}.")
            return

        try:
            salidas = await inventario.registrar_salida(id, asignacion)
        except inventario.InventarioNoDisponible:
            return
        except inventario.ExistenciasInsuficientes:
            continue  # alguien saco unidades antes, se vuelve a evaluar

        await aprobar(id, salidas)
        return

    await rechazar(id, "Las existencias cambiaron durante la evaluación y ya no alcanzan.")


@router.post(
    "",
    response_model=Solicitud,
    status_code=201,
    summary="Registrar solicitud de sangre (Personal solicitante y administrador)",
    description="CU-08, RF-13 a RF-16.",
)
async def registrar_solicitud(datos: SolicitudCreate):
    solicitud = await database.fetch_one(
        solicitudes.insert().values(**datos.model_dump()).returning(*solicitudes.c)
    )
    # se guarda como Pendiente y enseguida se evalua
    await evaluar_pendiente(solicitud["id_solicitud"])
    return await obtener_solicitud(solicitud["id_solicitud"])


@router.get(
    "",
    response_model=list[Solicitud],
    summary="Listar solicitudes (Personal solicitante y administrador)",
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
    summary="Consultar una solicitud (Personal solicitante y administrador)",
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
                   f"se pueden reevaluar o cancelar.",
        )
    return solicitud


async def evaluar_pendiente(id: int) -> None:
    async with database.transaction():
        solicitud = await bloquear_pendiente(id)
        await evaluar_solicitud(solicitud)


@router.post(
    "/{id}/reevaluar",
    response_model=Solicitud,
    summary="Reevaluar solicitud pendiente (Personal solicitante y administrador)",
    description="CU-09, RF-18.",
)
async def reevaluar_solicitud(id: IdSolicitud):
    await evaluar_pendiente(id)
    return await obtener_solicitud(id)


@router.patch(
    "/{id}/cancelar",
    response_model=Solicitud,
    summary="Cancelar solicitud pendiente (Personal solicitante y administrador)",
    description="CU-09, RF-18.",
)
async def cancelar_solicitud(id: IdSolicitud):
    async with database.transaction():
        await bloquear_pendiente(id)
        # si el inventario ya desconto las unidades (se perdio su respuesta), cancelar
        # dejaria esas unidades fuera del inventario sin una solicitud que las explique
        try:
            previas = await inventario.salidas_registradas(id)
        except inventario.InventarioNoDisponible:
            raise HTTPException(
                status_code=503,
                detail="No se pudo confirmar con el inventario si ya se descontaron unidades "
                       "para esta solicitud. Sigue pendiente; intente cancelarla más tarde.",
            )
        if previas:
            await aprobar(id, previas)
        else:
            await database.execute(
                solicitudes.update()
                .where(solicitudes.c.id_solicitud == id)
                .values(estado="Cancelada", fecha_resolucion=func.now())
            )
    if previas:
        raise HTTPException(
            status_code=409,
            detail="No se canceló: el inventario ya había descontado las unidades de esta "
                   "solicitud, así que quedó Aprobada.",
        )
    return await obtener_solicitud(id)
