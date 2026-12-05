"""Pruebas del servicio de solicitudes (RNF-11)."""

from app.database import database
from app.datos_iniciales import cargar_compatibilidad
from app.reglas import asignar_unidades
from tests.conftest import nueva_solicitud


# Regla de asignación (RN-09, RN-10)

def test_asignar_en_orden_de_preferencia():
    compatibles = ["A+", "A-", "O+", "O-"]
    existencias = {"A+": 2, "A-": 1, "O+": 0, "O-": 4}
    assert asignar_unidades(5, compatibles, existencias) == [("A+", 2), ("A-", 1), ("O-", 2)]


def test_asignar_sin_aprobacion_parcial():
    assert asignar_unidades(3, ["O-"], {"O-": 2}) is None


# Compatibilidad (RN-08)

def test_tabla_de_compatibilidad(cliente):
    filas = cliente.portal.call(database.fetch_all, "SELECT * FROM compatibilidad")
    assert len(filas) == 27
    ab_mas = cliente.portal.call(
        database.fetch_all,
        "SELECT tipo_donante FROM compatibilidad WHERE tipo_receptor = 'AB+' ORDER BY orden_preferencia",
    )
    assert [f["tipo_donante"] for f in ab_mas] == ["AB+", "AB-", "A+", "A-", "B+", "B-", "O+", "O-"]


def test_compatibilidad_se_carga_al_iniciar_sin_duplicar(cliente):
    # Se vacía la tabla (dentro de la transacción de prueba) y se carga como al iniciar
    cliente.portal.call(database.execute, "DELETE FROM compatibilidad")
    cliente.portal.call(cargar_compatibilidad)
    # Cargarla otra vez (como en un segundo arranque) no duplica nada: ON CONFLICT DO NOTHING
    cliente.portal.call(cargar_compatibilidad)
    total = cliente.portal.call(database.fetch_val, "SELECT COUNT(*) FROM compatibilidad")
    assert total == 27


# Registrar y evaluar (CU-08)

def test_aprobada_mismo_tipo(cliente, inv):
    inv.existencias["A+"] = 5
    respuesta = nueva_solicitud(cliente, "A+", 2)
    assert respuesta.status_code == 201
    datos = respuesta.json()
    assert datos["estado"] == "Aprobada"
    assert datos["fecha_resolucion"] is not None
    assert datos["detalles"] == [
        {"tipo_sanguineo_asignado": "A+", "cantidad_asignada": 2, "id_movimiento": 100}
    ]
    assert inv.existencias["A+"] == 3                       # RN-11: se descontó al aprobar


def test_aprobada_con_varios_tipos(cliente, inv):
    inv.existencias.update({"A+": 1, "O+": 1, "O-": 5})
    datos = nueva_solicitud(cliente, "A+", 4).json()
    asignados = [(d["tipo_sanguineo_asignado"], d["cantidad_asignada"]) for d in datos["detalles"]]
    assert asignados == [("A+", 1), ("O+", 1), ("O-", 2)]   # O- al final (RN-09)


def test_incompatible_no_se_usa(cliente, inv):
    inv.existencias["A+"] = 10                              # O- no puede recibir A+
    datos = nueva_solicitud(cliente, "O-", 1).json()
    assert datos["estado"] == "Rechazada"
    assert "hay 0 disponible(s)" in datos["motivo_rechazo"]
    assert inv.salidas == []


def test_rechazada_por_existencias_insuficientes(cliente, inv):
    inv.existencias.update({"B-": 1, "O-": 1})
    datos = nueva_solicitud(cliente, "B-", 3).json()
    assert datos["estado"] == "Rechazada"                   # RN-10: sin aprobación parcial
    assert "se necesitan 3" in datos["motivo_rechazo"]
    assert datos["detalles"] == []
    assert inv.existencias == {**inv.existencias, "B-": 1, "O-": 1}   # no se tocó


def test_inventario_caido_queda_pendiente(cliente, inv):
    inv.caido = True
    datos = nueva_solicitud(cliente, "O+", 1).json()
    assert datos["estado"] == "Pendiente"                   # CU-08, flujo 4a
    assert datos["fecha_resolucion"] is None


def test_existencias_cambiaron_se_reintenta(cliente, inv):
    inv.existencias["O+"] = 3
    inv.conflictos = 1                                      # la primera salida responde 409
    datos = nueva_solicitud(cliente, "O+", 2).json()
    assert datos["estado"] == "Aprobada"                    # CU-08, flujo 6a


def test_existencias_cambiaron_dos_veces_se_rechaza(cliente, inv):
    inv.existencias["O+"] = 3
    inv.conflictos = 2
    datos = nueva_solicitud(cliente, "O+", 2).json()
    assert datos["estado"] == "Rechazada"
    assert "cambiaron" in datos["motivo_rechazo"]


