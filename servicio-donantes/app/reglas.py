"""Reglas de negocio del servicio de donantes (Tarea 2, sección 4).

Se separan en un archivo propio para que sean fáciles de encontrar,
probar y explicar.
"""

from datetime import date, timedelta

EDAD_MINIMA = 18                 # RN-03
EDAD_MAXIMA = 65                 # RN-03
DIAS_ENTRE_DONACIONES = 90       # RN-04


def calcular_edad(fecha_nacimiento: date, fecha_referencia: date) -> int:
    """Edad cumplida en la fecha de referencia."""
    edad = fecha_referencia.year - fecha_nacimiento.year
    # Si todavía no ha llegado su cumpleaños ese año, se resta uno
    if (fecha_referencia.month, fecha_referencia.day) < (fecha_nacimiento.month, fecha_nacimiento.day):
        edad -= 1
    return edad


def edad_permitida(edad: int) -> bool:
    """RN-03: el donante debe tener entre 18 y 65 años."""
    return EDAD_MINIMA <= edad <= EDAD_MAXIMA


def proxima_fecha_para_donar(ultima_donacion: date) -> date:
    """RN-04: fecha a partir de la cual el donante puede volver a donar."""
    return ultima_donacion + timedelta(days=DIAS_ENTRE_DONACIONES)
