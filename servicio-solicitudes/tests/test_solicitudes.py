from app.database import database
from app.datos_iniciales import cargar_compatibilidad
from app.reglas import apartar_para_urgentes, asignar_unidades
from tests.conftest import encabezado, nueva_solicitud


def test_asignar_en_orden_de_preferencia():
    compatibles = ["A+", "A-", "O+", "O-"]
    existencias = {"A+": 2, "A-": 1, "O+": 0, "O-": 4}
    assert asignar_unidades(5, compatibles, existencias) == [("A+", 2), ("A-", 1), ("O-", 2)]


def test_asignar_sin_aprobacion_parcial():
    assert asignar_unidades(3, ["O-"], {"O-": 2}) is None


def test_apartar_para_urgentes():
    libres = apartar_para_urgentes({"A+": 2, "O-": 3}, [(3, ["A+", "O-"]), (5, ["O-"])])
    # la primera urgente aparta 2 A+ y 1 O-; la segunda aparta los 2 O- que quedan
    assert libres == {"A+": 0, "O-": 0}


def test_tabla_de_compatibilidad(cliente):
    filas = cliente.portal.call(database.fetch_all, "SELECT * FROM compatibilidad")
    assert len(filas) == 27
    ab_mas = cliente.portal.call(
        database.fetch_all,
        "SELECT tipo_donante FROM compatibilidad WHERE tipo_receptor = 'AB+' ORDER BY orden_preferencia",
    )
    assert [f["tipo_donante"] for f in ab_mas] == ["AB+", "AB-", "A+", "A-", "B+", "B-", "O+", "O-"]


def test_compatibilidad_se_carga_al_iniciar_sin_duplicar(cliente):
    cliente.portal.call(database.execute, "DELETE FROM compatibilidad")
    cliente.portal.call(cargar_compatibilidad)
    cliente.portal.call(cargar_compatibilidad)
    total = cliente.portal.call(database.fetch_val, "SELECT COUNT(*) FROM compatibilidad")
    assert total == 27


def aprobar(cliente, id):
    return cliente.post(f"/solicitudes/{id}/aprobar", headers=encabezado("REGISTRO"))


def test_nueva_queda_pendiente_sin_tocar_el_inventario(cliente, inv):
    inv.existencias["A+"] = 5
    datos = nueva_solicitud(cliente, "A+", 2).json()
    assert datos["estado"] == "Pendiente"
    assert datos["observacion"] is None
    assert inv.salidas == []
    assert inv.existencias["A+"] == 5


def test_aprobada_mismo_tipo(cliente, inv):
    inv.existencias["A+"] = 5
    id = nueva_solicitud(cliente, "A+", 2).json()["id_solicitud"]
    respuesta = aprobar(cliente, id)
    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["estado"] == "Aprobada"
    assert datos["fecha_resolucion"] is not None
    assert datos["detalles"] == [
        {"tipo_sanguineo_asignado": "A+", "cantidad_asignada": 2, "id_movimiento": 100}
    ]
    assert inv.existencias["A+"] == 3


def test_aprobada_con_varios_tipos(cliente, inv):
    inv.existencias.update({"A+": 1, "O+": 1, "O-": 5})
    id = nueva_solicitud(cliente, "A+", 4).json()["id_solicitud"]
    datos = aprobar(cliente, id).json()
    asignados = [(d["tipo_sanguineo_asignado"], d["cantidad_asignada"]) for d in datos["detalles"]]
    assert asignados == [("A+", 1), ("O+", 1), ("O-", 2)]


def test_incompatible_no_se_usa(cliente, inv):
    inv.existencias["A+"] = 10
    id = nueva_solicitud(cliente, "O-", 1).json()["id_solicitud"]
    datos = aprobar(cliente, id).json()
    assert datos["estado"] == "Pendiente"
    assert "hay 0" in datos["observacion"]
    assert inv.salidas == []


def test_sin_existencias_queda_en_espera_y_luego_se_aprueba(cliente, inv):
    inv.existencias.update({"B-": 1, "O-": 1})
    id = nueva_solicitud(cliente, "B-", 3).json()["id_solicitud"]
    datos = aprobar(cliente, id).json()
    assert datos["estado"] == "Pendiente"
    assert datos["fecha_resolucion"] is None
    assert "faltan 1 unidad" in datos["observacion"]
    assert datos["detalles"] == []
    assert inv.salidas == []

    # llegan donaciones y se aprueba
    inv.existencias["B-"] = 2
    datos = aprobar(cliente, id).json()
    assert datos["estado"] == "Aprobada"
    assert datos["observacion"] is None


def test_inventario_caido_queda_pendiente(cliente, inv):
    id = nueva_solicitud(cliente, "O+", 1).json()["id_solicitud"]
    inv.caido = True
    datos = aprobar(cliente, id).json()
    assert datos["estado"] == "Pendiente"
    assert datos["fecha_resolucion"] is None
    assert "no respondió" in datos["observacion"]


