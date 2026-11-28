"""Rutas del servicio de solicitudes (Tarea 2, sección 6.3)."""

from datetime import date, timedelta
from typing import Annotated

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


# ---------- Funciones de apoyo ----------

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


async def aprobar(id: int, asignacion: list[tuple[str, int]], ids_movimiento: list[int]) -> None:
    # Detalles y cambio de estado juntos: o se guarda todo o nada
    async with database.transaction():
        for (tipo, cantidad), id_movimiento in zip(asignacion, ids_movimiento):
            await database.execute(
                detalles_solicitud.insert().values(
                    id_solicitud=id,
                    tipo_sanguineo_asignado=tipo,
                    cantidad_asignada=cantidad,
                    id_movimiento=id_movimiento,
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
            ids_movimiento = await inventario.registrar_salida(id, asignacion)
        except inventario.InventarioNoDisponible:
            return                      # queda Pendiente
        except inventario.ExistenciasInsuficientes:
            continue                    # las existencias cambiaron: se evalúa otra vez (6a)

        # 7. Aprobada, con las unidades asignadas por tipo
        await aprobar(id, asignacion, ids_movimiento)
        return

    await rechazar(id, "Las existencias cambiaron durante la evaluación y ya no alcanzan.")


# ---------- RF-13 a RF-16: Registrar y evaluar solicitud ----------

@router.post("", response_model=Solicitud, status_code=201)
async def registrar_solicitud(datos: SolicitudCreate):
    # 2. Se guarda primero como Pendiente
    solicitud = await database.fetch_one(
        solicitudes.insert().values(**datos.model_dump()).returning(*solicitudes.c)
    )
    # 3 a 7. Se evalúa enseguida
    await evaluar_solicitud(solicitud)
    return await obtener_solicitud(solicitud["id_solicitud"])


# ---------- RF-17: Listar y filtrar solicitudes ----------

@router.get("", response_model=list[Solicitud])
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


# ---------- RF-17: Consultar una solicitud ----------

@router.get("/{id}", response_model=Solicitud)
async def consultar_solicitud(id: IdSolicitud):
    return await obtener_solicitud(id)


# ---------- RF-18: Reevaluar o cancelar una solicitud pendiente ----------

async def buscar_pendiente(id: int):
    """RN-12: solo las solicitudes Pendientes pueden reevaluarse o cancelarse."""
    solicitud = await database.fetch_one(solicitudes.select().where(solicitudes.c.id_solicitud == id))
    if solicitud is None:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    if solicitud["estado"] != "Pendiente":
        raise HTTPException(
            status_code=400,
            detail=f"La solicitud está {solicitud['estado']}: solo las pendientes "
                   f"se pueden reevaluar o cancelar.",
        )
    return solicitud


@router.post("/{id}/reevaluar", response_model=Solicitud)
async def reevaluar_solicitud(id: IdSolicitud):
    solicitud = await buscar_pendiente(id)
    await evaluar_solicitud(solicitud)
    return await obtener_solicitud(id)


@router.patch("/{id}/cancelar", response_model=Solicitud)
async def cancelar_solicitud(id: IdSolicitud):
    await buscar_pendiente(id)
    await database.execute(
        solicitudes.update()
        .where(solicitudes.c.id_solicitud == id)
        .values(estado="Cancelada", fecha_resolucion=func.now())
    )
    return await obtener_solicitud(id)
