"""Pruebas del servicio de inventario (RNF-11)."""

from datetime import date, timedelta
from itertools import count

from fastapi.testclient import TestClient

from app.avisos import anotar_aviso, reenviar_avisos_pendientes
from app.clientes import alertas
from app.database import database
from app.main import app

# Cada entrada simula una donación distinta (referencia_origen distinta)
_donacion = count(1)


def existencias_por_tipo(cliente):
    """Devuelve {tipo: cantidad_disponible} para revisar fácilmente."""
    return {e["tipo_sanguineo"]: e["cantidad_disponible"] for e in cliente.get("/inventario").json()}


def entrada(cliente, tipo, referencia=None):
    """Registra la entrada de 1 unidad, como lo hace una donación (RN-07)."""
    return cliente.post("/inventario/entradas", json={
        "tipo_sanguineo": tipo, "cantidad": 1,
        "referencia_origen": referencia or next(_donacion),
    })


def avisos_pendientes(cliente):
    filas = cliente.portal.call(database.fetch_all,
                                "SELECT tipo_sanguineo, version FROM aviso_pendiente ORDER BY id_aviso")
    return [(f["tipo_sanguineo"], f["version"]) for f in filas]


def cargar(cliente, tipo, unidades):
    """Deja varias unidades de un tipo: una entrada por cada unidad."""
    for _ in range(unidades):
        assert entrada(cliente, tipo).status_code == 201


# Existencias (CU-05)
def test_ocho_tipos_con_minimo_10(cliente):
    datos = cliente.get("/inventario").json()
    assert len(datos) == 8                                   # RF-07
    assert all(e["nivel_minimo"] == 10 for e in datos)       # RN-15


# Entradas (RF-08)
def test_entrada_suma_y_avisa(cliente, avisos_enviados):
    respuesta = entrada(cliente, "O+")
    assert respuesta.status_code == 201
    movimiento = respuesta.json()
    assert movimiento["id_movimiento"] > 0
    assert movimiento["tipo_movimiento"] == "Entrada"
    assert movimiento["motivo"] == "Donacion"
    assert movimiento["cantidad_resultante"] == 1
    assert existencias_por_tipo(cliente)["O+"] == 1
    assert avisos_enviados == [("O+", 1, 10)]                # CU-10


def test_entrada_solo_una_unidad(cliente):
    # RN-07: cada donación suma una unidad; el inventario no acepta más
    respuesta = cliente.post("/inventario/entradas", json={"tipo_sanguineo": "O+", "cantidad": 5})
    assert respuesta.status_code == 422
    assert respuesta.json()["errores"][0]["campo"] == "cantidad"
    assert existencias_por_tipo(cliente)["O+"] == 0


def test_entrada_tipo_invalido(cliente):
    respuesta = entrada(cliente, "C+")
    assert respuesta.status_code == 422
    assert respuesta.json()["errores"][0]["campo"] == "tipo_sanguineo"


# Salidas (RF-09)
def test_salida_varios_tipos(cliente):
    cargar(cliente, "A+", 5)
    cargar(cliente, "O-", 3)
    respuesta = cliente.post("/inventario/salidas", json={
        "motivo": "Solicitud",
        "referencia_origen": 7,
        "detalles": [{"tipo_sanguineo": "A+", "cantidad": 2},
                     {"tipo_sanguineo": "O-", "cantidad": 3}],
    })
    assert respuesta.status_code == 201
    assert [m["cantidad_resultante"] for m in respuesta.json()] == [3, 0]
    assert existencias_por_tipo(cliente)["A+"] == 3


