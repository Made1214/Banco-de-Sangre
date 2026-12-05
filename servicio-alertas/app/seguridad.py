# Validacion del token JWT que emite el servicio de usuarios.
# Este archivo es igual en donantes, inventario, solicitudes y alertas.
# La firma se comprueba con JWT_CLAVE, asi que no hace falta preguntarle
# nada al servicio de usuarios en cada peticion.

from datetime import datetime, timedelta, timezone

import jwt
from decouple import config
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

JWT_CLAVE = config("JWT_CLAVE")
ALGORITMO = "HS256"

# auto_error=False para responder nosotros el 401 en español
esquema_bearer = HTTPBearer(auto_error=False)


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


# permitir("admin") deja pasar solo a ese rol; si el rol no esta en la lista responde 403
def permitir(*roles: str):
    def revisar_rol(token: dict = Depends(leer_token)) -> dict:
        if token.get("rol") not in roles:
            raise HTTPException(status_code=403, detail="Su rol no tiene permiso para esta operación.")
        return token
    return revisar_rol


# token corto que un servicio usa para llamar a otro (rol "sistema")
def encabezado_de_servicio(nombre_servicio: str) -> dict:
    ahora = datetime.now(timezone.utc)
    datos = {"sub": nombre_servicio, "rol": "sistema", "iat": ahora,
             "exp": ahora + timedelta(minutes=5)}
    token = jwt.encode(datos, JWT_CLAVE, algorithm=ALGORITMO)
    return {"Authorization": f"Bearer {token}"}
