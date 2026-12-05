import os

os.environ["PRUEBAS"] = "1"  # tiene que ir antes de importar la app

import pytest
from fastapi.testclient import TestClient

from app.database import database
from app.main import app


@pytest.fixture
def cliente():
    with TestClient(app) as c:
        c.portal.call(database.execute, "DELETE FROM alerta")
        yield c


def evaluar(cliente, tipo, cantidad, minimo=10):
    return cliente.post("/alertas/evaluar", json={
        "tipo_sanguineo": tipo, "cantidad_disponible": cantidad, "nivel_minimo": minimo,
    })
