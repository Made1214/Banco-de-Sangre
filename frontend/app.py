"""Frontend Flask: formularios HTML y llamadas HTTP a los microservicios.

Sigue el frontend-flask visto en clase: el navegador envia formularios a Flask,
Flask llama a la API con httpx y Jinja arma el HTML. El token JWT se queda en
el servidor; el navegador solo guarda una cookie con un identificador.
"""

import csv
import io
import secrets
import time
from datetime import date, datetime
from functools import wraps

import httpx
from decouple import config
from flask import (Flask, Response, abort, flash, redirect, render_template,
                   request, session, url_for)

# la web vive bajo /app; la API sigue en /donantes, /inventario, etc.
app = Flask(__name__, static_url_path="/app/static")
secret = config("FLASK_SECRET_KEY")
if len(secret.encode("utf-8")) < 32:
    raise ValueError("Configure FLASK_SECRET_KEY con al menos 32 bytes en el archivo .env")
app.config.update(
    SECRET_KEY=secret,
    SESSION_COOKIE_NAME="banco_sangre",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=config("COOKIE_SECURE", default=False, cast=bool),
)

# todas las llamadas pasan por el gateway, igual que las de Swagger o Postman
API_URL = config("API_URL", default="http://gateway").rstrip("/")

# el JWT queda en memoria del servidor; la cookie firmada solo tiene un
# identificador aleatorio y el token CSRF. Reiniciar el contenedor cierra las sesiones
sessions = {}

TIPOS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
SERVICIOS = ["donantes", "inventario", "solicitudes", "alertas", "usuarios"]

NOMBRE_ROL = {
    "REGISTRO": "Personal de registro",
    "ADMIN": "Administrador",
    "SOLICITANTE": "Personal solicitante",
}

# que roles entran a cada seccion y quien hace cada accion (los mismos permisos que
# revisa la API). El administrador entra a todo y puede hacer cualquier accion;
# los demas solo lo de su trabajo
PERMISOS = {
    "donantes": ["REGISTRO", "ADMIN"],
    "inventario": ["REGISTRO", "ADMIN"],
    "solicitudes": ["SOLICITANTE", "REGISTRO", "ADMIN"],
    "editar_donantes": ["REGISTRO", "ADMIN"],
    "descartar": ["REGISTRO", "ADMIN"],
    # el hospital registra y cancela; quien maneja el inventario aprueba o rechaza
    "editar_solicitudes": ["SOLICITANTE", "ADMIN"],
    "resolver_solicitudes": ["REGISTRO", "ADMIN"],
    "nivel_minimo": ["ADMIN"],
    "alertas": ["ADMIN"],
    "estado": ["ADMIN"],
}

# menu lateral: (pagina, texto, icono)
MENU = [
    ("inicio", "Inicio", "inicio"),
    ("donantes", "Donantes", "donantes"),
    ("inventario", "Inventario", "inventario"),
    ("solicitudes", "Solicitudes", "solicitudes"),
    ("alertas", "Alertas", "alertas"),
]


def puede(user, seccion):
    """True si alguno de los roles del usuario entra a esa seccion."""
    if seccion not in PERMISOS:
        return True
    return bool(set(user["roles"]) & set(PERMISOS[seccion]))


class APIError(Exception):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


def call_api(path, method="GET", token=None, **kwargs):
    """HTTPX hace la solicitud desde Python, con timeout y sin seguir redirecciones."""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        response = httpx.request(method, API_URL + path, headers=headers, timeout=15, **kwargs)
    except httpx.RequestError:
        raise APIError("No se pudo conectar con la API. Compruebe que los servicios estén encendidos.") from None
    try:
        data = response.json()
    except ValueError:
        raise APIError("La API devolvió una respuesta inválida.", response.status_code) from None
    if not response.is_success:
        raise APIError(mensaje_de_error(data), response.status_code)
    return data


# nombre que ve el usuario para cada campo que puede venir en "errores"
CAMPOS = {
    "nombre": "Nombre", "apellido": "Apellido", "cedula": "Cédula",
    "fecha_nacimiento": "Fecha de nacimiento", "sexo": "Sexo", "tipo_sanguineo": "Tipo sanguíneo",
    "telefono": "Teléfono", "correo": "Correo", "direccion": "Dirección", "estado": "Estado",
    "fecha_donacion": "Fecha de la donación", "numero_constancia": "N.º de constancia",
    "observaciones": "Observaciones", "nombre_receptor": "Nombre del paciente",
    "tipo_sanguineo_receptor": "Tipo de sangre", "cantidad_unidades": "Unidades",
    "prioridad": "Prioridad", "solicitante": "Solicitante", "cantidad": "Cantidad",
    "nivel_minimo": "Nivel mínimo", "observacion": "Observación", "desde": "Desde", "hasta": "Hasta",
}


