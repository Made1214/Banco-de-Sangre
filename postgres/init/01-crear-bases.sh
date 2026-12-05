#!/bin/bash
set -e

# una base y un usuario por cada microservicio
crear_base() {
    local base=$1
    local usuario=$2
    local clave=$3

    echo ">> Creando base '$base' con el usuario '$usuario'"
    psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
        CREATE USER $usuario WITH PASSWORD '$clave';
        CREATE DATABASE $base OWNER $usuario;
        -- los demas usuarios no pueden conectarse a esta base (RNF-04)
        REVOKE ALL ON DATABASE $base FROM PUBLIC;
EOSQL

    # las tablas se crean con el usuario del servicio para que sea su dueño
    local archivo="/docker-entrypoint-initdb.d/sql/$base.sql"
    if [ -f "$archivo" ]; then
        echo ">> Creando tablas de '$base'"
        psql -v ON_ERROR_STOP=1 --username "$usuario" --dbname "$base" -f "$archivo"
    fi
}

crear_base donantes_db    donantes_user    "$DONANTES_DB_PASSWORD"
crear_base inventario_db  inventario_user  "$INVENTARIO_DB_PASSWORD"
crear_base solicitudes_db solicitudes_user "$SOLICITUDES_DB_PASSWORD"
crear_base alertas_db     alertas_user     "$ALERTAS_DB_PASSWORD"
crear_base usuarios_db    usuarios_user    "$USUARIOS_DB_PASSWORD"