def test_existencias_cambiaron_se_reintenta(cliente, inv):
    inv.existencias["O+"] = 3
    inv.conflictos = 1
    id = nueva_solicitud(cliente, "O+", 2).json()["id_solicitud"]
    assert aprobar(cliente, id).json()["estado"] == "Aprobada"


def test_existencias_cambiaron_dos_veces_sigue_pendiente(cliente, inv):
    inv.existencias["O+"] = 3
    inv.conflictos = 2
    id = nueva_solicitud(cliente, "O+", 2).json()["id_solicitud"]
    datos = aprobar(cliente, id).json()
    assert datos["estado"] == "Pendiente"
    assert "cambiaron" in datos["observacion"]


def test_normal_no_usa_la_sangre_de_una_urgente(cliente, inv):
    inv.existencias["O-"] = 3
    urgente = nueva_solicitud(cliente, "O-", 2, prioridad="Urgente").json()["id_solicitud"]
    normal = nueva_solicitud(cliente, "O-", 2).json()["id_solicitud"]

    datos = aprobar(cliente, normal).json()
    assert datos["estado"] == "Pendiente"
    assert "2 apartadas para urgentes anteriores" in datos["observacion"]
    assert "faltan 1 unidad" in datos["observacion"]

    assert aprobar(cliente, urgente).json()["estado"] == "Aprobada"
    inv.existencias["O-"] += 1
    assert aprobar(cliente, normal).json()["estado"] == "Aprobada"


def test_urgente_no_espera_a_las_normales(cliente, inv):
    inv.existencias["O-"] = 2
    nueva_solicitud(cliente, "O-", 2)
    urgente = nueva_solicitud(cliente, "O-", 2, prioridad="Urgente").json()["id_solicitud"]
    assert aprobar(cliente, urgente).json()["estado"] == "Aprobada"


def test_urgentes_se_atienden_por_fecha(cliente, inv):
    inv.existencias["O-"] = 3
    primera = nueva_solicitud(cliente, "O-", 2, prioridad="Urgente").json()["id_solicitud"]
    segunda = nueva_solicitud(cliente, "O-", 2, prioridad="Urgente").json()["id_solicitud"]

    datos = aprobar(cliente, segunda).json()
    assert datos["estado"] == "Pendiente"
    assert "2 apartadas para urgentes anteriores" in datos["observacion"]

    # la mas antigua no espera a la nueva
    assert aprobar(cliente, primera).json()["estado"] == "Aprobada"


def test_si_no_alcanza_queda_pendiente_sin_descontar(cliente, inv):
    inv.existencias["A+"] = 3
    id = nueva_solicitud(cliente, "A+", 5, prioridad="Urgente").json()["id_solicitud"]
    datos = aprobar(cliente, id).json()
    assert datos["estado"] == "Pendiente"
    assert "hay 3 y faltan 2 unidades" in datos["observacion"]
    assert inv.existencias["A+"] == 3
    assert inv.salidas == []


def test_rechazar_con_motivo(cliente, inv):
    inv.existencias["A+"] = 5
    id = nueva_solicitud(cliente, "A+", 1).json()["id_solicitud"]
    registro = encabezado("REGISTRO")
    respuesta = cliente.post(f"/solicitudes/{id}/rechazar", json={"motivo": ""}, headers=registro)
    assert respuesta.status_code == 422

    datos = cliente.post(f"/solicitudes/{id}/rechazar", json={"motivo": "Paciente trasladado"},
                         headers=registro).json()
    assert datos["estado"] == "Rechazada"
    assert datos["motivo_rechazo"] == "Paciente trasladado"
    assert datos["fecha_resolucion"] is not None
    assert inv.existencias["A+"] == 5


def test_datos_invalidos(cliente):
    respuesta = cliente.post("/solicitudes", json={
        "nombre_receptor": "J", "tipo_sanguineo_receptor": "Z", "cantidad_unidades": 0,
    })
    assert respuesta.status_code == 422
    campos = {e["campo"] for e in respuesta.json()["errores"]}
    assert campos == {"nombre_receptor", "tipo_sanguineo_receptor", "cantidad_unidades", "solicitante"}


def test_consultar_y_filtrar(cliente, inv):
    inv.existencias["A+"] = 5
    aprobada = nueva_solicitud(cliente, "A+", 1).json()["id_solicitud"]
    aprobar(cliente, aprobada)
    nueva_solicitud(cliente, "B+", 1)

    assert cliente.get(f"/solicitudes/{aprobada}").json()["detalles"][0]["cantidad_asignada"] == 1
    assert cliente.get("/solicitudes/999999").status_code == 404

    aprobadas = cliente.get("/solicitudes", params={"estado": "Aprobada"}).json()
    assert [s["id_solicitud"] for s in aprobadas] == [aprobada]
    assert aprobadas[0]["detalles"] != []


