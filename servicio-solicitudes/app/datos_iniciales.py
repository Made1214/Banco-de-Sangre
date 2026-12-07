# Datos que el servicio carga al arrancar.

import logging

from sqlalchemy.dialects.postgresql import insert

from app.database import database
from app.models.solicitud import compatibilidad

logger = logging.getLogger(__name__)

# tabla de compatibilidad de globulos rojos (RN-08); cada lista va en orden de preferencia (RN-09)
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
    filas = []
    for receptor, donantes in TABLA_COMPATIBILIDAD.items():
        for orden, donante in enumerate(donantes, start=1):
            filas.append({
                "tipo_receptor": receptor,
                "tipo_donante": donante,
                "orden_preferencia": orden,
            })
    return filas


async def cargar_compatibilidad() -> None:
    # on_conflict_do_nothing para no duplicar filas cada vez que arranca el servicio
    query = insert(compatibilidad).values(filas_de_compatibilidad()).on_conflict_do_nothing()
    await database.execute(query)
    logger.info("Tabla de compatibilidad cargada (27 combinaciones)")


# las bases creadas antes de que existiera la columna «observacion» la reciben al arrancar,
# asi no hace falta borrar los datos con «docker compose down -v»
async def actualizar_tablas() -> None:
    await database.execute("ALTER TABLE solicitud ADD COLUMN IF NOT EXISTS observacion VARCHAR(200)")
