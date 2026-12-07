import jwt
from decouple import config

from app.database import database
from app.security.jwt import get_jwt_settings


def login(cliente, username, password):
    return cliente.post("/api/auth/login", json={"username": username, "password": password})


def leer(token):
    ajustes = get_jwt_settings()
    return jwt.decode(token, ajustes.jwt_secret_key, algorithms=[ajustes.jwt_algorithm])


def test_login_correcto_devuelve_token_con_roles(cliente):
    respuesta = login(cliente, "admin", config("CLAVE_ADMIN"))
    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["token_type"] == "bearer"

    contenido = leer(datos["access_token"])
    assert contenido["username"] == "admin"
    assert contenido["roles"] == ["ADMIN"]
    assert {"sub", "iat", "exp"} <= contenido.keys()


def test_cada_usuario_tiene_su_rol(cliente):
    registro = login(cliente, "registro", config("CLAVE_REGISTRO")).json()["access_token"]
    solicitante = login(cliente, "solicitante", config("CLAVE_SOLICITANTE")).json()["access_token"]
    assert leer(registro)["roles"] == ["REGISTRO"]
    assert leer(solicitante)["roles"] == ["SOLICITANTE"]


def test_clave_incorrecta(cliente):
    respuesta = login(cliente, "admin", "no-es-la-clave")
    assert respuesta.status_code == 401
    assert respuesta.json()["detail"] == "Credenciales inválidas o cuenta no disponible"


def test_usuario_que_no_existe_da_el_mismo_mensaje(cliente):
    respuesta = login(cliente, "nadie", "x")
    assert respuesta.status_code == 401
    assert respuesta.json()["detail"] == "Credenciales inválidas o cuenta no disponible"


def test_campos_vacios_o_de_mas(cliente):
    assert login(cliente, "", "").status_code == 422
    respuesta = cliente.post("/api/auth/login", json={"username": "admin", "password": "x", "rol": "ADMIN"})
    assert respuesta.status_code == 422


def test_la_clave_se_guarda_con_argon2id(cliente):
    password_hash = cliente.portal.call(
        database.fetch_val, "SELECT password_hash FROM usuarios WHERE username = 'admin'"
    )
    assert password_hash.startswith("$argon2id$")
    assert config("CLAVE_ADMIN") not in password_hash


def test_usuario_bloqueado_no_entra(cliente):
    cliente.portal.call(database.execute, "UPDATE usuarios SET bloqueado = TRUE WHERE username = 'registro'")
    assert login(cliente, "registro", config("CLAVE_REGISTRO")).status_code == 401


def test_me_con_token(cliente):
    token = login(cliente, "solicitante", config("CLAVE_SOLICITANTE")).json()["access_token"]
    respuesta = cliente.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert respuesta.status_code == 200
    assert respuesta.json()["username"] == "solicitante"
    assert respuesta.json()["roles"] == ["SOLICITANTE"]


def test_me_de_usuario_desactivado_despues_del_login(cliente):
    token = login(cliente, "admin", config("CLAVE_ADMIN")).json()["access_token"]
    cliente.portal.call(database.execute, "UPDATE usuarios SET activo = FALSE WHERE username = 'admin'")
    assert cliente.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_me_sin_token(cliente):
    assert cliente.get("/api/auth/me").status_code == 401


def test_salud(cliente):
    assert cliente.get("/usuarios/salud").json()["base_datos"] == "usuarios_db"
