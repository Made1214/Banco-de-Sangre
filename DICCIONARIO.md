# Diccionario del proyecto: Banco de Sangre con microservicios

Guía rápida de qué hace cada parte del sistema, para exponer.

---

## 1. Vista general (cómo viaja una petición)

```
Navegador ──► Gateway (Nginx, puerto 80)
                 ├── /app/...          ──► Frontend Flask (5000)
                 ├── /donantes/...     ──► servicio-donantes (8001)
                 ├── /inventario/...   ──► servicio-inventario (8002)
                 ├── /solicitudes/...  ──► servicio-solicitudes (8003)
                 ├── /alertas/...      ──► servicio-alertas (8004)
                 └── /usuarios, /api/auth ──► servicio-usuarios (8005)

Cada servicio ──► su propia base en PostgreSQL (un solo contenedor, 5 bases)
```

- **Un solo punto de entrada**: solo el gateway tiene puerto hacia afuera.
- **Una base por servicio**: ningún servicio puede leer la base de otro; si necesita un dato, lo pide por HTTP.
- **Todo corre en Docker Compose**, en una red interna donde cada servicio se encuentra por su nombre (`http://inventario:8002`).

---

## 2. Infraestructura

| Pieza | Archivo | Qué hace |
|---|---|---|
| **Docker Compose** | `docker-compose.yml` | Define y levanta los 8 contenedores (postgres, 5 servicios, frontend, gateway). Pasa a cada uno sus variables (base, usuario, clave, URL de otros servicios). Si falta una variable del `.env`, no arranca. |
| **Archivo .env** | `.env.example` | Guarda las contraseñas y secretos (claves de las bases, `JWT_SECRET_KEY`, `FLASK_SECRET_KEY`, claves de los usuarios). No se sube al repositorio. |
| **API Gateway** | `gateway/nginx.conf` | Nginx que recibe todo en el puerto 80 y reenvía según el prefijo de la URL al servicio que corresponde. La raíz `/` redirige a `/app/`. Si un servicio está caído responde un JSON 503 en vez de la página de error de Nginx. Usa el DNS de Docker para que no falle si un servicio se reinicia. |
| **PostgreSQL** | `postgres/init/01-crear-bases.sh` | Al iniciar por primera vez crea 5 bases y 5 usuarios (uno por servicio). Cada usuario solo puede entrar a su base (`REVOKE ALL ... FROM PUBLIC`). |
| **Tablas** | `postgres/init/sql/*.sql` | El script SQL de cada base: crea sus tablas y restricciones. |
| **Volumen** | `datos_postgres` | Donde quedan guardados los datos aunque se borren los contenedores (`down -v` sí los borra). |
| **Datos demo** | `scripts/cargar_datos_demo.py` | Inicia sesión como `registro` y crea donantes y donaciones por la API (3 por tipo sanguíneo) para que el inventario no esté vacío. |

---

## 3. Frontend (Flask)

**Carpeta:** `frontend/` · **Puerto:** 5000 · **Ruta pública:** `/app/`

Es la página web que usa la gente. No toca ninguna base de datos: todo lo pide a la API pasando por el gateway.

| Parte | Qué hace |
|---|---|
| `app.py` | La aplicación Flask: recibe los formularios, llama a la API con **httpx** y arma el HTML con Jinja. |
| `templates/` | Páginas HTML (Jinja): `login`, `inicio`, `donantes`, `inventario`, `solicitudes`, `alertas`, `acerca`, `error`. `base.html` es el esqueleto común (menú lateral) y `macros.html` / `_mensajes.html` son piezas reutilizables. |
| `static/` | Estilos CSS y el ícono de la gota. |
| `tests/test_app.py` | Pruebas del frontend con `unittest`. |

**Conceptos clave de `app.py`:**

| Nombre | Qué es |
|---|---|
| `call_api()` | Función que hace cada llamada HTTP a la API, con el token y un tiempo máximo. Convierte los errores en mensajes entendibles. |
| `sessions` | El token JWT se guarda **en el servidor**; el navegador solo tiene una cookie con un identificador aleatorio (más seguro). |
| `PERMISOS` / `puede()` | Qué rol puede ver cada sección y hacer cada acción (los mismos permisos que revisa la API). |
| `login_required` / `requiere_rol` | Decoradores que protegen las páginas: piden sesión iniciada y el rol correcto. |
| `protect_forms` | Protección CSRF: cada formulario lleva un token que se verifica. |
| `all_pages()` | Recorre la paginación (`limit`/`offset`) para traer todos los registros. |
| Descarga CSV | `/app/donantes/descargar` exporta la lista de donantes. |

