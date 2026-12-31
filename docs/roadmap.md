# Roadmap ejecutable

## Fase 0 — Preparación (realizada en gran parte)
Inventario, conectividad, Huawei local, paquetes PAH, geolocalización y webhook, consulta Open-Meteo, base de datos y redes. Ver docs/status.md: no confundir configurado con validado.

## 1 — Fundamentos e ingesta (prioridad)
- Inicializar monorepo, entorno Python y frontend mínimo, dependencias fijadas, Compose dev, Alembic, configuración validada, pruebas, documentación de comandos.
- Modelos data_sources/entities/state_events/collection_runs/cursors y mapa declarativo. Implementar HA mock + conector REST, WebSocket, backfill, idempotencia, calidad, logs y health.
- Entrega: pruebas T01–T04, T23, conectividad autorizada de solo lectura, ingesta mínima sin producción alterada. Priorizar captura cuanto antes para no perder registros; GPS solo tras confirmar privacidad/TTL.

## 2 — Energía y climatización
Deltas por día, cobertura, validación de signos, historial, dashboard/API mínimo. Consumos individuales y tiempos por equipos. No compresor efectivo hasta validación. Contrastar helpers HA. Entrega: T05–T10 + validación física.

## 3 — Actividad y movilidad
Clasificación oficina/teletrabajo independiente y Pilates, corrección manual; señales desconocidas. Implementar ubicación y purga, paradas, catálogo privado, scoring, bandeja. Primero mocks/sintéticos, después OSM de lectura autorizado con límites. Entrega: T11–T17, T24 y pruebas de campo.

## 4 — Meteorología
Adaptador Open-Meteo, etiquetado de reanálisis, AEMET observaciones, actualización tardía y atribución. Entrega T19–T20; confirmar estación y fuente observacional antes de declarar F06 completo.

## 5 — Dashboard y PWA
Inicio responsive, vistas energía, actividad, clima, visitas, preferencias, autenticación, accesibilidad y exportación. Gráficos consistentes, estados vacíos, pendientes editables. Entrega Playwright, T23–T25. Grafana opcional si aporta valor técnico.

## 6 — Informes
Jinja2 HTML/texto, generación 06:00 y lunes, snapshot, deduplicación, SMTP TLS, IA agregada opcional. Entrega T21–T22, vista previa y prueba autorizada. No usar suscripciones profesionales.

## 7 — Producción
Revisión seguridad, credenciales, despliegue PAH únicamente, backups/retención, Uptime Kuma, logs y rollback. Entrega T26 y revisión de aislamiento; no afectar Odoo.
Se puede desplegar un worker de ingesta antes de terminar toda la UI una vez que seguridad y pruebas de ingesta estén aprobadas.

## 8 — OSM contribuciones y ampliaciones
Enlace a iD primero, notas manuales, luego OAuth/API de publicación revisada, T18. Tarifas, previsión solar, automatización de termos, jardinería y Grafana se evalúan después; no son bloqueos.
