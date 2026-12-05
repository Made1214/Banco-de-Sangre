import os

os.environ["PRUEBAS"] = "1"  # tiene que ir antes de importar la app

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

from app.clientes import inventario
from app.database import database
from app.main import app
from app.seguridad import ALGORITMO, JWT_CLAVE


# token de prueba firmado con la misma clave que usan los servicios
def encabezado(rol, minutos=5):
    vence = datetime.now(timezone.utc) + timedelta(minutes=minutos)
    token = jwt.encode({"sub": "pruebas", "rol": rol, "exp": vence}, JWT_CLAVE, algorithm=ALGORITMO)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def cliente(monkeypatch):
    async def entrada_falsa(tipo_sanguineo, id_donacion):
        return 999

    monkeypatch.setattr(inventario, "registrar_entrada", entrada_falsa)

    with TestClient(app) as c:
        c.portal.call(database.execute, "DELETE FROM donacion")
        c.portal.call(database.execute, "DELETE FROM donante")
        c.headers.update(encabezado("registro"))
        yield c


@pytest.fixture
def donante(cliente):
    datos = {
        "cedula": "8-1004-668",
        "nombre": "Madelaine",
        "apellido": "Arosemena",
        "fecha_nacimiento": "2000-05-10",
        "sexo": "F",
        "tipo_sanguineo": "O+",
        "telefono": "6123-4567",
        "correo": "made@correo.com",
        "direccion": "Vía España, Ciudad de Panamá",
    }
    respuesta = cliente.post("/donantes", json=datos)
    assert respuesta.status_code == 201
    return respuesta.json()
