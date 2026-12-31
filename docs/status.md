# Estado de partida · 31/12/2026

Leyenda: **V** probado con salida/captura aportada; **C** configurado, pendiente de validación funcional; **D** diseñado; **P** pendiente. No confundir disponibilidad de una entidad con precisión o cobertura.

| Bloque | Estado | Evidencia y limitación |
|---|---|---|
| HA API desde VPS | V | GET /api/ respondió API running; lectura de potencia solar 0,18 kW. HTTPS remoto ya existente; URL/token quedan fuera del repo. |
| Histórico HA | V | 135 cambios del contador Kiosk, 23–30/12; intervalo explícito end_time. No prueba retención mayor ni histórico local Huawei. |
| Huawei local | V/C | SUN2000-4KTL-L1 firmware V200R001C00SPC130, medidor DDSU666-H, sin batería; HA en Raspberry Pi con Ethernet doméstico y Wi-Fi directa a 192.168.200.1:6607. Puerto probado y entidades leídas; estabilidad prolongada pendiente. HACS y Huawei Solar 2.3.4 instalados. |
| Panel energía | V/C | Importación/exportación, potencia invertida, solar local, consumo calculado por HA; flujo nocturno coherente, 1.403 W. Falta prueba diurna y validar resultados diarios. |
| Paquete energia_hogar.yaml | C | Sensores base: 8/10 con datos, producción/exportación diaria inicialmente unknown. Se propuso ampliación diaria/mensual/anual; verificar las 20 entidades tras cambios. |
| Climatización | C | 21/21 entidades creadas: 9 con valor y 12 contadores unknown. Modos y acumulados comprobados; compresor no validado, W y A a cero incluso con incrementos de energía. |
| Termos | C | Dos medidores; termo patio potencia aparentemente antigua y contador cero, no fiable todavía. |
| Geolocalización | C | Pixel pasó de unknown a home; precisión 100 m en interiores; zonas Casa 100 m, Trabajo 100 m, Pilates 50 m. Falta validar en exterior, segundo plano, datos móviles y nombres de estado de zonas. |
| Actividad personal | C | 8/8 entidades encontradas, contador casa 0,02 h. No confirma todavía visitas reales. |
| Teletrabajo | C | LaunchDaemon cada 60 s, webhook local HTTP puerto 80. HA recibe off desde usuario personal; indicador diario quedó on, posible prueba previa o estado restaurado sin confirmar. Validar secuencia y reinicio; no asumir que registro de ese día sea correcto. |
| Visitas y edición OSM | D | Flujo acordado, ningún backend implementado. Precisión de 100 m obliga a revisión. |
| Meteorología | V/C | Open-Meteo archive respondió 20 días del 1 al 20/12/2026 con medias/máx/mín, lluvia, sol en segundos y radiación. No son observaciones instrumentales. AEMET aún pendiente. |
| VPS | V | srv2247560, Ubuntu 26.04.1 LTS, 2 vCPU, 7,7 GiB RAM (5,7 disponibles en prueba), 96 GB disco (76 libres), sin swap; Docker 29.10.1 y Compose v5.8.1. |
| PostgreSQL | V | postgres18 versión 18.7, BD personal_analytics propietaria pah_app, UTF-8, TimeZone Europe/Madrid, PUBLIC revocado; conexión desde contenedor temporal exitosa. PostGIS no disponible. |
| Redes | V/C | pah_backend creada y conectada manualmente a postgres18; odoo_backend conservada; compose de Odoo editado y config --quiet correcto. Persistencia efectiva tras futura recreación no probada; no recrear ahora. |
| Desarrollo y UI | D | OpenCode personal elegido; monorepo, backend, PWA, DB migrations y correos aún sin implementar. |
| Git, DNS, SMTP, IA | P | Confirmar repositorio privado personal, dominio PAH, acceso seguro, remitente/destinatario, proveedor/modelo de IA y presupuesto. |

## Acciones abiertas prioritarias
- Arrancar captura fiable de histórico/estado de HA sin esperar a todas las interfaces; verificar Recorder y eventos de atributos GPS.
- Confirmar 24–48 h de estabilidad Huawei y los contadores de energía/climatización al cruzar el cambio de día/año.
- Validar teletrabajo con 15 minutos continuos, cambio de usuario, pérdida de señal, reinicio y medianoche.
- Medir frecuencia/precisión GPS fuera de casa, sin compartir coordenadas en chat.
- Verificar aislamiento del rol pah_app respecto a bases de Odoo; rotar credenciales débiles del ERP en mantenimiento separado.
- Verificar fuente AEMET, estación representativa, clave y condiciones; decidir si se admite reanálisis como sustituto etiquetado.
- Activar consultas externas de paradas únicamente tras aprobar política de privacidad y proveedor; edición OSM desactivada hasta fase correspondiente.
- No confundir un hito de preparación con código implementado.