def test_pendientes_urgentes_primero(cliente, inv):
    normal_1 = nueva_solicitud(cliente, prioridad="Normal").json()["id_solicitud"]
    urgente = nueva_solicitud(cliente, prioridad="Urgente").json()["id_solicitud"]
    normal_2 = nueva_solicitud(cliente, prioridad="Normal").json()["id_solicitud"]

    pendientes = cliente.get("/solicitudes", params={"estado": "Pendiente"}).json()
    assert [s["id_solicitud"] for s in pendientes] == [urgente, normal_1, normal_2]


def test_cancelar_pendiente(cliente, inv):
    id = nueva_solicitud(cliente).json()["id_solicitud"]
    datos = cliente.patch(f"/solicitudes/{id}/cancelar").json()
    assert datos["estado"] == "Cancelada"
    assert datos["fecha_resolucion"] is not None


def test_solo_pendientes_se_aprueban_rechazan_o_cancelan(cliente, inv):
    inv.existencias["A+"] = 5
    id = nueva_solicitud(cliente, "A+", 1).json()["id_solicitud"]
    aprobar(cliente, id)
    assert aprobar(cliente, id).status_code == 400
    assert cliente.post(f"/solicitudes/{id}/rechazar", json={"motivo": "Ya no"},
                        headers=encabezado("REGISTRO")).status_code == 400
    respuesta = cliente.patch(f"/solicitudes/{id}/cancelar")
    assert respuesta.status_code == 400
    assert "Aprobada" in respuesta.json()["detail"]
    assert inv.existencias["A+"] == 4


def test_respuesta_perdida_no_descuenta_dos_veces(cliente, inv):
    inv.existencias["A-"] = 5
    inv.respuesta_perdida = True
    id = nueva_solicitud(cliente, "A-", 2).json()["id_solicitud"]
    datos = aprobar(cliente, id).json()
    assert datos["estado"] == "Pendiente"
    assert inv.existencias["A-"] == 3

    datos = aprobar(cliente, id).json()
    assert datos["estado"] == "Aprobada"
    assert [(d["tipo_sanguineo_asignado"], d["cantidad_asignada"]) for d in datos["detalles"]] == [("A-", 2)]
    assert inv.existencias["A-"] == 3


def test_rechazar_o_cancelar_con_salida_ya_registrada_queda_aprobada(cliente, inv):
    # al aprobar se perdio la respuesta: el inventario desconto, pero la solicitud sigue Pendiente
    for accion in ("rechazar", "cancelar"):
        inv.existencias["B+"] = 4
        inv.respuesta_perdida = True
        id = nueva_solicitud(cliente, "B+", 2).json()["id_solicitud"]
        assert aprobar(cliente, id).json()["estado"] == "Pendiente"
        assert inv.existencias["B+"] == 2

        if accion == "rechazar":
            respuesta = cliente.post(f"/solicitudes/{id}/rechazar", json={"motivo": "Ya no"},
                                     headers=encabezado("REGISTRO"))
        else:
            respuesta = cliente.patch(f"/solicitudes/{id}/cancelar")
        assert respuesta.status_code == 409
        assert "Aprobada" in respuesta.json()["detail"]
        datos = cliente.get(f"/solicitudes/{id}").json()
        assert datos["estado"] == "Aprobada"
        assert [(d["tipo_sanguineo_asignado"], d["cantidad_asignada"]) for d in datos["detalles"]] == [("B+", 2)]


def test_rechazar_o_cancelar_con_inventario_caido_sigue_pendiente(cliente, inv):
    id = nueva_solicitud(cliente).json()["id_solicitud"]
    inv.caido = True
    rechazo = cliente.post(f"/solicitudes/{id}/rechazar", json={"motivo": "Ya no"},
                           headers=encabezado("REGISTRO"))
    cancelacion = cliente.patch(f"/solicitudes/{id}/cancelar")
    assert rechazo.status_code == 503 and cancelacion.status_code == 503
    assert cliente.get(f"/solicitudes/{id}").json()["estado"] == "Pendiente"


def test_solicitud_bloqueada_responde_409(cliente, inv, monkeypatch):
    from asyncpg.exceptions import LockNotAvailableError
    from app.routers import solicitudes as rutas

    id = nueva_solicitud(cliente).json()["id_solicitud"]

    original = rutas.database.fetch_one

    async def fetch_bloqueado(query, *args, **kwargs):
        if getattr(query, "_for_update_arg", None) is not None:
            raise LockNotAvailableError("bloqueada")
        return await original(query, *args, **kwargs)

    monkeypatch.setattr(rutas.database, "fetch_one", fetch_bloqueado)
    for respuesta in (aprobar(cliente, id), cliente.patch(f"/solicitudes/{id}/cancelar")):
        assert respuesta.status_code == 409
        assert "procesando" in respuesta.json()["detail"]


def test_fechas_invertidas(cliente):
    respuesta = cliente.get("/solicitudes", params={"desde": "2026-12-05", "hasta": "2026-12-01"})
    assert respuesta.status_code == 400
    assert "posterior" in respuesta.json()["detail"]
