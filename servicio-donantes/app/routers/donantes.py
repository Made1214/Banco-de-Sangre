# Rutas /donantes. Cada ruta revisa las reglas antes de guardar y si algo no se
# cumple responde 400, 404 o 409 con el motivo en español.

from datetime import date
from typing import Annotated

from asyncpg.exceptions import UniqueViolationError
from fastapi import APIRouter, HTTPException, Path, Query
from sqlalchemy import func, select

from app.clientes import inventario
from app.database import database
from app.models.donante import donaciones, donantes
from app.reglas import calcular_edad, edad_permitida, proxima_fecha_para_donar
from app.security.jwt import requiere_roles
from app.schemas.donante import (
    Donacion, DonacionCreate, Donante, DonanteCreate, DonanteUpdate,
    EstadoDonante, TipoSanguineo,
)

# las rutas de donantes son del personal de registro; el administrador entra a todo
router = APIRouter(prefix="/donantes", tags=["donantes"],
                   dependencies=[requiere_roles("REGISTRO", "ADMIN")])
IdDonante = Annotated[int, Path(gt=0, description="ID positivo del donante")]

MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


# 2027-03-05 -> 5 mar 2027, para los mensajes que lee el personal
def fecha_texto(dia: date) -> str:
    return f"{dia.day} {MESES[dia.month - 1]} {dia.year}"


# con bloquear=True la fila queda reservada hasta el final de la transaccion; asi dos
# peticiones del mismo donante a la vez se atienden una despues de la otra y no se
# saltan las reglas RN-04 y RN-06
async def buscar_donante(id: int, bloquear: bool = False):
    query = donantes.select().where(donantes.c.id_donante == id)
    if bloquear:
        query = query.with_for_update()
    donante = await database.fetch_one(query)
    if donante is None:
        raise HTTPException(status_code=404, detail="Donante no encontrado")
    return donante


@router.post(
    "",
    response_model=Donante,
    status_code=201,
    summary="Registrar donante (Personal de registro y administrador)",
    description="CU-01, RF-01 y RF-02.",
)
async def registrar_donante(datos: DonanteCreate):
    # RN-03: edad al registrarse
    edad = calcular_edad(datos.fecha_nacimiento, date.today())
    if not edad_permitida(edad):
        raise HTTPException(
            status_code=400,
            detail=f"El donante debe tener entre 18 y 65 años. Edad calculada: {edad} años.",
        )

    # RN-02: la cedula es UNIQUE en la base, si se repite postgres da el error
    query = donantes.insert().values(**datos.model_dump()).returning(*donantes.c)
    try:
        return await database.fetch_one(query)
    except UniqueViolationError:
        raise HTTPException(
            status_code=409, detail=f"Ya existe un donante con la cédula {datos.cedula}."
        )


@router.get(
    "",
    response_model=list[Donante],
    summary="Listar y buscar donantes (Personal de registro y administrador)",
    description="CU-02, RF-03.",
)
async def listar_donantes(
    cedula: str | None = Query(None, description="Cédula exacta, ej. 8-1004-668"),
    tipo_sanguineo: TipoSanguineo | None = Query(None, description="Ej. O+ (en la URL: O%2B)"),
    estado: EstadoDonante | None = Query(None),
    limit: int = Query(100, ge=1, le=1000, description="Máximo de registros por página"),
    offset: int = Query(0, ge=0, description="Registros que se omiten"),
):
    # los filtros solo se agregan si vienen en la URL
    query = donantes.select()
    if cedula:
        query = query.where(donantes.c.cedula == cedula.strip().upper())
    if tipo_sanguineo:
        query = query.where(donantes.c.tipo_sanguineo == tipo_sanguineo)
    if estado:
        query = query.where(donantes.c.estado == estado)

    query = query.order_by(donantes.c.apellido, donantes.c.nombre).limit(limit).offset(offset)
    return await database.fetch_all(query)


@router.get(
    "/{id}",
    response_model=Donante,
    summary="Consultar un donante (Personal de registro y administrador)",
    description="CU-02, RF-03.",
)
async def obtener_donante(id: IdDonante):
    return await buscar_donante(id)


@router.put(
    "/{id}",
    response_model=Donante,
    summary="Actualizar donante (Personal de registro y administrador)",
    description="CU-03, RF-02 y RF-04.",
)
async def actualizar_donante(id: IdDonante, datos: DonanteUpdate):
    # solo se cambian los campos que se enviaron
    cambios = datos.model_dump(exclude_unset=True, exclude_none=True)
    if not cambios:
        raise HTTPException(status_code=400, detail="No se envió ningún dato para actualizar.")

    async with database.transaction():
        donante = await buscar_donante(id, bloquear=True)

        # RN-06: el tipo solo se corrige si todavia no tiene donaciones
        if "tipo_sanguineo" in cambios and cambios["tipo_sanguineo"] != donante["tipo_sanguineo"]:
            total = await database.fetch_val(
                select(func.count()).select_from(donaciones).where(donaciones.c.id_donante == id)
            )
            if total > 0:
                raise HTTPException(
                    status_code=400,
                    detail=f"No se puede cambiar el tipo sanguíneo: el donante ya tiene "
                           + ("1 donación registrada." if total == 1 else f"{total} donaciones registradas."),
                )

        query = (
            donantes.update()
            .where(donantes.c.id_donante == id)
            .values(**cambios)
            .returning(*donantes.c)
        )
        return await database.fetch_one(query)


