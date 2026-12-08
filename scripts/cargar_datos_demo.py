# carga los datos para la demostracion usando la api, igual que lo haria la web:
#   - donantes con su historial de donaciones (usuario registro); cada donacion suma
#     una unidad al inventario, asi todos los tipos quedan sobre el minimo de 10
#   - solicitudes pendientes de varios hospitales (usuario solicitante), para
#     aprobarlas, rechazarlas o cancelarlas en vivo
# uso: python scripts/cargar_datos_demo.py [url]
# las contraseñas se toman de CLAVE_REGISTRO y CLAVE_SOLICITANTE o se piden por teclado
import getpass
import json
import os
import sys
import unicodedata
import urllib.error
import urllib.request
from datetime import date, timedelta

# unidades que debe tener cada tipo al terminar; los mas comunes en Panama tienen mas
UNIDADES_POR_TIPO = {
    "O+": 34, "A+": 28, "B+": 24, "O-": 22,
    "A-": 20, "AB+": 20, "B-": 16, "AB-": 13,
}

NOMBRES_F = ["María", "Ana", "Carmen", "Luisa", "Gabriela", "Daniela", "Rosa", "Patricia",
             "Valeria", "Yaritza", "Itzel", "Lourdes", "Melissa", "Karina", "Sofía"]
NOMBRES_M = ["José", "Carlos", "Luis", "Juan", "Ricardo", "Eduardo", "Fernando", "Jorge",
             "Rubén", "Abdiel", "Omar", "Ernesto", "Rolando", "Iván", "Andrés"]
APELLIDOS = ["González", "Rodríguez", "Pérez", "Sánchez", "Castillo", "Herrera", "Batista",
             "Moreno", "Vega", "Ríos", "Samaniego", "Quintero", "De León", "Pinzón", "Cedeño",
             "Barrios", "Jaén", "Montenegro", "Guerra", "Delgado"]
DIRECCIONES = ["Betania, Ciudad de Panamá", "San Francisco, Ciudad de Panamá",
               "Bella Vista, Ciudad de Panamá", "Juan Díaz, Ciudad de Panamá",
               "Pueblo Nuevo, Ciudad de Panamá", "Villa Lucre, San Miguelito",
               "Brisas del Golf, San Miguelito", "Arraiján, Panamá Oeste",
               "La Chorrera, Panamá Oeste", "Sabanitas, Colón", "Penonomé, Coclé",
               "Santiago, Veraguas", "Chitré, Herrera", "Las Tablas, Los Santos", "David, Chiriquí"]
# provincia de la cedula; la mayoria de Panama (8)
PROVINCIAS = ["8", "8", "8", "8", "3", "2", "9", "6", "7", "4"]

# Normal y Urgente; la de AB- urgente deja ese tipo bajo el minimo al aprobarla y
# sale la alerta. La de O- pide mas de lo que hay y queda en espera de existencias
SOLICITUDES = [
    ("María Fernanda Ríos", "AB-", 4, "Urgente", "Hospital Santo Tomás - Urgencias"),
    ("Héctor Julio Aguilar", "O+", 6, "Urgente", "Complejo Hospitalario Dr. Arnulfo Arias Madrid"),
    ("Valentina Cedeño", "A+", 2, "Normal", "Hospital del Niño"),
    ("Roberto Castillo Vega", "B+", 3, "Normal", "Hospital San Miguel Arcángel"),
    ("Ana Lucía Pinzón", "AB+", 2, "Normal", "Hospital Regional de Chiriquí"),
    ("Esteban Moreno", "O-", 25, "Normal", "Hospital Santo Tomás - Quirófano"),
]

# se llena al iniciar sesion y se envia en cada peticion
encabezados = {"Content-Type": "application/json"}


def llamar(metodo: str, url: str, datos: dict | None = None) -> tuple[int, object]:
    cuerpo = json.dumps(datos).encode() if datos is not None else None
    peticion = urllib.request.Request(url, data=cuerpo, method=metodo, headers=encabezados)
    try:
        with urllib.request.urlopen(peticion, timeout=10) as respuesta:
            return respuesta.status, json.loads(respuesta.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read() or b"{}")


def iniciar_sesion(base: str, usuario: str, variable: str) -> None:
    clave = os.environ.get(variable) or getpass.getpass(f"Contraseña del usuario {usuario}: ")
    codigo, sesion = llamar("POST", f"{base}/api/auth/login", {"username": usuario, "password": clave})
    if codigo != 200:
        print(f"No se pudo iniciar sesión como {usuario}: {sesion.get('detail')}")
        sys.exit(1)
    encabezados["Authorization"] = f"Bearer {sesion['access_token']}"