def test_salida_insuficiente_no_guarda_nada(cliente):
    cargar(cliente, "A+", 5)
    cargar(cliente, "O-", 1)
    respuesta = cliente.post("/inventario/salidas", json={
        "motivo": "Descarte",
        "detalles": [{"tipo_sanguineo": "A+", "cantidad": 2},     # este sí alcanza...
                     {"tipo_sanguineo": "O-", "cantidad": 4}],    # ...este no
    })
    assert respuesta.status_code == 409                           # RN-14
    assert "disponibles 1" in respuesta.json()["detail"]
    # Todo o nada: el A+ tampoco se descontó (ROLLBACK)
    assert existencias_por_tipo(cliente)["A+"] == 5
    salidas = cliente.get("/inventario/movimientos").json()
    assert all(m["tipo_movimiento"] == "Entrada" for m in salidas)


def test_salida_sin_detalles(cliente):
    respuesta = cliente.post("/inventario/salidas", json={"motivo": "Descarte", "detalles": []})
    assert respuesta.status_code == 422


# Movimientos (RF-11)
def test_movimientos_filtrados(cliente):
    entrada(cliente, "B+")
    entrada(cliente, "AB-")
    hoy = str(date.today())

    solo_b = cliente.get("/inventario/movimientos", params={"tipo_sanguineo": "B+"}).json()
    assert [m["tipo_sanguineo"] for m in solo_b] == ["B+"]

    de_hoy = cliente.get("/inventario/movimientos", params={"desde": hoy, "hasta": hoy}).json()
    assert len(de_hoy) == 2

    ayer = str(date.today() - timedelta(days=1))
    assert cliente.get("/inventario/movimientos", params={"hasta": ayer}).json() == []

    rango_malo = cliente.get("/inventario/movimientos", params={"desde": hoy, "hasta": ayer})
    assert rango_malo.status_code == 400


# Nivel mínimo (RF-12)

def test_cambiar_nivel_minimo(cliente, avisos_enviados):
    respuesta = cliente.put("/inventario/AB-/nivel-minimo", json={"nivel_minimo": 4})
    assert respuesta.status_code == 200
    assert respuesta.json()["nivel_minimo"] == 4
    assert avisos_enviados == [("AB-", 0, 4)]                # CU-07 avisa a alertas


def test_nivel_minimo_negativo(cliente):
    respuesta = cliente.put("/inventario/AB-/nivel-minimo", json={"nivel_minimo": -1})
    assert respuesta.status_code == 422


# Alertas caído (CU-10, flujo 1a / RNF-07)

def test_alertas_caido_guarda_aviso_y_lo_reenvia(cliente, monkeypatch, avisos_enviados):
    async def alertas_caido(tipo_sanguineo, cantidad_disponible, nivel_minimo):
        return False

    monkeypatch.setattr(alertas, "notificar", alertas_caido)

    # El movimiento se registra aunque alertas no responda
    assert entrada(cliente, "O+").status_code == 201
    assert entrada(cliente, "O+").status_code == 201
    assert existencias_por_tipo(cliente)["O+"] == 2

    # Solo queda un aviso pendiente para O+
    pendientes = cliente.portal.call(database.fetch_all, "SELECT tipo_sanguineo FROM aviso_pendiente")
    assert [p["tipo_sanguineo"] for p in pendientes] == ["O+"]

    # Alertas vuelve: se reenvía con las existencias actuales y se borra el pendiente
    async def alertas_activo(tipo_sanguineo, cantidad_disponible, nivel_minimo):
        avisos_enviados.append((tipo_sanguineo, cantidad_disponible, nivel_minimo))
        return True

    monkeypatch.setattr(alertas, "notificar", alertas_activo)
    assert cliente.portal.call(reenviar_avisos_pendientes) == 1
    assert avisos_enviados == [("O+", 2, 10)]
    assert cliente.portal.call(database.fetch_all, "SELECT * FROM aviso_pendiente") == []


# Evaluación inicial (RN-15, RN-16)

