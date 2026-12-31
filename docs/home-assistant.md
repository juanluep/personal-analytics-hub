# Home Assistant: integración e inventario

HA OS en Raspberry Pi, LAN Ethernet 192.168.1.31, HTTP local puerto 80 (no 8123). Acceso remoto HTTPS existente probado desde VPS, sin URL pública ni token en repo. Wi-Fi directa del inversor en red 192.168.200.0/24, Modbus TCP 192.168.200.1:6607; conservar Ethernet como salida predeterminada. HACS Huawei Solar instalado; no modificar configuración eléctrica. Kiosk permanece para contraste/histórico, no sumar ambas fuentes.

Paquetes creados bajo /config/packages: energia_hogar.yaml, climatizacion.yaml, actividad_personal.yaml, teletrabajo.yaml. Inclusión mediante homeassistant: packages: !include_dir_named packages. La instalación ya existe; no volver a aplicar YAML automáticamente. Cualquier cambio futuro requiere copia, ha core check y reinicio autorizado. El mapa JSON asociado al repositorio es declarativo; validar las entidades y atributos contra HA antes de activar ingesta.

## Huawei local: fuentes principales reales

| Entity ID | Unidad / clase | Uso |
|---|---|---|
| sensor.cuartillo_inversor_potencia_activa | W / power, measurement | potencia AC |
| sensor.cuartillo_inversor_rendimiento_total | kWh / energy,total | producción acumulada |
| sensor.cuartillo_inversor_rendimiento_diario | kWh / energy,total_increasing | contraste diario |
| sensor.cuartillo_inversor_rendimiento_por_hora | kWh / energy,total_increasing | diagnóstico, no fuente principal |
| sensor.salita_medidor_de_energia_consumo | kWh / energy,total_increasing | importación de red |
| sensor.salita_medidor_de_energia_energia_exportada | kWh / energy,total_increasing | exportación |
| sensor.salita_medidor_de_energia_potencia_activa | W / power,measurement | negativo importación, positivo exportación |
| sensor.salita_medidor_de_energia_potencia_activa_inverted | W | helper generado por Energy, positivo importación |
| sensor.salita_medidor_de_energia_factor_de_potencia | sin unidad | diagnóstico |
| sensor.cuartillo_inversor_potencia_de_entrada | W | DC, no balance AC |
| sensor.cuartillo_inversor_total_de_energia_de_entrada_dc | kWh,total | DC, no sumar |
| sensor.cuartillo_inversor_pico_de_potencia_diurna | W | diagnóstico |
| sensor.cuartillo_inversor_eficiencia | % | diagnóstico |
| sensor.cuartillo_inversor_corriente_fv_1 | A | diagnóstico |
| sensor.cuartillo_inversor_corriente_fv_2 | A | diagnóstico |
| sensor.cuartillo_inversor_tension_fv_1 | V | diagnóstico |
| sensor.cuartillo_inversor_tension_fv_2 | V | diagnóstico |
| sensor.cuartillo_inversor_alarmas | texto | diagnóstico |
| sensor.cuartillo_inversor_estado_de_bloqueo | texto | diagnóstico |
| sensor.cuartillo_inversor_estado_de_conexion_fv | texto | diagnóstico |
| sensor.cuartillo_inversor_estado_del_dispositivo | texto | diagnóstico |
| sensor.cuartillo_inversor_estado_del_inversor | texto | diagnóstico |
| sensor.cuartillo_inversor_estado_off_grid | texto | diagnóstico |
| sensor.cuartillo_inversor_interruptor_off_grid | texto | diagnóstico |
| sensor.cuartillo_inversor_hora_de_apagado | timestamp | diagnóstico |
| sensor.cuartillo_inversor_hora_de_arranque | timestamp | diagnóstico |
| sensor.cuartillo_inversor_recopilacion_de_datos_dsp | texto | diagnóstico |

## Kiosk (histórico alternativo)
Prefijo literal: `sensor.azotea_superior_rosariova_np7hbvncrxwl22q9hg2pakmuqmwjypda_`. Sufijos exactos: realtime_power (kW sin state_class), total_current_day_energy, total_current_month_energy, total_current_year_energy, total_lifetime_energy (kWh,total_increasing). Helper normalizado `sensor.azotea_superior_solares_potencia_solar_instantanea` kW/measurement. 135 registros del acumulado recuperados en prueba de 7 días (23–30/12); no confundir con histórico local. Mantener como alternativa explicitando fuente.

## Entidades PAH energía

