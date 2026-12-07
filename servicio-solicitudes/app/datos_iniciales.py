"""Datos que el servicio carga cada vez que inicia (Tarea 2, sección 7).

La tabla de compatibilidad "se carga al iniciar el servicio con las 27
combinaciones válidas". La tabla la crea postgres/init/sql/solicitudes_db.sql
(vacía); este archivo la llena al arrancar.
"""

import logging

from sqlalchemy.dialects.postgresql import insert

from app.database import database
from app.models.solicitud import compatibilidad

logger = logging.getLogger(__name__)

# RN-08 y RN-09: misma tabla que la Tarea 2 (sección 4).
# Para cada tipo del receptor, los tipos que puede recibir EN ORDEN DE PREFERENCIA:
# primero el mismo tipo y al final O-, por ser donante universal.
TABLA_COMPATIBILIDAD = {
    "O-":  ["O-"],
    "O+":  ["O+", "O-"],
    "A-":  ["A-", "O-"],
    "A+":  ["A+", "A-", "O+", "O-"],
    "B-":  ["B-", "O-"],
    "B+":  ["B+", "B-", "O+", "O-"],
    "AB-": ["AB-", "A-", "B-", "O-"],
    "AB+": ["AB+", "AB-", "A+", "A-", "B+", "B-", "O+", "O-"],
}


def filas_de_compatibilidad() -> list[dict]:
    """Convierte la tabla en filas: el orden de preferencia es la posición (1, 2, 3...)."""
    filas = []
    for receptor, donantes in TABLA_COMPATIBILIDAD.items():
        for orden, donante in enumerate(donantes, start=1):
            filas.append({
                "tipo_receptor": receptor,
                "tipo_donante": donante,
                "orden_preferencia": orden,
            })
    return filas   # 27 combinaciones


async def cargar_compatibilidad() -> None:
    """Inserta las 27 combinaciones. Si ya existen, no las duplica.

    "ON CONFLICT DO NOTHING": si la combinación (receptor, donante) ya está
    en la tabla (llave primaria), PostgreSQL la salta en lugar de dar error.
    Por eso se puede ejecutar en cada arranque sin problema.
    """
    query = insert(compatibilidad).values(filas_de_compatibilidad()).on_conflict_do_nothing()
    await database.execute(query)
    logger.info("Tabla de compatibilidad cargada (27 combinaciones)")
