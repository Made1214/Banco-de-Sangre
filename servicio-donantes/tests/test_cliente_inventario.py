import asyncio
import json

import httpx
import pytest

from app.clientes import inventario


def usar_inventario_simulado(monkeypatch, respuestas):
    recibidas = []

    def manejar(request: httpx.Request):
        recibidas.append(json.loads(request.content))
        siguiente = respuestas.pop(0)
        if isinstance(siguiente, Exception):
            raise siguiente
        return siguiente

    clase_original = httpx.AsyncClient

    def cliente_simulado(**kwargs):
        return clase_original(transport=httpx.MockTransport(manejar), **kwargs)

    monkeypatch.setattr(inventario.httpx, "AsyncClient", cliente_simulado)
    monkeypatch.setattr(inventario, "ESPERA_ENTRE_INTENTOS", 0)
    return recibidas


def test_sin_respuesta_se_repite_la_misma_peticion(monkeypatch):
    recibidas = usar_inventario_simulado(monkeypatch, [
        httpx.ReadTimeout("sin respuesta"),
        httpx.Response(201, json={"id_movimiento": 55}),
    ])
    assert asyncio.run(inventario.registrar_entrada("O+", 7)) == 55
    assert len(recibidas) == 2
    assert recibidas[0] == recibidas[1]
    assert recibidas[0]["referencia_origen"] == 7


def test_sigue_sin_responder(monkeypatch):
    usar_inventario_simulado(monkeypatch, [httpx.ConnectError("caído"), httpx.ConnectError("caído")])
    with pytest.raises(inventario.InventarioNoDisponible):
        asyncio.run(inventario.registrar_entrada("O+", 7))


def test_error_de_datos_no_se_repite(monkeypatch):
    recibidas = usar_inventario_simulado(monkeypatch, [httpx.Response(422, json={"detail": "x"})])
    with pytest.raises(inventario.InventarioNoDisponible):
        asyncio.run(inventario.registrar_entrada("O+", 7))
    assert len(recibidas) == 1