# las APIs responden {"detail": "...", "errores": [{"campo", "mensaje"}]}
def mensaje_de_error(data):
    if not isinstance(data, dict):
        return "La API no pudo completar la solicitud."
    texto = data.get("detail")
    if not isinstance(texto, str):
        texto = "La API no pudo completar la solicitud."
    errores = data.get("errores")
    if isinstance(errores, list) and errores:
        texto += ": " + "; ".join(f"{CAMPOS.get(e.get('campo'), e.get('campo'))}: {e.get('mensaje')}"
                                  for e in errores)
    return texto


def all_pages(path, token, **filtros):
    """Recorre limit/offset para traer todos los registros, no solo la primera pagina."""
    params = {campo: valor for campo, valor in filtros.items() if valor not in ("", None)}
    rows, offset = [], 0
    while True:
        page = call_api(path, token=token, params={**params, "limit": 100, "offset": offset})
        if not isinstance(page, list):
            raise APIError("La API no devolvió una lista válida.")
        rows.extend(page)
        if len(page) < 100:
            return rows
        offset += 100


def buscar(path, token, **filtros):
    """Para las listas con filtros: si la API rechaza un filtro se avisa y la lista sale vacia."""
    try:
        return all_pages(path, token, **filtros)
    except APIError as error:
        if error.status not in (400, 422):
            raise
        flash(str(error), "error")
        return []


def try_api(path, token, **filtros):
    """Para el inicio: si un servicio no responde se muestra lo demas (None = caido)."""
    try:
        return all_pages(path, token, **filtros)
    except APIError as error:
        if error.status == 401:
            raise
        return None


def clear_login():
    sessions.pop(session.get("sid"), None)
    session.clear()