---

## 4. Microservicios (FastAPI)

Los 5 tienen **la misma estructura**:

| Carpeta / archivo | Qué hace |
|---|---|
| `app/main.py` | Crea la app FastAPI, conecta/desconecta la base al arrancar/apagar (`lifespan`) y traduce los errores a JSON en español. |
| `app/database.py` | Conexión a PostgreSQL con la URL armada desde las variables de entorno. |
| `app/routers/` | Los **endpoints** (las rutas de la API). `salud.py` es el chequeo de estado `/salud`. |
| `app/schemas/` | Modelos **Pydantic**: validan los datos que entran y definen la forma de lo que sale. |
| `app/models/` | Definición de las tablas con **SQLAlchemy** para construir las consultas. |
| `app/security/jwt.py` | Valida el token JWT (firma, vencimiento) y los roles con `requiere_roles(...)`. También genera el token de rol **SISTEMA** que usa un servicio para llamar a otro. |
| `app/clientes/` | Llamadas HTTP (httpx) a otros microservicios. |
| `app/reglas.py` | Reglas de negocio separadas para poder probarlas solas. |
| `tests/` | Pruebas con **pytest** (`conftest.py` prepara el entorno; las pruebas no dejan datos guardados). |
| `Dockerfile` / `requirements.txt` | Cómo se construye el contenedor y qué librerías usa. |

### 4.1 servicio-usuarios (8005) — Autenticación

| Endpoint | Qué hace |
|---|---|
| `POST /api/auth/login` | Recibe usuario y contraseña, los verifica y devuelve un **token JWT**. |
| `GET /api/auth/me` | Dice de quién es un token (usuario y roles). |

- Contraseñas guardadas con **Argon2id** (`security/password.py`), nunca en texto plano.
- Token firmado con **HS256** y vence a los 15 minutos (configurable).
- `datos_iniciales.py`: al arrancar crea los 3 usuarios (`registro`, `admin`, `solicitante`) con las claves del `.env`.
- Tablas: `usuarios`, `roles`, `usuario_roles`.

### 4.2 servicio-donantes (8001) — Donantes y donaciones

| Endpoint | Qué hace |
|---|---|
| `POST /donantes` | Registrar un donante. |
| `GET /donantes` | Listar/buscar donantes (con filtros y paginación). |
| `GET /donantes/{id}` | Ver un donante. |
| `PUT /donantes/{id}` | Actualizar un donante. |
| `POST /donantes/{id}/donaciones` | Registrar una donación → **llama a inventario** para sumar 1 unidad. |
| `POST /donantes/{id}/donaciones/{id}/reintentar` | Si inventario no respondió, reintenta sumar la unidad. |
| `GET /donantes/{id}/donaciones` | Historial de donaciones. |

- **Reglas** (`reglas.py`): edad entre 18 y 65 años; 90 días entre donaciones.
- `clientes/inventario.py`: llama a `POST /inventario/entradas`; manda el id de la donación para que no se sume dos veces.
- Roles: REGISTRO y ADMIN. Tablas: `donante`, `donacion`.

### 4.3 servicio-inventario (8002) — Existencias de sangre

| Endpoint | Qué hace |
|---|---|
| `GET /inventario` | Existencias por tipo sanguíneo. |
| `POST /inventario/entradas` | Sumar unidades (solo lo llama el servicio de donantes, rol SISTEMA). |
| `POST /inventario/salidas` | Restar unidades: descartes del personal o salidas por solicitud aprobada. |
| `GET /inventario/movimientos` | Historial de entradas y salidas. |
| `PUT /inventario/{tipo}/nivel-minimo` | Cambiar el nivel mínimo de un tipo (solo ADMIN). |

- Después de cada movimiento **avisa a alertas** (`clientes/alertas.py`).
- `avisos.py`: si alertas está caído, el aviso queda guardado en `aviso_pendiente` y se **reenvía cada 30 segundos** (no se pierde).
- Tablas: `existencia`, `movimiento`, `aviso_pendiente`.

