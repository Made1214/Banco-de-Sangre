"""Rutas del servicio de inventario (Tarea 2, sección 6.2)."""

from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query
from sqlalchemy import select

from app.avisos import avisar_alertas
from app.database import database
from app.models.inventario import existencias, movimientos
from app.schemas.inventario import (
    EntradaCreate, Existencia, Movimiento, NivelMinimoUpdate, SalidaCreate, TipoSanguineo,
)

router = APIRouter(prefix="/inventario", tags=["inventario"])


# ---------- RF-07 / RF-10: Consultar existencias ----------

@router.get("", response_model=list[Existencia])
async def consultar_existencias():
    query = existencias.select().order_by(existencias.c.tipo_sanguineo)
    return await database.fetch_all(query)


# ---------- RF-08: Registrar entrada ----------

@router.post("/entradas", response_model=Movimiento, status_code=201)
async def registrar_entrada(datos: EntradaCreate):
    # Transacción: se actualiza la existencia y se guarda el movimiento, o nada (RNF-09)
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

    # Ya guardado (COMMIT): ahora se avisa a alertas. Si falla, queda pendiente.
    await avisar_alertas(datos.tipo_sanguineo)
    return movimiento


# ---------- RF-09: Registrar salida (uno o varios tipos) ----------

@router.post("/salidas", response_model=list[Movimiento], status_code=201)
async def registrar_salida(datos: SalidaCreate):
    registrados = []

    # Todo o nada: si un tipo no alcanza, se deshacen también los anteriores (ROLLBACK)
    async with database.transaction():
        for detalle in datos.detalles:
            # Se descuenta SOLO si hay suficiente (RN-14). Si no alcanza, no se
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

    # Se avisa a alertas una vez por cada tipo afectado
    for tipo in dict.fromkeys(d.tipo_sanguineo for d in datos.detalles):
        await avisar_alertas(tipo)
    return registrados


# ---------- RF-11: Historial de movimientos ----------

@router.get("/movimientos", response_model=list[Movimiento])
async def listar_movimientos(
    tipo_sanguineo: TipoSanguineo | None = Query(None, description="Ej. O+ (en la URL: O%2B)"),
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
    if desde:
        query = query.where(movimientos.c.fecha_movimiento >= desde)
    if hasta:
        # Se incluye todo el día "hasta": menor que el día siguiente
        query = query.where(movimientos.c.fecha_movimiento < hasta + timedelta(days=1))

    query = query.order_by(movimientos.c.fecha_movimiento.desc()).limit(limit).offset(offset)
    return await database.fetch_all(query)


# ---------- RF-12: Configurar nivel mínimo ----------

@router.put("/{tipo}/nivel-minimo", response_model=Existencia)
async def cambiar_nivel_minimo(
    tipo: Annotated[TipoSanguineo, Path(description="Tipo sanguíneo, ej. O+ (en la URL: O%2B)")],
    datos: NivelMinimoUpdate,
):
    existencia = await database.fetch_one(
        existencias.update()
        .where(existencias.c.tipo_sanguineo == tipo)
        .values(nivel_minimo=datos.nivel_minimo)
        .returning(*existencias.c)
    )
    # CU-07: al cambiar el mínimo también se avisa a alertas
    await avisar_alertas(tipo)
    return existencia
