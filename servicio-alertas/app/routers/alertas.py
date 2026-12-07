# Rutas /alertas. /evaluar la llama el inventario; listar y atender las usa el administrador.

from typing import Annotated

from asyncpg.exceptions import UniqueViolationError
from fastapi import APIRouter, HTTPException, Path, Query
from sqlalchemy import func

from app.database import database
from app.models.alerta import alertas
from app.security.jwt import requiere_roles
from app.schemas.alerta import (
    Alerta, AtencionCreate, EvaluacionCreate, ResultadoEvaluacion, TipoSanguineo,
)

router = APIRouter(prefix="/alertas", tags=["alertas"])
SOLO_ADMIN = requiere_roles("ADMIN")
# SISTEMA es el rol del token que usa el inventario al llamar a /evaluar. Nadie mas
# la llama, para que una alerta solo se abra o se cierre con las existencias reales
SOLO_SISTEMA = requiere_roles("SISTEMA")
IdAlerta = Annotated[int, Path(gt=0, description="ID positivo de la alerta")]

# RN-16: Activa o Atendida cuentan como alerta abierta
ESTADOS_ABIERTOS = ("Activa", "Atendida")


def crear_mensaje(tipo: str, cantidad: int, minimo: int) -> str:
    unidades = "1 unidad disponible" if cantidad == 1 else f"{cantidad} unidades disponibles"
    return f"Existencias bajas de {tipo}: {unidades}, por debajo del mínimo de {minimo}."


async def aplicar_evaluacion(datos: EvaluacionCreate) -> dict:
    abierta = await database.fetch_one(
        alertas.select().where(
            alertas.c.tipo_sanguineo == datos.tipo_sanguineo,
            alertas.c.estado.in_(ESTADOS_ABIERTOS),
        )
    )
    bajo_minimo = datos.cantidad_disponible < datos.nivel_minimo

    # bajo el minimo y sin alerta abierta: se crea una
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

    # ya habia una abierta: solo se actualiza la cantidad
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

    # RN-17: volvio al minimo y la alerta se cierra sola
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
    summary="Evaluar existencias (Sistema)",
    description="La llama el inventario con las existencias reales después de cada movimiento "
                "o cambio de nivel mínimo. CU-10, RF-19 y RF-22.",
    dependencies=[SOLO_SISTEMA],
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
    summary="Consultar alertas (Administrador)",
    description="CU-11, RF-20.",
    dependencies=[SOLO_ADMIN],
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
    summary="Atender alerta (Administrador)",
    description="CU-11, RF-21.",
    dependencies=[SOLO_ADMIN],
)
async def atender_alerta(id: IdAlerta, datos: AtencionCreate):
    alerta = await database.fetch_one(alertas.select().where(alertas.c.id_alerta == id))
    if alerta is None:
        raise HTTPException(status_code=404, detail="Alerta no encontrada")

    # solo se atiende una alerta Activa (CU-11)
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
