import os

os.environ["PRUEBAS"] = "1"  # tiene que ir antes de importar la app

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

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
def cliente():
    with TestClient(app) as c:
        c.portal.call(database.execute, "DELETE FROM alerta")
        c.headers.update(encabezado("ADMIN"))
        yield c


def evaluar(cliente, tipo, cantidad, minimo=10):
    # /evaluar la llama el inventario, por eso va con el rol sistema
    return cliente.post("/alertas/evaluar", json={
        "tipo_sanguineo": tipo, "cantidad_disponible": cantidad, "nivel_minimo": minimo,
    }, headers=encabezado("SISTEMA"))