def test_datos_invalidos(cliente):
    respuesta = cliente.post("/solicitudes", json={
        "nombre_receptor": "J", "tipo_sanguineo_receptor": "Z", "cantidad_unidades": 0,
    })
    assert respuesta.status_code == 422
    campos = {e["campo"] for e in respuesta.json()["errores"]}
    assert campos == {"nombre_receptor", "tipo_sanguineo_receptor", "cantidad_unidades", "solicitante"}


# Consultar (RF-17)

def test_consultar_y_filtrar(cliente, inv):
    inv.existencias["A+"] = 5
    aprobada = nueva_solicitud(cliente, "A+", 1).json()
    nueva_solicitud(cliente, "B+", 1)                       # rechazada (no hay B+ ni compatibles)

    assert cliente.get(f"/solicitudes/{aprobada['id_solicitud']}").json()["detalles"][0]["cantidad_asignada"] == 1
    assert cliente.get("/solicitudes/999999").status_code == 404

    aprobadas = cliente.get("/solicitudes", params={"estado": "Aprobada"}).json()
    assert [s["id_solicitud"] for s in aprobadas] == [aprobada["id_solicitud"]]
    assert aprobadas[0]["detalles"] != []                   # el listado incluye las unidades


def test_pendientes_urgentes_primero(cliente, inv):
    inv.caido = True                                        # todas quedan Pendientes
    normal_1 = nueva_solicitud(cliente, prioridad="Normal").json()["id_solicitud"]
    urgente = nueva_solicitud(cliente, prioridad="Urgente").json()["id_solicitud"]
    normal_2 = nueva_solicitud(cliente, prioridad="Normal").json()["id_solicitud"]

    pendientes = cliente.get("/solicitudes", params={"estado": "Pendiente"}).json()
    assert [s["id_solicitud"] for s in pendientes] == [urgente, normal_1, normal_2]   # RN-13


# Reevaluar y cancelar (CU-09)

def test_reevaluar_pendiente(cliente, inv):
    inv.caido = True
    id = nueva_solicitud(cliente, "O-", 1).json()["id_solicitud"]

    inv.caido = False                                       # el inventario vuelve
    inv.existencias["O-"] = 2
    datos = cliente.post(f"/solicitudes/{id}/reevaluar").json()
    assert datos["estado"] == "Aprobada"


def test_cancelar_pendiente(cliente, inv):
    inv.caido = True
    id = nueva_solicitud(cliente).json()["id_solicitud"]
    datos = cliente.patch(f"/solicitudes/{id}/cancelar").json()
    assert datos["estado"] == "Cancelada"
    assert datos["fecha_resolucion"] is not None


def test_solo_pendientes_se_reevaluan_o_cancelan(cliente, inv):
    inv.existencias["A+"] = 5
    id = nueva_solicitud(cliente, "A+", 1).json()["id_solicitud"]    # Aprobada
    assert cliente.post(f"/solicitudes/{id}/reevaluar").status_code == 400   # CU-09, 3a
    respuesta = cliente.patch(f"/solicitudes/{id}/cancelar")
    assert respuesta.status_code == 400
    assert "Aprobada" in respuesta.json()["detail"]


# Respuesta perdida y concurrencia

def test_respuesta_perdida_no_descuenta_dos_veces(cliente, inv):
    inv.existencias["A-"] = 5
    inv.respuesta_perdida = True            # el inventario descuenta, pero la respuesta no llega
    datos = nueva_solicitud(cliente, "A-", 2).json()
    assert datos["estado"] == "Pendiente"
    assert inv.existencias["A-"] == 3

    # Al reevaluar se encuentran las salidas ya registradas y se aprueba con ellas
    datos = cliente.post(f"/solicitudes/{datos['id_solicitud']}/reevaluar").json()
    assert datos["estado"] == "Aprobada"
    assert [(d["tipo_sanguineo_asignado"], d["cantidad_asignada"]) for d in datos["detalles"]] == [("A-", 2)]
    assert inv.existencias["A-"] == 3      # no se descontó otra vez


def test_solicitud_bloqueada_responde_409(cliente, inv, monkeypatch):
    from asyncpg.exceptions import LockNotAvailableError
    from app.routers import solicitudes as rutas

    inv.caido = True
    id = nueva_solicitud(cliente).json()["id_solicitud"]

    # Simula que otra petición tiene la solicitud bloqueada (SELECT ... FOR UPDATE NOWAIT)
    original = rutas.database.fetch_one

    async def fetch_bloqueado(query, *args, **kwargs):
        if getattr(query, "_for_update_arg", None) is not None:
            raise LockNotAvailableError("bloqueada")
        return await original(query, *args, **kwargs)

    monkeypatch.setattr(rutas.database, "fetch_one", fetch_bloqueado)
    for respuesta in (cliente.post(f"/solicitudes/{id}/reevaluar"), cliente.patch(f"/solicitudes/{id}/cancelar")):
        assert respuesta.status_code == 409
        assert "procesando" in respuesta.json()["detail"]
