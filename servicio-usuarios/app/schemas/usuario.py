from uuid import UUID

from pydantic import BaseModel


class UsuarioResponse(BaseModel):
    id: UUID
    username: str
    roles: list[str]
