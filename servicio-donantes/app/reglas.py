# Reglas del donante separadas de las rutas, asi se pueden probar solas con pytest.

from datetime import date, timedelta

# RN-03 y RN-04
EDAD_MINIMA = 18
EDAD_MAXIMA = 65
DIAS_ENTRE_DONACIONES = 90


def calcular_edad(fecha_nacimiento: date, fecha_referencia: date) -> int:
    edad = fecha_referencia.year - fecha_nacimiento.year
    # si en esa fecha todavia no cumple años se resta uno
    if (fecha_referencia.month, fecha_referencia.day) < (fecha_nacimiento.month, fecha_nacimiento.day):
        edad -= 1
    return edad


def edad_permitida(edad: int) -> bool:
    return EDAD_MINIMA <= edad <= EDAD_MAXIMA


def proxima_fecha_para_donar(ultima_donacion: date) -> date:
    return ultima_donacion + timedelta(days=DIAS_ENTRE_DONACIONES)
