import os

os.environ["PRUEBAS"] = "1"  # tiene que ir antes de importar la app

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

from app.clientes import inventario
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

TIPOS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]


# reemplaza al servicio de inventario para probar sin levantarlo;
# con caido, conflictos y respuesta_perdida se simulan las fallas
class InventarioFalso:

    def __init__(self):
        self.existencias = {tipo: 0 for tipo in TIPOS}
        self.caido = False
        self.conflictos = 0
        self.salidas = []
        self.respuesta_perdida = False
        self._movimiento = 100

    async def obtener_existencias(self):
        if self.caido:
            raise inventario.InventarioNoDisponible()
        return dict(self.existencias)

    async def registrar_salida(self, id_solicitud, asignacion):
        if self.caido:
            raise inventario.InventarioNoDisponible()
        if self.conflictos > 0:
            self.conflictos -= 1
            raise inventario.ExistenciasInsuficientes()
        previas = await self.salidas_registradas(id_solicitud)
        if previas:
            return previas
        movimientos = []
        for tipo, cantidad in asignacion:
            self.existencias[tipo] -= cantidad
            movimientos.append({"tipo_sanguineo": tipo, "cantidad": cantidad,
                                "id_movimiento": self._movimiento})
            self._movimiento += 1
        self.salidas.append((id_solicitud, movimientos))
        if self.respuesta_perdida:
            self.respuesta_perdida = False
            raise inventario.InventarioNoDisponible()
        return movimientos

    async def salidas_registradas(self, id_solicitud):
        if self.caido:
            raise inventario.InventarioNoDisponible()
        return [m for id_, movs in self.salidas if id_ == id_solicitud for m in movs]


@pytest.fixture
def inv(monkeypatch):
    falso = InventarioFalso()
    monkeypatch.setattr(inventario, "obtener_existencias", falso.obtener_existencias)
    monkeypatch.setattr(inventario, "registrar_salida", falso.registrar_salida)
    monkeypatch.setattr(inventario, "salidas_registradas", falso.salidas_registradas)
    return falso


@pytest.fixture
def cliente(inv):
    with TestClient(app) as c:
        c.portal.call(database.execute, "DELETE FROM detalle_solicitud")
        c.portal.call(database.execute, "DELETE FROM solicitud")
        c.headers.update(encabezado("SOLICITANTE"))
        yield c


def nueva_solicitud(cliente, tipo="A+", cantidad=1, prioridad="Normal"):
    return cliente.post("/solicitudes", json={
        "nombre_receptor": "Juan Pérez",
        "tipo_sanguineo_receptor": tipo,
        "cantidad_unidades": cantidad,
        "prioridad": prioridad,
        "solicitante": "Hospital de prueba",
    })
