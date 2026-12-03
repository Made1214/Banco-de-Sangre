"""Esquemas Pydantic del servicio de solicitudes."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

# RN-01: solo los 8 tipos sanguíneos
TipoSanguineo = Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]

# Fecha y hora en la zona horaria del contenedor (TZ=America/Panama en docker-compose.yml).
# PostgreSQL la guarda con zona horaria (TIMESTAMPTZ) y asyncpg la entrega en UTC;
# aquí se convierte para que la respuesta muestre la hora de Panamá (-05:00).
FechaHora = Annotated[datetime, AfterValidator(lambda fecha: fecha.astimezone())]
Prioridad = Literal["Normal", "Urgente"]
EstadoSolicitud = Literal["Pendiente", "Aprobada", "Rechazada", "Cancelada"]   # RN-12

Texto120 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=120)]


class SolicitudCreate(BaseModel):
    """Datos para registrar una solicitud de sangre (RF-13)."""
    nombre_receptor: Texto120
    tipo_sanguineo_receptor: TipoSanguineo
    cantidad_unidades: int = Field(ge=1, le=100)
    prioridad: Prioridad = "Normal"
    solicitante: Texto120


class DetalleAsignado(BaseModel):
    """Unidades asignadas de un tipo sanguíneo (RF-17)."""
    model_config = ConfigDict(from_attributes=True)
    tipo_sanguineo_asignado: str
    cantidad_asignada: int
    id_movimiento: int | None


class Solicitud(BaseModel):
    """Lo que devuelve la API: la solicitud con sus unidades asignadas."""
    model_config = ConfigDict(from_attributes=True)
    id_solicitud: int
    nombre_receptor: str
    tipo_sanguineo_receptor: str
    cantidad_unidades: int
    prioridad: str
    solicitante: str
    estado: str
    motivo_rechazo: str | None
    fecha_solicitud: FechaHora
    fecha_resolucion: FechaHora | None
    detalles: list[DetalleAsignado] = []
