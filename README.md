# SAM Academy

Backend en Python para la gestión de academias de matemáticas con el método Singapur.
Es la base de un SaaS multi-academia (franquicias) que tendrá un frontend web en TypeScript.

Incluye:

- **El núcleo del backend**: dominio, casos de uso y persistencia en ficheros JSON locales.
- **La API HTTP `samacademy-api`** (FastAPI): la usará el frontend web de los franquiciados. Funciona con tokens y roles.
- **La CLI `samacademy`**: herramienta de administración para el superusuario y demostrador del backend.

> Arquitectura, decisiones de diseño y hoja de ruta: [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md).

## Funcionalidad (v0.1)

- **Alta de academias (tenants)** con configuración horaria propia:
  - días de apertura (por defecto, de lunes a viernes)
  - horario (por defecto, de 16:00 a 20:00)
  - duración de la sesión (por defecto, 60 min)
  - sesiones por alumno y semana (por defecto, 1)
  - máximo de alumnos por clase (por defecto, 10)
- **Cambio de configuración** de una academia. El sistema rechaza los cambios que dejarían a algún alumno fuera de horario o sobrepasarían la capacidad de una clase.
- **Alta de alumnos** con:
  - nombre y apellidos
  - fecha de nacimiento (la edad se calcula a partir de ella)
  - nivel o curso
  - dirección
  - 1 o 2 tutores legales (madre, padre o tutor/a legal), uno de ellos titular de la cuenta
  - IBAN, validado con su dígito de control
- **Asignación de horario**: la CLI muestra las franjas con plazas libres y el administrador elige una, o pide la asignación automática (la primera libre).
  - Nunca se supera la capacidad de una clase, aunque se hagan dos altas a la vez.
- **Consultas**: ocupación del horario, listado y ficha de alumnos. El IBAN aparece siempre enmascarado.
- **API HTTP v1** con autenticación por token y dos roles:
  - `superadmin`: todas las academias;
  - `franquiciado`: solo la suya.

## Requisitos e instalación

Python ≥ 3.12. El núcleo y la CLI no tienen dependencias externas; la API necesita el extra `api` (FastAPI y Uvicorn).

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'      # dev = api + pytest, ruff, mypy, httpx2
# En un servidor que solo ejecute la API: pip install '.[api]'
```

## Uso de la CLI

Los datos se guardan en `./data`. Puedes cambiar la ubicación con `--data-dir` o con la variable de entorno `SAMACADEMY_DATA_DIR`.

```bash
# Academias
samacademy academia crear --id valencia-centro --nombre "SAM Valencia Centro"
samacademy academia crear --id madrid-norte --nombre "SAM Madrid Norte" \
    --dias LUN,MAR,MIE,JUE --apertura 17:00 --cierre 21:00 --max-alumnos 8
samacademy academia configurar valencia-centro --cierre 21:00
samacademy academia listar
samacademy academia ver valencia-centro

# Horario y plazas
samacademy horario valencia-centro
samacademy horario valencia-centro --disponibles

# Alumnos
samacademy alumno alta valencia-centro                     # asistente interactivo
samacademy alumno alta valencia-centro --desde-json examples/alumno.json
samacademy alumno alta valencia-centro --desde-json examples/alumno.json --franjas auto
samacademy alumno listar valencia-centro
samacademy alumno ver valencia-centro <ID>

