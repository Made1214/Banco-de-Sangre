from pydantic import BaseModel, ConfigDict


# datos que van dentro del token. sub es texto y no UUID porque los tokens
# entre servicios usan el nombre del servicio (ej. servicio-donantes)
class TokenClaims(BaseModel):
    model_config = ConfigDict(extra="ignore")
    sub: str
    username: str
    roles: list[str]
    iat: int
    exp: int
