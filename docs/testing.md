# Pruebas y criterios de aceptación

Pytest + fixtures sintéticos para dominio y conectores; PostgreSQL 18 desechable para integración y Alembic; frontend tests y Playwright para flujos. No usar HA real, datos personales ni APIs públicas durante CI. Mockear HTTP/WebSocket, SMTP y LLM. Registrar pruebas manuales por separado.

| Caso | Entrada / acción | Esperado |
|---|---|---|
| T01 | REST historia 7d con end_time | Todos los días disponibles; sin end_time se detecta intervalo erróneo; parser lista por entidad |
| T02 | Repetir ingesta y reconexión solapada | Sin duplicados, cursor persistente, datos fuera de orden reconciliados |
| T03 | HA token inválido / 429 / timeout | Estado fuente error saneado, backoff, no falso cero |
| T04 | Día DST de 23/25h y cruce medianoche | Límites Europe/Madrid, duración real, sin doble conteo |
| T05 | S=0 W,R=-1421 W | Consumo/importación 1421 W, export 0 |
| T06 | P=12.8,I=5.2,X=3.2 kWh | C=14.8,A=9.6, 75%, 64.86% |
| T07 | Contador reinicia o cae, dato ausente | No delta gigante; calidad partial/invalid, sin cero artificial |
| T08 | Fuentes local/Kiosk simultáneas | Una producción por periodo, sin suma |
| T09 | Dos climas on simultáneos | Horas-equipo y unión de tiempo diferenciadas; unavailable no off |
| T10 | Hz>0 y potencia/corriente cero | Compresor no confirmado, duración NULL |
| T11 | Webhook personal/profesional, señal perdida <15 min, luego 15 min | Solo último caso registra sí; caducidad invalidada, sin horas trabajo |
| T12 | Medianoche/HA reinicio con flag restaurado | No atribuir día sin evidencia, recuperar registros anteriores |
| T13 | Trabajo y teletrabajo mismo día | Ambos true, híbrido; desconocido si sin cobertura |
| T14 | 5 min tránsito, 15 min parada, GPS 100 m, muestra única vieja | Tránsito no visita; parada evaluada; baja confianza pendiente; muestra vieja no confirma |
| T15 | Jitter zona/unión de visita, regreso posterior | Sin doble conteo; segunda visita solo con salida acreditada |
| T16 | Sin OSM, dos candidatos similares, HTTP 429 | Pendiente visible; conservar datos, reintento limitado |
| T17 | Corrección manual a nuevo local | Persiste, histórico recalculado, próxima visita puede reconocerlo |
| T18 | Propuesta OSM sin confirmación / conflicto versión | No envío; conflicto solicita revisar; ningún dato personal publicado |
| T19 | Weather arrays inconsistentes/null, segundos de sol | Rechazo o parcial; conversión /3600; fuente etiquetada |
| T20 | AEMET llega después de reanálisis | Actualiza métrica y revisión, conserva provenance, no correo duplicado |
| T21 | Informe diario y retry/SMTP incierto | Una intención de envío por periodo; preview sin envío; revisar estado incierto |
| T22 | IA timeout o alucinación | Fallback determinista; sin PII, cifras verificadas |
| T23 | Usuario no autenticado, CSRF, revisión obsoleta | Sin acceso privado, 403/409 según caso |
| T24 | Vencen 7 días GPS | Purga incluyendo copias derivadas; visitas confirmadas conservan catálogo |
| T25 | PWA offline | No datos privados cacheados, aviso claro |
| T26 | pg_dump/restore de PAH | Recuperación comprobada aislada, otras BD intactas |

## Validación física pendiente con usuario
- Día soleado: comprobar signo de R, export/import, comparación de producción local/Kiosk, utility_meter día/mes/año y estabilidad 24–48h.
- Climatización: medir estado y contador durante uso; verificar horas diarias y 12 contadores iniciales unknown. Potencia efectiva queda pendiente.
- Termo patio: observar potencia/contador con uso real y timestamp; no emplearlo hasta comprobar.
- Pixel: bloqueado, fuera de casa y con datos móviles; precisión/frecuencia suficientes, entradas/salidas oficina/Pilates. No compartir ubicaciones en chat ni fixtures.
- Teletrabajo: cambio cuenta 15 min, regreso, fallo de red, Mac suspendido, reinicio y medianoche; comprobar indicador diario, incluyendo on anterior no explicado.
- End-to-end: informe diario y semanal sobre periodo cerrado, con ausencias explícitas, autenticación y móvil; enviar prueba solo bajo autorización.
