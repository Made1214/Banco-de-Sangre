from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Table

from app.database import metadata

# mismas tablas que en postgres/init/sql/inventario_db.sql
existencias = Table(
    "existencia",
    metadata,
    Column("tipo_sanguineo", String(3), primary_key=True),
    Column("cantidad_disponible", Integer, nullable=False),
    Column("nivel_minimo", Integer, nullable=False),
    Column("fecha_actualizacion", DateTime(timezone=True)),
)

movimientos = Table(
    "movimiento",
    metadata,
    Column("id_movimiento", Integer, primary_key=True),
    Column("tipo_sanguineo", String(3), ForeignKey("existencia.tipo_sanguineo"), nullable=False),
    Column("tipo_movimiento", String(10), nullable=False),
    Column("motivo", String(15), nullable=False),
    Column("cantidad", Integer, nullable=False),
    Column("cantidad_resultante", Integer, nullable=False),
    Column("referencia_origen", Integer),
    Column("fecha_movimiento", DateTime(timezone=True)),
)

avisos_pendientes = Table(
    "aviso_pendiente",
    metadata,
    Column("id_aviso", Integer, primary_key=True),
    Column("tipo_sanguineo", String(3), ForeignKey("existencia.tipo_sanguineo"),
           nullable=False, unique=True),
    Column("version", Integer, nullable=False),
    Column("fecha_aviso", DateTime(timezone=True)),
)
