"""Rutas del servicio de donantes."""

from datetime import date
from typing import Annotated

from asyncpg.exceptions import UniqueViolationError
from fastapi import APIRouter, HTTPException, Path, Query
from sqlalchemy import func, select

from app.clientes import inventario
from app.database import database
from app.models.donante import donaciones, donantes
from app.reglas import calcular_edad, edad_permitida, proxima_fecha_para_donar
from app.schemas.donante import (
    Donacion, DonacionCreate, Donante, DonanteCreate, DonanteUpdate,
    EstadoDonante, TipoSanguineo,
)

router = APIRouter(prefix="/donantes", tags=["donantes"])
IdDonante = Annotated[int, Path(gt=0, description="ID positivo del donante")]


async def buscar_donante(id: int):
    """Devuelve el donante o lanza 404 si no existe."""
    query = donantes.select().where(donantes.c.id_donante == id)
    donante = await database.fetch_one(query)
    if donante is None:
        raise HTTPException(status_code=404, detail="Donante no encontrado")
    return donante


# RF-01 / RF-02: registrar donante
@router.post(
    "",
    response_model=Donante,
    status_code=201,
    summary="Registrar donante",
    description="**Actor:** Personal de registro<br>**Caso de uso:** CU-01 · **Requerimiento:** RF-01, RF-02",
)
async def registrar_donante(datos: DonanteCreate):
    # El formato de cada campo ya lo validó Pydantic; aquí van las reglas de negocio
    edad = calcular_edad(datos.fecha_nacimiento, date.today())
    if not edad_permitida(edad):
        raise HTTPException(
            status_code=400,
            detail=f"El donante debe tener entre 18 y 65 años. Edad calculada: {edad} años.",
        )

    query = donantes.insert().values(**datos.model_dump()).returning(*donantes.c)
    try:
        return await database.fetch_one(query)
    except UniqueViolationError:
        # RN-02: la cédula es única (la base de datos lo garantiza)
        raise HTTPException(
            status_code=409, detail=f"Ya existe un donante con la cédula {datos.cedula}."
        )


# RF-03: listar y filtrar donantes
@router.get(
    "",
    response_model=list[Donante],
    summary="Listar y buscar donantes",
    description="**Actor:** Personal de registro<br>**Caso de uso:** CU-02 · **Requerimiento:** RF-03",
)
async def listar_donantes(
    cedula: str | None = Query(None, description="Cédula exacta, ej. 8-1004-668"),
    tipo_sanguineo: TipoSanguineo | None = Query(None, description="Ej. O+ (en la URL: O%2B)"),
    estado: EstadoDonante | None = Query(None),
    limit: int = Query(100, ge=1, le=1000, description="Máximo de registros por página"),
    offset: int = Query(0, ge=0, description="Registros que se omiten"),
):
    query = donantes.select()
    # Cada filtro solo se aplica si se envió
    if cedula:
        query = query.where(donantes.c.cedula == cedula.strip().upper())
    if tipo_sanguineo:
        query = query.where(donantes.c.tipo_sanguineo == tipo_sanguineo)
    if estado:
        query = query.where(donantes.c.estado == estado)

    query = query.order_by(donantes.c.apellido, donantes.c.nombre).limit(limit).offset(offset)
    return await database.fetch_all(query)


# RF-03: consultar un donante
@router.get(
    "/{id}",
    response_model=Donante,
    summary="Consultar un donante",
    description="**Actor:** Personal de registro<br>**Caso de uso:** CU-02 · **Requerimiento:** RF-03",
)
async def obtener_donante(id: IdDonante):
    return await buscar_donante(id)


