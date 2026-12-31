# Climatización

Cuatro equipos, todos con entidades climate y acumulados kWh. La prueba mostró que los sensores instantáneos W/A estaban en cero incluso al aumentar el acumulado. Charo pasó de 350,76 a 350,81 kWh en una prueba de unos dos minutos; frecuencia 56 Hz, corriente 0 A y objetivo 0 Hz. No prueba compresor activo simultáneamente. También hubo ventilador no cero en modo off.

## MVP
- Encendido si estado en auto,cool,dry,heat,fan_only (lista real de modos); apagado si off. Unknown/unavailable no se interpreta como off.
- Registrar si estuvo encendido y duración de intervalos válidos por equipo, recortados al día local (incluido cambio de hora). Obtener estado previo al inicio; no prolongar un estado por huecos no verificados. Los estados de encendido son configuración, no demanda térmica real.
- Consumo: delta de consumo_total_de_energia por equipo, con reglas de energía; sumar deltas cuando todos estén disponibles o mostrar suma parcial. No usar consumo_de_energia_actual como acumulado fiable sin comprobar su semántica.
- Mostrar modos, temperaturas interior, consigna (opcional), con media ponderada temporal si procede. No atribuir calefacción a una persona por el nombre del aparato.
- Sumar tiempo de equipos y etiquetar equipo-horas; para tiempo de climatización de la casa unir intervalos, evitando doble conteo simultáneo.
- Tiempo de compresor activo: NULL/no disponible hasta validar potencias o corriente bajo carga. Frecuencia y ventilador no son pruebas por sí solos. No asignar consumo nominal ni interpolar minutos de compresor a partir de energía.

## Fuente local creada
4 binarios de encendido, 4 history_stats diarios, 12 utility_meter diarios/mensuales/anuales, agregado kWh. Los history_stats solo acumulan desde disponibilidad del histórico; tras 00:00 se reinician. El backend usa eventos climate originales para backfill y contrasta auxiliares. Verificar Recorder cubre binarios y que los contadores cambian tras funcionamiento; no forzar estados.