# Salida JSON (scripts, pruebas): añade --json antes del comando
samacademy --json horario valencia-centro
```

Las franjas tienen un identificador estable, `DÍA-HHMM` (por ejemplo `MON-1600` o `WED-1800`).
Es el que se usa en `--franjas` y en el campo `slot_ids` del JSON.
En [examples/alumno.json](examples/alumno.json) tienes el formato JSON del alta, que es el mismo que acepta la API HTTP.

Códigos de salida:

- `0`: correcto
- `1`: error de negocio (datos no válidos, clase completa…)
- `2`: uso incorrecto
- `130`: operación cancelada

## API HTTP

### 1. Crear tokens

Los tokens se emiten desde la CLI y **solo se muestran una vez**: en disco se guarda únicamente su hash.

```bash
samacademy token crear --nombre "Administración" --rol superadmin
samacademy token crear --nombre "Frontend Valencia" --rol franquiciado --academia valencia-centro
samacademy token listar
samacademy token revocar <ID>
```

### 2. Arrancar el servidor

```bash
samacademy-api                                   # http://127.0.0.1:8000 (solo local)
samacademy-api --port 8080 --data-dir /ruta/datos
SAMACADEMY_CORS_ORIGINS=http://localhost:5173 samacademy-api   # permitir el frontend en desarrollo
```

La documentación interactiva está en `http://127.0.0.1:8000/docs` y el contrato OpenAPI en `/openapi.json`. A partir de ese contrato se puede generar el cliente TypeScript, por ejemplo con `openapi-typescript`.

### 3. Llamar a la API

Todas las rutas de `/api/v1` requieren `Authorization: Bearer <token>`.

| Método | Ruta                                                | Quién                 |
|--------|-----------------------------------------------------|-----------------------|
| GET    | `/api/v1/me`                                        | cualquiera            |
| GET    | `/api/v1/academies`                                 | cualquiera (filtrado) |
| POST   | `/api/v1/academies`                                 | superadmin            |
| GET    | `/api/v1/academies/{id}`                            | su academia           |
| PATCH  | `/api/v1/academies/{id}/schedule`                   | superadmin            |
| GET    | `/api/v1/academies/{id}/slots?available=true`       | su academia           |
| GET    | `/api/v1/academies/{id}/students`                   | su academia           |
| POST   | `/api/v1/academies/{id}/students`                   | su academia           |
| GET    | `/api/v1/academies/{id}/students/{student_id}`      | su academia           |
| GET    | `/health`                                           | público               |

```bash
curl -X POST http://127.0.0.1:8000/api/v1/academies/valencia-centro/students \
     -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
     --data @examples/alumno.json
```

Los errores tienen siempre el mismo formato:

```json
{"error": {"code": "class_full", "message": "La clase de Lunes 16:00-17:00 está completa.", "field": null}}
```

| Código               | HTTP | Significado                                        |
|----------------------|------|----------------------------------------------------|
| `unauthenticated`    | 401  | falta el token, no es válido o está revocado       |
| `forbidden`          | 403  | sin permiso para esa academia u operación          |
| `not_found`          | 404  | el recurso no existe                               |
| `class_full`         | 409  | la clase elegida no tiene plazas                   |
| `conflict`           | 409  | duplicado o cambio incompatible con el estado      |
| `validation_error`   | 422  | dato no válido según las reglas de negocio (`field` indica cuál) |
| `invalid_request`    | 422  | JSON mal formado o campos desconocidos (`details`) |

## Desarrollo

```bash
.venv/bin/pytest              # tests: dominio, casos de uso, persistencia, API y CLI de extremo a extremo
.venv/bin/ruff check src tests && .venv/bin/ruff format --check src tests
.venv/bin/mypy                # tipado estricto
```

## Protección de datos

Los ficheros de `data/` contienen datos personales de menores y datos bancarios, sujetos al RGPD. Por eso:

- se crean con permisos `0600` (directorios `0700`);
- `data/` está en `.gitignore` y **nunca debe versionarse**;
- el IBAN completo no sale nunca de la capa de aplicación: las vistas, los listados y la API lo muestran enmascarado;
- las respuestas de la API llevan `Cache-Control: no-store`;
- el servidor escucha solo en `127.0.0.1` por defecto. Para exponerlo, ponlo detrás de un proxy con HTTPS.

Si vas a trabajar con datos reales, la hoja de ruta incluye además cifrado en reposo y registro de auditoría.
