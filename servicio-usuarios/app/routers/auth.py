# Rutas /api/auth, iguales a las del usuario-service visto en clase.
# El login devuelve el token que la web envia en cada peticion a los demas
# servicios, en el encabezado Authorization: Bearer <token>.
import logging
from typing import Annotated
from uuid import UUID

from databases import Database
from databases.interfaces import Record
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from pydantic import ValidationError
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.database import database
from app.models import roles, usuario_roles, usuarios
from app.schemas.auth import LoginRequest
from app.schemas.token import TokenResponse
from app.schemas.usuario import UsuarioResponse
from app.security.jwt import create_access_token, decode_access_token
from app.security.password import hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["Autenticación"])
bearer = HTTPBearer(auto_error=False)
logger = logging.getLogger(__name__)


def get_db() -> Database:
    return database


DB = Annotated[Database, Depends(get_db)]
# si el usuario no existe se verifica contra este hash, asi la respuesta
# tarda lo mismo y no se puede adivinar que usuarios existen
dummy_hash = hash_password("dummy-verification-only")


def unauthorized() -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                         detail="Credenciales inválidas o cuenta no disponible",
                         headers={"WWW-Authenticate": "Bearer"})


async def get_roles(db: Database, user_id: UUID) -> list[str]:
    result = await db.fetch_all(
        select(roles.c.nombre).join(usuario_roles, usuario_roles.c.rol_id == roles.c.id)
        .where(usuario_roles.c.usuario_id == user_id, roles.c.activo.is_(True))
        .order_by(roles.c.nombre)
    )
    return [row["nombre"] for row in result]


async def current_user(
    db: DB,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Record:
    if credentials is None:
        raise unauthorized()
    try:
        claims = decode_access_token(credentials.credentials)
    except (InvalidTokenError, ValidationError):
        raise unauthorized() from None
    user = await db.fetch_one(select(usuarios).where(usuarios.c.id == claims.sub))
    if user is None or not user["activo"] or user["bloqueado"]:
        raise unauthorized()
    return user


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Iniciar sesión",
    description="Devuelve un token JWT con los roles del usuario. No requiere token.",
)
async def login(data: LoginRequest, db: DB) -> TokenResponse:
    user = await db.fetch_one(select(usuarios).where(usuarios.c.username == data.username))
    available = user is not None and user["activo"] and not user["bloqueado"]
    # Argon2 tarda a proposito; se corre aparte para no frenar las demas peticiones
    valid = await run_in_threadpool(
        verify_password, data.password.get_secret_value(),
        user["password_hash"] if available else dummy_hash,
    )
    if not available or not valid:
        logger.warning("Inicio de sesión fallido para '%s'", data.username)
        raise unauthorized()
    user_roles = await get_roles(db, user["id"])
    logger.info("Inicio de sesión de '%s' %s", user["username"], user_roles)
    return TokenResponse(access_token=create_access_token(user["id"], user["username"], user_roles))


@router.get(
    "/me",
    response_model=UsuarioResponse,
    summary="Usuario de la sesión",
    description="Devuelve a quién pertenece el token y sus roles.",
)
async def me(db: DB, user: Annotated[Record, Depends(current_user)]) -> UsuarioResponse:
    return UsuarioResponse(id=user["id"], username=user["username"], roles=await get_roles(db, user["id"]))
