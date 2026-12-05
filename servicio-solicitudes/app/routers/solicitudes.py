"""Rutas del servicio de solicitudes."""

from datetime import date, timedelta
from typing import Annotated

from asyncpg.exceptions import LockNotAvailableError
from fastapi import APIRouter, HTTPException, Path, Query
from sqlalchemy import func, select

from app.clientes import inventario
from app.database import database
from app.models.solicitud import compatibilidad, detalles_solicitud, solicitudes
from app.reglas import asignar_unidades
from app.schemas.solicitud import EstadoSolicitud, Prioridad, Solicitud, SolicitudCreate

router = APIRouter(prefix="/solicitudes", tags=["solicitudes"])
IdSolicitud = Annotated[int, Path(gt=0, description="ID positivo de la solicitud")]

INTENTOS = 2  # CU-08, flujo 6a: si las existencias cambiaron, se evalúa una vez más


# Funciones de apoyo

async def obtener_solicitud(id: int) -> dict:
    """Devuelve la solicitud con sus unidades asignadas, o 404."""
    solicitud = await database.fetch_one(solicitudes.select().where(solicitudes.c.id_solicitud == id))
    if solicitud is None:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    detalles = await database.fetch_all(
        detalles_solicitud.select()
        .where(detalles_solicitud.c.id_solicitud == id)
        .order_by(detalles_solicitud.c.id_detalle)
    )
    return {**dict(solicitud._mapping), "detalles": detalles}


async def tipos_compatibles(tipo_receptor: str) -> list[str]:
    """RN-08 y RN-09: tipos que puede recibir, en orden de preferencia."""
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
    """Guarda las unidades asignadas tal como las registró el inventario."""
    # Detalles y cambio de estado juntos: o se guarda todo o nada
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


async def evaluar_solicitud(solicitud) -> None:
    """CU-08, pasos 3 a 7: decide si la solicitud se aprueba, se rechaza o queda Pendiente."""
    id = solicitud["id_solicitud"]
    cantidad = solicitud["cantidad_unidades"]
    compatibles = await tipos_compatibles(solicitud["tipo_sanguineo_receptor"])

    # Si en un intento anterior el inventario registró la salida pero su respuesta
    # no llegó, la solicitud se aprueba con esas unidades y no se descuenta otra vez.
    try:
        previas = await inventario.salidas_registradas(id)
    except inventario.InventarioNoDisponible:
        return                          # queda Pendiente (4a)
    if previas:
        await aprobar(id, previas)
        return

    for _ in range(INTENTOS):
        # 4. Consultar existencias. Si el inventario no responde -> queda Pendiente (4a)
        try:
            existencias = await inventario.obtener_existencias()
        except inventario.InventarioNoDisponible:
            return

        # 5. Asignar unidades según el orden de preferencia (RN-09, RN-10)
        asignacion = asignar_unidades(cantidad, compatibles, existencias)
        if asignacion is None:
            total = sum(existencias.get(tipo, 0) for tipo in compatibles)
            await rechazar(id, f"Existencias insuficientes: se necesitan {cantidad} unidad(es) "
                               f"compatibles con {solicitud['tipo_sanguineo_receptor']} "
                               f"y hay {total} disponible(s).")
            return

        # 6. Pedir al inventario que registre la salida (RN-11)
        try:
            salidas = await inventario.registrar_salida(id, asignacion)
        except inventario.InventarioNoDisponible:
            return                      # queda Pendiente
        except inventario.ExistenciasInsuficientes:
            continue                    # las existencias cambiaron: se evalúa otra vez (6a)

        # 7. Aprobada, con las unidades asignadas por tipo
        await aprobar(id, salidas)
        return

    await rechazar(id, "Las existencias cambiaron durante la evaluación y ya no alcanzan.")


# RF-13 a RF-16: registrar y evaluar solicitud
@router.post(
    "",
    response_model=Solicitud,
    status_code=201,
    summary="Registrar solicitud de sangre",
    description="**Actor:** Personal solicitante<br>**Caso de uso:** CU-08 · **Requerimiento:** RF-13 a RF-16",
)
async def registrar_solicitud(datos: SolicitudCreate):
    # 2. Se guarda primero como Pendiente
    solicitud = await database.fetch_one(
        solicitudes.insert().values(**datos.model_dump()).returning(*solicitudes.c)
    )
    # 3 a 7. Se evalúa enseguida
    await evaluar_pendiente(solicitud["id_solicitud"])
    return await obtener_solicitud(solicitud["id_solicitud"])


