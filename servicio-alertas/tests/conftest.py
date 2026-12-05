import os

os.environ["PRUEBAS"] = "1"  # tiene que ir antes de importar la app

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

from app.database import database
from app.main import app
from app.seguridad import ALGORITMO, JWT_CLAVE


# token de prueba firmado con la misma clave que usan los servicios
def encabezado(rol, minutos=5):
    vence = datetime.now(timezone.utc) + timedelta(minutes=minutos)
    token = jwt.encode({"sub": "pruebas", "rol": rol, "exp": vence}, JWT_CLAVE, algorithm=ALGORITMO)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def cliente():
    with TestClient(app) as c:
        c.portal.call(database.execute, "DELETE FROM alerta")
        c.headers.update(encabezado("admin"))
        yield c


def evaluar(cliente, tipo, cantidad, minimo=10):
    # /evaluar la llama el inventario, por eso va con el rol sistema
    return cliente.post("/alertas/evaluar", json={
        "tipo_sanguineo": tipo, "cantidad_disponible": cantidad, "nivel_minimo": minimo,
    }, headers=encabezado("sistema"))