def login_required(view):
    """Comprueba /me en cada pagina protegida para validar el token y el usuario."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        login = sessions.get(session.get("sid"))
        if not login:
            return redirect(url_for("login"))
        try:
            user = call_api("/api/auth/me", token=login["token"])
        except APIError as error:
            if error.status == 401:
                clear_login()
                flash("Su sesión terminó. Inicie sesión nuevamente.", "error")
                return redirect(url_for("login"))
            return render_template("error.html", user=None, message=str(error)), 503
        # el JWT no se envia a la plantilla: solo se usa en Python
        return view(user=user, token=login["token"], *args, **kwargs)
    return wrapped


def requiere_rol(seccion):
    """Va debajo de @login_required. Si el rol no entra a esa seccion responde 403."""
    def decorador(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not puede(kwargs["user"], seccion):
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorador


def enviar(path, method, token, json=None, exito=None):
    """Envia un formulario a la API. Devuelve la respuesta o None si fallo (ya con el mensaje)."""
    try:
        data = call_api(path, method=method, token=token, json=json)
    except APIError as error:
        if error.status == 401:
            raise
        flash(str(error), "error")
        return None
    if exito:
        flash(exito, "success")
    return data


@app.errorhandler(APIError)
def api_error(error):
    # un 401 en medio de una accion: el token vencio
    if error.status == 401:
        clear_login()
        flash("Su sesión terminó. Inicie sesión nuevamente.", "error")
        return redirect(url_for("login"))
    if error.status == 404:
        return render_template("error.html", user=None, titulo="No encontrado", message=str(error)), 404
    if error.status == 403:
        return sin_permiso(error)
    return render_template("error.html", user=None, message=str(error)), 503


@app.errorhandler(404)
@app.errorhandler(405)
def no_encontrada(error):
    return render_template("error.html", user=None, titulo="Página no encontrada",
                           message="La dirección no existe. Revise el enlace o vuelva al inicio."), 404


@app.errorhandler(500)
def error_interno(error):
    return render_template("error.html", user=None, titulo="Algo salió mal",
                           message="Ocurrió un error inesperado. Intente de nuevo en unos minutos."), 500


@app.errorhandler(400)
def formulario_invalido(error):
    return render_template("error.html", user=None, titulo="Formulario vencido",
                           message="Recargue la página e intente nuevamente."), 400


@app.errorhandler(403)
def sin_permiso(error):
    return render_template("error.html", user=None, titulo="Sin permiso",
                           message="Su rol no tiene acceso a esta sección."), 403


@app.before_request
def protect_forms():
    # limita la vida del almacen en memoria y retira sesiones antiguas
    now = time.time()
    for sid, entry in list(sessions.items()):
        if entry["expires"] <= now:
            sessions.pop(sid, None)
    session.setdefault("csrf", secrets.token_urlsafe(32))
    # un formulario POST debe traer el valor generado en esta sesion del navegador
    if request.method == "POST":
        supplied = request.form.get("csrf", "")
        if not secrets.compare_digest(supplied, session["csrf"]):
            abort(400, description="Formulario vencido. Recargue la página e intente nuevamente.")


@app.after_request
def private_pages(response):
    # evita ver paginas privadas desde la cache despues de cerrar sesion
    if request.endpoint != "static":
        response.headers["Cache-Control"] = "no-store"
    return response


@app.context_processor
def datos_comunes():
    return {"TIPOS": TIPOS, "MENU": MENU, "NOMBRE_ROL": NOMBRE_ROL, "puede": puede,
            "hoy": date.today().isoformat(), "fecha_larga": fecha_larga(date.today())}


DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]


def fecha_larga(dia):
    """sábado 5 de diciembre de 2026"""
    return f"{DIAS[dia.weekday()].capitalize()} {dia.day} de {MESES[dia.month - 1]} de {dia.year}"


@app.template_filter("fecha")
def filtro_fecha(valor):
    """2026-12-05T14:30:00-05:00 -> 5 dic 2026, 14:30"""
    if not valor:
        return ""
    meses = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    try:
        fecha = datetime.fromisoformat(str(valor))
    except ValueError:
        return str(valor)
    texto = f"{fecha.day} {meses[fecha.month - 1]} {fecha.year}"
    if "T" in str(valor):
        texto += fecha.strftime(", %H:%M")
    return texto


def situacion(cantidad, minimo):
    if cantidad == 0:
        return "vacio"
    if cantidad < minimo:
        return "bajo"
    return "normal"


app.jinja_env.globals["situacion"] = situacion


# inicio de sesion (CU: todos los actores)
@app.route("/app/", methods=["GET", "POST"])
def login():
    if request.method == "GET" and session.get("sid") in sessions:
        return redirect(url_for("inicio"))
    username = ""
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if not username or len(username) > 50 or not password or len(password) > 1024:
            flash("Introduzca un usuario y una contraseña válidos.", "error")
            return render_template("login.html", user=None, username=username), 400
        try:
            data = call_api("/api/auth/login", method="POST",
                            json={"username": username, "password": password})
            # se verifica el token con /me antes de dejarlo entrar
            call_api("/api/auth/me", token=data["access_token"])
        except APIError as error:
            flash(str(error), "error")
            return render_template("login.html", user=None, username=username), (401 if error.status == 401 else 502)
        clear_login()
        sid = secrets.token_urlsafe(32)
        sessions[sid] = {"token": data["access_token"], "expires": time.time() + 86400}
        session["sid"] = sid
        session["csrf"] = secrets.token_urlsafe(32)
        return redirect(url_for("inicio"))
    return render_template("login.html", user=None, username=username)


@app.post("/app/logout")
def logout():
    clear_login()
    flash("Sesión cerrada.", "success")
    return redirect(url_for("login"))


# inicio: cada rol ve el resumen de lo que le toca
@app.get("/app/inicio")
@login_required
def inicio(user, token):
    hoy = date.today().isoformat()
    # solo se consulta lo que el usuario puede ver; None = el servicio no respondio
    ve_solicitudes = puede(user, "solicitudes")
    solicitudes_todas = try_api("/solicitudes", token) if ve_solicitudes else None
    datos = {
        "donantes": try_api("/donantes", token) if puede(user, "donantes") else None,
        "existencias": try_api("/inventario", token) if puede(user, "inventario") else None,
        "alertas": try_api("/alertas", token) if puede(user, "alertas") else None,
        "solicitudes_hoy": try_api("/solicitudes", token, desde=hoy, hasta=hoy) if ve_solicitudes else None,
        "recientes": solicitudes_todas[:5] if solicitudes_todas is not None else None,
    }
    return render_template("inicio.html", user=user, **datos)


# donantes: CU-01 a CU-04
def filtros_donantes():
    return {campo: request.args.get(campo, "").strip() for campo in ("cedula", "tipo_sanguineo", "estado")}


@app.route("/app/donantes", methods=["GET", "POST"])
@login_required
@requiere_rol("donantes")
def donantes(user, token):
    nuevo = {}
    if request.method == "POST" and not puede(user, "editar_donantes"):
        abort(403)
    if request.method == "POST":
        campos = ("nombre", "apellido", "cedula", "fecha_nacimiento", "sexo", "tipo_sanguineo",
                  "telefono", "correo", "direccion")
        nuevo = {campo: request.form.get(campo, "").strip() for campo in campos}
        creado = enviar("/donantes", "POST", token, json=nuevo)
        if creado:
            flash(f"Donante registrado con el ID {creado['id_donante']}.", "success")
            # redirect despues del POST evita duplicados al recargar la pagina
            return redirect(url_for("donante", id=creado["id_donante"]))
    filtros = filtros_donantes()
    rows = buscar("/donantes", token, **filtros)
    return render_template("donantes.html", user=user, rows=rows, filtros=filtros,
                           seleccionado=None, nuevo=nuevo,
                           mostrar_nuevo=puede(user, "editar_donantes")
                           and (request.method == "POST" or request.args.get("nuevo") == "1"))


@app.get("/app/donantes/<int:id>")
@login_required
@requiere_rol("donantes")
def donante(user, token, id):
    filtros = filtros_donantes()
    rows = buscar("/donantes", token, **filtros)
    seleccionado = call_api(f"/donantes/{id}", token=token)
    donaciones = call_api(f"/donantes/{id}/donaciones", token=token)
    return render_template("donantes.html", user=user, rows=rows, filtros=filtros,
                           seleccionado=seleccionado, donaciones=donaciones, nuevo={}, mostrar_nuevo=False)


@app.post("/app/donantes/<int:id>/actualizar")
@login_required
@requiere_rol("editar_donantes")
def actualizar_donante(user, token, id):
    actual = call_api(f"/donantes/{id}", token=token)
    # se envian solo los campos que cambiaron
    cambios = {}
    for campo in ("telefono", "correo", "direccion", "estado", "tipo_sanguineo"):
        valor = request.form.get(campo, "").strip()
        if valor and valor != actual[campo]:
            cambios[campo] = valor
    if not cambios:
        flash("No hay cambios para guardar.", "error")
    else:
        enviar(f"/donantes/{id}", "PUT", token, json=cambios, exito="Datos del donante actualizados.")
    return redirect(url_for("donante", id=id))


@app.post("/app/donantes/<int:id>/donaciones")
@login_required
@requiere_rol("editar_donantes")
def registrar_donacion(user, token, id):
    datos = {
        "fecha_donacion": request.form.get("fecha_donacion") or date.today().isoformat(),
        "numero_constancia": request.form.get("numero_constancia", "").strip(),
        "observaciones": request.form.get("observaciones", "").strip() or None,
    }
    donacion = enviar(f"/donantes/{id}/donaciones", "POST", token, json=datos)
    if donacion and donacion["id_movimiento"]:
        flash(f"Donación {donacion['numero_constancia']} registrada. Se sumó 1 unidad al inventario.", "success")
    elif donacion:
        # el inventario no respondio: la donacion quedo guardada pero falta sumar la unidad
        flash(f"Donación {donacion['numero_constancia']} registrada, pero el inventario no respondió. "
              "Quedó pendiente; use «Sumar al inventario» en el historial más tarde.", "error")
    return redirect(url_for("donante", id=id))


@app.post("/app/donantes/<int:id>/donaciones/<int:id_donacion>/reintentar")
@login_required
@requiere_rol("editar_donantes")
def reintentar_donacion(user, token, id, id_donacion):
    enviar(f"/donantes/{id}/donaciones/{id_donacion}/reintentar", "POST", token,
           exito="Se sumó la unidad al inventario.")
    return redirect(url_for("donante", id=id))


# descarga de la lista de donantes en CSV (se abre en Excel)
@app.get("/app/donantes/descargar")
@login_required
@requiere_rol("donantes")
def descargar_donantes(user, token):
    rows = buscar("/donantes", token, **filtros_donantes())
    salida = io.StringIO()
    escritor = csv.writer(salida)
    columnas = ["id_donante", "cedula", "nombre", "apellido", "fecha_nacimiento", "sexo",
                "tipo_sanguineo", "telefono", "correo", "direccion", "estado"]
    escritor.writerow(columnas)
    for fila in rows:
        escritor.writerow([fila[c] for c in columnas])
    # el BOM hace que Excel reconozca las tildes
    return Response("﻿" + salida.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=donantes-{date.today()}.csv"})


# inventario: CU-05 a CU-07
@app.get("/app/inventario")
@login_required
@requiere_rol("inventario")
def inventario(user, token):
    filtros = {campo: request.args.get(campo, "").strip() for campo in ("tipo_sanguineo", "motivo", "desde", "hasta")}
    existencias = call_api("/inventario", token=token)
    try:
        movimientos = call_api("/inventario/movimientos", token=token,
                               params={**{c: v for c, v in filtros.items() if v}, "limit": 50})
    except APIError as error:
        # un filtro invalido (por ejemplo fechas al reves) se avisa en la misma pagina
        if error.status not in (400, 422):
            raise
        flash(str(error), "error")
        movimientos = []
    return render_template("inventario.html", user=user, existencias=existencias,
                           movimientos=movimientos, filtros=filtros)


# descarte de unidades vencidas o dañadas. Las entradas llegan solas con cada donacion
# y las salidas por solicitud con cada solicitud aprobada
@app.post("/app/inventario/salida")
@login_required
@requiere_rol("descartar")
def registrar_salida(user, token):
    tipo = request.form.get("tipo_sanguineo")
    cantidad = request.form.get("cantidad", type=int) or 0
    datos = {"motivo": "Descarte", "detalles": [{"tipo_sanguineo": tipo, "cantidad": cantidad}]}
    texto = "1 unidad" if cantidad == 1 else f"{cantidad} unidades"
    enviar("/inventario/salidas", "POST", token, json=datos, exito=f"Se descartaron {texto} de {tipo}.")
    return redirect(url_for("inventario"))


@app.post("/app/inventario/minimo")
@login_required
@requiere_rol("nivel_minimo")
def cambiar_minimo(user, token):
    tipo = request.form.get("tipo_sanguineo", "")
    if tipo not in TIPOS:
        abort(400)
    nivel = request.form.get("nivel_minimo", type=int)
    if enviar(f"/inventario/{tipo.replace('+', '%2B')}/nivel-minimo", "PUT", token,
              json={"nivel_minimo": nivel}):
        # el inventario guarda el aviso y lo reenvia solo, pero si alertas esta apagado
        # las alertas no cambian hasta que vuelva
        try:
            call_api("/alertas/salud")
            flash(f"Nivel mínimo de {tipo} actualizado a {nivel}.", "success")
        except APIError:
            flash(f"Nivel mínimo de {tipo} actualizado a {nivel}. El servicio de alertas no responde: "
                  "las alertas se actualizarán cuando vuelva a funcionar.", "error")
    return redirect(url_for("inventario"))


# solicitudes: CU-08, CU-09 y CU-12
def filtros_solicitudes():
    return {campo: request.args.get(campo, "").strip() for campo in ("estado", "prioridad", "desde", "hasta")}


def pagina_solicitudes(user, token, seleccionada=None, nueva=None, mostrar_nueva=False):
    filtros = filtros_solicitudes()
    rows = buscar("/solicitudes", token, **filtros)
    todas = rows if not any(filtros.values()) else all_pages("/solicitudes", token)
    conteo = {estado: sum(1 for s in todas if s["estado"] == estado)
              for estado in ("Pendiente", "Aprobada", "Rechazada", "Cancelada")}
    return render_template("solicitudes.html", user=user, rows=rows, filtros=filtros, conteo=conteo,
                           seleccionada=seleccionada, nueva=nueva or {}, mostrar_nueva=mostrar_nueva,
                           pacientes=pacientes_anteriores(todas))


def pacientes_anteriores(solicitudes):
    """Pacientes que ya tuvieron una solicitud, para elegirlos en el formulario.
    No hay tabla de pacientes: se toman de las solicitudes y, si un nombre se repite,
    queda la solicitud mas reciente (su tipo de sangre y su solicitante)."""
    pacientes = {}
    for s in sorted(solicitudes, key=lambda s: s["fecha_solicitud"]):
        pacientes[s["nombre_receptor"].strip().lower()] = s
    return sorted(pacientes.values(), key=lambda s: s["nombre_receptor"].lower())


@app.route("/app/solicitudes", methods=["GET", "POST"])
@login_required
@requiere_rol("solicitudes")
def solicitudes(user, token):
    if request.method == "POST" and not puede(user, "editar_solicitudes"):
        abort(403)
    if request.method == "POST":
        nueva = {campo: request.form.get(campo, "").strip()
                 for campo in ("nombre_receptor", "tipo_sanguineo_receptor", "prioridad", "solicitante")}
        nueva["cantidad_unidades"] = request.form.get("cantidad_unidades", type=int) or 0
        creada = enviar("/solicitudes", "POST", token, json=nueva,
                        exito="Solicitud registrada: queda pendiente hasta que el banco la apruebe.")
        if creada:
            return redirect(url_for("solicitud", id=creada["id_solicitud"]))
        return pagina_solicitudes(user, token, nueva=nueva, mostrar_nueva=True)
    return pagina_solicitudes(user, token, mostrar_nueva=puede(user, "editar_solicitudes")
                              and request.args.get("nueva") == "1")


@app.get("/app/solicitudes/<int:id>")
@login_required
@requiere_rol("solicitudes")
def solicitud(user, token, id):
    return pagina_solicitudes(user, token, seleccionada=call_api(f"/solicitudes/{id}", token=token))


@app.post("/app/solicitudes/<int:id>/aprobar")
@login_required
@requiere_rol("resolver_solicitudes")
def aprobar_solicitud(user, token, id):
    s = enviar(f"/solicitudes/{id}/aprobar", "POST", token)
    if s and s["estado"] == "Aprobada":
        flash("Solicitud aprobada: las unidades se descontaron del inventario.", "success")
    elif s:
        flash(f"No se aprobó: {s.get('observacion') or 'sigue pendiente.'}", "error")
    return redirect(url_for("solicitud", id=id))


@app.post("/app/solicitudes/<int:id>/rechazar")
@login_required
@requiere_rol("resolver_solicitudes")
def rechazar_solicitud(user, token, id):
    enviar(f"/solicitudes/{id}/rechazar", "POST", token,
           json={"motivo": request.form.get("motivo", "").strip()}, exito="Solicitud rechazada.")
    return redirect(url_for("solicitud", id=id))


@app.post("/app/solicitudes/<int:id>/cancelar")
@login_required
@requiere_rol("editar_solicitudes")
def cancelar_solicitud(user, token, id):
    enviar(f"/solicitudes/{id}/cancelar", "PATCH", token, exito="Solicitud cancelada.")
    return redirect(url_for("solicitud", id=id))


# alertas: CU-10 y CU-11
ESTADOS_ALERTA = ["Activa", "Atendida", "Resuelta"]


@app.get("/app/alertas")
@login_required
@requiere_rol("alertas")
def alertas(user, token):
    tipo = request.args.get("tipo_sanguineo", "")
    estado = request.args.get("estado", "")
    if estado not in ESTADOS_ALERTA:
        estado = ""
    rows = buscar("/alertas", token, solo_abiertas="false", tipo_sanguineo=tipo)
    if estado:
        rows = [a for a in rows if a["estado"] == estado]
    # primero lo que falta atender; dentro de cada estado siguen de la mas nueva a la mas vieja
    orden = {"Activa": 0, "Atendida": 1, "Resuelta": 2}
    rows.sort(key=lambda a: orden.get(a["estado"], 3))
    return render_template("alertas.html", user=user, rows=rows, tipo=tipo,
                           estado=estado, ESTADOS_ALERTA=ESTADOS_ALERTA)


@app.post("/app/alertas/<int:id>/atender")
@login_required
@requiere_rol("alertas")
def atender_alerta(user, token, id):
    enviar(f"/alertas/{id}/atender", "PATCH", token,
           json={"observacion": request.form.get("observacion", "").strip()},
           exito=f"Alerta {id} marcada como atendida.")
    # se vuelve con los mismos filtros que tenia puestos
    return redirect(url_for("alertas", tipo_sanguineo=request.form.get("tipo_sanguineo") or None,
                            estado=request.form.get("estado") or None))


# estado de los servicios y enlaces a Swagger
@app.get("/app/acerca")
@login_required
def acerca(user, token):
    estado = {}
    for servicio in (SERVICIOS if puede(user, "estado") else []):
        try:
            call_api(f"/{servicio}/salud")
            estado[servicio] = True
        except APIError:
            estado[servicio] = False
    return render_template("acerca.html", user=user, estado=estado)


if __name__ == "__main__":
    # servidor de desarrollo; en Docker se usa gunicorn
    app.run(host="127.0.0.1", port=5000)
