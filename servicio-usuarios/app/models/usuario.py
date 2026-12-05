from sqlalchemy import Table, Column, String, Boolean, SmallInteger, DateTime, CheckConstraint, text
from sqlalchemy.dialects.postgresql import UUID

from app.database import metadata

# misma tabla que en postgres/init/sql/usuarios_db.sql
usuarios = Table(
    "usuarios",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("username", String(50), nullable=False, unique=True),
    Column("email", String(150), nullable=False, unique=True),
    Column("password_hash", String(255), nullable=False),
    Column("activo", Boolean, nullable=False, server_default=text("true")),
    Column("bloqueado", Boolean, nullable=False, server_default=text("false")),
    Column("intentos_fallidos", SmallInteger, nullable=False, server_default=text("0")),
    Column("ultimo_login", DateTime(timezone=True), nullable=True),
    Column("creado_en", DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")),
    Column("actualizado_en", DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")),
    CheckConstraint("intentos_fallidos >= 0", name="ck_usuarios_intentos_fallidos"),
)
