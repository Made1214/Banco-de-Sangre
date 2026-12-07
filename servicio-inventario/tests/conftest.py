"""Configuración común de las pruebas del inventario.

- PRUEBAS=1: la base de datos deshace (ROLLBACK) todo al terminar cada prueba.
- El servicio de alertas se reemplaza por una función falsa que anota los avisos.
"""

import os

os.environ["PRUEBAS"] = "1"   # debe definirse ANTES de importar la app

import pytest
from fastapi.testclient import TestClient

from app.clientes import alertas
from app.database import database
from app.main import app


@pytest.fixture
def avisos_enviados():
    """Lista donde la función falsa de alertas guarda cada aviso recibido."""
    return []


@pytest.fixture
def cliente(monkeypatch, avisos_enviados):
    # Alertas simulado: anota el aviso y responde que llegó bien
    async def notificar_falso(tipo_sanguineo, cantidad_disponible, nivel_minimo):
        avisos_enviados.append((tipo_sanguineo, cantidad_disponible, nivel_minimo))
        return True

    monkeypatch.setattr(alertas, "notificar", notificar_falso)

    with TestClient(app) as c:
        # Estado inicial conocido: 0 unidades y mínimo 10 en los 8 tipos, sin historial.
        # Todo se deshace al final (ROLLBACK), así que los datos reales no se pierden.
        c.portal.call(database.execute, "DELETE FROM aviso_pendiente")
        c.portal.call(database.execute, "DELETE FROM movimiento")
        c.portal.call(database.execute,
                      "UPDATE existencia SET cantidad_disponible = 0, nivel_minimo = 10")
        yield c
