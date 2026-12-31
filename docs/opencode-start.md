# Primera petición a OpenCode

Desde la raíz del proyecto, inicia OpenCode con tus credenciales personales y pega:

> Lee AGENTS.md, README.md, docs/status.md, docs/functional.md, docs/architecture.md, docs/database.md, docs/security.md, docs/testing.md, docs/roadmap.md y el inventario config/entities.example.json. Este proyecto es personal, no corporativo. No utilices Codex ni conectores corporativos.
>
> Implementa exclusivamente la fase 1 en una rama local feature/foundation. Antes de programar, presenta un plan breve y enumera las decisiones o incompatibilidades que detectes. Crea el monorepo mínimo con backend FastAPI/Python 3.13, SQLAlchemy 2/Alembic/PostgreSQL 18, frontend React/TypeScript/Vite inicial, Compose de desarrollo aislado, configuración segura, health endpoints, estructura de conectores, migración base y tests. Define un conector HA de solo lectura con REST/history y WebSocket, mocks, deduplicación, cursores y control de calidad según los documentos. Usa datos sintéticos; no contactes HA ni bases de producción sin mi confirmación. No implementes todas las fases de golpe, no publiques nada en OSM, no envíes correos y no despliegues.
>
> Fija y verifica las versiones necesarias. Ejecuta las pruebas y linters, documenta comandos reales, y actualiza docs/status.md con evidencia. Al finalizar indica qué funciona, qué no se ha probado y el próximo paso. No hagas push sin permiso.

Si prefieres que OpenCode planifique antes de modificar nada, usa su modo de planificación y aprueba el plan antes de ejecutar. Elige un modelo de tu cuenta personal según coste y capacidad; todavía no está decidido. No pegues .env, tokens, exportaciones GPS ni contraseñas en el prompt.
