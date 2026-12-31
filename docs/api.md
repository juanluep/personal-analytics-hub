# Contrato API propuesto (v1)

JSON bajo /api/v1, autenticación en todas las rutas privadas, sesión segura de mismo origen, validación de CSRF en mutaciones. UTC para timestamps ISO 8601, fechas civiles YYYY-MM-DD. Errores estructurados {code,message,details} sin datos privados. Paginación por cursor para listados largos, límites explícitos y orden estable. Nunca enviar token HA al cliente.

| Método | Ruta | Finalidad |
|---|---|---|
| GET | /health/live | Liveness, sin detalles internos |
| GET | /health/ready | Readiness mínimo, sin secretos |
| POST | /api/v1/auth/login | Sesión |
| POST | /api/v1/auth/logout | Invalidar sesión |
| GET | /api/v1/dashboard?start=&end= | Resumen agregado con rango [start,end), timezone |
| GET | /api/v1/energy?start=&end= | Serie por día y desglose |
| GET | /api/v1/climate?start=&end= | Equipos, energía, horas, calidad |
| GET | /api/v1/activity?start=&end= | Modalidad diaria, Pilates, conteos |
| PATCH | /api/v1/activity/{date} | Corrección manual con revisión esperada |
| GET | /api/v1/visits?status=&start=&end=&cursor= | Bandeja |
| GET | /api/v1/visits/{id} | Detalle y candidatos |
| PATCH | /api/v1/visits/{id} | Confirmar/descartar/corregir/asociar; optimistic locking |
| POST | /api/v1/places | Crear local privado |
| PATCH | /api/v1/places/{id} | Corregir catálogo privado |
| GET | /api/v1/weather?start=&end= | Datos y fuentes |
| GET | /api/v1/sources | Estado y última actualización |
| GET | /api/v1/reports | Historial |
| GET | /api/v1/reports/{id} | Informe guardado |
| POST | /api/v1/reports/preview | Generar sin enviar |
| POST | /api/v1/reports/{id}/send | Envío explícito, idempotency key |
| GET/PATCH | /api/v1/settings | Preferencias no secretas |
| POST | /api/v1/osm/proposals | Crear borrador local (fase futura) |
| POST | /api/v1/osm/proposals/{id}/publish | Confirmación y autorización explícitas, apagada por defecto |

Ejemplo de métrica sintética:
~~~json
{"key":"solar_production","date":"2027-01-02","value":12.8,"unit":"kWh","quality":["derived"],"coverage":1.0,"source":"huawei_local","updated_at":"2027-01-03T00:10:00Z"}
~~~
Si no hay datos: value=null, quality=["missing"]. Para ratios añadir denominador y cobertura. Una revisión conflictiva devuelve 409; no se pierde el cambio previo. No incluir endpoint público de GPS ni exponer exportaciones sin sesión.
