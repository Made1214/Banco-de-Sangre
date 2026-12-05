# Rutas /usuarios. El login devuelve el token que la web envia en cada peticion
# a los demas servicios, en el encabezado Authorization: Bearer <token>.

import logging

from fastapi import APIRouter, Depends, HTTPException

from app.database import database
from app.models.usuario import usuarios
from app.schemas.usuario import LoginEntrada, Token, UsuarioActual
from app.seguridad import MINUTOS_DE_VALIDEZ, clave_correcta, crear_token, leer_token

router = APIRouter(prefix="/usuarios", tags=["usuarios"])
logger = logging.getLogger(__name__)


@router.post(
    "/login",
    response_model=Token,
    summary="Iniciar sesión",
    description="Devuelve un token JWT con el rol del usuario. No requiere token.",
)
async def iniciar_sesion(datos: LoginEntrada):
    usuario = await database.fetch_one(
        usuarios.select().where(usuarios.c.nombre_usuario == datos.usuario)
    )
    # el mismo mensaje si falla el usuario o la contraseña, para no dar pistas
    if usuario is None or not clave_correcta(datos.clave, usuario["clave_hash"]):
        logger.warning("Intento de inicio de sesión fallido para '%s'", datos.usuario)
        raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos.")
    if not usuario["activo"]:
        raise HTTPException(status_code=403, detail="El usuario está desactivado.")

    token = crear_token(usuario["nombre_usuario"], usuario["nombre"], usuario["rol"])
    logger.info("Inicio de sesión de '%s' (%s)", usuario["nombre_usuario"], usuario["rol"])
    return {
        "access_token": token,
        "usuario": usuario["nombre_usuario"],
        "nombre": usuario["nombre"],
        "rol": usuario["rol"],
        "expira_en_minutos": MINUTOS_DE_VALIDEZ,
    }


@router.get(
    "/yo",
    response_model=UsuarioActual,
    summary="Usuario de la sesión",
    description="Devuelve a quién pertenece el token enviado.",
)
async def usuario_actual(token: dict = Depends(leer_token)):
    return {"usuario": token["sub"], "nombre": token["nombre"], "rol": token["rol"]}
