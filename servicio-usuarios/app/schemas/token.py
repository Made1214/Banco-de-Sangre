from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


# datos que van dentro del token
class TokenClaims(BaseModel):
    model_config = ConfigDict(extra="ignore")
    sub: UUID
    username: str
    roles: list[str]
    iat: int
    exp: int
