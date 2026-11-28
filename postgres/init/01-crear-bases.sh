#!/bin/bash
# ============================================================
# Script de inicialización de PostgreSQL.
# La imagen oficial de postgres ejecuta todo lo que esté en
# /docker-entrypoint-initdb.d/ SOLO la primera vez, cuando el
# volumen de datos está vacío.
#
# Crea una base de datos por microservicio (RNF-04) y un usuario
# propio para cada una. Cada usuario solo puede conectarse a su
# base, así ningún servicio puede leer ni escribir en la de otro.
# ============================================================
set -e   # Si un comando falla, el script se detiene

crear_base() {
    local base=$1
    local usuario=$2
    local clave=$3

    echo ">> Creando base '$base' con el usuario '$usuario'"
    psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
        CREATE USER $usuario WITH PASSWORD '$clave';
        CREATE DATABASE $base OWNER $usuario;
        -- Quitamos el permiso de conexión que PostgreSQL da a todos por defecto
        REVOKE ALL ON DATABASE $base FROM PUBLIC;
EOSQL
}

crear_base donantes_db    donantes_user    "$DONANTES_DB_PASSWORD"
crear_base inventario_db  inventario_user  "$INVENTARIO_DB_PASSWORD"
crear_base solicitudes_db solicitudes_user "$SOLICITUDES_DB_PASSWORD"
crear_base alertas_db     alertas_user     "$ALERTAS_DB_PASSWORD"
