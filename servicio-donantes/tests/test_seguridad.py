from datetime import datetime, timedelta, timezone

import jwt

from app.security.jwt import get_jwt_settings
from tests.conftest import encabezado

MENSAJE_401 = "Credenciales inválidas o cuenta no disponible"


def token_a_mano(datos, clave):
    return {"Authorization": f"Bearer {jwt.encode(datos, clave, algorithm='HS256')}"}


def test_sin_token_responde_401(cliente):
    del cliente.headers["Authorization"]
    respuesta = cliente.get("/donantes")
    assert respuesta.status_code == 401
    assert respuesta.json()["detail"] == MENSAJE_401


def test_otro_rol_responde_403(cliente):
    respuesta = cliente.get("/donantes", headers=encabezado("SOLICITANTE"))
    assert respuesta.status_code == 403


def test_token_vencido(cliente):
    respuesta = cliente.get("/donantes", headers=encabezado("REGISTRO", minutos=-1))
    assert respuesta.status_code == 401


def test_token_con_otra_clave(cliente):
    ahora = datetime.now(timezone.utc)
    datos = {"sub": "x", "username": "x", "roles": ["REGISTRO"], "iat": ahora,
             "exp": ahora + timedelta(minutes=5)}
    respuesta = cliente.get("/donantes", headers=token_a_mano(datos, "otra-clave-de-al-menos-32-bytes!!"))
    assert respuesta.status_code == 401
    assert respuesta.json()["detail"] == MENSAJE_401


def test_token_sin_vencimiento(cliente):
    datos = {"sub": "x", "username": "x", "roles": ["REGISTRO"], "iat": datetime.now(timezone.utc)}
    respuesta = cliente.get("/donantes", headers=token_a_mano(datos, get_jwt_settings().jwt_secret_key))
    assert respuesta.status_code == 401


def test_salud_no_pide_token(cliente):
    del cliente.headers["Authorization"]
    assert cliente.get("/donantes/salud").status_code == 200


def test_administrador_tambien_registra(cliente):
    admin = encabezado("ADMIN")
    assert cliente.get("/donantes", headers=admin).status_code == 200
    # 422 porque faltan datos: paso el control de permisos
    assert cliente.post("/donantes", json={}, headers=admin).status_code == 422
