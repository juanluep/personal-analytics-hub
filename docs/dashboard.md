# Interfaz y resúmenes

## Diseño
Aplicación propia React + TypeScript + Vite, Tailwind, ECharts, Leaflet. Responsive desde 360 px, navegación Inicio / Actividad / Energía / Visitas / Informes / Ajustes. En móvil priorizar tarjetas y revisión rápida; accesible con teclado, estados no solo por color, etiquetas ES, formatos es-ES y modo oscuro opcional. Grafana puede añadirse para diagnóstico, no requerido.

## Pantallas
- Inicio: selector hoy/ayer/semana/mes/año/rango; tarjetas trabajo diario, Pilates, restauración, climatización, producción/consumo, meteorología. Mostrar fecha/hora, fuente y estado de calidad. Comparativa con periodo anterior de igual longitud si cobertura comparable.
- Actividad: calendario diario (oficina/teletrabajo/ambos/desconocido), Pilates y revisión manual. No mostrar horas laborales.
- Energía: líneas potencia W, barras energía kWh, balance solar/red/casa, ratios y consumo por aparato. Tiempo de aire en h/min, etiquetar horas-equipo y tiempo de casa. Evitar extrapolar datos ausentes.
- Visitas: bandeja filtros pendientes/probables/confirmadas/descartadas, contador de visitas y locales; mapa de parada y candidatos con círculo de precisión y atribución OSM. Ver docs/openstreetmap.md.
- Meteorología: series media/máx/mín, lluvia y radiación; fuente observación/reanálisis y días faltantes.
- Informes: historial y vista previa sin envío, periodo/fuente/calidad, botón de envío con confirmación; estado entregado/pendiente/fallido/incierto.
- Ajustes: umbrales, retención, preferencias horarias, fuentes, estado de conexiones, edición OSM y envío IA apagados por defecto. No mostrar secretos en UI; no exponer datos a terceros sin aprobación.

## Informes
Diario 06:00 Europe/Madrid sobre día anterior; semanal lunes 06:00 sobre semana anterior. Mensual opcional. Generar instantánea con versión de cálculo, listar principales KPI y pendientes de revisar. Tablas y texto accesibles por correo HTML con alternativa texto plano. SMTP TLS, destino personal configurable, sin adjuntar recorridos ni mapas sensibles. Deduplicar por periodo/tipo; registrar message ID y estado. En fallo de confirmación SMTP, gestionar como incierto antes de reintentar.

IA de runtime opcional: recibir solo JSON agregado sin nombres de lugares, coordenadas, emails ni identificadores HA; instruir no inventar métricas, distinguir estimación y recomendar de forma prudente. Validar cifras y formato, fallback Jinja2 determinista ante error/timeout. Proveedor personal (Google Gemini/OpenCode o compatible solo si dispone de API adecuada y autorización), coste y modelo elegidos aparte; OpenCode asistente de desarrollo no implica API de producción ni que su suscripción cubra IA de informes.

## PWA
Manifest, icono propio, responsive, instalación Android; HTTPS necesario. Cachear solo assets públicos versionados; no cachear API privada, sesiones, ubicaciones ni informes. Offline mostrar aviso, no fingir datos recientes. Cierre sesión limpia datos locales.
