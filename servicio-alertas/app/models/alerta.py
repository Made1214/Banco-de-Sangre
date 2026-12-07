from sqlalchemy import Column, DateTime, Integer, String, Table

from app.database import metadata

# misma tabla que en postgres/init/sql/alertas_db.sql
alertas = Table(
    "alerta",
    metadata,
    Column("id_alerta", Integer, primary_key=True),
    Column("tipo_sanguineo", String(3), nullable=False),
    Column("cantidad_detectada", Integer, nullable=False),
    Column("nivel_minimo", Integer, nullable=False),
    Column("estado", String(10), nullable=False),
    Column("mensaje", String(200), nullable=False),
    Column("fecha_generacion", DateTime(timezone=True)),
    Column("fecha_cierre", DateTime(timezone=True)),
    Column("observacion", String(200)),
)
