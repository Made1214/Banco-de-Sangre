# Lo que recibe y devuelve la API. Pydantic valida los datos antes de llegar a la ruta.

from typing import Annotated

from pydantic import BaseModel, StringConstraints


class LoginEntrada(BaseModel):
    usuario: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]
    clave: Annotated[str, StringConstraints(min_length=1, max_length=100)]


# respuesta del login: el token y los datos que la web necesita para mostrar el menu
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    usuario: str
    nombre: str
    rol: str
    expira_en_minutos: int


class UsuarioActual(BaseModel):
    usuario: str
    nombre: str
    rol: str
