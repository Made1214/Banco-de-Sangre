"""Configuración común de las pruebas de alertas.

PRUEBAS=1: la base de datos deshace (ROLLBACK) todo al terminar cada prueba.
"""

import os

os.environ["PRUEBAS"] = "1"   # debe definirse ANTES de importar la app

import pytest
from fastapi.testclient import TestClient

from app.database import database
from app.main import app


@pytest.fixture
def cliente():
    with TestClient(app) as c:
        # Cada prueba empieza sin alertas; el ROLLBACK final devuelve los datos reales
        c.portal.call(database.execute, "DELETE FROM alerta")
        yield c


def evaluar(cliente, tipo, cantidad, minimo=10):
    """Simula el aviso que envía el inventario."""
    return cliente.post("/alertas/evaluar", json={
        "tipo_sanguineo": tipo, "cantidad_disponible": cantidad, "nivel_minimo": minimo,
    })
