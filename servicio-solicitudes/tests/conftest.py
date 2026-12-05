"""Configuración común de las pruebas de solicitudes.

Con PRUEBAS=1 la base deshace (ROLLBACK) todo al terminar cada prueba. El inventario
se cambia por uno falso en memoria para controlar las existencias y simular fallas.
"""

import os

os.environ["PRUEBAS"] = "1"   # tiene que ir antes de importar la app

import pytest
from fastapi.testclient import TestClient

from app.clientes import inventario
from app.database import database
from app.main import app

TIPOS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]


class InventarioFalso:
    """Imita al servicio de inventario guardando las existencias en un diccionario."""

    def __init__(self):
        self.existencias = {tipo: 0 for tipo in TIPOS}
        self.caido = False          # True: simula que no responde
        self.conflictos = 0         # cuántas salidas responderán 409 antes de aceptar
        self.salidas = []           # salidas registradas (para revisar en las pruebas)
        self.respuesta_perdida = False   # True: registra la salida pero "no responde"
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
        if previas:                 # idempotencia: no se descuenta dos veces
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
        # Cada prueba empieza sin solicitudes; la tabla de compatibilidad se conserva
        c.portal.call(database.execute, "DELETE FROM detalle_solicitud")
        c.portal.call(database.execute, "DELETE FROM solicitud")
        yield c


def nueva_solicitud(cliente, tipo="A+", cantidad=1, prioridad="Normal"):
    return cliente.post("/solicitudes", json={
        "nombre_receptor": "Juan Pérez",
        "tipo_sanguineo_receptor": tipo,
        "cantidad_unidades": cantidad,
        "prioridad": prioridad,
        "solicitante": "Hospital de prueba",
    })
