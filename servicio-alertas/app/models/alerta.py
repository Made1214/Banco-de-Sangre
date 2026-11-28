"""Definición de la tabla de alertas_db con SQLAlchemy.

La tabla la crea postgres/init/sql/alertas_db.sql; aquí solo se describe.
"""

from sqlalchemy import Column, DateTime, Integer, String, Table

from app.database import metadata

alertas = Table(
    "alerta",
    metadata,
    Column("id_alerta", Integer, primary_key=True),
    Column("tipo_sanguineo", String(3), nullable=False),
    Column("cantidad_detectada", Integer, nullable=False),
    Column("nivel_minimo", Integer, nullable=False),
    Column("estado", String(10), nullable=False),       # Activa | Atendida | Resuelta
    Column("mensaje", String(200), nullable=False),
    Column("fecha_generacion", DateTime(timezone=True)),
    Column("fecha_cierre", DateTime(timezone=True)),
    Column("observacion", String(200)),
)
