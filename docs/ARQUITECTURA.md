# Arquitectura

## Visión

```
            ┌──────────────────────┐      ┌───────────────────────────┐
            │ Frontend web (TS)    │      │ CLI superusuario (Python) │
            │ franquiciados        │      │ administración / demo     │
            └──────────┬───────────┘      └─────────────┬─────────────┘
                       │ HTTP/JSON + Bearer             │ en proceso
            ┌──────────▼───────────┐                    │
            │ API HTTP (FastAPI)   │                    │
            └──────────┬───────────┘                    │
                       └──────────────┬─────────────────┘
                          ┌───────────▼───────────┐
                          │ Aplicación            │  casos de uso, DTOs, puertos
                          └───────────┬───────────┘
                          ┌───────────▼───────────┐
                          │ Dominio               │  entidades y reglas de negocio
                          └───────────────────────┘
                          ┌───────────────────────┐
                          │ Infraestructura       │  JSON en disco (hoy) / BD (mañana)
                          └───────────────────────┘
```

Es una **arquitectura hexagonal** (puertos y adaptadores): las dependencias apuntan siempre hacia dentro.
El dominio no conoce ni la CLI, ni el HTTP, ni el almacenamiento.

## Estructura

```
src/samacademy/
├── domain/                 # Núcleo puro: solo stdlib, sin I/O
│   ├── academy.py          # Academia (tenant)
│   ├── schedule.py         # ScheduleSettings (configurable), TimeSlot, Weekday
│   ├── student.py          # Student, Guardian, Address, Relationship
│   ├── iban.py             # Value object IBAN (ISO 13616, mod 97)
│   ├── timetable.py        # Servicio de dominio: ocupación, reserva y sugerencia de franjas
│   ├── text.py             # Normalización de texto (tildes, mayúsculas)
│   └── errors.py           # ValidationError, NotFoundError, ConflictError, CapacityError
├── application/
│   ├── ports.py            # Interfaces: repositorios, UnitOfWork, Clock, IdGenerator
│   ├── dto.py              # Comandos de entrada y vistas de salida (solo primitivos)
│   ├── mappers.py          # DTO <-> dominio
│   ├── academies.py        # CreateAcademy, UpdateSchedule, GetAcademy, ListAcademies
│   ├── enrolment.py        # EnrolStudent, ListSlots, ListStudents, GetStudent
│   └── security.py         # Role, Principal, ApiToken; Issue/List/Revoke/Authenticate
├── infrastructure/
│   ├── files/              # Adaptador de persistencia JSON (atómico, con cerrojo)
│   ├── memory.py           # Adaptador en memoria (tests)
│   ├── serialization.py    # Dominio <-> JSON con schema_version
│   └── system.py           # Reloj y generador de UUID
├── interfaces/
│   ├── cli/                # CLI de superusuario (argparse)
│   └── http/               # API FastAPI: schemas, errores, dependencias, rutas
└── bootstrap.py            # Composition root: conecta puertos y adaptadores
```

## Decisiones (ADR resumidos)

### ADR-001: Arquitectura hexagonal con casos de uso explícitos

Cada operación de negocio es una clase con un método `execute(command)`.
La CLI y la API HTTP son adaptadores finos que traducen su entrada a un comando y su salida a una vista.

Así, la CLI de superusuario ejecuta **exactamente la misma lógica** que usará el frontend web. Esto la convierte en un demostrador y tester fiable del backend.

### ADR-002: La CLI llama a los casos de uso en proceso

Así se decidió para la v0.1: es más simple y no necesita un servidor.

La CLI actúa como superusuario local: quien tiene acceso a la máquina y a `data/` ya tiene acceso a todo. La capa HTTP se prueba con sus propios tests (`tests/api`). Si hiciera falta, la CLI podría usar un adaptador HTTP con la misma interfaz que `Application` sin cambiar sus comandos.

### ADR-003: Multi-tenant desde el día 1

Todo cuelga de una academia (`academy_id`): los datos, la configuración horaria y el aislamiento.

- En ficheros, cada academia tiene su propio directorio.
- En base de datos será una columna `academy_id`, con filtrado obligatorio en los repositorios (y opcionalmente *row-level security*).

El identificador es un *slug* legible (`valencia-centro`) y seguro para rutas y URLs.

### ADR-004: Persistencia en JSON tras un `UnitOfWork`

- Un fichero por agregado (`academy.json`, `students/<id>.json`), con `schema_version` para poder migrar.
- La escritura es atómica: fichero temporal + `os.replace`.
- Un cerrojo exclusivo (`flock`) envuelve cada transacción. La comprobación de plazas y la escritura ocurren dentro del mismo cerrojo, así que la capacidad de una clase nunca se supera.
- Las escrituras se aplazan hasta `commit()`. Si algo falla, no se escribe nada.

Migrar a PostgreSQL consistirá en implementar `UnitOfWork` y los repositorios con SQLAlchemy y cambiar una línea en `bootstrap.py`. Los casos de uso no cambian.

El cerrojo global es suficiente para una sola máquina. En producción, la base de datos garantizará la capacidad con transacciones `SERIALIZABLE`, con `SELECT … FOR UPDATE` sobre la clase o con una restricción.

### ADR-005: Modelo horario

- `ScheduleSettings` es configurable por academia. Define:
  - los días de apertura;
  - las horas de apertura y cierre;
  - la duración de la sesión;
  - las sesiones por alumno y semana;
  - la capacidad máxima por clase.
