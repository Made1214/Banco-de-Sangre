import os

os.environ["PRUEBAS"] = "1"  # tiene que ir antes de importar la app

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

from app.clientes import alertas
from app.database import database
from app.main import app
from app.security.jwt import get_jwt_settings


# token de prueba con los mismos datos que pone el servicio de usuarios
def encabezado(rol, minutos=5):
    ajustes = get_jwt_settings()
    ahora = datetime.now(timezone.utc)
    datos = {"sub": "00000000-0000-0000-0000-000000000001", "username": "pruebas",
             "roles": [rol], "iat": ahora, "exp": ahora + timedelta(minutes=minutos)}
    token = jwt.encode(datos, ajustes.jwt_secret_key, algorithm=ajustes.jwt_algorithm)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def avisos_enviados():
    return []


@pytest.fixture
def cliente(monkeypatch, avisos_enviados):
    async def notificar_falso(tipo_sanguineo, cantidad_disponible, nivel_minimo):
        avisos_enviados.append((tipo_sanguineo, cantidad_disponible, nivel_minimo))
        return True

    monkeypatch.setattr(alertas, "notificar", notificar_falso)

    with TestClient(app) as c:
        c.portal.call(database.execute, "DELETE FROM aviso_pendiente")
        c.portal.call(database.execute, "DELETE FROM movimiento")
        c.portal.call(database.execute,
                      "UPDATE existencia SET cantidad_disponible = 0, nivel_minimo = 10")
        c.headers.update(encabezado("REGISTRO"))
        yield c
