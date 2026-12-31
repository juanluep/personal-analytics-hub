# Meteorología de Sevilla

## Requisito y decisión pendiente
El usuario pidió temperatura media diaria de datos reales. Open-Meteo archive ya responde desde VPS, pero sus datos proceden de modelos/reanálisis, no son mediciones directas de estación. Mantenerlo como fuente histórica complementaria/estimación etiquetada. Para cumplir la solicitud estricta, incorporar AEMET OpenData con observaciones climatológicas diarias de estación representativa de Sevilla (identificador pendiente de validar, no inventar). Elegir estación y confirmar disponibilidad de API key con el usuario. No combinar sin indicar método, estación y periodo.

## Open-Meteo (validado acceso)
Referencia pública centro Sevilla lat=37.3891 lon=-5.9845, zona Europe/Madrid. Respuesta de prueba 1–20 dic devolvió rejilla 37.363796,-5.976074 y elevación 18 m. Guardar rejilla real además de coordenada solicitada. No usar domicilio.
~~~
GET https://archive-api.open-meteo.com/v1/archive
latitude=37.3891
longitude=-5.9845
start_date=2026-12-01
end_date=2026-12-20
daily=temperature_2m_mean,temperature_2m_max,temperature_2m_min,precipitation_sum,sunshine_duration,shortwave_radiation_sum
timezone=Europe/Madrid
~~~
Respuesta arrays paralelos: comprobar longitudes, fechas, unidades, nulls y modelo. °C, mm, sol en segundos (display horas = s/3600), radiación MJ/m². Humedad media opcional según variables disponibles (no probada). Fijar dataset/modelo tras comprobar que cubre variables (ERA5/ERA5-Land pueden tener retraso de varios días); no mezclar sin metadatos. La prueba original no fijó modelo. No etiquetar salida como medida de estación.

## AEMET
Documentación https://opendata.aemet.es/centrodedescargas/inicio. Validar estación dentro de Sevilla o próxima y su representatividad; almacenar identificador, nombre, periodo y fuente. Obtener climatología diaria con API key en secreto; validar contrato en documentación, descarga de resultado según URL/metadatos que devuelva el servicio. Manejar campos con coma decimal, indicios de precipitación inapreciable, nulos, calidad y retraso. Usar media publicada, no inventar media (máx+mín)/2 salvo método explícito y etiquetado. Verificar posibles limitaciones de radiación/horas de sol; usar fuentes separadas si faltan.

## Plan de ejecución
- Job diario tras medianoche y nueva consulta antes de 06:00. Recuperar últimos 10 días como ventana configurable, upsert por fecha y fuente.
- Si no hay observación reciente, mostrar pendiente o reanálisis disponible identificado. Previsión o historical forecast solo si se desea como aproximación diferenciada, nunca definitiva.
- Reconciliar días cuando llega observación; dashboard conserva fecha de actualización y método, no reenviar automáticamente correos.
- Comparar energía diaria con lluvia, radiación, temperaturas, no atribuir causalidad sin datos.
- La API gratuita Open-Meteo revisada es para uso no comercial, con límites publicados 10.000/día, 5.000/h y 600/min; respetar límites y CC BY 4.0, atribuir fuente en UI/correo. Revisar términos antes de producción (ver referencias).