@router.post(
    "/{id}/donaciones",
    response_model=Donacion,
    status_code=201,
    summary="Registrar donación (Personal de registro y administrador)",
    description="CU-04, RF-05 y RF-08.",
)
async def registrar_donacion(id: IdDonante, datos: DonacionCreate):
    fecha = datos.fecha_donacion
    if fecha > date.today():
        raise HTTPException(status_code=400, detail="La fecha de la donación no puede ser futura.")

    # las reglas se revisan y la donacion se guarda con el donante bloqueado, para que
    # dos donaciones enviadas a la vez no pasen las dos la regla de los 90 dias
    async with database.transaction():
        donante = await buscar_donante(id, bloquear=True)

        # RN-05
        if donante["estado"] != "Activo":
            raise HTTPException(status_code=400, detail="El donante está inactivo y no puede donar.")

        # RN-03: edad en la fecha de la donacion
        edad = calcular_edad(donante["fecha_nacimiento"], fecha)
        if not edad_permitida(edad):
            raise HTTPException(
                status_code=400,
                detail=f"En la fecha de la donación el donante tiene {edad} años; "
                       f"debe tener entre 18 y 65.",
            )

        # RN-04: 90 dias desde la ultima donacion
        ultima = await database.fetch_val(
            select(func.max(donaciones.c.fecha_donacion)).where(donaciones.c.id_donante == id)
        )
        if ultima is not None and fecha < proxima_fecha_para_donar(ultima):
            raise HTTPException(
                status_code=400,
                detail=f"Deben pasar al menos 90 días entre donaciones. Última donación: {fecha_texto(ultima)}. "
                       f"Podrá volver a donar a partir del {fecha_texto(proxima_fecha_para_donar(ultima))}.",
            )

        # la donacion se guarda aunque el inventario este caido; queda pendiente
        # (id_movimiento vacio) hasta que se pueda sumar la unidad
        nueva = await database.fetch_one(
            donaciones.insert()
            .values(id_donante=id, **datos.model_dump())
            .returning(*donaciones.c)
        )

    # la llamada al inventario va fuera de la transaccion para no tener el donante
    # bloqueado mientras se espera la respuesta
    try:
        return await sumar_al_inventario(donante["tipo_sanguineo"], nueva)
    except inventario.InventarioNoDisponible:
        return nueva


# pide al inventario la unidad de esta donacion y guarda el id del movimiento.
# el inventario usa el id de la donacion como referencia, asi que si se pide
# dos veces devuelve el mismo movimiento y no suma otra unidad
async def sumar_al_inventario(tipo_sanguineo: str, donacion):
    id_movimiento = await inventario.registrar_entrada(tipo_sanguineo, donacion["id_donacion"])
    return await database.fetch_one(
        donaciones.update()
        .where(donaciones.c.id_donacion == donacion["id_donacion"])
        .values(id_movimiento=id_movimiento)
        .returning(*donaciones.c)
    )


@router.post(
    "/{id}/donaciones/{id_donacion}/reintentar",
    response_model=Donacion,
    summary="Sumar al inventario una donación pendiente (Personal de registro y administrador)",
    description="CU-04, RF-08. Para donaciones que se guardaron cuando el inventario no respondía.",
)
async def reintentar_donacion(id: IdDonante, id_donacion: Annotated[int, Path(gt=0)]):
    donante = await buscar_donante(id)
    donacion = await database.fetch_one(
        donaciones.select().where(
            donaciones.c.id_donacion == id_donacion,
            donaciones.c.id_donante == id,
        )
    )
    if donacion is None:
        raise HTTPException(status_code=404, detail="Donación no encontrada")
    if donacion["id_movimiento"] is not None:
        raise HTTPException(status_code=400, detail="Esta donación ya se sumó al inventario.")

    try:
        return await sumar_al_inventario(donante["tipo_sanguineo"], donacion)
    except inventario.InventarioNoDisponible:
        raise HTTPException(
            status_code=503,
            detail="El servicio de inventario sigue sin responder. "
                   "La donación sigue pendiente; intente más tarde.",
        )


@router.get(
    "/{id}/donaciones",
    response_model=list[Donacion],
    summary="Historial de donaciones (Personal de registro y administrador)",
    description="CU-02, RF-06.",
)
async def historial_donaciones(id: IdDonante):
    await buscar_donante(id)
    query = (
        donaciones.select()
        .where(donaciones.c.id_donante == id)
        .order_by(donaciones.c.fecha_donacion.desc())
    )
    return await database.fetch_all(query)
