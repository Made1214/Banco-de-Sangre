"""Configuración común de las pruebas de donantes.

Con PRUEBAS=1 la base deshace (ROLLBACK) todo al terminar cada prueba. El inventario
se cambia por una función falsa para no depender de que esté encendido.
"""

import os

os.environ["PRUEBAS"] = "1"   # tiene que ir antes de importar la app

import pytest
from fastapi.testclient import TestClient

from app.clientes import inventario
from app.database import database
from app.main import app


@pytest.fixture
def cliente(monkeypatch):
    # Inventario simulado: siempre responde con el movimiento 999
    async def entrada_falsa(tipo_sanguineo, id_donacion):
        return 999

    monkeypatch.setattr(inventario, "registrar_entrada", entrada_falsa)

    # "with" ejecuta el lifespan: conecta y al final desconecta (ROLLBACK)
    with TestClient(app) as c:
        # Cada prueba empieza con las tablas vacías. Como todo está dentro de la
        # transacción de prueba, al final el ROLLBACK devuelve los datos reales.
        c.portal.call(database.execute, "DELETE FROM donacion")
        c.portal.call(database.execute, "DELETE FROM donante")
        yield c


@pytest.fixture
def donante(cliente):
    """Registra un donante válido y lo devuelve."""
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
