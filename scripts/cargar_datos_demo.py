"""Carga datos de demostración usando la propia API (a través del gateway).

Por cada tipo sanguíneo registra varios donantes y una donación de cada uno.
Así el inventario se llena por el flujo real: donante -> donación -> entrada
en el inventario (1 unidad, RN-07) -> aviso al servicio de alertas.

Uso (con el sistema levantado):
    python3 scripts/cargar_datos_demo.py                          # 3 unidades por tipo
    python3 scripts/cargar_datos_demo.py http://localhost:8080 5  # otro puerto, 5 por tipo

Solo usa la librería estándar de Python (no hay que instalar nada).
Se puede ejecutar varias veces: si un donante ya existe, lo reutiliza.
"""

import json
import sys
import urllib.error
import urllib.request

TIPOS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]


def llamar(metodo: str, url: str, datos: dict | None = None) -> tuple[int, object]:
    """Hace una petición HTTP con JSON y devuelve (código, respuesta)."""
    cuerpo = json.dumps(datos).encode() if datos is not None else None
    peticion = urllib.request.Request(
        url, data=cuerpo, method=metodo, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(peticion, timeout=10) as respuesta:
            return respuesta.status, json.loads(respuesta.read())
    except urllib.error.HTTPError as error:   # 4xx o 5xx: se devuelve igual para revisarlo
        return error.code, json.loads(error.read() or b"{}")


def main() -> None:
    base = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost"
    por_tipo = int(sys.argv[2]) if len(sys.argv) > 2 else 3

    for i, tipo in enumerate(TIPOS):
        for n in range(1, por_tipo + 1):
            cedula = f"9-{900 + i}-{n}"   # cédulas inventadas, una por donante
            codigo, donante = llamar("POST", f"{base}/donantes", {
                "cedula": cedula,
                "nombre": "Donante",
                "apellido": f"Demo {tipo} {n}",
                "fecha_nacimiento": "1995-03-15",
                "sexo": "F" if n % 2 else "M",
                "tipo_sanguineo": tipo,
                "telefono": f"6000-{i}{n:03d}",
                "correo": f"demo{i}{n}@correo.com",
                "direccion": "Ciudad de Panamá",
            })
            if codigo == 409:   # ya existía: se busca por cédula
                _, encontrados = llamar("GET", f"{base}/donantes?cedula={cedula}")
                donante = encontrados[0]
            elif codigo != 201:
                print(f"  Error al registrar {cedula}: {codigo} {donante}")
                continue

            codigo, donacion = llamar(
                "POST", f"{base}/donantes/{donante['id_donante']}/donaciones",
                {"numero_constancia": f"DEMO-{i}{n:03d}"},
            )
            estado = "donó 1 unidad" if codigo == 201 else f"no donó ({donacion.get('detail')})"
            print(f"{tipo:>3}  {cedula:<10} {estado}")

    print("\nExistencias actuales:")
    _, existencias = llamar("GET", f"{base}/inventario")
    for e in existencias:
        print(f"  {e['tipo_sanguineo']:>3}: {e['cantidad_disponible']} (mínimo {e['nivel_minimo']})")


if __name__ == "__main__":
    main()
