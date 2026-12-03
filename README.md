# Sistema de gestión de un banco de sangre (microservicios)

Proyecto semestral – Lenguajes de Programación – UTP.
Integrantes: Fernando Barrios, Madelaine Arosemena.

## Levantar el sistema

```bash
docker compose up --build
```

No hace falta ningún paso previo (RNF-03): si no existe el archivo `.env`, se usan las
contraseñas por defecto de `docker-compose.yml`. Para usar contraseñas propias:
`cp .env.example .env`, editarlo y levantar de nuevo (si la base ya existía, con `docker compose down -v` antes).

| Ruta en el gateway        | Servicio      | Puerto interno |
|---------------------------|---------------|----------------|
| http://localhost/donantes/docs    | donantes    | 8001 |
| http://localhost/inventario/docs  | inventario  | 8002 |
| http://localhost/solicitudes/docs | solicitudes | 8003 |
| http://localhost/alertas/docs     | alertas     | 8004 |

Verificación rápida: `http://localhost/donantes/salud` (igual para los demás servicios).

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
Si se agregan o cambian tablas, hay que recrear la base (se pierden los datos):

```bash
docker compose down -v
docker compose up --build
```
