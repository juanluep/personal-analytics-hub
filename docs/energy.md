# Energía doméstica y fotovoltaica

Instalación 3,71 kWp, Huawei SUN2000-4KTL-L1 de 4 kW nominal y medidor DDSU666-H, sin batería. Fuentes locales primarias (ver inventario) con signos comprobados de noche. Las lecturas de ejemplo 0 W solar y -1421 W del medidor resultan en 1421 W hogar. La nube Kiosk permite recuperar producción histórica, no consumo de vivienda.

## Potencia instantánea
Sea S potencia AC solar (W), R lectura **original** del medidor (W, exportación positiva).
- Importación = max(-R,0), exportación = max(R,0).
- Hogar = S - R (si el inversor reporta potencia negativa por consumo nocturno, tratarla explícitamente conforme a medición; verificar coherencia).
- Solar autoconsumida = S - exportación; excedente = exportación.
- Si se usa sensor invertido, hogar = S + potencia de red invertida; no invertir dos veces.
- Las muestras de entradas no son atómicas. Tolerar un desajuste temporal configurable, marcar incoherencias (p. ej. exportación > producción) y no afirmar cero si una fuente no disponible. Para UI se puede recortar ruido pequeño, conservar bruto y marcar corrección.

## Energía por periodo
Calcular deltas de cada contador original con límites comunes:
- P = producción AC; I = importación; X = exportación (kWh).
- A = P - X (autoconsumo); C = P + I - X (consumo hogar).
- Autoconsumo % = A/P*100 (indefinido si P=0).
- Autosuficiencia % = A/C*100 (indefinido si C=0).
- No sumar valores diarios acumulativos ni utilizar potencia como energía. No sumar aire y termos al total casa: ya están incluidos.
- Para derivar deltas: obtener lecturas anterior/al límite y posteriores con cobertura, marcar estimación si interpolar. Para incrementos entre intervalos con datos faltantes no asignar todo a un día. Manejar reinicios, correcciones negativas y cambios de fuente como discontinuidades; no sumar como reset sin evidencia. Guardar delta y calidad. Validar que el autoconsumo no sea negativo ni supere P o C.
- Los sensores de HA calculados son útiles para vistas y contraste; los utility_meter recién creados no heredan histórico y pueden estar unknown antes de primera actualización. En PAH preferir contadores originales y datos de Recorder/estadísticas validados.
- No usar el acumulado combinado como contador siempre creciente: los tres orígenes pueden actualizarse por separado. Los valores absolutos históricos (aprox. 21.389 kWh producidos, 8.020 importados y 16.274 exportados) solo permiten inferir balance histórico si el origen temporal y los reinicios coinciden; no validado.

## Fuentes y migración
Huawei local para periodo con datos coherentes. Kiosk para días previos solo producción, sin mezclar ambos dentro de una misma serie salvo transición explícita verificada. Comparar acumulados/deltas en 24–48 h. No recalcular importación/exportación anterior a la instalación local a partir de ausencia de lecturas.

## Casos
P=12.8, I=5.2, X=3.2 => C=14.8, A=9.6, autoconsumo 75%, autosuficiencia 64.86%. Noche P=0, I=4, X=0 => C=4, A=0, ratio autoconsumo nulo (no aplicable), autosuficiencia 0%. Si X falta, C y A nulos y calidad missing/partial.

## Futuro
Costes y compensación requieren tarifa real, tramos/impuestos y distinción entre vertido y venta. Automatización de excedentes para termos fuera de MVP, con intervención del propietario, límites y anti-ciclos; jamás accionar desde este primer backend.
