# Arquitectura

## Visión

```
            ┌──────────────────────┐      ┌───────────────────────────┐
            │ Frontend web (TS)    │      │ CLI superusuario (Python) │
            │ franquiciados        │      │ administración / demo     │
            └──────────┬───────────┘      └─────────────┬─────────────┘
                       │ HTTP/JSON (futuro)             │ en proceso
            ┌──────────▼───────────┐                    │
            │ API HTTP (futuro)    │                    │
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
│   └── enrolment.py        # EnrolStudent, ListSlots, ListStudents, GetStudent
├── infrastructure/
│   ├── files/              # Adaptador de persistencia JSON (atómico, con cerrojo)
│   ├── memory.py           # Adaptador en memoria (tests)
│   ├── serialization.py    # Dominio <-> JSON con schema_version
│   └── system.py           # Reloj y generador de UUID
├── interfaces/cli/         # CLI de superusuario (argparse)
└── bootstrap.py            # Composition root: conecta puertos y adaptadores
```

## Decisiones (ADR resumidos)

### ADR-001: Arquitectura hexagonal con casos de uso explícitos

Cada operación de negocio es una clase con un método `execute(command)`.
La CLI de hoy y la API HTTP de mañana son adaptadores finos que traducen su entrada a un comando y su salida a una vista.

Así, la CLI de superusuario ejecuta **exactamente la misma lógica** que usará el frontend web. Esto la convierte en un demostrador y tester fiable del backend.

### ADR-002: La CLI llama a los casos de uso en proceso

Así se decidió para la v0.1: es más simple y no necesita un servidor.

Cuando exista la API, se podrá añadir un adaptador HTTP con la misma interfaz que `Application`. La CLI podrá entonces probar también la capa HTTP sin cambiar sus comandos.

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

La API usará FastAPI. Los DTOs de `application/dto.py` (dataclasses con primitivos) se pueden reflejar en modelos Pydantic y en tipos TypeScript generados desde OpenAPI.

## Estrategia de tests

| Nivel        | Carpeta                    | Qué cubre                                               |
|--------------|----------------------------|---------------------------------------------------------|
| Dominio      | `tests/unit/domain`        | Reglas puras: IBAN, horario, capacidad, validaciones    |
| Aplicación   | `tests/unit/application`   | Casos de uso con el repositorio en memoria              |
| Integración  | `tests/integration`        | Ficheros: ida y vuelta, permisos, rollback, path traversal |
| Extremo a extremo | `tests/e2e`           | CLI completa, incluido el asistente interactivo         |

## Hoja de ruta propuesta

1. **API HTTP (FastAPI)** en `interfaces/http/`.
   - Mismos casos de uso, OpenAPI y errores de dominio → 400, 404 o 409.
   - El tenant se resuelve a partir del token.
2. **Autenticación y autorización**: roles `superadmin` (todas las academias) y `franchisee` (solo la suya). OIDC/JWT.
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