# RF-04: actualizar donante
@router.put(
    "/{id}",
    response_model=Donante,
    summary="Actualizar donante",
    description="**Actor:** Personal de registro<br>**Caso de uso:** CU-03 · **Requerimiento:** RF-02, RF-04",
)
async def actualizar_donante(id: IdDonante, datos: DonanteUpdate):
    # Solo se toman los campos que el cliente envió
    cambios = datos.model_dump(exclude_unset=True, exclude_none=True)
    if not cambios:
        raise HTTPException(status_code=400, detail="No se envió ningún dato para actualizar.")

    donante = await buscar_donante(id)

    # RN-06: el tipo sanguíneo solo se corrige si no tiene donaciones
    if "tipo_sanguineo" in cambios and cambios["tipo_sanguineo"] != donante["tipo_sanguineo"]:
        total = await database.fetch_val(
            select(func.count()).select_from(donaciones).where(donaciones.c.id_donante == id)
        )
        if total > 0:
            raise HTTPException(
                status_code=400,
                detail=f"No se puede cambiar el tipo sanguíneo: el donante ya tiene "
                       f"{total} donación(es) registrada(s).",
            )

    query = (
        donantes.update()
        .where(donantes.c.id_donante == id)
        .values(**cambios)
        .returning(*donantes.c)
    )
    return await database.fetch_one(query)


# RF-05: registrar donación
@router.post(
    "/{id}/donaciones",
    response_model=Donacion,
    status_code=201,
    summary="Registrar donación",
    description="**Actor:** Personal de registro<br>**Caso de uso:** CU-04 · **Requerimiento:** RF-05, RF-08",
)
async def registrar_donacion(id: IdDonante, datos: DonacionCreate):
    donante = await buscar_donante(id)
    fecha = datos.fecha_donacion

    # RN-05: solo los donantes activos pueden donar
    if donante["estado"] != "Activo":
        raise HTTPException(status_code=400, detail="El donante está inactivo y no puede donar.")

    if fecha > date.today():
        raise HTTPException(status_code=400, detail="La fecha de la donación no puede ser futura.")

    # RN-03: edad permitida en la fecha de la donación
    edad = calcular_edad(donante["fecha_nacimiento"], fecha)
    if not edad_permitida(edad):
        raise HTTPException(
            status_code=400,
            detail=f"En la fecha de la donación el donante tiene {edad} años; "
                   f"debe tener entre 18 y 65.",
        )

    # RN-04: al menos 90 días desde la última donación
    ultima = await database.fetch_val(
        select(func.max(donaciones.c.fecha_donacion)).where(donaciones.c.id_donante == id)
    )
    if ultima is not None and fecha < proxima_fecha_para_donar(ultima):
        raise HTTPException(
            status_code=400,
            detail=f"Deben pasar al menos 90 días entre donaciones. Última donación: {ultima}. "
                   f"Podrá volver a donar a partir del {proxima_fecha_para_donar(ultima)}.",
        )

    # Todo dentro de una transacción: si el inventario falla, la donación se deshace (CU-04, 3a)
    async with database.transaction():
        # 1. Se guarda la donación (todavía sin confirmar)
        nueva = await database.fetch_one(
            donaciones.insert()
            .values(id_donante=id, **datos.model_dump())
            .returning(*donaciones.c)
        )

        # 2. Se pide al inventario que sume la unidad
        try:
            id_movimiento = await inventario.registrar_entrada(
                donante["tipo_sanguineo"], nueva["id_donacion"]
            )
        except inventario.InventarioNoDisponible:
            # Al lanzar el error dentro de la transacción, se hace ROLLBACK
            raise HTTPException(
                status_code=503,
                detail="El servicio de inventario no responde. "
                       "La donación no se registró; intente más tarde.",
            )

        # 3. Se asocia el movimiento a la donación y se confirma (COMMIT al salir)
        return await database.fetch_one(
            donaciones.update()
            .where(donaciones.c.id_donacion == nueva["id_donacion"])
            .values(id_movimiento=id_movimiento)
            .returning(*donaciones.c)
        )


# RF-06: historial de donaciones
@router.get(
    "/{id}/donaciones",
    response_model=list[Donacion],
    summary="Historial de donaciones",
    description="**Actor:** Personal de registro<br>**Caso de uso:** CU-02 · **Requerimiento:** RF-06",
)
async def historial_donaciones(id: IdDonante):
    await buscar_donante(id)  # 404 si no existe
    query = (
        donaciones.select()
        .where(donaciones.c.id_donante == id)
        .order_by(donaciones.c.fecha_donacion.desc())
    )
    return await database.fetch_all(query)
