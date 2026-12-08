"""SAM Academy: gestión de academias de matemáticas (método Singapur).

Capas (arquitectura hexagonal):

- ``domain``: entidades, value objects y reglas de negocio. Sin dependencias.
- ``application``: casos de uso, DTOs y puertos (interfaces) que la
  infraestructura implementa.
- ``infrastructure``: adaptadores concretos (persistencia en ficheros JSON,
  reloj del sistema, generador de identificadores...).
- ``interfaces``: puntos de entrada (CLI de administración; en el futuro, API
  HTTP para el frontend web).
"""

__version__ = "0.2.0"
