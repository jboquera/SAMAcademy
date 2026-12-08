# SAM Academy

Backend en Python para la gestión de academias de matemáticas con el método Singapur.
Es la base de un SaaS multi-academia (franquicias) que tendrá un frontend web en TypeScript.

Esta primera versión incluye:

- **El núcleo del backend**: dominio, casos de uso y persistencia en ficheros JSON locales.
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

## Requisitos e instalación

Python ≥ 3.12. El núcleo no tiene dependencias externas.

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'      # dev = pytest, ruff, mypy
```

## Uso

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
En [examples/alumno.json](examples/alumno.json) tienes el formato JSON del alta, que será el mismo que acepte la futura API HTTP.

Códigos de salida:

- `0`: correcto
- `1`: error de negocio (datos no válidos, clase completa…)
- `2`: uso incorrecto
- `130`: operación cancelada

## Desarrollo

```bash
.venv/bin/pytest              # tests: dominio, casos de uso, persistencia y CLI de extremo a extremo
.venv/bin/ruff check src tests && .venv/bin/ruff format --check src tests
.venv/bin/mypy                # tipado estricto
```

## Protección de datos

Los ficheros de `data/` contienen datos personales de menores y datos bancarios, sujetos al RGPD. Por eso:

- se crean con permisos `0600` (directorios `0700`);
- `data/` está en `.gitignore` y **nunca debe versionarse**;
- el IBAN completo no sale nunca de la capa de aplicación: las vistas y los listados lo muestran enmascarado.

Si vas a trabajar con datos reales, la hoja de ruta incluye además cifrado en reposo y registro de auditoría.
