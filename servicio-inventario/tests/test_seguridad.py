from tests.conftest import encabezado


def test_sin_token_responde_401(cliente):
    del cliente.headers["Authorization"]
    assert cliente.get("/inventario").status_code == 401


def test_solicitante_no_ve_el_inventario(cliente):
    assert cliente.get("/inventario", headers=encabezado("solicitante")).status_code == 403


def test_solo_admin_cambia_el_minimo(cliente):
    respuesta = cliente.put("/inventario/O+/nivel-minimo", json={"nivel_minimo": 5})
    assert respuesta.status_code == 403


def test_otro_servicio_puede_consultar(cliente):
    assert cliente.get("/inventario", headers=encabezado("sistema")).status_code == 200
