from datetime import datetime, timedelta, timezone

import jwt

from app.seguridad import ALGORITMO, JWT_CLAVE
from tests.conftest import encabezado


def test_sin_token_responde_401(cliente):
    del cliente.headers["Authorization"]
    respuesta = cliente.get("/donantes")
    assert respuesta.status_code == 401
    assert respuesta.json()["detail"] == "Debe iniciar sesión para usar esta ruta."


def test_otro_rol_responde_403(cliente):
    respuesta = cliente.get("/donantes", headers=encabezado("solicitante"))
    assert respuesta.status_code == 403


def test_token_vencido(cliente):
    respuesta = cliente.get("/donantes", headers=encabezado("registro", minutos=-1))
    assert respuesta.status_code == 401
    assert "venció" in respuesta.json()["detail"]


def test_token_con_otra_clave(cliente):
    vence = datetime.now(timezone.utc) + timedelta(minutes=5)
    falso = jwt.encode({"sub": "x", "rol": "registro", "exp": vence}, "otra-clave", algorithm=ALGORITMO)
    respuesta = cliente.get("/donantes", headers={"Authorization": f"Bearer {falso}"})
    assert respuesta.status_code == 401
    assert respuesta.json()["detail"] == "Token inválido."


def test_token_sin_vencimiento(cliente):
    sin_exp = jwt.encode({"sub": "x", "rol": "registro"}, JWT_CLAVE, algorithm=ALGORITMO)
    respuesta = cliente.get("/donantes", headers={"Authorization": f"Bearer {sin_exp}"})
    assert respuesta.status_code == 401


def test_salud_no_pide_token(cliente):
    del cliente.headers["Authorization"]
    assert cliente.get("/donantes/salud").status_code == 200
