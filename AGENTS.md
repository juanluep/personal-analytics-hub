# Instrucciones de proyecto para OpenCode

## Contexto y límites
- Proyecto Personal Analytics Hub (PAH), de uso personal, independiente del trabajo de Juanlu.
- Responder, documentar y mostrar la interfaz en español de España, de tú. Código e identificadores técnicos en inglés.
- Leer README, docs/status.md, docs/functional.md, docs/architecture.md, docs/security.md y la fase activa de docs/roadmap.md antes de cambiar código. Consultar el documento específico para cada módulo. Los requisitos del usuario prevalecen sobre propuestas anteriores.
- No usar Codex, cuentas corporativas, VPN de empresa, repositorios de trabajo ni modelos de IA corporativos. OpenCode será el asistente de programación. El proveedor de IA de ejecución es independiente, configurable y opcional.
- No modificar HA, Odoo, redes, PostgreSQL compartido ni Traefik sin autorización explícita. No ejecutar despliegues, migraciones de producción, acciones de dispositivos, publicaciones en OSM o envíos reales de correo durante desarrollo por iniciativa propia.
- No inventar entidades ni declarar que algo está validado sin resultados. Distinguir datos medidos, inferidos, provisionales, ausentes y corregidos manualmente.

## Diseño
- Monorepo modular: Python 3.13, FastAPI, Pydantic, SQLAlchemy 2, Alembic, PostgreSQL 18; React/TypeScript/Vite, Tailwind, ECharts y Leaflet. APScheduler en un único worker, HTTPX y cliente WebSocket para HA, Jinja2 y SMTP para informes. Versiones exactas fijadas y comprobadas al implementar.
- PostgreSQL sin PostGIS al inicio. No instalar extensiones en la instancia de Odoo; emplear distancias Haversine en Python.
- Separar adaptadores, dominio, casos de uso, persistencia, API y UI. Los cálculos deben ser puros y comprobables; IA solo redacta sobre métricas agregadas.
- UTC/TIMESTAMPTZ para instantes; días, semanas ISO (lunes a domingo) y meses en Europe/Madrid. Usar intervalos semiabiertos [inicio, fin) y contemplar DST.
- Contadores: calcular diferencias por periodo con cobertura y detección de reinicios; no sumar absolutos ni convertir ausencia en cero. No duplicar fuentes solares ni agregar W con kWh. No inferir funcionamiento efectivo del compresor a partir de Hz sin validación.
- Teletrabajo solo sí/no por día, no tiempos, actividad del teclado, aplicaciones, contenido ni VPN. Mantener presencia/teletrabajo estimados separados de jornada real.
- Visitas: conservar paradas dudosas, edición manual persistente, distinguir visitas de establecimientos; nunca publicar coordenadas personales, recorridos o visitas en OSM. Cualquier publicación requiere confirmación independiente.
- Integraciones sustituibles, políticas de uso respetadas, caché y límites. No consultar OSM por cada posición. Solicitar aprobación antes de activar envíos externos de ubicaciones.
- API con autenticación, permisos, paginación, errores claros, métricas con calidad. Sin secretos, PII ni coordenadas en logs. Usar fixtures sintéticos.
- Preparar PWA móvil sin cachear respuestas privadas sensibles en service worker. Grafana opcional, no dependencia del MVP.

## Flujo de trabajo
1. Proponer plan pequeño, criterio de aceptación y archivos afectados.
2. Implementar una fase vertical con pruebas; no desarrollar todo de golpe.
3. Ejecutar linters, tests, revisión de migraciones y construcción; comunicar resultados exactos y lo no probado.
4. Actualizar README, estado, roadmap, decisiones y ejemplos seguros cuando cambien contratos.
5. No tocar archivos ajenos a la fase. No sobreescribir cambios del usuario. No usar operaciones Git destructivas.
6. Pedir confirmación para cambios irreversibles o externos; no hacer git push sin petición.
7. Terminar con resumen, comandos ejecutados, limitaciones y siguiente paso.

## Verificación prevista
Definir en la fase 1 comandos reproducibles (por ejemplo `pytest`, `ruff check .`, `ruff format --check .`, `npm run lint`, `npm run typecheck`, `npm run build`, `npm run test`, Playwright). Hasta que existan, no simular su ejecución. Las pruebas de integración usan una BD desechable y mocks; una prueba de conexión a producción necesita autorización, se limita a lectura y nunca imprime credenciales.

## Gestión de secretos
Usar configuración local ignorada por Git, variables de entorno o ficheros de secretos con permisos restringidos. No copiar tokens, contraseñas, webhooks, claves OAuth, coordenadas privadas ni registros personales en el prompt del modelo. No usar datos de producción como fixtures. No desactivar TLS.
