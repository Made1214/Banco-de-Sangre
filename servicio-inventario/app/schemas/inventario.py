"""Esquemas Pydantic del servicio de inventario."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

# RN-01: solo los 8 tipos sanguíneos
TipoSanguineo = Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
Motivo = Literal["Donacion", "Solicitud", "Descarte"]

# asyncpg entrega las fechas en UTC; astimezone() las pasa a la zona del
# contenedor (TZ=America/Panama) para que la respuesta salga en hora de Panamá
FechaHora = Annotated[datetime, AfterValidator(lambda fecha: fecha.astimezone())]


# Existencias
class Existencia(BaseModel):
    """Cantidad disponible y nivel mínimo de un tipo sanguíneo (RF-07, RF-10)."""
    model_config = ConfigDict(from_attributes=True)
    tipo_sanguineo: str
    cantidad_disponible: int
    nivel_minimo: int
    fecha_actualizacion: FechaHora


class NivelMinimoUpdate(BaseModel):
    """Nuevo nivel mínimo (RF-12): entero mayor o igual a cero (RN-15)."""
    nivel_minimo: int = Field(ge=0)


# Entradas
class EntradaCreate(BaseModel):
    """Entrada de unidades (RF-08). La usa el servicio de donantes.

    RN-07: cada donación suma una unidad, por eso solo se acepta cantidad 1.
    """
    tipo_sanguineo: TipoSanguineo
    cantidad: Literal[1] = 1
    motivo: Literal["Donacion"] = "Donacion"
    referencia_origen: int | None = Field(default=None, ge=1, description="ID de la donación. "
                                          "Si se repite, no se suma otra vez (idempotencia)")


# Salidas
class DetalleSalida(BaseModel):
    """Unidades que salen de un tipo sanguíneo."""
    tipo_sanguineo: TipoSanguineo
    cantidad: int = Field(ge=1)


class SalidaCreate(BaseModel):
    """Salida de uno o varios tipos (RF-09). Se guarda completa o no se guarda."""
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


# Movimientos
class Movimiento(BaseModel):
    """Una entrada o salida registrada (RF-11)."""
    model_config = ConfigDict(from_attributes=True)
    id_movimiento: int
    tipo_sanguineo: str
    tipo_movimiento: str
    motivo: str
    cantidad: int
    cantidad_resultante: int
    referencia_origen: int | None
    fecha_movimiento: FechaHora
