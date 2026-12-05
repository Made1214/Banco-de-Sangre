import jwt
from decouple import config

from app.database import database
from app.seguridad import ALGORITMO, JWT_CLAVE


def login(cliente, usuario, clave):
    return cliente.post("/usuarios/login", json={"usuario": usuario, "clave": clave})


def test_login_correcto_devuelve_token_con_rol(cliente):
    respuesta = login(cliente, "admin", config("CLAVE_ADMIN"))
    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["rol"] == "admin"
    assert datos["token_type"] == "bearer"

    contenido = jwt.decode(datos["access_token"], JWT_CLAVE, algorithms=[ALGORITMO])
    assert contenido["sub"] == "admin"
    assert contenido["rol"] == "admin"
    assert "exp" in contenido


def test_cada_usuario_tiene_su_rol(cliente):
    assert login(cliente, "registro", config("CLAVE_REGISTRO")).json()["rol"] == "registro"
    assert login(cliente, "solicitante", config("CLAVE_SOLICITANTE")).json()["rol"] == "solicitante"


def test_clave_incorrecta(cliente):
    respuesta = login(cliente, "admin", "no-es-la-clave")
    assert respuesta.status_code == 401
    assert respuesta.json()["detail"] == "Usuario o contraseña incorrectos."


def test_usuario_que_no_existe_da_el_mismo_mensaje(cliente):
    respuesta = login(cliente, "nadie", "x")
    assert respuesta.status_code == 401
    assert respuesta.json()["detail"] == "Usuario o contraseña incorrectos."


def test_campos_vacios(cliente):
    respuesta = login(cliente, "", "")
    assert respuesta.status_code == 422


def test_la_clave_no_se_guarda_en_texto(cliente):
    clave_hash = cliente.portal.call(
        database.fetch_val, "SELECT clave_hash FROM usuario WHERE nombre_usuario = 'admin'"
    )
    assert clave_hash.startswith("$argon2")
    assert config("CLAVE_ADMIN") not in clave_hash


def test_usuario_desactivado(cliente):
    cliente.portal.call(database.execute,
                        "UPDATE usuario SET activo = FALSE WHERE nombre_usuario = 'registro'")
    respuesta = login(cliente, "registro", config("CLAVE_REGISTRO"))
    assert respuesta.status_code == 403


def test_yo_con_token(cliente):
    token = login(cliente, "solicitante", config("CLAVE_SOLICITANTE")).json()["access_token"]
    respuesta = cliente.get("/usuarios/yo", headers={"Authorization": f"Bearer {token}"})
    assert respuesta.status_code == 200
    assert respuesta.json() == {"usuario": "solicitante", "nombre": "Personal solicitante",
                                "rol": "solicitante"}


def test_yo_sin_token(cliente):
    assert cliente.get("/usuarios/yo").status_code == 401


def test_salud(cliente):
    assert cliente.get("/usuarios/salud").json()["base_datos"] == "usuarios_db"
