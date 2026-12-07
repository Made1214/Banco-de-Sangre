# Lo que recibe y devuelve la API. Pydantic valida los datos antes de llegar a la ruta.

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

TipoSanguineo = Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]

FechaHora = Annotated[datetime, AfterValidator(lambda fecha: fecha.astimezone())]
Prioridad = Literal["Normal", "Urgente"]
# Pendiente: falta que el inventario la apruebe, o esta en espera (faltan unidades o
#            el inventario no respondio; el motivo va en «observacion»)
# Aprobada:  se asignaron las unidades y se descontaron del inventario
# Rechazada: el banco decidio no atenderla (motivo_rechazo)
# Cancelada: el hospital la retiro porque ya no la necesita
EstadoSolicitud = Literal["Pendiente", "Aprobada", "Rechazada", "Cancelada"]

Texto120 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=120)]


# RF-13: datos de la solicitud; la prioridad es Normal si no se indica
class SolicitudCreate(BaseModel):
    nombre_receptor: Texto120
    tipo_sanguineo_receptor: TipoSanguineo
    cantidad_unidades: int = Field(ge=1, le=100)
    prioridad: Prioridad = "Normal"
    solicitante: Texto120


# RF-18: al rechazar hay que decir por que
class Rechazo(BaseModel):
    motivo: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]


class DetalleAsignado(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    tipo_sanguineo_asignado: str
    cantidad_asignada: int
    id_movimiento: int | None


class Solicitud(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id_solicitud: int
    nombre_receptor: str
    tipo_sanguineo_receptor: str
    cantidad_unidades: int
    prioridad: str
    solicitante: str
    estado: str
    motivo_rechazo: str | None
    observacion: str | None = None
    fecha_solicitud: FechaHora
    fecha_resolucion: FechaHora | None
    detalles: list[DetalleAsignado] = []
