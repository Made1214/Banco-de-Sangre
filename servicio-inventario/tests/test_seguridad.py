from tests.conftest import encabezado


def test_sin_token_responde_401(cliente):
    del cliente.headers["Authorization"]
    assert cliente.get("/inventario").status_code == 401


def test_solicitante_no_ve_el_inventario(cliente):
    assert cliente.get("/inventario", headers=encabezado("SOLICITANTE")).status_code == 403


def test_solo_admin_cambia_el_minimo(cliente):
    respuesta = cliente.put("/inventario/O+/nivel-minimo", json={"nivel_minimo": 5})
    assert respuesta.status_code == 403


def test_otro_servicio_puede_consultar(cliente):
    assert cliente.get("/inventario", headers=encabezado("SISTEMA")).status_code == 200


def test_administrador_consulta_pero_no_descarta(cliente):
    assert cliente.get("/inventario", headers=encabezado("ADMIN")).status_code == 200
    # el descarte es del personal de registro (CU-06)
    respuesta = cliente.post("/inventario/salidas", headers=encabezado("ADMIN"), json={
        "motivo": "Descarte", "detalles": [{"tipo_sanguineo": "O+", "cantidad": 1}]})
    assert respuesta.status_code == 403


def test_entradas_solo_por_donacion(cliente):
    # RN-07: la entrada la registra el servicio de donantes, no el personal
    for rol in ("REGISTRO", "ADMIN"):
        respuesta = cliente.post("/inventario/entradas", json={"tipo_sanguineo": "O+"}, headers=encabezado(rol))
        assert respuesta.status_code == 403


def test_personal_no_registra_salidas_por_solicitud(cliente):
    respuesta = cliente.post("/inventario/salidas", json={
        "motivo": "Solicitud", "referencia_origen": 5,
        "detalles": [{"tipo_sanguineo": "O+", "cantidad": 1}]})
    assert respuesta.status_code == 403
