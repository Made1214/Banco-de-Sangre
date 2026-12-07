from sqlalchemy import Column, DateTime, ForeignKey, Integer, SmallInteger, String, Table

from app.database import metadata

# mismas tablas que en postgres/init/sql/solicitudes_db.sql
solicitudes = Table(
    "solicitud",
    metadata,
    Column("id_solicitud", Integer, primary_key=True),
    Column("nombre_receptor", String(120), nullable=False),
    Column("tipo_sanguineo_receptor", String(3), nullable=False),
    Column("cantidad_unidades", SmallInteger, nullable=False),
    Column("prioridad", String(10), nullable=False),
    Column("solicitante", String(120), nullable=False),
    Column("estado", String(12), nullable=False),
    Column("motivo_rechazo", String(200)),
    # por que sigue Pendiente (faltan unidades o el inventario no respondio)
    Column("observacion", String(200)),
    Column("fecha_solicitud", DateTime(timezone=True)),
    Column("fecha_resolucion", DateTime(timezone=True)),
)

detalles_solicitud = Table(
    "detalle_solicitud",
    metadata,
    Column("id_detalle", Integer, primary_key=True),
    Column("id_solicitud", Integer, ForeignKey("solicitud.id_solicitud"), nullable=False),
    Column("tipo_sanguineo_asignado", String(3), nullable=False),
    Column("cantidad_asignada", SmallInteger, nullable=False),
    # referencia al movimiento de salida en el inventario
    Column("id_movimiento", Integer),
)

compatibilidad = Table(
    "compatibilidad",
    metadata,
    Column("tipo_receptor", String(3), primary_key=True),
    Column("tipo_donante", String(3), primary_key=True),
    Column("orden_preferencia", SmallInteger, nullable=False),
)
