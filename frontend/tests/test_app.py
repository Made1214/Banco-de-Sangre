"""Pruebas del frontend con la API simulada: no escriben nada en las bases reales."""
import importlib.util
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("FLASK_SECRET_KEY", "clave-solo-para-pruebas-de-32-bytes-o-mas")

spec = importlib.util.spec_from_file_location("frontend_app", Path(__file__).resolve().parents[1] / "app.py")
portal = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = portal
spec.loader.exec_module(portal)

DONANTE = {
    "id_donante": 1, "cedula": "8-1004-668", "nombre": "Ana", "apellido": "<script>x</script>",
    "fecha_nacimiento": "2000-05-10", "sexo": "F", "tipo_sanguineo": "O+", "telefono": "6000-1001",
    "correo": "ana@correo.com", "direccion": "Panamá", "estado": "Activo",
    "fecha_registro": "2026-12-05T10:00:00-05:00", "fecha_actualizacion": "2026-12-05T10:00:00-05:00",
}

DONACION_PENDIENTE = {"id_donacion": 3, "id_donante": 1, "fecha_donacion": "2026-12-05",
                      "numero_constancia": "C-9", "observaciones": None, "id_movimiento": None}


SOLICITUD_PENDIENTE = {
    "id_solicitud": 1, "nombre_receptor": "Luis Pérez", "tipo_sanguineo_receptor": "A+",
    "cantidad_unidades": 2, "prioridad": "Urgente", "solicitante": "Hospital", "estado": "Pendiente",
    "motivo_rechazo": None, "observacion": None, "fecha_solicitud": "2026-12-05T10:00:00-05:00",
    "fecha_resolucion": None, "detalles": [],
}


