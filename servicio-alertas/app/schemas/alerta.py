# Lo que recibe y devuelve la API. Pydantic valida los datos antes de llegar a la ruta.

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

TipoSanguineo = Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]

FechaHora = Annotated[datetime, AfterValidator(lambda fecha: fecha.astimezone())]


# lo que envia el inventario despues de cada movimiento o cambio de minimo
class EvaluacionCreate(BaseModel):
    tipo_sanguineo: TipoSanguineo
    cantidad_disponible: int = Field(ge=0)
    nivel_minimo: int = Field(ge=0)


class AtencionCreate(BaseModel):
    observacion: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]


class Alerta(BaseModel):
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


# respuesta de /evaluar: que se hizo con la alerta
class ResultadoEvaluacion(BaseModel):
    accion: Literal["creada", "actualizada", "resuelta", "sin_cambios"]
    alerta: Alerta | None
