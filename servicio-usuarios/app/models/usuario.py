from sqlalchemy import Boolean, Column, DateTime, Integer, String, Table

from app.database import metadata

# misma tabla que en postgres/init/sql/usuarios_db.sql
usuarios = Table(
    "usuario",
    metadata,
    Column("id_usuario", Integer, primary_key=True),
    Column("nombre_usuario", String(30), nullable=False, unique=True),
    Column("nombre", String(80), nullable=False),
    Column("clave_hash", String(200), nullable=False),
    Column("rol", String(15), nullable=False),
    Column("activo", Boolean, nullable=False),
    Column("fecha_registro", DateTime(timezone=True)),
)
