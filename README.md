# Sistema de gestión de un banco de sangre (microservicios)

Proyecto semestral – Lenguajes de Programación – UTP.
Integrantes: Fernando Barrios, Madelaine Arosemena.

## Levantar el sistema

```bash
cp .env.example .env      # la primera vez; luego cambiar las contraseñas
docker compose up --build
```

El archivo `.env` es obligatorio y no se sube a Git. Si falta, Compose se detiene con el
mensaje "falta en el archivo .env". Si se cambian las contraseñas cuando la base ya existe,
hay que recrearla con `docker compose down -v` (se borran los datos).

Web del sistema: http://localhost/ (integrantes, estado de cada servicio y pantallas para
usar todas las rutas de la API, incluida la descarga de donantes en CSV).
Sus archivos están en `gateway/web/` (HTML, CSS y JavaScript sin librerías), una carpeta
montada en el contenedor de Nginx.

| Ruta en el gateway        | Servicio      | Puerto interno |
|---------------------------|---------------|----------------|
| http://localhost/donantes/docs    | donantes    | 8001 |
| http://localhost/inventario/docs  | inventario  | 8002 |
| http://localhost/solicitudes/docs | solicitudes | 8003 |
| http://localhost/alertas/docs     | alertas     | 8004 |

Verificación rápida: `http://localhost/donantes/salud` (igual para los demás servicios).

## Datos de demostración

El inventario empieza en 0 y cada donación suma 1 unidad (RN-07). Para tener existencias,
este script registra donantes y donaciones por la API (3 por tipo; se puede cambiar):

```bash
python3 scripts/cargar_datos_demo.py                          # http://localhost, 3 por tipo
python3 scripts/cargar_datos_demo.py http://localhost:8080 5  # otro puerto, 5 por tipo
```

## Comandos útiles

```bash
docker compose ps                       # estado de los contenedores
docker compose logs -f donantes         # ver logs de un servicio
docker compose down                     # detener (los datos se conservan)
docker compose down -v                  # detener y BORRAR la base de datos
docker compose exec postgres psql -U postgres          # entrar a PostgreSQL
```

## Pruebas automáticas (pytest)

Con el sistema levantado:

```bash
docker compose exec donantes pytest -v
docker compose exec inventario pytest -v
docker compose exec alertas pytest -v
docker compose exec solicitudes pytest -v
```

Las pruebas no dejan datos en la base: todo se deshace (ROLLBACK) al terminar.

## Importante: cambios en las tablas

Los scripts de `postgres/init/` solo se ejecutan cuando el volumen de la base está vacío.
Si se agregan o cambian tablas, hay que recrear la base (se pierden los datos).
Esto aplica al actualizar a esta versión (cambió `inventario_db.sql`):

```bash
docker compose down -v
docker compose up --build
```
