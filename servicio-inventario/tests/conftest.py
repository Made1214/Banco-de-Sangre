import os

os.environ["PRUEBAS"] = "1"  # tiene que ir antes de importar la app

import pytest
from fastapi.testclient import TestClient

from app.clientes import alertas
from app.database import database
from app.main import app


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
        yield c
