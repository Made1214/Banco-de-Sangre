from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

TipoSanguineo = Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]

FechaHora = Annotated[datetime, AfterValidator(lambda fecha: fecha.astimezone())]

Sexo = Literal["M", "F"]
EstadoDonante = Literal["Activo", "Inactivo"]

Cedula = Annotated[
    str,
    StringConstraints(strip_whitespace=True, to_upper=True,
                      pattern=r"^(PE|E|N|[0-9]{1,2})-[0-9]{1,4}-[0-9]{1,6}$"),
]
Nombre = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60)]
Telefono = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9+\- ]{7,15}$")]
Correo = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=100, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
]
Direccion = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=150)]
Constancia = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
Observaciones = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


class DonanteCreate(BaseModel):
    cedula: Cedula
    nombre: Nombre
    apellido: Nombre
    fecha_nacimiento: date
    sexo: Sexo
    tipo_sanguineo: TipoSanguineo
    telefono: Telefono
    correo: Correo
    direccion: Direccion


class DonanteUpdate(BaseModel):
    telefono: Telefono | None = None
    correo: Correo | None = None
    direccion: Direccion | None = None
    estado: EstadoDonante | None = None
    tipo_sanguineo: TipoSanguineo | None = None


class Donante(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id_donante: int
    cedula: str
    nombre: str
    apellido: str
    fecha_nacimiento: date
    sexo: str
    tipo_sanguineo: str
    telefono: str
    correo: str
    direccion: str
    estado: str
    fecha_registro: FechaHora
    fecha_actualizacion: FechaHora


class DonacionCreate(BaseModel):
    fecha_donacion: date = Field(default_factory=date.today)
    numero_constancia: Constancia
    observaciones: Observaciones | None = None


class Donacion(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id_donacion: int
    id_donante: int
    fecha_donacion: date
    numero_constancia: str
    observaciones: str | None
    id_movimiento: int | None