### 4.4 servicio-solicitudes (8003) — Pedidos de sangre

| Endpoint | Qué hace |
|---|---|
| `POST /solicitudes` | El hospital registra una solicitud (queda **Pendiente**). |
| `GET /solicitudes` | Listar con filtros. |
| `GET /solicitudes/{id}` | Ver una solicitud. |
| `POST /solicitudes/{id}/aprobar` | Busca sangre compatible, la descuenta del inventario y queda **Aprobada**. Si no alcanza, sigue Pendiente con la razón. |
| `POST /solicitudes/{id}/rechazar` | El banco la rechaza (motivo obligatorio). |
| `PATCH /solicitudes/{id}/cancelar` | El hospital la retira. |

- **Compatibilidad** (`datos_iniciales.py`): tabla de qué tipos puede recibir cada receptor, en orden de preferencia (ej. A+ recibe A+, A-, O+, O-).
- **Reglas** (`reglas.py`): no hay aprobaciones parciales; las **Urgentes** van primero y su sangre queda apartada.
- `clientes/inventario.py`: consulta existencias y registra salidas.
- Roles: SOLICITANTE registra/cancela; REGISTRO aprueba/rechaza; ADMIN todo.
- Tablas: `solicitud`, `detalle_solicitud`, `compatibilidad`.

### 4.5 servicio-alertas (8004) — Existencias bajas

| Endpoint | Qué hace |
|---|---|
| `POST /alertas/evaluar` | Lo llama inventario: si un tipo bajó del mínimo crea una alerta **Activa**; si ya hay una, la actualiza; si se recuperó, la cierra. |
| `GET /alertas` | Listar alertas (solo ADMIN). |
| `PATCH /alertas/{id}/atender` | El administrador marca la alerta como atendida. |

- Solo hay una alerta abierta por tipo sanguíneo a la vez.
- Tabla: `alerta`.

---

## 5. Seguridad (resumen)

| Concepto | Cómo se aplica |
|---|---|
| **JWT** | El usuario inicia sesión en usuarios y recibe un token. Lo manda en `Authorization: Bearer <token>`. Cada servicio revisa la firma, el vencimiento y el rol. |
| **Roles** | `REGISTRO` (personal del banco), `SOLICITANTE` (hospital), `ADMIN` (todo), `SISTEMA` (servicio a servicio). |
| **Argon2id** | Algoritmo para guardar las contraseñas cifradas. |
| **Bases aisladas** | Un usuario de base por servicio, sin acceso a las demás. |
| **Secretos en .env** | Ninguna contraseña está escrita en el código. |
| **CSRF y cookie HttpOnly** | En el frontend, contra ataques desde otras páginas. |

---

## 6. Flujos para explicar en la exposición

**Donación:** Flask → gateway → donantes (valida edad y 90 días) → inventario suma 1 unidad → inventario avisa a alertas → si el tipo sigue bajo el mínimo, la alerta sigue activa; si ya subió, se cierra.

**Solicitud:** hospital registra (Pendiente) → personal de registro pulsa Aprobar → solicitudes busca tipos compatibles, revisa existencias y Urgentes anteriores → si alcanza, inventario descuenta y queda Aprobada → inventario avisa a alertas → si bajó del mínimo, se crea alerta.

**Tolerancia a fallos:** si un servicio cae, el gateway responde 503 en JSON; si inventario no responde, la donación se puede reintentar; si alertas no responde, el aviso queda pendiente y se reenvía.

---

## 7. Tecnologías

| Tecnología | Para qué |
|---|---|
| Python + **FastAPI** | Los 5 microservicios (API REST, Swagger automático en `/docs`). |
| **Flask** + Jinja | El frontend web. |
| **httpx** | Llamadas HTTP entre servicios y desde Flask. |
| **Pydantic** | Validación de datos. |
| **SQLAlchemy** + `databases` | Consultas a PostgreSQL. |
| **PostgreSQL 17** | Base de datos. |
| **Nginx** | API Gateway. |
| **Docker / Docker Compose** | Contenedores y orquestación. |
| **PyJWT** / **Argon2** | Tokens y contraseñas. |
| **pytest** / unittest | Pruebas. |
