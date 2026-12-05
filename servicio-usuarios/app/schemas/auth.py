from pydantic import BaseModel, ConfigDict, Field, SecretStr


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=50)
    # SecretStr evita que la contraseña aparezca en logs o mensajes de error
    password: SecretStr = Field(min_length=1, max_length=1024)
