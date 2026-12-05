# Creacion y lectura del token JWT, igual que en el usuario-service visto en clase.
# JWT_SECRET_KEY es la misma en los cinco servicios: este la usa para firmar
# y los demas para comprobar la firma.
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from uuid import UUID

import jwt
from decouple import config

from app.schemas.token import TokenClaims


@dataclass(frozen=True)
class JWTSettings:
    jwt_secret_key: str
    jwt_algorithm: str
    access_token_expire_minutes: int


# se llama al arrancar: si la configuracion esta mal el servicio no levanta
@lru_cache
def get_jwt_settings() -> JWTSettings:
    secret = config("JWT_SECRET_KEY")
    algorithm = config("JWT_ALGORITHM", default="HS256")
    minutes = config("ACCESS_TOKEN_EXPIRE_MINUTES", default=15, cast=int)
    if len(secret.encode("utf-8")) < 32:
        raise ValueError("JWT_SECRET_KEY debe contener al menos 32 bytes")
    if algorithm != "HS256":
        raise ValueError("JWT_ALGORITHM debe ser HS256")
    if minutes <= 0:
        raise ValueError("ACCESS_TOKEN_EXPIRE_MINUTES debe ser positivo")
    return JWTSettings(secret, algorithm, minutes)


def create_access_token(user_id: UUID, username: str, roles: list[str]) -> str:
    settings = get_jwt_settings()
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": str(user_id), "username": username, "roles": roles,
         "iat": now, "exp": now + timedelta(minutes=settings.access_token_expire_minutes)},
        settings.jwt_secret_key, algorithm=settings.jwt_algorithm,
    )


# revisa la firma y el vencimiento; si falta algun dato el token no se acepta
def decode_access_token(token: str) -> TokenClaims:
    settings = get_jwt_settings()
    payload = jwt.decode(
        token, settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
        options={"require": ["sub", "username", "roles", "iat", "exp"]},
    )
    return TokenClaims.model_validate(payload)
