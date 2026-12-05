from tests.conftest import encabezado


def test_sin_token_responde_401(cliente):
    del cliente.headers["Authorization"]
    assert cliente.get("/solicitudes").status_code == 401


def test_registro_no_crea_solicitudes(cliente):
    respuesta = cliente.post("/solicitudes", headers=encabezado("REGISTRO"), json={
        "nombre_receptor": "Juan Pérez", "tipo_sanguineo_receptor": "A+",
        "cantidad_unidades": 1, "prioridad": "Normal", "solicitante": "Hospital",
    })
    assert respuesta.status_code == 403


def test_administrador_tambien_ve_solicitudes(cliente):
    assert cliente.get("/solicitudes", headers=encabezado("ADMIN")).status_code == 200
