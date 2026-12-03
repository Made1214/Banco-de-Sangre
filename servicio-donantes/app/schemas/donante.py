"""Esquemas Pydantic: validan los datos que entran y definen los que salen."""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

# ---------- Tipos reutilizables ----------

# RN-01: solo los 8 tipos sanguíneos
TipoSanguineo = Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]

# Fecha y hora en la zona horaria del contenedor (TZ=America/Panama en docker-compose.yml).
# PostgreSQL la guarda con zona horaria (TIMESTAMPTZ) y asyncpg la entrega en UTC;
# aquí se convierte para que la respuesta muestre la hora de Panamá (-05:00).
FechaHora = Annotated[datetime, AfterValidator(lambda fecha: fecha.astimezone())]

Sexo = Literal["M", "F"]
EstadoDonante = Literal["Activo", "Inactivo"]

# Cédula panameña: provincia (1-13) o letras (PE, E, N) - tomo - asiento.  Ej: 8-1004-668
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


# ---------- Donante ----------

class DonanteCreate(BaseModel):
    """Datos para registrar un donante (RF-01).

    Todos son obligatorios: el RF-02 pide comprobar que los datos estén
    completos, incluidos los de contacto (teléfono, correo y dirección).
    """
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
    """Datos que se pueden modificar (RF-04). Todos son opcionales."""
    telefono: Telefono | None = None
    correo: Correo | None = None
    direccion: Direccion | None = None
    estado: EstadoDonante | None = None
    tipo_sanguineo: TipoSanguineo | None = None   # solo si no tiene donaciones (RN-06)


class Donante(BaseModel):
    """Lo que devuelve la API al consultar un donante."""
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


# ---------- Donación ----------

class DonacionCreate(BaseModel):
    """Datos para registrar una donación (RF-05)."""
    # Si no se envía la fecha, se usa la de hoy
    fecha_donacion: date = Field(default_factory=date.today)
    numero_constancia: Constancia          # RN-18: obligatorio
    observaciones: Observaciones | None = None


class Donacion(BaseModel):
    """Lo que devuelve la API al consultar una donación."""
    model_config = ConfigDict(from_attributes=True)
    id_donacion: int
    id_donante: int
    fecha_donacion: date
    numero_constancia: str
    observaciones: str | None
    id_movimiento: int | None