# el correo no lleva tildes ni espacios
def sin_tildes(texto: str) -> str:
    return unicodedata.normalize("NFD", texto).encode("ascii", "ignore").decode().replace(" ", "")


def datos_donante(n: int, tipo: str) -> dict:
    sexo = "F" if n % 2 else "M"
    nombre = (NOMBRES_F if sexo == "F" else NOMBRES_M)[n % 15]
    apellido = APELLIDOS[n % 20]
    # con n // 20 el segundo apellido cambia cada vuelta, asi no se repite el nombre completo
    segundo = APELLIDOS[(n // 20 + n * 7) % 20]
    return {
        "cedula": f"{PROVINCIAS[n % 10]}-{700 + n * 3}-{1000 + n * 37}",
        "nombre": nombre,
        "apellido": f"{apellido} {segundo}",
        # entre 21 y 60 años
        "fecha_nacimiento": date(1966 + (n * 7) % 40, 1 + n % 12, 1 + (n * 5) % 28).isoformat(),
        "sexo": sexo,
        "tipo_sanguineo": tipo,
        "telefono": f"6{(n * 37) % 1000:03d}-{(n * 1301) % 10000:04d}",
        "correo": f"{sin_tildes(nombre).lower()}.{sin_tildes(apellido).lower()}{n}@correo.com",
        "direccion": DIRECCIONES[n % 15],
    }


# uno de cada tres donantes es frecuente y ya habia donado antes (cada 90 dias o mas);
# las fechas van de la mas vieja a la mas nueva porque la api revisa la ultima donacion
def fechas_de_donacion(n: int, frecuente: bool) -> list[date]:
    hoy = date.today()
    reciente = hoy - timedelta(days=n % 45)
    if frecuente:
        return [hoy - timedelta(days=260), hoy - timedelta(days=150), reciente]
    return [reciente]


def cargar_donantes(base: str) -> None:
    n = 0
    for tipo, objetivo in UNIDADES_POR_TIPO.items():
        unidades = 0
        while unidades < objetivo:
            n += 1
            codigo, donante = llamar("POST", f"{base}/donantes", datos_donante(n, tipo))
            if codigo != 201:
                print(f"  Error al registrar el donante {n}: {codigo} {donante}")
                sys.exit(1)

            frecuente = n % 3 == 0 and objetivo - unidades >= 3
            for numero, fecha in enumerate(fechas_de_donacion(n, frecuente), start=1):
                codigo, donacion = llamar(
                    "POST", f"{base}/donantes/{donante['id_donante']}/donaciones",
                    {"fecha_donacion": fecha.isoformat(), "numero_constancia": f"CD-{n:04d}-{numero}"},
                )
                if codigo != 201:
                    print(f"  Error en la donación de {donante['cedula']}: {donacion.get('detail')}")
                    sys.exit(1)
                unidades += 1
        print(f"  {tipo:>3}: {unidades} unidades donadas")
    print(f"  {n} donantes registrados")


def cargar_solicitudes(base: str) -> None:
    for receptor, tipo, cantidad, prioridad, solicitante in SOLICITUDES:
        codigo, solicitud = llamar("POST", f"{base}/solicitudes", {
            "nombre_receptor": receptor,
            "tipo_sanguineo_receptor": tipo,
            "cantidad_unidades": cantidad,
            "prioridad": prioridad,
            "solicitante": solicitante,
        })
        if codigo != 201:
            print(f"  Error en la solicitud de {receptor}: {codigo} {solicitud}")
            sys.exit(1)
        print(f"  #{solicitud['id_solicitud']} {prioridad:<7} {tipo:>3} x{cantidad:<2} {receptor}")


def main() -> None:
    base = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost"

    print("Donantes y donaciones (usuario registro):")
    iniciar_sesion(base, "registro", "CLAVE_REGISTRO")
    cargar_donantes(base)

    print("\nExistencias:")
    _, existencias = llamar("GET", f"{base}/inventario")
    for e in existencias:
        print(f"  {e['tipo_sanguineo']:>3}: {e['cantidad_disponible']} (mínimo {e['nivel_minimo']})")

    print("\nSolicitudes pendientes (usuario solicitante):")
    iniciar_sesion(base, "solicitante", "CLAVE_SOLICITANTE")
    cargar_solicitudes(base)


if __name__ == "__main__":
    main()