Verificadas con valores: sensor.potencia_consumo_vivienda, sensor.potencia_importada_red, sensor.potencia_exportada_red, sensor.potencia_solar_autoconsumida, sensor.excedente_solar_disponible (W), sensor.energia_total_vivienda, sensor.energia_solar_autoconsumida_total, sensor.energia_importada_diaria (kWh).
Existentes con unknown inicial: sensor.energia_exportada_diaria, sensor.energia_producida_diaria.
Propuestas de ampliación (comprobar creación/valor): sensor.energia_consumo_vivienda_diario, sensor.energia_solar_autoconsumida_diaria, sensor.porcentaje_autoconsumo_diario, sensor.porcentaje_autosuficiencia_diaria; sensor.energia_{importada,exportada,producida}_{mensual,anual}. No escribir llaves literales en consultas: expandir cada combinación.

## Climatización: cuatro equipos reales
| Equipo | Entidad climate | Prefijo literal de sensores |
|---|---|---|
| Juanlu | climate.estudio_juanlu_aire_juanlu | sensor.estudio_juanlu_aire_juanlu_ |
| Charo | climate.aire_charo | sensor.aire_charo_ |
| Comedor | climate.comedor_aire_comedor | sensor.comedor_aire_comedor_ |
| Dormitorio | climate.dormitorio_aire_dormitorio | sensor.dormitorio_aire_dormitorio_ |

Para cada prefijo constan sufijos reales: consumo_total_de_energia, consumo_de_energia_actual (kWh); potencia_en_tiempo_real, potencia_del_compresor (W); frecuencia_del_compresor, frecuencia_objetivo_del_compresor (Hz); corriente_del_compresor (A), tension_del_compresor (V), temperatura_interior, temperatura_exterior, temperatura_exterior_2, temperatura_del_serpentin_interior, temperatura_de_la_tuberia_de_descarga (°C); velocidad_del_ventilador_interior, velocidad_objetivo_del_ventilador_interior (rpm). Atributos climate: current_temperature, temperature, hvac_modes; NO hvac_action. Excluir climate.hvac_a0x (riego).
Entidades creadas (21): binary_sensor.aire_{juanlu,charo,comedor,dormitorio}_encendido, sensor.aire_{juanlu,charo,comedor,dormitorio}_horas_diarias, sensor.aire_{juanlu,charo,comedor,dormitorio}_energia_{diaria,mensual,anual}, sensor.energia_climatizacion_total. Los 12 utility_meter estaban unknown tras creación. Los identificadores expandidos están en config/entities.example.json.

## Termos
- sensor.azotea_inferior_termo_azotea_energia_total, sensor.azotea_inferior_termo_azotea_potencia, switch.azotea_inferior_termo_azotea_enchufe.
- sensor.termo_patio_energia_total, sensor.termo_patio_potencia, switch.termo_patio_enchufe.
Termo patio pendiente: 724,9 W antiguos con acumulado 0. No estimar consumo ni accionar switches; estados solo lectura.

## Temperaturas domésticas
sensor.temperatura_media_de_la_casa, sensor.la_casa_temperatura, sensor.termometro_azotea_temperatura, sensor.termometro_dormitorio_temperatura, sensor.termometro_salon_cocina_temperatura. No sustituir por ellas temperatura oficial de Sevilla. Sensores de jardín fuera de MVP.

## Actividad
device_tracker.pixel_9_pro_xl (GPS: latitude, longitude, gps_accuracy, altitude, course, speed, vertical_accuracy, in_zones, tracking_type, source_type cuando disponibles); person.juan_luis_estevez_prieto; zone.home 100 m, zone.trabajo 100 m, zone.pilates 50 m. Tablet no debe determinar presencia personal. Estado inicial home, precisión 100 m, velocidad 0. No publicar coordenadas reales.
binary_sensor.juanlu_en_casa, binary_sensor.juanlu_en_oficina, binary_sensor.juanlu_en_pilates, binary_sensor.juanlu_fuera_de_casa; sensor.juanlu_horas_casa_diarias, sensor.juanlu_horas_oficina_diarias, sensor.juanlu_horas_pilates_diarias, sensor.juanlu_horas_fuera_de_casa_diarias: 8/8 creadas. No recopilar horas laborales.
binary_sensor.mac_usuario_profesional, binary_sensor.juanlu_teletrabajando, input_boolean.juanlu_teletrabajo_hoy: existentes, webhook operativo (personal off), indicador diario on sin confirmar prueba completa.

## Verificaciones y fallos
- Consultar GET /api/ y /api/states/<entity_id> con Bearer token desde entorno autorizado. Capturar únicamente resultados saneados.
- History REST: end_time explícito (sin ello retorna solo hasta +24 h desde inicio); no extrapolar lagunas. Usar attributes para GPS y climate, incluir estado de inicio, comprobar Recorder exclusions y retención.
- last_changed = cambio de state, last_updated = cambio de estado/atributos, last_reported = escritura de estado; ninguno garantiza nueva medición física. Definir frescura por fuente, no solo por sondeo del backend.
- Registrar unavailable y unknown; distinguir fallo de red y ausencia de señal. No hacer set_state ni llamadas a servicios HA desde PAH.
