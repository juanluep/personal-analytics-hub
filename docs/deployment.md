# Despliegue y operación

## Infraestructura confirmada
VPS srv2247560, Ubuntu 26.04.1 LTS, 2 CPU, 7,7 GiB RAM, 96 GB disco. Docker/Compose existentes; /opt/stacks/personal-analytics-hub creado. PostgreSQL 18.7 contenedor postgres18, BD personal_analytics, usuario pah_app, UTF-8 y TimeZone Europe/Madrid. Conexión probada desde contenedor en pah_backend por DNS postgres18:5432. Password fuera del paquete. Sin PostGIS.

Redes: proxy externa existente (Traefik v3), odoo_backend interna, pah_backend externa bridge creada y conectada. /opt/stacks/odoo/compose.yaml modificado para incluir en postgres redes backend y pah_backend, declaración pah_backend external:true; validación compose config --quiet correcta. No recrear contenedor de PostgreSQL solo para aplicar red ya conectada. PGDATA /var/lib/postgresql/data/pgdata en volumen odoo_postgres-data: conservar sin intervención.

## Topología PAH
| Servicio | Redes | Acceso |
|---|---|---|
| pah-api | pah_backend, red interna UI o proxy si necesario | Solo a través del frontend/proxy |
| pah-worker | pah_backend | Egreso HA, OSM, clima, SMTP; sin puertos |
| pah-web | proxy y red privada API | Traefik HTTPS + sesión |
| postgres18 existente | odoo_backend y pah_backend | Sin publicar 5432 |
| Grafana opcional | red privada controlada | No MVP, rol solo lectura |

En Compose de PAH declarar pah_backend y proxy como external:true (nombres exactos); no declarar postgres18 como servicio nuevo en producción. Si API/web usan red interna propia, no conectar a proxy innecesariamente. No fijar IPs. Evitar rutas Traefik ambiguas configurando traefik.docker.network=proxy y puerto interno del web. Seleccionar dominio y certificado con usuario; certresolver le usado por Odoo, confirmar Traefik y middleware vigente. Un único origen HTTPS, proxy interno /api al backend. No reutilizar dominio Odoo.

## Desarrollo
Mac personal, repositorio privado, Docker Compose dev con PostgreSQL desechable y puertos loopback, datos sintéticos, .env local. Documentar comandos de arranque y migraciones tras implementar; nunca ejecutar tests contra producción. No se incluye compose ejecutable en este paquete.

## Primer despliegue (cuando código y pruebas listos)
1. Confirmar conectividad HA/DB y credenciales rol mínimo. Verificar backups y capacidad actual, aprobar dominio/SMTP/IA. Opcional swap 4 GiB, operación independiente.
2. Clonar repositorio privado en /opt/stacks/personal-analytics-hub con clave personal. Configurar .env protegido. Verificar redes con docker network inspect. Revisar Compose sin imprimir secretos (docker compose config --quiet).
3. Construir imágenes con versiones fijas; revisar consumo, ejecutar tests/migración primero en staging. Copia de PAH, aprobar migración producción. No ejecutar down -v ni prune.
4. Levantar solo stack PAH, no stack Odoo. Comprobar health, rutas TLS, logs y reanudación; validar ingesta de solo lectura y cobertura.
5. Configurar Uptime Kuma para health mínimo y monitor de jobs, logs via Dozzle; Portainer opcional. Activar informes solo tras prueba de vista previa y destinatario. Activar OSM/IA explícitamente después.
6. Rollback: conservar imagen/tag/revisión, detener PAH si falla, volver a versión compatible y restaurar BD PAH si necesario, sin tocar Odoo. No automatizar downgrade destructivo.

## Operación
Backups diarios cifrados de la BD PAH (pg_dump formato custom, credenciales seguras y almacenamiento externo al VPS); excluir coordenadas crudas o rotarlas conforme a retención. Ensayar pg_restore en BD aislada y comprobar recuentos/contexto. Vigilar CPU/RAM/disco, última ingesta, errores por fuente, cola y retraso de informes. Limitar worker, API y frontend según mediciones; intervalo de referencia 60s y pequeños lotes. Mantener PostgreSQL/Traefik por su proceso de mantenimiento independiente.
