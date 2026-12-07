"""Pruebas del servicio de alertas (RNF-11)."""

from asyncpg.exceptions import UniqueViolationError

from app.database import database
from tests.conftest import evaluar


# ---------- Evaluar (CU-10) ----------

def test_bajo_minimo_crea_alerta(cliente):
    respuesta = evaluar(cliente, "O-", 3)
    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["accion"] == "creada"
    assert datos["alerta"]["estado"] == "Activa"
    assert datos["alerta"]["cantidad_detectada"] == 3
    assert "O-" in datos["alerta"]["mensaje"]


def test_existencias_suficientes_sin_cambios(cliente):
    datos = evaluar(cliente, "O-", 10).json()      # igual al mínimo: no es "por debajo"
    assert datos == {"accion": "sin_cambios", "alerta": None}


def test_segundo_aviso_solo_actualiza(cliente):
    primera = evaluar(cliente, "A+", 5).json()["alerta"]
    segunda = evaluar(cliente, "A+", 2).json()
    assert segunda["accion"] == "actualizada"                  # CU-10, flujo 2a
    assert segunda["alerta"]["id_alerta"] == primera["id_alerta"]
    assert segunda["alerta"]["cantidad_detectada"] == 2
    assert len(cliente.get("/alertas").json()) == 1            # RN-16: una sola abierta


def test_recupera_existencias_cierra_alerta(cliente):
    evaluar(cliente, "B-", 4)
    datos = evaluar(cliente, "B-", 12).json()
    assert datos["accion"] == "resuelta"                       # RN-17
    assert datos["alerta"]["estado"] == "Resuelta"
    assert datos["alerta"]["fecha_cierre"] is not None


def test_bajar_minimo_tambien_cierra(cliente):
    evaluar(cliente, "AB+", 4, minimo=10)
    datos = evaluar(cliente, "AB+", 4, minimo=3).json()        # CU-07: nuevo mínimo
    assert datos["accion"] == "resuelta"


def test_nueva_alerta_despues_de_resuelta(cliente):
    primera = evaluar(cliente, "O+", 1).json()["alerta"]
    evaluar(cliente, "O+", 20)                                 # se resuelve
    nueva = evaluar(cliente, "O+", 2).json()                   # vuelve a bajar
    assert nueva["accion"] == "creada"
    assert nueva["alerta"]["id_alerta"] != primera["id_alerta"]


def test_aviso_invalido(cliente):
    respuesta = cliente.post("/alertas/evaluar", json={"tipo_sanguineo": "X", "cantidad_disponible": -1})
    assert respuesta.status_code == 422
    campos = {e["campo"] for e in respuesta.json()["errores"]}
    assert campos == {"tipo_sanguineo", "cantidad_disponible", "nivel_minimo"}


def test_base_de_datos_impide_dos_abiertas(cliente):
    """RN-16 también está garantizada por el índice único parcial."""
    evaluar(cliente, "A-", 1)

    async def insertar_duplicada():
        async with database.transaction():
            await database.execute(
                "INSERT INTO alerta (tipo_sanguineo, cantidad_detectada, nivel_minimo, mensaje) "
                "VALUES ('A-', 1, 10, 'duplicada')"
            )

    try:
        cliente.portal.call(insertar_duplicada)
        assert False, "debió fallar por el índice único"
    except UniqueViolationError:
        pass


# ---------- Consultar (RF-20) ----------

def test_abiertas_e_historial(cliente):
    evaluar(cliente, "A+", 1)
    evaluar(cliente, "B+", 1)
    evaluar(cliente, "B+", 50)                                 # B+ se resuelve

    abiertas = cliente.get("/alertas").json()
    assert [a["tipo_sanguineo"] for a in abiertas] == ["A+"]

    historial = cliente.get("/alertas", params={"solo_abiertas": "false"}).json()
    assert len(historial) == 2

    solo_b = cliente.get("/alertas", params={"solo_abiertas": "false", "tipo_sanguineo": "B+"}).json()
    assert [a["estado"] for a in solo_b] == ["Resuelta"]


# ---------- Atender (CU-11) ----------

def test_atender_alerta(cliente):
    id = evaluar(cliente, "O-", 2).json()["alerta"]["id_alerta"]
    respuesta = cliente.patch(f"/alertas/{id}/atender",
                              json={"observacion": "Se convocó a donantes O- por teléfono"})
    assert respuesta.status_code == 200
    assert respuesta.json()["estado"] == "Atendida"
    # Sigue abierta hasta que se recuperen las existencias
    assert len(cliente.get("/alertas").json()) == 1

    # Un nuevo aviso bajo el mínimo la actualiza pero NO la vuelve Activa
    assert evaluar(cliente, "O-", 1).json()["alerta"]["estado"] == "Atendida"
    # Y al recuperarse, se cierra
    assert evaluar(cliente, "O-", 15).json()["accion"] == "resuelta"


def test_no_atender_resuelta(cliente):
    id = evaluar(cliente, "O-", 2).json()["alerta"]["id_alerta"]
    evaluar(cliente, "O-", 15)
    respuesta = cliente.patch(f"/alertas/{id}/atender", json={"observacion": "Revisado"})
    assert respuesta.status_code == 400                         # CU-11, flujo 2a
    assert "resuelta" in respuesta.json()["detail"]


def test_atender_errores(cliente):
    assert cliente.patch("/alertas/999999/atender", json={"observacion": "Hola"}).status_code == 404
    id = evaluar(cliente, "O-", 2).json()["alerta"]["id_alerta"]
    assert cliente.patch(f"/alertas/{id}/atender", json={"observacion": " "}).status_code == 422