class FrontendTests(unittest.TestCase):
    def setUp(self):
        portal.app.config["TESTING"] = True
        portal.sessions.clear()
        self.client = portal.app.test_client()
        self.calls = []
        self.roles = ["REGISTRO"]
        self.alertas = []
        self.donaciones = []
        self.solicitudes = []
        self.alertas_apagado = False
        self.donantes_apagado = False
        self.patcher = patch.object(portal, "call_api", side_effect=self.api)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    # respuestas falsas de la API
    def api(self, path, method="GET", token=None, **kwargs):
        self.calls.append((path, method, token, kwargs))
        if path == "/api/auth/login":
            if kwargs["json"]["password"] != "clave-buena":
                raise portal.APIError("Credenciales inválidas o cuenta no disponible", 401)
            return {"access_token": "token-solo-del-servidor", "token_type": "bearer"}
        if path == "/api/auth/me":
            return {"id": "uuid", "username": "prueba", "roles": self.roles}
        if path == "/donantes" and method == "POST":
            if kwargs["json"]["cedula"] == "mala":
                raise portal.APIError("Datos inválidos: cedula - Formato inválido.", 422)
            return {**DONANTE, "id_donante": 7}
        if path == "/donantes" and self.donantes_apagado:
            raise portal.APIError("La API devolvió una respuesta inválida.", 502)
        if path == "/donantes":
            return [DONANTE]
        if path == "/donantes/1" and method == "PUT":
            return DONANTE
        if path == "/donantes/1":
            return DONANTE
        if path == "/donantes/1/donaciones" and method == "POST":
            # el inventario no respondio: la donacion queda sin movimiento
            return {**DONACION_PENDIENTE, **kwargs["json"]}
        if path == "/donantes/1/donaciones":
            return self.donaciones
        if path == "/donantes/1/donaciones/3/reintentar":
            return {**DONACION_PENDIENTE, "id_movimiento": 40}
        if path == "/donantes/999":
            raise portal.APIError("Donante no encontrado", 404)
        if path == "/inventario/movimientos" and kwargs["params"].get("desde") == "2026-12-05":
            raise portal.APIError("La fecha «Desde» no puede ser posterior a la fecha «Hasta».", 400)
        if path == "/inventario/salidas":
            return []
        if path == "/alertas/5/atender":
            return {}
        if path == "/alertas":
            return self.alertas
        if path == "/inventario":
            return [{"tipo_sanguineo": t, "cantidad_disponible": 3, "nivel_minimo": 10,
                     "fecha_actualizacion": "2026-12-05T10:00:00-05:00"} for t in portal.TIPOS]
        if path == "/solicitudes" and method == "GET":
            return self.solicitudes
        if path == "/solicitudes/1":
            return SOLICITUD_PENDIENTE
        if path == "/solicitudes/1/aprobar":
            return {**SOLICITUD_PENDIENTE, "observacion": "En espera de existencias: faltan 1 unidad."}
        if path == "/solicitudes/1/rechazar":
            return {**SOLICITUD_PENDIENTE, "estado": "Rechazada", "motivo_rechazo": kwargs["json"]["motivo"]}
        if path in ("/alertas", "/solicitudes", "/inventario/movimientos"):
            return []
        if path.endswith("/nivel-minimo") and method == "PUT":
            return {"tipo_sanguineo": "B+", "nivel_minimo": kwargs["json"]["nivel_minimo"]}
        if path == "/alertas/salud" and self.alertas_apagado:
            raise portal.APIError("La API devolvió una respuesta inválida.", 502)
        if path.endswith("/salud"):
            return {"estado": "activo"}
        raise AssertionError(f"ruta no simulada: {method} {path}")

    def csrf(self):
        with self.client.session_transaction() as state:
            return state["csrf"]

    def login(self):
        self.client.get("/app/")
        return self.client.post("/app/", data={"csrf": self.csrf(), "username": "prueba", "password": "clave-buena"})

    def escrituras(self):
        return [c for c in self.calls if c[1] in ("POST", "PUT", "PATCH") and not c[0].startswith("/api/auth")]

    def test_sin_sesion_y_sin_csrf(self):
        self.assertEqual(self.client.get("/app/inicio").status_code, 302)
        self.assertEqual(self.client.get("/app/donantes").status_code, 302)
        self.assertEqual(self.client.post("/app/", data={"username": "a", "password": "b"}).status_code, 400)
        self.assertFalse(self.calls)

    def test_login_e_inicio_sin_mostrar_el_token(self):
        self.assertEqual(self.login().status_code, 302)
        html = self.client.get("/app/inicio").get_data(as_text=True)
        self.assertIn("Unidades disponibles", html)
        self.assertNotIn("token-solo-del-servidor", html)

    def test_jinja_escapa_los_datos(self):
        self.login()
        html = self.client.get("/app/donantes").get_data(as_text=True)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>x</script>", html)

    def test_menu_y_permisos_por_rol(self):
        self.login()
        html = self.client.get("/app/inicio").get_data(as_text=True)
        self.assertIn('href="/app/donantes"', html)
        self.assertNotIn('href="/app/alertas"', html)
        self.assertEqual(self.client.get("/app/alertas").status_code, 403)
        # registro ve las solicitudes para aprobarlas, pero no las registra
        self.assertNotIn("Nueva solicitud", self.client.get("/app/solicitudes").get_data(as_text=True))

    def test_crear_donante_y_redirigir(self):
        self.login()
        datos = {"csrf": self.csrf(), "nombre": " Ana ", "apellido": "Paz", "cedula": "8-1-1",
                 "fecha_nacimiento": "2000-01-01", "sexo": "F", "tipo_sanguineo": "O+",
                 "telefono": "6000-1001", "correo": "ana@correo.com", "direccion": "Panamá"}
        respuesta = self.client.post("/app/donantes", data=datos)
        self.assertEqual(respuesta.status_code, 302)
        self.assertTrue(respuesta.headers["Location"].endswith("/app/donantes/7"))
        escritas = self.escrituras()
        self.assertEqual(len(escritas), 1)
        self.assertEqual(escritas[0][3]["json"]["nombre"], "Ana")
        self.assertEqual(escritas[0][2], "token-solo-del-servidor")

    def test_error_de_validacion_se_muestra(self):
        self.login()
        respuesta = self.client.post("/app/donantes", data={"csrf": self.csrf(), "cedula": "mala"})
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("Formato inválido", respuesta.get_data(as_text=True))

    def test_actualizar_envia_solo_lo_que_cambio(self):
        self.login()
        self.client.post("/app/donantes/1/actualizar", data={
            "csrf": self.csrf(), "telefono": "6999-0000", "correo": DONANTE["correo"],
            "direccion": DONANTE["direccion"], "estado": "Activo", "tipo_sanguineo": "O+"})
        self.assertEqual(self.escrituras()[0][3]["json"], {"telefono": "6999-0000"})

    def test_donacion_pendiente_y_reintento(self):
        self.login()
        respuesta = self.client.post("/app/donantes/1/donaciones", data={
            "csrf": self.csrf(), "numero_constancia": "C-9"}, follow_redirects=True)
        self.assertIn("Quedó pendiente", respuesta.get_data(as_text=True))

        self.donaciones = [DONACION_PENDIENTE]
        html = self.client.get("/app/donantes/1").get_data(as_text=True)
        self.assertIn("Sumar al inventario", html)

        respuesta = self.client.post("/app/donantes/1/donaciones/3/reintentar",
                                     data={"csrf": self.csrf()}, follow_redirects=True)
        self.assertIn("Se sumó la unidad al inventario", respuesta.get_data(as_text=True))

    def test_descargar_csv(self):
        self.login()
        respuesta = self.client.get("/app/donantes/descargar")
        self.assertEqual(respuesta.mimetype, "text/csv")
        self.assertIn("cedula,nombre", respuesta.get_data(as_text=True))

    def test_login_malo_y_cerrar_sesion(self):
        self.client.get("/app/")
        respuesta = self.client.post("/app/", data={"csrf": self.csrf(), "username": "prueba", "password": "mala"})
        self.assertEqual(respuesta.status_code, 401)
        self.login()
        self.assertEqual(self.client.post("/app/logout", data={"csrf": self.csrf()}).status_code, 302)
        self.assertFalse(portal.sessions)
        self.assertEqual(self.client.get("/app/inicio").status_code, 302)

    def test_token_vencido_y_api_caida(self):
        self.login()
        with patch.object(portal, "call_api", side_effect=portal.APIError("Token vencido", 401)):
            self.assertEqual(self.client.get("/app/inicio").status_code, 302)
        self.assertFalse(portal.sessions)
        self.login()
        with patch.object(portal, "call_api", side_effect=portal.APIError("API apagada")):
            respuesta = self.client.get("/app/donantes")
            self.assertEqual(respuesta.status_code, 503)
            self.assertIn("API apagada", respuesta.get_data(as_text=True))

    def test_inicio_dice_que_servicio_no_responde(self):
        self.login()
        self.donantes_apagado = True
        html = self.client.get("/app/inicio").get_data(as_text=True)
        self.assertIn("El servicio de donantes no responde", html)
        self.assertNotIn("El servicio de inventario no responde", html)

    def test_cada_rol_entra_a_sus_paginas(self):
        for roles, paginas in [(["REGISTRO"], ["/app/inicio", "/app/donantes", "/app/donantes/1", "/app/inventario", "/app/solicitudes", "/app/acerca"]),
                               (["ADMIN"], ["/app/inicio", "/app/donantes", "/app/inventario", "/app/solicitudes",
                                            "/app/alertas", "/app/acerca"]),
                               (["SOLICITANTE"], ["/app/inicio", "/app/solicitudes"])]:
            self.roles = roles
            self.login()
            for pagina in paginas:
                with self.subTest(rol=roles[0], pagina=pagina):
                    self.assertEqual(self.client.get(pagina).status_code, 200)


    def test_administrador_ve_todo_el_menu(self):
        self.roles = ["ADMIN"]
        self.login()
        html = self.client.get("/app/inicio").get_data(as_text=True)
        for seccion in ("donantes", "inventario", "solicitudes", "alertas"):
            self.assertIn(f'href="/app/{seccion}"', html)
        self.assertIn("Alertas sin atender", html)
        self.assertIn("Solicitudes de hoy", html)

    def test_administrador_tambien_registra(self):
        self.roles = ["ADMIN"]
        self.login()
        html = self.client.get("/app/donantes/1").get_data(as_text=True)
        self.assertIn("Nuevo donante", html)
        self.assertIn("Registrar donación", html)
        self.assertIn("Nueva solicitud", self.client.get("/app/solicitudes").get_data(as_text=True))
        self.assertIn("Descartar unidades", self.client.get("/app/inventario").get_data(as_text=True))
        respuesta = self.client.post("/app/inventario/salida", data={
            "csrf": self.csrf(), "tipo_sanguineo": "O+", "cantidad": "1", "motivo": "Descarte"})
        self.assertNotEqual(respuesta.status_code, 403)
        self.assertIn("/inventario/salidas", [c[0] for c in self.escrituras()])

    def test_nueva_solicitud_sugiere_pacientes_anteriores(self):
        base = {"cantidad_unidades": 1, "prioridad": "Normal", "estado": "Aprobada",
                "motivo_rechazo": None, "fecha_resolucion": None}
        self.solicitudes = [
            {**base, "id_solicitud": 1, "nombre_receptor": "Luis Pérez", "tipo_sanguineo_receptor": "A+",
             "solicitante": "Hospital Santo Tomás", "fecha_solicitud": "2026-12-01T10:00:00-05:00"},
            {**base, "id_solicitud": 2, "nombre_receptor": "luis pérez ", "tipo_sanguineo_receptor": "A+",
             "solicitante": "Hospital del Niño", "fecha_solicitud": "2026-12-03T10:00:00-05:00"},
        ]
        self.roles = ["SOLICITANTE"]
        self.login()
        html = self.client.get("/app/solicitudes?nueva=1").get_data(as_text=True)
        self.assertIn('<datalist id="pacientes">', html)
        # el nombre repetido sale una sola vez, con el solicitante de la solicitud mas reciente
        self.assertEqual(html.count('data-tipo="A+"'), 1)
        self.assertIn('data-solicitante="Hospital del Niño"', html)

    def test_registro_aprueba_o_rechaza_y_el_solicitante_cancela(self):
        self.login()
        html = self.client.get("/app/solicitudes/1").get_data(as_text=True)
        self.assertIn("Aprobar y asignar unidades", html)
        self.assertNotIn("Cancelar solicitud", html)
        respuesta = self.client.post("/app/solicitudes/1/aprobar", data={"csrf": self.csrf()}, follow_redirects=True)
        self.assertIn("faltan 1 unidad", respuesta.get_data(as_text=True))
        self.client.post("/app/solicitudes/1/rechazar", data={"csrf": self.csrf(), "motivo": "Sin personal"})
        self.assertIn(("/solicitudes/1/rechazar", "POST"), [(c[0], c[1]) for c in self.escrituras()])
        self.assertEqual(self.client.post("/app/solicitudes/1/cancelar", data={"csrf": self.csrf()}).status_code, 403)

        self.roles = ["SOLICITANTE"]
        self.login()
        html = self.client.get("/app/solicitudes/1").get_data(as_text=True)
        self.assertIn("Cancelar solicitud", html)
        self.assertNotIn("Aprobar y asignar unidades", html)
        self.assertEqual(self.client.post("/app/solicitudes/1/aprobar", data={"csrf": self.csrf()}).status_code, 403)

    def test_registro_no_cambia_el_minimo(self):
        self.login()
        respuesta = self.client.post("/app/inventario/minimo", data={"csrf": self.csrf(), "tipo_sanguineo": "O+", "nivel_minimo": "5"})
        self.assertEqual(respuesta.status_code, 403)
        self.assertFalse(self.escrituras())

    def test_minimo_avisa_si_alertas_esta_apagado(self):
        self.roles = ["ADMIN"]
        self.login()
        datos = {"csrf": self.csrf(), "tipo_sanguineo": "B+", "nivel_minimo": "0"}
        html = self.client.post("/app/inventario/minimo", data=datos, follow_redirects=True).get_data(as_text=True)
        self.assertIn("Nivel mínimo de B+ actualizado a 0.", html)
        self.assertNotIn("alertas no responde", html)

        self.alertas_apagado = True
        html = self.client.post("/app/inventario/minimo", data=datos, follow_redirects=True).get_data(as_text=True)
        self.assertIn("El servicio de alertas no responde", html)

    def test_paginas_de_error_en_espanol(self):
        self.login()
        respuesta = self.client.get("/app/no-existe")
        self.assertEqual(respuesta.status_code, 404)
        self.assertIn("Página no encontrada", respuesta.get_data(as_text=True))
        respuesta = self.client.get("/app/donantes/999")
        self.assertEqual(respuesta.status_code, 404)
        self.assertIn("Donante no encontrado", respuesta.get_data(as_text=True))

    def test_filtro_invalido_avisa_en_la_misma_pagina(self):
        self.login()
        respuesta = self.client.get("/app/inventario?desde=2026-12-05&hasta=2026-12-01")
        self.assertEqual(respuesta.status_code, 200)
        html = respuesta.get_data(as_text=True)
        self.assertIn("no puede ser posterior", html)
        self.assertIn("Descartar unidades", html)

    def test_el_personal_solo_registra_descartes(self):
        self.login()
        self.client.post("/app/inventario/salida", data={
            "csrf": self.csrf(), "tipo_sanguineo": "A+", "cantidad": "2", "motivo": "Solicitud"})
        self.assertEqual(self.escrituras()[0][3]["json"]["motivo"], "Descarte")
        self.assertEqual(self.client.post("/app/inventario/entrada", data={"csrf": self.csrf()}).status_code, 404)

    def test_atender_alerta_conserva_el_filtro(self):
        self.roles = ["ADMIN"]
        self.login()
        respuesta = self.client.post("/app/alertas/5/atender", data={
            "csrf": self.csrf(), "observacion": "Se pidió reposición", "tipo_sanguineo": "A-",
            "estado": "Activa"})
        self.assertIn("estado=Activa", respuesta.headers["Location"])
        self.assertIn("tipo_sanguineo=A-", respuesta.headers["Location"])

    def test_alertas_filtradas_por_estado(self):
        def alerta(id_alerta, estado):
            return {"id_alerta": id_alerta, "tipo_sanguineo": "O+", "estado": estado,
                    "cantidad_detectada": 12, "nivel_minimo": 10, "mensaje": "", "observacion": None,
                    "fecha_generacion": "2026-12-05T10:00:00-05:00",
                    "fecha_cierre": "2026-12-06T10:00:00-05:00" if estado == "Resuelta" else None}
        self.alertas = [alerta(1, "Resuelta"), alerta(2, "Activa"), alerta(3, "Atendida")]
        self.roles = ["ADMIN"]
        self.login()
        todas = self.client.get("/app/alertas").get_data(as_text=True)
        # salen todas y la activa va primero
        self.assertLess(todas.index("Alerta #2"), todas.index("Alerta #3"))
        self.assertLess(todas.index("Alerta #3"), todas.index("Alerta #1"))
        resueltas = self.client.get("/app/alertas?estado=Resuelta").get_data(as_text=True)
        self.assertIn("Alerta #1", resueltas)
        self.assertNotIn("Alerta #2", resueltas)

    def test_login_permite_ver_la_contrasena(self):
        html = self.client.get("/app/").get_data(as_text=True)
        self.assertIn("Mostrar contraseña", html)
        self.assertNotIn("CU-", html)


if __name__ == "__main__":
    unittest.main()
