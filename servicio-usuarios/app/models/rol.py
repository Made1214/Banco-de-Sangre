from sqlalchemy import Table, Column, SmallInteger, String, Boolean, DateTime, ForeignKey, Identity, text
from sqlalchemy.dialects.postgresql import UUID

from app.database import metadata

roles = Table(
    "roles",
    metadata,
    Column("id", SmallInteger, Identity(always=True), primary_key=True),
    Column("nombre", String(50), nullable=False, unique=True),
    Column("descripcion", String(255), nullable=True),
    Column("activo", Boolean, nullable=False, server_default=text("true")),
)

usuario_roles = Table(
    "usuario_roles",
    metadata,
    Column("usuario_id", UUID(as_uuid=True), ForeignKey("usuarios.id", ondelete="CASCADE"), primary_key=True),
    Column("rol_id", SmallInteger, ForeignKey("roles.id", ondelete="RESTRICT"), primary_key=True),
    Column("asignado_en", DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")),
)
