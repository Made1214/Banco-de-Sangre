from typing import Annotated

from asyncpg.exceptions import UniqueViolationError
from fastapi import APIRouter, HTTPException, Path, Query
from sqlalchemy import func

from app.database import database
from app.models.alerta import alertas
from app.schemas.alerta import (
    Alerta, AtencionCreate, EvaluacionCreate, ResultadoEvaluacion, TipoSanguineo,
)

router = APIRouter(prefix="/alertas", tags=["alertas"])
IdAlerta = Annotated[int, Path(gt=0, description="ID positivo de la alerta")]

ESTADOS_ABIERTOS = ("Activa", "Atendida")


def crear_mensaje(tipo: str, cantidad: int, minimo: int) -> str:
    return (f"Existencias bajas de {tipo}: {cantidad} unidad(es) disponible(s), "
            f"por debajo del mínimo de {minimo}.")


async def aplicar_evaluacion(datos: EvaluacionCreate) -> dict:
    abierta = await database.fetch_one(
        alertas.select().where(
            alertas.c.tipo_sanguineo == datos.tipo_sanguineo,
            alertas.c.estado.in_(ESTADOS_ABIERTOS),
        )
    )
    bajo_minimo = datos.cantidad_disponible < datos.nivel_minimo

    if bajo_minimo and abierta is None:
        async with database.transaction():
            nueva = await database.fetch_one(
                alertas.insert()
                .values(
                    tipo_sanguineo=datos.tipo_sanguineo,
                    cantidad_detectada=datos.cantidad_disponible,
                    nivel_minimo=datos.nivel_minimo,
                    estado="Activa",
                    mensaje=crear_mensaje(datos.tipo_sanguineo, datos.cantidad_disponible,
                                          datos.nivel_minimo),
                )
                .returning(*alertas.c)
            )
        return {"accion": "creada", "alerta": nueva}

    if bajo_minimo:
        actualizada = await database.fetch_one(
            alertas.update()
            .where(alertas.c.id_alerta == abierta["id_alerta"])
            .values(
                cantidad_detectada=datos.cantidad_disponible,
                nivel_minimo=datos.nivel_minimo,
                mensaje=crear_mensaje(datos.tipo_sanguineo, datos.cantidad_disponible,
                                      datos.nivel_minimo),
            )
            .returning(*alertas.c)
        )
        return {"accion": "actualizada", "alerta": actualizada}

    if abierta is not None:
        resuelta = await database.fetch_one(
            alertas.update()
            .where(alertas.c.id_alerta == abierta["id_alerta"])
            .values(
                estado="Resuelta",
                cantidad_detectada=datos.cantidad_disponible,
                nivel_minimo=datos.nivel_minimo,
                fecha_cierre=func.now(),
            )
            .returning(*alertas.c)
        )
        return {"accion": "resuelta", "alerta": resuelta}

    return {"accion": "sin_cambios", "alerta": None}


@router.post(
    "/evaluar",
    response_model=ResultadoEvaluacion,
    summary="Evaluar existencias",
    description="**Actor:** Sistema: la llama el inventario automáticamente<br>**Caso de uso:** CU-10 · **Requerimiento:** RF-19, RF-22",
)
async def evaluar_existencias(datos: EvaluacionCreate):
    try:
        return await aplicar_evaluacion(datos)
    except UniqueViolationError:
        # dos avisos al mismo tiempo, se evalua otra vez
        return await aplicar_evaluacion(datos)


@router.get(
    "",
    response_model=list[Alerta],
    summary="Consultar alertas",
    description="**Actor:** Administrador<br>**Caso de uso:** CU-11 · **Requerimiento:** RF-20",
)
async def listar_alertas(
    solo_abiertas: bool = Query(True, description="true: abiertas (Activa/Atendida). false: historial completo"),
    tipo_sanguineo: TipoSanguineo | None = Query(None, description="Ej. O+ (en la URL: O%2B)"),
    limit: int = Query(100, ge=1, le=1000, description="Máximo de registros por página"),
    offset: int = Query(0, ge=0, description="Registros que se omiten"),
):
    query = alertas.select()
    if solo_abiertas:
        query = query.where(alertas.c.estado.in_(ESTADOS_ABIERTOS))
    if tipo_sanguineo:
        query = query.where(alertas.c.tipo_sanguineo == tipo_sanguineo)

    query = query.order_by(alertas.c.fecha_generacion.desc()).limit(limit).offset(offset)
    return await database.fetch_all(query)


@router.patch(
    "/{id}/atender",
    response_model=Alerta,
    summary="Atender alerta",
    description="**Actor:** Administrador<br>**Caso de uso:** CU-11 · **Requerimiento:** RF-21",
)
async def atender_alerta(id: IdAlerta, datos: AtencionCreate):
    alerta = await database.fetch_one(alertas.select().where(alertas.c.id_alerta == id))
    if alerta is None:
        raise HTTPException(status_code=404, detail="Alerta no encontrada")

    if alerta["estado"] == "Resuelta":
        raise HTTPException(status_code=400, detail="La alerta ya está resuelta: no requiere atención.")
    if alerta["estado"] == "Atendida":
        raise HTTPException(status_code=400, detail="La alerta ya fue atendida.")

    return await database.fetch_one(
        alertas.update()
        .where(alertas.c.id_alerta == id)
        .values(estado="Atendida", observacion=datos.observacion)
        .returning(*alertas.c)
    )
