from tests.conftest import encabezado


def test_sin_token_responde_401(cliente):
    del cliente.headers["Authorization"]
    assert cliente.get("/alertas").status_code == 401


def test_registro_no_ve_alertas(cliente):
    assert cliente.get("/alertas", headers=encabezado("REGISTRO")).status_code == 403


def test_sistema_no_atiende_alertas(cliente):
    respuesta = cliente.patch("/alertas/1/atender", json={"observacion": "Revisado"},
                              headers=encabezado("SISTEMA"))
    assert respuesta.status_code == 403
