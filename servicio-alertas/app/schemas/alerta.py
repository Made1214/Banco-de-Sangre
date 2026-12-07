"""Esquemas Pydantic del servicio de alertas."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

# RN-01: solo los 8 tipos sanguíneos
TipoSanguineo = Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]

# Fecha y hora en la zona horaria del contenedor (TZ=America/Panama en docker-compose.yml).
# PostgreSQL la guarda con zona horaria (TIMESTAMPTZ) y asyncpg la entrega en UTC;
# aquí se convierte para que la respuesta muestre la hora de Panamá (-05:00).
FechaHora = Annotated[datetime, AfterValidator(lambda fecha: fecha.astimezone())]


class EvaluacionCreate(BaseModel):
    """Aviso que envía el inventario después de cada cambio (CU-10)."""
    tipo_sanguineo: TipoSanguineo
    cantidad_disponible: int = Field(ge=0)
    nivel_minimo: int = Field(ge=0)


class AtencionCreate(BaseModel):
    """Observación del administrador sobre las acciones tomadas (RF-21)."""
    observacion: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]


class Alerta(BaseModel):
    """Lo que devuelve la API al consultar una alerta."""
    model_config = ConfigDict(from_attributes=True)
    id_alerta: int
    tipo_sanguineo: str
    cantidad_detectada: int
    nivel_minimo: int
    estado: str
    mensaje: str
    fecha_generacion: FechaHora
    fecha_cierre: FechaHora | None
    observacion: str | None


class ResultadoEvaluacion(BaseModel):
    """Qué hizo el servicio con el aviso recibido."""
    accion: Literal["creada", "actualizada", "resuelta", "sin_cambios"]
    alerta: Alerta | None