- Las **franjas** (`TimeSlot`) se derivan de esa configuración y tienen un ID estable `DÍA-HHMM`. Una clase es una franja semanal recurrente.
- Un alumno ocupa exactamente `sessions_per_week` franjas distintas.
- Los cambios de configuración se validan contra los alumnos existentes (`schedule_change_conflicts`).
- En la v0.1, los grupos se forman **solo por franja**. El `level` del alumno ya se guarda, así que agrupar por nivel (algo habitual en el método Singapur) se podrá añadir después sin migrar datos.

### ADR-006: Datos personales y bancarios

- La fecha de nacimiento se guarda en lugar de la edad, que se calcula.
- El IBAN es un value object validado: `str()` y `repr()` lo enmascaran, y las vistas solo exponen `iban_masked`.
- Cada alumno tiene entre 1 y 2 tutores legales, y exactamente uno es el titular de la cuenta (necesario para el mandato SEPA).
- Los ficheros se crean con permisos `0600`.

### ADR-007: Sin dependencias de runtime en el núcleo

El dominio y la aplicación solo usan la biblioteca estándar: son portables, fáciles de testear y no tienen problemas de compatibilidad de versiones.

FastAPI y Uvicorn son un extra opcional (`pip install '.[api]'`). Las peticiones se validan con modelos Pydantic, que solo comprueban la forma y el tamaño. Las respuestas reutilizan directamente las vistas (dataclasses) de `application/dto.py`.

### ADR-008: Autenticación por token y autorización por tenant

- **Credencial**: token Bearer opaco `sam_<id>_<secreto>`.
  - El secreto tiene 256 bits aleatorios.
  - Solo se guarda su SHA-256: con esa entropía no hace falta un KDF lento.
  - Se compara en tiempo constante.
  - Lo emite el superusuario desde la CLI, se muestra una sola vez y se puede revocar.
- **Identidad**: `Principal` (id, nombre, rol, academia). La API solo trabaja con `Principal`, no con el token. Por eso cambiar a OIDC/JWT consistirá en reemplazar la dependencia `current_principal`, y las rutas no cambian.
- **Autorización**: las reglas están en la capa de aplicación (`Principal.ensure_can_access` y `ensure_superadmin`). Las aplican dos dependencias de FastAPI:
  - `academy_scope` protege toda ruta con `{academy_id}`;
  - `require_superadmin` protege la creación de academias y el cambio de horario.
- **Respuestas**: 401 cuando falta el token o no es válido, siempre con el mismo mensaje para no revelar si un token existe. 403 cuando el token es válido pero no tiene permiso.
- **Garantías por test**: un test recorre todas las rutas de `/api/v1` y exige 401 sin token. Otro comprueba que un franquiciado recibe 403 en cualquier ruta de otra academia.

### ADR-009: Contrato HTTP

- Rutas versionadas (`/api/v1`). Los `operationId` son estables (`enrol_student`, `list_slots`…) para generar el cliente TypeScript.
- Las creaciones devuelven `201` con cabecera `Location`.
- Todos los errores usan un único formato, `{"error": {"code", "message", "field"}}`, documentado en OpenAPI como `ErrorResponse`. El frontend decide con `code`; `message` se puede mostrar al usuario.
- Las respuestas llevan `Cache-Control: no-store`. CORS está desactivado salvo que se configure (`SAMACADEMY_CORS_ORIGINS`).
- El servidor escucha en `127.0.0.1` por defecto. Los errores inesperados se registran en el log y nunca exponen trazas al cliente.
- Los endpoints son síncronos: FastAPI los ejecuta en un pool de hilos y el cerrojo de la unidad de trabajo los serializa. Hay un test con 20 altas concurrentes sobre una clase de 3 plazas: se admiten exactamente 3.

## Estrategia de tests

| Nivel        | Carpeta                    | Qué cubre                                               |
|--------------|----------------------------|---------------------------------------------------------|
| Dominio      | `tests/unit/domain`        | Reglas puras: IBAN, horario, capacidad, validaciones    |
| Aplicación   | `tests/unit/application`   | Casos de uso con el repositorio en memoria              |
| Integración  | `tests/integration`        | Ficheros: ida y vuelta, permisos, rollback, path traversal, concurrencia |
| API          | `tests/api`                | Contrato HTTP, autenticación, aislamiento entre academias, errores, CORS |
| Extremo a extremo | `tests/e2e`           | CLI completa, incluido el asistente interactivo y los tokens |

## Hoja de ruta propuesta

1. ~~**API HTTP (FastAPI)**~~ ✓ (v0.2)
2. ~~**Autenticación y autorización** con roles `superadmin` y `franchisee`~~ ✓ (tokens propios). Pendiente: OIDC/JWT con un proveedor de identidad, usuarios por persona y caducidad de los tokens.
3. **PostgreSQL** + SQLAlchemy + Alembic. Migración de los JSON existentes mediante `serialization.py`.
4. **Frontend TypeScript** con un cliente generado desde OpenAPI.
5. **Gestión de alumnos**:
   - baja/reactivación (el modelo ya tiene `status`);
   - cambio de franja;
   - edición de datos;
   - grupos por nivel.
6. **Cumplimiento RGPD**:
   - cifrado del IBAN en reposo;
   - registro de auditoría;
   - consentimientos;
   - derecho de supresión.
7. **Observabilidad y despliegue**: logging estructurado, contenedores, CI (ruff + mypy + pytest).
