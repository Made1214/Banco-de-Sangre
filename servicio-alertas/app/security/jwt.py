# Validacion del token que emite el servicio de usuarios. Este archivo es igual
# en donantes, inventario, solicitudes y alertas.
# get_jwt_settings, decode_access_token y unauthorized son las mismas del
# usuario-service visto en clase. Lo que se agrega es la revision de roles
# (requiere_roles) y el token que usa un servicio para llamar a otro.
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Annotated

import jwt
from decouple import config
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from pydantic import ValidationError

from app.schemas.token import TokenClaims

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class JWTSettings:
    jwt_secret_key: str
    jwt_algorithm: str


# se llama al arrancar: si la configuracion esta mal el servicio no levanta
@lru_cache
def get_jwt_settings() -> JWTSettings:
    secret = config("JWT_SECRET_KEY")
    algorithm = config("JWT_ALGORITHM", default="HS256")
    if len(secret.encode("utf-8")) < 32:
        raise ValueError("JWT_SECRET_KEY debe contener al menos 32 bytes")
    if algorithm != "HS256":
        raise ValueError("JWT_ALGORITHM debe ser HS256")
    return JWTSettings(secret, algorithm)


# revisa la firma y el vencimiento; si falta algun dato el token no se acepta
def decode_access_token(token: str) -> TokenClaims:
    settings = get_jwt_settings()
    payload = jwt.decode(
        token, settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
        options={"require": ["sub", "username", "roles", "iat", "exp"]},
    )
    return TokenClaims.model_validate(payload)


def unauthorized() -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                         detail="Credenciales inválidas o cuenta no disponible",
                         headers={"WWW-Authenticate": "Bearer"})


# lee Authorization: Bearer <token>; sin token o con token invalido responde 401
def current_claims(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> TokenClaims:
    if credentials is None:
        raise unauthorized()
    try:
        return decode_access_token(credentials.credentials)
    except (InvalidTokenError, ValidationError):
        raise unauthorized() from None


# requiere_roles("ADMIN") deja pasar solo a ese rol; con otro rol responde 403
def requiere_roles(*permitidos: str):
    def revisar(claims: Annotated[TokenClaims, Depends(current_claims)]) -> TokenClaims:
        if not set(claims.roles) & set(permitidos):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                                detail="Su rol no tiene permiso para esta operación")
        return claims
    return Depends(revisar)


# token corto (5 minutos) con el rol SISTEMA, para cuando este servicio llama a otro
def encabezado_de_servicio(servicio: str) -> dict:
    settings = get_jwt_settings()
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {"sub": f"servicio-{servicio}", "username": servicio, "roles": ["SISTEMA"],
         "iat": now, "exp": now + timedelta(minutes=5)},
        settings.jwt_secret_key, algorithm=settings.jwt_algorithm,
    )
    return {"Authorization": f"Bearer {token}"}
