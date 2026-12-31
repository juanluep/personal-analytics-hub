# Especificación funcional

## Alcance y criterios
Aplicación personal para un usuario con acceso móvil y escritorio. Los periodos son día local, semana de lunes a domingo, mes, año y rango personalizado. Mostrar unidades, fecha de última actualización, cobertura y origen. Las cifras no disponibles no se representan como cero.

| ID | Requisito | Criterio de aceptación |
|---|---|---|
| F01 | Modalidad diaria de trabajo | Dos booleanos independientes oficina y teletrabajo, cada uno verdadero/falso/desconocido y editable. Mostrar ambos si suceden el mismo día. No registrar horas laborales. Oficina inferida con presencia >=60 min en su zona; teletrabajo según señal HA validada de 15 min. Sin evidencia suficiente, no afirmar descanso. No limitar automáticamente a lunes-viernes. |
| F02 | Pilates | Contar sesiones con permanencia >=30 min en zona Pilates, evitar duplicados por jitter; mostrar sí/no/dudoso y duración si hay cobertura. Permitir corrección manual. |
| F03 | Restauración | Detectar paradas, identificar bares/restaurantes/cafeterías (también desayunos; incluir pub y comida rápida como categorías configurables), contar visitas por día y distinguir locales únicos. Conservar pendientes y descartes. |
| F04 | Climatización | Mostrar por equipo modo, si estuvo encendido, tiempo encendido y energía del periodo; sumar equipo-horas como tal y calcular por separado tiempo de al menos un equipo encendido mediante unión de intervalos. Tiempo efectivo de compresor no disponible hasta validar. |
| F05 | Energía doméstica | Calcular producción, importación, exportación, consumo, solar autoconsumida y porcentajes cuando existan datos compatibles. Mostrar consumo individual de cuatro aires y termos fiables, sin doble conteo. |
| F06 | Meteorología | Media de Sevilla, máximas, mínimas, lluvia, horas de sol y radiación; indicar medición de estación frente a reanálisis/estimación. No presentar modelo como observación. |
| F07 | Revisión de visitas | Bandeja de candidatos con punto aproximado, precisión, hora, duración y explicaciones; confirmar, editar, asociar local existente, crear local privado o descartar; historial de correcciones y recálculo. |
| F08 | Contribución OSM | Abrir editor iD centrado en ubicación revisada; opción nota manual; fase posterior propuestas de cambios vía OAuth, con vista previa y confirmación explícita. No publicar datos de desplazamientos. |
| F09 | Informes | Correo HTML diario 06:00 (día anterior) y semanal lunes 06:00 (semana anterior), horarios editables. Mostrar indicadores, cambios y ausencia de datos. IA opcional; informe determinista sin IA. Evitar envíos duplicados automáticos. |
| F10 | Dashboard | Vista responsive privada, PWA opcional, selección de periodo, histórico, gráficos y revisión de pendientes. Exportación personal CSV/JSON; no compartir por defecto. |
| F11 | Calidad | Mostrar provisional/parcial/estimado/revisado/error y marcas de actualización. Datos manuales conservados al recalcular. |
| F12 | Operación | Estado de fuentes, ejecución y errores sin secretos, alertas de indisponibilidad, copias y restauración probada. |

## Fuera del MVP
Automatizar control de termos o HVAC, tarifas y compensación exactas (faltan contratos), predicción solar, jardinería, finanzas, salud, métricas de productividad, calendarios corporativos. Grafana como visualización técnica opcional; no sustituye el frontend de revisión.

## Reglas transversales
- Configuración inicial de un usuario; no multiusuario ni aplicación comercial en el MVP.
- Datos brutos y derivados separados. Versionar algoritmos y respetar correcciones.
- Los resúmenes diarios son instantáneas revisables; semanal suma días/incrementos y calcula ratios ponderados, no medias simples de porcentajes.
- Un informe atrasado por fuente ausente no se bloquea indefinidamente: enviar marcado parcial y actualizar dashboard después, sin reenvío automático no solicitado.
- La preferencia explícita es no medir horas trabajadas, aun cuando HA conserve presencia en oficina; usar solo la permanencia necesaria para la clasificación.
