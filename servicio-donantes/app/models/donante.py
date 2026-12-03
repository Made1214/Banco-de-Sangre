"""Definición de las tablas de donantes_db con SQLAlchemy (igual que en clase).

Las tablas ya existen en PostgreSQL (las crea postgres/init/sql/donantes_db.sql);
aquí solo las describimos para poder armar las consultas desde Python.
"""

from sqlalchemy import CHAR, Column, Date, DateTime, ForeignKey, Integer, String, Table

from app.database import metadata

donantes = Table(
    "donante",
    metadata,
    Column("id_donante", Integer, primary_key=True),
    Column("cedula", String(20), nullable=False),
    Column("nombre", String(60), nullable=False),
    Column("apellido", String(60), nullable=False),
    Column("fecha_nacimiento", Date, nullable=False),
    Column("sexo", CHAR(1), nullable=False),
    Column("tipo_sanguineo", String(3), nullable=False),
    Column("telefono", String(15), nullable=False),
    Column("correo", String(100), nullable=False),
    Column("direccion", String(150), nullable=False),
    Column("estado", String(10), nullable=False),
    Column("fecha_registro", DateTime(timezone=True)),
    Column("fecha_actualizacion", DateTime(timezone=True)),
)

donaciones = Table(
    "donacion",
    metadata,
    Column("id_donacion", Integer, primary_key=True),
    Column("id_donante", Integer, ForeignKey("donante.id_donante"), nullable=False),
    Column("fecha_donacion", Date, nullable=False),
    Column("numero_constancia", String(20), nullable=False),
    Column("observaciones", String(200)),
    Column("id_movimiento", Integer),  # referencia lógica al inventario
)
