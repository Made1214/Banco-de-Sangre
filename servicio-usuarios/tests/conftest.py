import os

os.environ["PRUEBAS"] = "1"  # tiene que ir antes de importar la app

import pytest
from fastapi.testclient import TestClient

from app.main import app


# al arrancar, la app crea los usuarios iniciales con las claves del .env
@pytest.fixture
def cliente():
    with TestClient(app) as c:
        yield c
