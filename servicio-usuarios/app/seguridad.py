# Contraseñas con Argon2 y tokens JWT firmados con HS256.
# La clave JWT_CLAVE es la misma en los cinco servicios: el de usuarios firma
# el token y los demas solo comprueban que la firma sea valida.

from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from decouple import config
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

JWT_CLAVE = config("JWT_CLAVE")
ALGORITMO = "HS256"
# un turno de trabajo; despues hay que iniciar sesion otra vez
MINUTOS_DE_VALIDEZ = config("JWT_MINUTOS", default=480, cast=int)

hasher = PasswordHasher()
# auto_error=False para responder nosotros el 401 en español
esquema_bearer = HTTPBearer(auto_error=False)


def cifrar_clave(clave: str) -> str:
    return hasher.hash(clave)


def clave_correcta(clave: str, clave_hash: str) -> bool:
    try:
        return hasher.verify(clave_hash, clave)
    except VerifyMismatchError:
        return False


def crear_token(usuario: str, nombre: str, rol: str) -> str:
    ahora = datetime.now(timezone.utc)
    datos = {
        "sub": usuario,
        "nombre": nombre,
        "rol": rol,
        "iat": ahora,
        "exp": ahora + timedelta(minutes=MINUTOS_DE_VALIDEZ),
    }
    return jwt.encode(datos, JWT_CLAVE, algorithm=ALGORITMO)


def no_autorizado(mensaje: str) -> HTTPException:
    return HTTPException(status_code=401, detail=mensaje, headers={"WWW-Authenticate": "Bearer"})


# lee el encabezado Authorization: Bearer <token> y devuelve los datos del token
def leer_token(credenciales: HTTPAuthorizationCredentials | None = Depends(esquema_bearer)) -> dict:
    if credenciales is None:
        raise no_autorizado("Debe iniciar sesión para usar esta ruta.")
    try:
        # decode revisa la firma y la fecha de vencimiento; un token sin exp no se acepta
        return jwt.decode(credenciales.credentials, JWT_CLAVE, algorithms=[ALGORITMO],
                          options={"require": ["exp"]})
    except jwt.ExpiredSignatureError:
        raise no_autorizado("La sesión venció. Inicie sesión otra vez.")
    except jwt.InvalidTokenError:
        raise no_autorizado("Token inválido.")
