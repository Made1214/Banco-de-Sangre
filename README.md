# Banco de Sangre con microservicios

Proyecto final de Lenguajes de Programación (UTP, FISC).
Integrantes: Fernando Barrios y Madelaine Arosemena.

Sistema para gestionar donantes, inventario de sangre, solicitudes y alertas de
existencias bajas. Son cinco microservicios en Python con FastAPI, cada uno con su
propia base de datos en PostgreSQL, y un API Gateway con Nginx. Todo se levanta con
Docker Compose.

| Servicio    | Qué hace                                              | Puerto interno |
|-------------|-------------------------------------------------------|----------------|
| donantes    | Donantes, donaciones e historial                      | 8001           |
| inventario  | Existencias por tipo, entradas, salidas, nivel mínimo | 8002           |
| solicitudes | Solicitudes de sangre y compatibilidad                | 8003           |
| alertas     | Alertas cuando un tipo baja del mínimo                | 8004           |
| usuarios    | Inicio de sesión y emisión del token JWT              | 8005           |
| frontend    | Web en Flask (páginas HTML), llama a la API           | 5000           |

Hacia afuera solo el gateway tiene un puerto abierto (80). Los servicios se llaman entre
ellos por la red interna de Docker. Postgres además abre el 5434, pero solo para la misma
computadora, para poder revisar las bases con DBeaver (ver más abajo).

La autenticación sigue el `usuario-service` visto en clase: contraseñas con Argon2id y
token JWT (HS256) en `POST /api/auth/login`, y `GET /api/auth/me` para saber de quién es
un token. El token se envía en el encabezado `Authorization: Bearer <token>` y cada
servicio revisa la firma, el vencimiento y el rol. Hay tres usuarios: `registro`, `admin`
y `solicitante` (roles REGISTRO, ADMIN y SOLICITANTE); sus contraseñas son `CLAVE_REGISTRO`,
`CLAVE_ADMIN` y `CLAVE_SOLICITANTE` del archivo `.env`. Cuando un servicio llama a otro
usa un token propio con el rol SISTEMA.

## Cómo se atiende una solicitud de sangre

| Estado    | Qué significa                                                                 | Quién lo pone            |
|-----------|-------------------------------------------------------------------------------|--------------------------|
| Pendiente | Recién registrada, o en espera: faltan unidades o el inventario no respondió (el motivo va en `observacion`) | Al registrarla           |
| Aprobada  | Se asignaron unidades compatibles y se descontaron del inventario             | Registro o administrador |
| Rechazada | El banco decidió no atenderla (`motivo_rechazo` es obligatorio)               | Registro o administrador |
| Cancelada | El hospital la retiró porque ya no la necesita                                | Solicitante o administrador |

Al aprobar se respeta el orden de atención: primero las Urgentes por fecha de llegada y
después las Normales. Una solicitud no puede usar la sangre que necesitan las Urgentes
pendientes que van antes que ella: esas unidades quedan apartadas y sigue en espera.
No hay aprobaciones parciales: si hay 3 unidades y se piden 5, sigue Pendiente y no se
descuenta nada.
Solo las pendientes se pueden aprobar, rechazar o cancelar.

## Requisitos

Docker con el plugin de Compose (Linux, Windows o macOS).

## Levantar el sistema

```bash
cp .env.example .env        # la primera vez, y cambiar las claves
docker compose up --build -d
```

Sin el archivo `.env` Compose no arranca y muestra "falta en el archivo .env".

Luego abrir:

- Web: http://localhost/ (lleva a `/app/`). Es un frontend en Flask como el `frontend-flask`
  visto en clase: el navegador envía formularios a Flask y Flask llama a la API con httpx.
  El token JWT queda en el servidor; el navegador solo guarda una cookie con un identificador.
- Swagger de cada servicio: http://localhost/donantes/docs, `/inventario/docs`,
  `/solicitudes/docs`, `/alertas/docs` y `/usuarios/docs`. En Swagger se hace el login
  en `/usuarios/docs` (`/api/auth/login`) y el `access_token` se pega en el botón
  Authorize de cada servicio.
- Estado de un servicio: http://localhost/donantes/salud (igual para los demás)

## Datos de prueba

El inventario empieza en cero. Este script carga los datos de la demostración por la API:
como `registro` registra 111 donantes con sus donaciones (todos los tipos quedan sobre el
mínimo de 10) y como `solicitante` registra 6 solicitudes pendientes. Pide las contraseñas
o las toma de `CLAVE_REGISTRO` y `CLAVE_SOLICITANTE`:

```bash
docker compose down -v
docker compose up --build -d
python3 scripts/cargar_datos_demo.py
```

Al crear la base el inventario está en cero y se abren las 8 alertas iniciales; con las
donaciones se cierran solas. Para empezar la demostración sin ese historial:

```bash
docker compose exec postgres psql -U postgres -d alertas_db -c "DELETE FROM alerta WHERE estado = 'Resuelta';"
```

Las solicitudes quedan listas para mostrar en vivo: al aprobar la #1 (urgente, AB-) ese
tipo baja de 13 a 9 y se abre una alerta; la #6 pide 25 unidades de O- y solo hay 22,
así que al aprobarla queda en espera de existencias.

## Detener y volver a levantar

```bash
docker compose down          # detiene todo, los datos se conservan
docker compose up -d         # vuelve a levantar
docker compose ps            # ver el estado de los contenedores
docker compose logs -f donantes
```

Para empezar con la base vacía (borra los datos):

```bash
docker compose down -v
docker compose up --build -d
```

Los scripts de `postgres/init/` solo corren cuando la base está vacía, así que si se
cambia alguna tabla hay que usar `down -v`.

## Ver las bases con DBeaver

Nueva conexión de tipo PostgreSQL con estos datos:

- Host `localhost`, puerto `5434` (o el `POSTGRES_PORT` del `.env`)
- Base `postgres`, usuario `postgres` y la contraseña `POSTGRES_PASSWORD` del `.env`
- En la pestaña PostgreSQL marcar "Show all databases" para ver las cinco bases

También se puede entrar con el usuario de un servicio, por ejemplo `donantes_user` con
`DONANTES_DB_PASSWORD` y la base `donantes_db`; ese usuario solo puede abrir su propia base.

Sin DBeaver, desde la terminal: `docker compose exec postgres psql -U postgres -d donantes_db`

## Pruebas

Con el sistema levantado:

```bash
docker compose exec donantes pytest -v
docker compose exec inventario pytest -v
docker compose exec solicitudes pytest -v
docker compose exec alertas pytest -v
docker compose exec usuarios pytest -v
docker compose exec frontend python -m unittest discover -s tests -v
```

Las pruebas no dejan datos guardados, todo se deshace al terminar.

## Estructura

```
gateway/            nginx.conf: /app va al frontend y cada prefijo de la API a su servicio
frontend/           app.py (Flask), templates/ (Jinja), static/ (CSS) y tests/
postgres/init/      crea las 5 bases, un usuario por servicio y las tablas
servicio-<nombre>/  app/ (main, routers, schemas, models, clientes) y tests/
scripts/            carga de datos de prueba
```
