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


def test_administrador_tambien_registra(cliente):
    admin = encabezado("ADMIN")
    assert cliente.get("/solicitudes", headers=admin).status_code == 200
    # 422 porque faltan datos: paso el control de permisos
    assert cliente.post("/solicitudes", json={}, headers=admin).status_code == 422
