"""Pruebas del servicio de donantes (RNF-11)."""

from datetime import date, timedelta

from app.clientes import inventario
from app.reglas import calcular_edad


def nuevo_donante(**cambios):
    """Datos válidos de un donante; se pueden cambiar campos para cada prueba."""
    datos = {
        "cedula": "4-725-1890",
        "nombre": "Fernando",
        "apellido": "Barrios",
        "fecha_nacimiento": "1998-01-20",
        "sexo": "M",
        "tipo_sanguineo": "A-",
        "telefono": "6555-1234",
        "correo": "fernando@correo.com",
        "direccion": "Calle 50, Ciudad de Panamá",
    }
    datos.update(cambios)
    return datos


# ---------- Reglas ----------

def test_calcular_edad():
    assert calcular_edad(date(2000, 5, 10), date(2026, 5, 9)) == 25   # un día antes del cumpleaños
    assert calcular_edad(date(2000, 5, 10), date(2026, 5, 10)) == 26  # el día del cumpleaños


# ---------- Registrar donante (CU-01) ----------

def test_registrar_donante(donante):
    assert donante["id_donante"] > 0
    assert donante["estado"] == "Activo"
    assert donante["cedula"] == "8-1004-668"


def test_fechas_en_hora_de_panama(donante):
    # TZ=America/Panama: las fechas y horas se devuelven con el desfase de Panamá (UTC-5)
    assert donante["fecha_registro"].endswith("-05:00")


def test_cedula_duplicada(cliente, donante):
    respuesta = cliente.post("/donantes", json=nuevo_donante(cedula="8-1004-668"))
    assert respuesta.status_code == 409
    assert "Ya existe" in respuesta.json()["detail"]


def test_datos_invalidos_indica_campos(cliente):
    respuesta = cliente.post(
        "/donantes", json=nuevo_donante(cedula="abc", tipo_sanguineo="Z+", sexo=None)
    )
    assert respuesta.status_code == 422
    campos = {error["campo"] for error in respuesta.json()["errores"]}
    assert {"cedula", "tipo_sanguineo", "sexo"} <= campos


def test_datos_de_contacto_obligatorios(cliente):
    # RF-01 / RF-02: sin teléfono, correo ni dirección no se registra
    datos = nuevo_donante()
    del datos["telefono"], datos["correo"], datos["direccion"]
    respuesta = cliente.post("/donantes", json=datos)
    assert respuesta.status_code == 422
    errores = respuesta.json()["errores"]
    assert {e["campo"] for e in errores} == {"telefono", "correo", "direccion"}
    assert all(e["mensaje"] == "Campo obligatorio." for e in errores)


def test_menor_de_edad(cliente):
    nacimiento = date.today().replace(year=date.today().year - 17)
    respuesta = cliente.post("/donantes", json=nuevo_donante(fecha_nacimiento=str(nacimiento)))
    assert respuesta.status_code == 400
    assert "18 y 65" in respuesta.json()["detail"]


# ---------- Consultar (CU-02) ----------

def test_consultar_y_filtrar(cliente, donante):
    cliente.post("/donantes", json=nuevo_donante())  # un A-

    por_cedula = cliente.get("/donantes", params={"cedula": "8-1004-668"}).json()
    assert len(por_cedula) == 1

    por_tipo = cliente.get("/donantes", params={"tipo_sanguineo": "O+"}).json()
    assert all(d["tipo_sanguineo"] == "O+" for d in por_tipo)

    assert cliente.get(f"/donantes/{donante['id_donante']}").status_code == 200
    assert cliente.get("/donantes/999999").status_code == 404


# ---------- Actualizar (CU-03) ----------

def test_actualizar_contacto_y_estado(cliente, donante):
    id = donante["id_donante"]
    respuesta = cliente.put(f"/donantes/{id}", json={"telefono": "6999-0000", "estado": "Inactivo"})
    assert respuesta.status_code == 200
    assert respuesta.json()["telefono"] == "6999-0000"
    assert respuesta.json()["estado"] == "Inactivo"


def test_actualizar_sin_datos(cliente, donante):
    respuesta = cliente.put(f"/donantes/{donante['id_donante']}", json={})
    assert respuesta.status_code == 400


def test_cambiar_tipo_sin_donaciones(cliente, donante):
    respuesta = cliente.put(f"/donantes/{donante['id_donante']}", json={"tipo_sanguineo": "B+"})
    assert respuesta.status_code == 200
    assert respuesta.json()["tipo_sanguineo"] == "B+"


def test_no_cambiar_tipo_con_donaciones(cliente, donante):
    id = donante["id_donante"]
    cliente.post(f"/donantes/{id}/donaciones", json={"numero_constancia": "C-001"})
    respuesta = cliente.put(f"/donantes/{id}", json={"tipo_sanguineo": "B+"})
    assert respuesta.status_code == 400  # RN-06


# ---------- Donaciones (CU-04) ----------

def test_registrar_donacion(cliente, donante):
    respuesta = cliente.post(
        f"/donantes/{donante['id_donante']}/donaciones", json={"numero_constancia": "C-001"}
    )
    assert respuesta.status_code == 201
    assert respuesta.json()["id_movimiento"] == 999        # vino del inventario simulado
    assert respuesta.json()["fecha_donacion"] == str(date.today())


def test_donacion_sin_constancia(cliente, donante):
    respuesta = cliente.post(f"/donantes/{donante['id_donante']}/donaciones", json={})
    assert respuesta.status_code == 422
    assert respuesta.json()["errores"][0]["campo"] == "numero_constancia"  # RN-18


def test_intervalo_90_dias(cliente, donante):
    url = f"/donantes/{donante['id_donante']}/donaciones"
    hace_30 = date.today() - timedelta(days=30)
    cliente.post(url, json={"numero_constancia": "C-001", "fecha_donacion": str(hace_30)})

    respuesta = cliente.post(url, json={"numero_constancia": "C-002"})
    assert respuesta.status_code == 400  # RN-04
    assert str(hace_30 + timedelta(days=90)) in respuesta.json()["detail"]


def test_donante_inactivo_no_dona(cliente, donante):
    id = donante["id_donante"]
    cliente.put(f"/donantes/{id}", json={"estado": "Inactivo"})
    respuesta = cliente.post(f"/donantes/{id}/donaciones", json={"numero_constancia": "C-001"})
    assert respuesta.status_code == 400  # RN-05


def test_inventario_caido_deshace_donacion(cliente, donante, monkeypatch):
    async def inventario_caido(tipo_sanguineo, id_donacion):
        raise inventario.InventarioNoDisponible()

    monkeypatch.setattr(inventario, "registrar_entrada", inventario_caido)
    id = donante["id_donante"]

    respuesta = cliente.post(f"/donantes/{id}/donaciones", json={"numero_constancia": "C-001"})
    assert respuesta.status_code == 503
    # La donación NO quedó guardada (ROLLBACK)
    assert cliente.get(f"/donantes/{id}/donaciones").json() == []


def test_historial_ordenado(cliente, donante):
    url = f"/donantes/{donante['id_donante']}/donaciones"
    antigua = date.today() - timedelta(days=200)
    cliente.post(url, json={"numero_constancia": "C-001", "fecha_donacion": str(antigua)})
    cliente.post(url, json={"numero_constancia": "C-002"})

    historial = cliente.get(url).json()
    assert [d["numero_constancia"] for d in historial] == ["C-002", "C-001"]  # más reciente primero