def test_avisos_iniciales_de_los_8_tipos(cliente, avisos_enviados):
    # Al crear la base, inventario_db.sql deja un aviso por tipo (RN-16). Se repite aquí
    # ese mismo INSERT porque, con el sistema ya levantado, esos avisos ya se enviaron.
    cliente.portal.call(database.execute,
                        "INSERT INTO aviso_pendiente (tipo_sanguineo) "
                        "SELECT tipo_sanguineo FROM existencia")
    # El ciclo de reenvío (que corre al arrancar) los manda todos: 0 unidades, mínimo 10
    assert cliente.portal.call(reenviar_avisos_pendientes) == 8
    assert sorted(avisos_enviados) == sorted(
        (t, 0, 10) for t in ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"])
    assert avisos_pendientes(cliente) == []


# Idempotencia (petición repetida)

def test_entrada_repetida_no_suma_dos_veces(cliente):
    primera = entrada(cliente, "B-", referencia=500)
    repetida = entrada(cliente, "B-", referencia=500)       # el servicio de donantes reintenta
    assert primera.status_code == repetida.status_code == 201
    assert repetida.json()["id_movimiento"] == primera.json()["id_movimiento"]
    assert existencias_por_tipo(cliente)["B-"] == 1


def test_salida_repetida_no_descuenta_dos_veces(cliente):
    cargar(cliente, "A+", 5)
    pedido = {"motivo": "Solicitud", "referencia_origen": 42,
              "detalles": [{"tipo_sanguineo": "A+", "cantidad": 2}]}
    primera = cliente.post("/inventario/salidas", json=pedido)
    repetida = cliente.post("/inventario/salidas", json=pedido)
    assert primera.status_code == repetida.status_code == 201
    assert repetida.json() == primera.json()
    assert existencias_por_tipo(cliente)["A+"] == 3


def test_salida_con_tipo_repetido(cliente):
    respuesta = cliente.post("/inventario/salidas", json={
        "motivo": "Descarte",
        "detalles": [{"tipo_sanguineo": "A+", "cantidad": 1}, {"tipo_sanguineo": "A+", "cantidad": 1}],
    })
    assert respuesta.status_code == 422
    assert "una sola vez" in respuesta.json()["errores"][0]["mensaje"]


def test_movimientos_por_operacion(cliente):
    cargar(cliente, "O-", 4)
    cliente.post("/inventario/salidas", json={
        "motivo": "Solicitud", "referencia_origen": 77,
        "detalles": [{"tipo_sanguineo": "O-", "cantidad": 1}]})
    datos = cliente.get("/inventario/movimientos",
                        params={"motivo": "Solicitud", "referencia_origen": 77}).json()
    assert [(m["tipo_movimiento"], m["cantidad"]) for m in datos] == [("Salida", 1)]


# Bandeja de salida de avisos (outbox)

def test_salida_rechazada_no_deja_aviso(cliente, avisos_enviados):
    respuesta = cliente.post("/inventario/salidas", json={
        "motivo": "Descarte", "detalles": [{"tipo_sanguineo": "AB+", "cantidad": 1}]})
    assert respuesta.status_code == 409
    assert avisos_pendientes(cliente) == []                 # se deshizo junto con la salida
    assert avisos_enviados == []


def test_aviso_nuevo_durante_el_envio_no_se_pierde(cliente, monkeypatch, avisos_enviados):
    # Mientras se envía el aviso de O+, otro movimiento de O+ lo vuelve a anotar
    async def alertas_lento(tipo_sanguineo, cantidad_disponible, nivel_minimo):
        avisos_enviados.append((tipo_sanguineo, cantidad_disponible, nivel_minimo))
        if len(avisos_enviados) == 1:
            await anotar_aviso(tipo_sanguineo)
        return True

    monkeypatch.setattr(alertas, "notificar", alertas_lento)
    entrada(cliente, "O+")
    # El aviso no se borró porque cambió su versión: se enviará otra vez
    assert avisos_pendientes(cliente) == [("O+", 2)]
    assert cliente.portal.call(reenviar_avisos_pendientes) == 1
    assert avisos_pendientes(cliente) == []