# RF-17: listar y filtrar solicitudes
@router.get(
    "",
    response_model=list[Solicitud],
    summary="Listar solicitudes",
    description="**Actor:** Personal solicitante<br>**Caso de uso:** CU-09 · **Requerimiento:** RF-17",
)
async def listar_solicitudes(
    estado: EstadoSolicitud | None = Query(None),
    prioridad: Prioridad | None = Query(None),
    desde: date | None = Query(None, description="Fecha inicial AAAA-MM-DD (incluida)"),
    hasta: date | None = Query(None, description="Fecha final AAAA-MM-DD (incluida)"),
    limit: int = Query(100, ge=1, le=1000, description="Máximo de registros por página"),
    offset: int = Query(0, ge=0, description="Registros que se omiten"),
):
    query = solicitudes.select()
    if estado:
        query = query.where(solicitudes.c.estado == estado)
    if prioridad:
        query = query.where(solicitudes.c.prioridad == prioridad)
    if desde:
        query = query.where(solicitudes.c.fecha_solicitud >= desde)
    if hasta:
        query = query.where(solicitudes.c.fecha_solicitud < hasta + timedelta(days=1))

    if estado == "Pendiente":
        # RN-13: urgentes primero y después por fecha de registro (más antigua primero).
        # "prioridad <> 'Urgente'" vale false para las urgentes, y false se ordena antes que true.
        query = query.order_by(solicitudes.c.prioridad != "Urgente",
                               solicitudes.c.fecha_solicitud, solicitudes.c.id_solicitud)
    else:
        query = query.order_by(solicitudes.c.fecha_solicitud.desc())

    filas = await database.fetch_all(query.limit(limit).offset(offset))

    # Se traen los detalles de todas las solicitudes listadas en una sola consulta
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


# RF-17: consultar una solicitud
@router.get(
    "/{id}",
    response_model=Solicitud,
    summary="Consultar una solicitud",
    description="**Actor:** Personal solicitante<br>**Caso de uso:** CU-09 · **Requerimiento:** RF-17",
)
async def consultar_solicitud(id: IdSolicitud):
    return await obtener_solicitud(id)


# RF-18: reevaluar o cancelar una solicitud pendiente

async def bloquear_pendiente(id: int):
    """Bloquea la solicitud y comprueba que siga Pendiente (RN-12).

    Debe llamarse dentro de una transacción. El bloqueo (SELECT ... FOR UPDATE)
    dura hasta que la transacción termina, así dos peticiones no pueden evaluar
    o cancelar la misma solicitud al mismo tiempo (por ejemplo, con un doble clic).
    Si ya está bloqueada, se responde 409 en lugar de esperar (NOWAIT).
    """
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
    if solicitud["estado"] != "Pendiente":
        raise HTTPException(
            status_code=400,
            detail=f"La solicitud está {solicitud['estado']}: solo las pendientes "
                   f"se pueden reevaluar o cancelar.",
        )
    return solicitud


async def evaluar_pendiente(id: int) -> None:
    """Evalúa la solicitud mientras la mantiene bloqueada."""
    async with database.transaction():
        solicitud = await bloquear_pendiente(id)
        await evaluar_solicitud(solicitud)


@router.post(
    "/{id}/reevaluar",
    response_model=Solicitud,
    summary="Reevaluar solicitud pendiente",
    description="**Actor:** Personal solicitante<br>**Caso de uso:** CU-09 · **Requerimiento:** RF-18",
)
async def reevaluar_solicitud(id: IdSolicitud):
    await evaluar_pendiente(id)
    return await obtener_solicitud(id)


@router.patch(
    "/{id}/cancelar",
    response_model=Solicitud,
    summary="Cancelar solicitud pendiente",
    description="**Actor:** Personal solicitante<br>**Caso de uso:** CU-09 · **Requerimiento:** RF-18",
)
async def cancelar_solicitud(id: IdSolicitud):
    async with database.transaction():
        await bloquear_pendiente(id)
        await database.execute(
            solicitudes.update()
            .where(solicitudes.c.id_solicitud == id)
            .values(estado="Cancelada", fecha_resolucion=func.now())
        )
    return await obtener_solicitud(id)
