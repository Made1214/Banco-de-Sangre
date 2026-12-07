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


def test_registro_ve_y_resuelve_pero_no_cancela(cliente):
    registro = encabezado("REGISTRO")
    assert cliente.get("/solicitudes", headers=registro).status_code == 200
    assert cliente.patch("/solicitudes/1/cancelar", headers=registro).status_code == 403


def test_solicitante_no_aprueba_ni_rechaza(cliente):
    assert cliente.post("/solicitudes/1/aprobar").status_code == 403
    assert cliente.post("/solicitudes/1/rechazar", json={"motivo": "No hay"}).status_code == 403
