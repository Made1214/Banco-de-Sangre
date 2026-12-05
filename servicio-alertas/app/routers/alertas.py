"""Rutas del servicio de alertas."""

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


# RF-19 / RF-22: evaluar existencias (lo llama el inventario)
async def aplicar_evaluacion(datos: EvaluacionCreate) -> dict:
    """Decide si se crea, actualiza o cierra la alerta del tipo sanguíneo."""
    abierta = await database.fetch_one(
        alertas.select().where(
            alertas.c.tipo_sanguineo == datos.tipo_sanguineo,
            alertas.c.estado.in_(ESTADOS_ABIERTOS),
        )
    )
    bajo_minimo = datos.cantidad_disponible < datos.nivel_minimo

    # Caso 1: bajo el mínimo y sin alerta abierta -> se crea una alerta Activa (RN-16)
    if bajo_minimo and abierta is None:
        # La transacción permite deshacer solo este INSERT si choca con el índice único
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

    # Caso 2: sigue bajo el mínimo y ya hay alerta abierta -> solo se actualiza (CU-10, 2a)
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

    # Caso 3: alcanzó el mínimo y había alerta abierta -> se cierra sola (RN-17)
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

    # Caso 4: existencias suficientes y sin alerta abierta -> no hay nada que hacer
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
        # Dos avisos del mismo tipo llegaron al mismo tiempo y ambos intentaron crear
        # la alerta. El índice único dejó pasar solo uno; este se evalúa de nuevo
        # y ahora encontrará la alerta abierta y la actualizará.
        return await aplicar_evaluacion(datos)


# RF-20: consultar alertas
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


# RF-21: atender alerta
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

    # CU-11, flujo 2a: una alerta resuelta no requiere atención
    if alerta["estado"] == "Resuelta":
        raise HTTPException(status_code=400, detail="La alerta ya está resuelta: no requiere atención.")
    if alerta["estado"] == "Atendida":
        raise HTTPException(status_code=400, detail="La alerta ya fue atendida.")

    # Queda Atendida, pero sigue abierta hasta que las existencias se recuperen
    return await database.fetch_one(
        alertas.update()
        .where(alertas.c.id_alerta == id)
        .values(estado="Atendida", observacion=datos.observacion)
        .returning(*alertas.c)
    )
