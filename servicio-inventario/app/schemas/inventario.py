# Lo que recibe y devuelve la API. Pydantic valida los datos antes de llegar a la ruta.

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

TipoSanguineo = Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
Motivo = Literal["Donacion", "Solicitud", "Descarte"]

FechaHora = Annotated[datetime, AfterValidator(lambda fecha: fecha.astimezone())]


class Existencia(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    tipo_sanguineo: str
    cantidad_disponible: int
    nivel_minimo: int
    fecha_actualizacion: FechaHora


# RN-15: entero mayor o igual a cero
class NivelMinimoUpdate(BaseModel):
    nivel_minimo: int = Field(ge=0)


# RN-07: cada entrada es de una sola unidad
class EntradaCreate(BaseModel):
    tipo_sanguineo: TipoSanguineo
    cantidad: Literal[1] = 1
    motivo: Literal["Donacion"] = "Donacion"
    referencia_origen: int | None = Field(default=None, ge=1, description="ID de la donación. "
                                          "Si se repite, no se suma otra vez (idempotencia)")


class DetalleSalida(BaseModel):
    tipo_sanguineo: TipoSanguineo
    cantidad: int = Field(ge=1)


# una salida puede llevar varios tipos sanguineos (RF-09)
class SalidaCreate(BaseModel):
    motivo: Literal["Solicitud", "Descarte"]
    referencia_origen: int | None = Field(default=None, ge=1, description="ID de la solicitud. "
                                          "Si se repite, no se descuenta otra vez (idempotencia)")
    detalles: list[DetalleSalida] = Field(min_length=1)

    @field_validator("detalles")
    @classmethod
    def sin_tipos_repetidos(cls, detalles: list[DetalleSalida]) -> list[DetalleSalida]:
        tipos = [d.tipo_sanguineo for d in detalles]
        if len(tipos) != len(set(tipos)):
            raise ValueError("Cada tipo sanguíneo debe aparecer una sola vez")
        return detalles


class Movimiento(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id_movimiento: int
    tipo_sanguineo: str
    tipo_movimiento: str
    motivo: str
    cantidad: int
    cantidad_resultante: int
    referencia_origen: int | None
    fecha_movimiento: FechaHora
