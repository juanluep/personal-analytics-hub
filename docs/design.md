# Personal Analytics Hub — Guía de Diseño e Implementación UI (Prompt / Spec)

> **Cómo usar este documento:** Adjunta este archivo `.md` (o copia su contenido) como contexto principal para tu IA de programación. Contiene todas las decisiones visuales, tokens exactos, arquitectura multipantalla (escritorio y móvil), estructura de componentes y especificaciones por vista para implementar el rediseño **sin necesidad de imágenes de referencia**.

---

## 1. Instrucciones directas para la IA implementadora

Actúa como un ingeniero frontend senior especializado en sistemas de diseño y visualización de datos. Debes rediseñar la aplicación **Personal Analytics Hub** aplicando el sistema visual **Nordic Telemetry** (estilo *Architectural Flat* en modo claro) descrito en este documento.

### Reglas no negociables
1. **Cero sombras (`box-shadow: none`)**: Nunca uses `shadow-sm`, `shadow-md`, `shadow-lg` ni elevaciones por sombra. La jerarquía visual se construye únicamente mediante **escalado tonal de superficies** y **bordes finos de 1px** (`#C4C5D5`).
2. **Tipografía exacta y `tabular-nums`**: Carga desde Google Fonts **Wix Madefor Display**, **Instrument Sans** y **Spline Sans Mono**. Todo número, métrica, porcentaje, temperatura, hora o unidad (`kWh`, `W`, `°C`, `h`) debe llevar `font-variant-numeric: tabular-nums`.
3. **Idioma y formato numérico (Español de España)**:
   - Usa *sentence case* (solo mayúscula inicial) en títulos, navegación, botones y cabeceras de tabla (`Potencia instantánea`, `Cerrar sesión`, `Serie diaria`).
   - Usa **coma decimal** (`9,47 kWh`, `10,8 °C`, `32,42 %`) y espacio antes de la unidad.
4. **Limpieza de metadatos técnicos**: No muestres arrays de fechas ISO ni jerga interna de depuración en titulares o subtítulos principales. Muestra la calidad del dato (`derived · partial`, `missing`, `open_meteo`) exclusivamente como **insignias (pills) discretas** al pie de la tarjeta o en la celda de tabla correspondiente.
5. **Contraste WCAG AA**: Sobre fondo blanco (`#FFFFFF`), nunca uses `#B56100` para texto pequeño; usa siempre `#6E3900` (`on-warning-container`) sobre `#FFEDE3` (`warning-container`) o directamente sobre blanco.
6. **Responsive real (Escritorio 1280px+ y Móvil 390px)**: Mantén la arquitectura de barra lateral fija en escritorio y barra superior + navegación inferior de 5 elementos en móvil.

---

## 2. Sistema de Diseño: Tokens Exactos

### 2.1 Paleta de colores (Modo Claro — Principal)

| Rol / Token | Hex | Uso principal |
| :--- | :--- | :--- |
| `light-surface` / `light-background` | `#F8F9FB` | Fondo general del lienzo (alabastro frío) |
| `light-surface-container-lowest` | `#FFFFFF` | Tarjetas principales, barra lateral, cabecera móvil |
| `light-surface-container-low` | `#F2F4F6` | Pozos interiores (*inset wells*), filas alternas o cabeceras de tabla |
| `light-surface-container` | `#ECEEF0` | Badges numéricos neutros, pistas de barras de progreso |
| `light-on-surface` | `#191C1E` | Texto principal, cifras KPI, títulos |
| `light-on-surface-variant` | `#444653` | Subtítulos, etiquetas secundarias, iconos inactivos |
| `light-outline-variant` | `#C4C5D5` | Bordes de tarjetas, divisores `1px`, ejes de gráficas |
| `light-outline` | `#757684` | Bordes de inputs en foco/hover secundario |
| `light-primary` | `#00288E` | Ítem activo de navegación, botones primarios, importación de red |
| `light-on-primary` | `#FFFFFF` | Texto e icono sobre `light-primary` |
| `light-primary-container` | `#1E40AF` | Hover de botón primario / acento secundario azul |
| `light-secondary` / `success` | `#006A61` | Autoconsumo, exportación, estado activo (`activo`), confirmación |
| `success-container` | `#B3FFF3` | Fondo de badge de estado positivo |
| `on-success-container` | `#003732` | Texto sobre `success-container` |
| `solar` | `#D97706` | Producción solar (líneas/barras de gráfica e iconos solares) |
| `solar-container` / `warning-container` | `#FFEDE3` | Fondo de badge `derived · partial` o avisos solares |
| `on-solar-container` / `on-warning-container` | `#6E3900` | Texto de badge `derived · partial` o avisos |
| `light-error` | `#BA1A1A` | Estado `missing`, error de sensor o desconexión |
| `light-error-container` | `#FFDAD6` | Fondo de badge `missing` / error |
| `light-on-error-container` | `#93000A` | Texto sobre `light-error-container` |

### 2.2 Tipografía y Escala

Incluye en el `<head>`:
```html
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Instrument+Sans:wght@400;500;600;700&family=Spline+Sans+Mono:wght@400;500;600&family=Wix+Madefor+Display:wght@600;700&display=swap" rel="stylesheet">
<link href="https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:opsz,wght,FILL,GRAD@20..48,100..700,0..1,-50..200" rel="stylesheet">
```

| Token | Familia | Tamaño / Interlineado | Peso | Tracking | Uso |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `display-lg` | Wix Madefor Display | `36px / 42px` | `700` | `-0.5px` | KPI principal en escritorio |
| `display-lg-mobile` | Wix Madefor Display | `28px / 34px` | `700` | `-0.25px` | KPI principal en móvil |
| `headline-lg` | Wix Madefor Display | `26px / 32px` | `700` | `-0.25px` | Título de pantalla (`Inicio`, `Energía`, etc.) |
| `headline-md` | Wix Madefor Display | `20px / 26px` | `600` | `-0.1px` | Título de sección o panel destacado |
| `title-md` | Instrument Sans | `16px / 22px` | `600` | `0px` | Título de tarjeta |
| `title-sm` | Instrument Sans | `14px / 20px` | `600` | `0px` | Subtítulo de tarjeta o marca lateral |
| `body-md` | Instrument Sans | `14px / 20px` | `400` | `0px` | Texto descriptivo y celdas de tabla |
| `body-sm` | Instrument Sans | `12px / 16px` | `400` | `0.1px` | Notas al pie, leyendas de gráficos |
| `label-lg` | Instrument Sans | `14px / 18px` | `500` | `0px` | Enlaces de navegación y botones |
| `label-md` | Instrument Sans | `12px / 16px` | `500` | `0.2px` | Tabs segmentadas, etiquetas de formulario |
| `label-sm` | Instrument Sans | `12px / 14px` | `600` | `0.4px` | Cabeceras de tabla (mayúsculas opcionales o sentence case) |
| `mono-md` | Spline Sans Mono | `13px / 18px` | `500` | `0px` | Valores tabulares secundarios, fechas, horas |
| `mono-sm` | Spline Sans Mono | `12px / 14px` | `500` | `0.1px` | Badges (`derived · partial`, `HA · 60 s`, `3`) |

### 2.3 Espaciado, Radios y Transiciones

- **Espaciado**: `gutter-xs: 4px`, `gutter-sm: 8px`, `gutter-md: 12px`, `gutter-lg: 16px`, `gutter-xl: 24px`, `section: 32px`.
- **Bordes redondeados**:
  - Tarjetas y paneles: `8px` (`rounded` / `rounded-md`).
  - Botones, controles segmentados y inputs: `6px` o `8px` (`rounded-md`).
  - Celdas de estado / badges: `9999px` (`rounded-full`).
- **Transiciones**: `120ms ease-out` solo en `background-color`, `border-color` y `color`. Sin rebotes ni animaciones infinitas.

### 2.4 Configuración `tailwind.config.js` lista para copiar

```js
module.exports = {
  theme: {
    extend: {
      colors: {
        'solar': '#D97706',
        'solar-container': '#FFEDE3',
        'on-solar-container': '#6E3900',
        'success': '#006A61',
        'success-container': '#B3FFF3',
        'on-success-container': '#003732',
        'warning': '#B56100',
        'warning-container': '#FFEDE3',
        'on-warning-container': '#6E3900',
        'light-primary': '#00288E',
        'light-on-primary': '#FFFFFF',
        'light-primary-container': '#1E40AF',
        'light-secondary': '#006A61',
        'light-error': '#BA1A1A',
        'light-error-container': '#FFDAD6',
        'light-on-error-container': '#93000A',
        'light-surface': '#F8F9FB',
        'light-surface-container-lowest': '#FFFFFF',
        'light-surface-container-low': '#F2F4F6',
        'light-surface-container': '#ECEEF0',
        'light-on-surface': '#191C1E',
        'light-on-surface-variant': '#444653',
        'light-outline': '#757684',
        'light-outline-variant': '#C4C5D5',
      },
      borderRadius: {
        sm: '4px',
        DEFAULT: '8px',
        md: '8px',
        lg: '12px',
        full: '9999px',
      },
      fontFamily: {
        display: ['"Wix Madefor Display"', 'sans-serif'],
        headline: ['"Wix Madefor Display"', 'sans-serif'],
        title: ['"Instrument Sans"', 'sans-serif'],
        body: ['"Instrument Sans"', 'sans-serif'],
        label: ['"Instrument Sans"', 'sans-serif'],
        mono: ['"Spline Sans Mono"', 'monospace'],
      },
    },
  },
};
```

---

## 3. Arquitectura del Shell (Escritorio y Móvil)

### 3.1 Escritorio (`>= 1024px`)
- **Contenedor raíz**: `flex min-h-screen bg-[#F8F9FB] text-[#191C1E]`.
- **Barra lateral izquierda fija (`240px` / `w-60 shrink-0`)**:
  - Fondo `#FFFFFF`, borde derecho `1px solid #C4C5D5`, padding `16px`, `flex flex-col justify-between`.
  - **Cabecera de marca**: Cuadrado `36x36px` (`rounded-md bg-[#00288E] text-white font-bold`) con texto `PA`, junto a:
    - Título: `Personal Analytics` (`14px` semibold)
    - Subtítulo: `Hub · Sevilla` (`12px` mono `#444653`)
  - **Navegación principal (7 ítems en este orden exacto)**:
    1. `Inicio` (icono `dashboard`)
    2. `Actividad` (icono `work_history`)
    3. `Energía` (icono `bolt`)
    4. `Visitas` (icono `location_on` + badge numérico `3` a la derecha)
    5. `Clima` (icono `partly_cloudy_day`)
    6. `Informes` (icono `summarize`)
    7. `Ajustes` (icono `tune`)
  - **Estado activo**: Fondo `#00288E`, texto `#FFFFFF`, icono Material Symbol con `FILL: 1`. En `Visitas` cuando está activo, el badge `3` pasa a fondo blanco `#FFFFFF` y texto `#00288E`.
  - **Estado inactivo**: Texto `#444653`, hover `bg-[#F2F4F6] text-[#191C1E]`.
  - **Pie de barra lateral** (separado por `border-t border-[#C4C5D5] pt-4`):
    - Fila de telemetría: `HA · 60 s` (mono `12px`) a la izquierda + punto verde `#006A61` y texto `activo` a la derecha.
    - Botón `Cerrar sesión` (icono `logout`, estilo ghost con borde o fondo suave `#F2F4F6`).
- **Área principal**: `flex-1 min-w-0 p-6 lg:p-8` con contenedor interno `max-w-7xl mx-auto flex flex-col gap-6`.
  - **Cabecera de página**: Título (`headline-lg`), subtítulo breve (`body-md text-[#444653]`) y a la derecha controles de filtro de periodo (`Hoy`, `7d`, `30d`, etc.) o acción principal.

### 3.2 Móvil (`390px` / `< 1024px`)
- **Cabecera superior fija/sticky (`h-14`)**:
  - Fondo `#FFFFFF`, borde inferior `1px solid #C4C5D5`, padding horizontal `16px`.
  - Izquierda: Badge `PA` (`28x28px`) + `Personal Analytics`.
  - Derecha: Indicador compacto o botón menú (`menu`).
- **Contenido principal**: `px-4 pt-4 pb-24 flex flex-col gap-4` (espacio inferior extra para no quedar tapado por el dock).
- **Dock de navegación inferior fijo (`bottom-0 inset-x-0 h-16`)**:
  - Fondo `#FFFFFF`, borde superior `1px solid #C4C5D5`, `grid grid-cols-5`.
  - 5 ítems: `Inicio`, `Actividad`, `Energía`, `Visitas` (con punto/badge `3`), `Más` (enlaza a `Clima`, `Informes` y `Ajustes`; cuando el usuario está en cualquiera de esas tres pantallas, `Más` se muestra activo).
  - Ítem activo: icono relleno (`FILL: 1`) y texto en `#00288E`.

---

## 4. Patrones de Componentes Reutilizables

1. **Tarjeta estándar (`card-outlined`)**:
   - `bg-white border border-[#C4C5D5] rounded-lg p-4 flex flex-col gap-3` (sin sombras).
   - Cabecera de tarjeta: título a la izquierda (`title-sm` o `title-md`), icono o badge de estado a la derecha.
2. **Pozo interior (`inset-well`)**:
   - `bg-[#F2F4F6] rounded-md p-3` para agrupar sub-métricas dentro de una tarjeta sin añadir más bordes.
3. **Insignias de calidad de datos**:
   - `derived · partial`: `bg-[#FFEDE3] text-[#6E3900] font-mono text-[12px] px-2 py-0.5 rounded-full`.
   - `missing`: `bg-[#FFDAD6] text-[#93000A] font-mono text-[12px] px-2 py-0.5 rounded-full`.
   - `ok` / `activo`: `bg-[#B3FFF3] text-[#003732] font-mono text-[12px] px-2 py-0.5 rounded-full`.
4. **Control segmentado de periodo (`tabs-horizontal`)**:
   - Contenedor `inline-flex bg-[#F2F4F6] p-1 rounded-md border border-[#C4C5D5]`.
   - Botón activo: `bg-white text-[#191C1E] font-medium rounded px-3 py-1 border border-[#C4C5D5]` (o `bg-[#00288E] text-white`).
   - Botón inactivo: `text-[#444653] px-3 py-1`.
5. **Tabla de datos (`table-standard`)**:
   - Contenedor con `border border-[#C4C5D5] rounded-lg overflow-hidden bg-white`.
   - `thead` con fondo `#F2F4F6`, texto `#444653`, `12px` semibold, `border-b border-[#C4C5D5]`.
   - Filas con `border-b border-[#C4C5D5] last:border-b-0`, padding `12px 16px`, hover `bg-[#F8F9FB]`.
   - Columnas numéricas alineadas a la derecha (`text-right font-mono tabular-nums`).

---

## 5. Especificación Pantalla por Pantalla (7 Vistas)

### 5.1 `Inicio` (Resumen diario)
- **Cabecera**: Título `Inicio` + subtítulo de fecha (`Hoy · Sevilla`) + selector de rango (`Hoy`, `7 días`, `30 días`).
- **Grid Escritorio (12 cols)**:
  - **Fila 1 (4 tarjetas KPI de 3 cols cada una)**:
    1. *Estado actual / Presencia*: En casa / Trabajando, hora de entrada, badge de estado.
    2. *Producción solar*: Valor en `kWh` (`display-lg`), comparación con media, icono solar `#D97706`.
    3. *Consumo hogar*: Valor en `kWh`, potencia instantánea en `W`, indicador de importación/exportación.
    4. *Clima Sevilla*: Temperatura actual (`°C`), mínima/máxima del día, badge `open_meteo` discreto.
  - **Fila 2 (7 cols + 5 cols)**:
    - Izquierda (7 cols): **Balance energético del día** — gráfica SVG limpia de barras o líneas (solar `#D97706`, consumo `#00288E`, autoconsumo `#006A61`) con leyenda superior y ejes `#C4C5D5`.
    - Derecha (5 cols): **Actividad reciente y visitas** — lista compacta de últimos eventos (ej. entrada/salida, visitas pendientes `3`) con enlace a detalle.
- **Móvil**: Mismas tarjetas apiladas en columna única (`gap-4`), KPIs en grid `2x2` compacta usando `display-lg-mobile` (`28px`).

### 5.2 `Actividad` (Tiempo de trabajo y hábitos)
- **Cabecera**: Título `Actividad` + selector (`7 días`, `30 días`, `Mes`).
- **Grid Escritorio**:
  - **Fila 1 (3 KPIs de 4 cols)**: *Horas trabajadas*, *Media diaria*, *Días registrados* (con badge `derived · partial` discreto si faltan días).
  - **Fila 2 (12 cols)**: **Serie diaria de actividad** — gráfico de barras verticales por día con línea de objetivo diario (`8,0 h`), valores `tabular-nums` y tooltip/resumen.
  - **Fila 3 (12 cols)**: **Registro de sesiones** — tabla limpia con columnas: `Fecha`, `Inicio`, `Fin`, `Duración`, `Estado` (badge `ok` o `partial`).
- **Móvil**: KPIs apilados (o `2+1`), gráfico scrollable/adaptado al ancho de `358px` y lista de sesiones en tarjetas compactas o tabla de 3 columnas visibles.

### 5.3 `Energía` (Solar, red y consumo)
- **Cabecera**: Título `Energía` + selector (`Hoy`, `7 días`, `30 días`).
- **Grid Escritorio**:
  - **Fila 1 (4 KPIs de 3 cols)**: *Potencia instantánea* (`W`), *Producción solar* (`kWh`, acento `#D97706`), *Consumo total* (`kWh`, acento `#00288E`), *Autoconsumo* (`%`, acento `#006A61`).
  - **Fila 2 (8 cols + 4 cols)**:
    - Izquierda (8 cols): **Curva de potencia y producción** — gráfico SVG comparando generación solar vs. consumo de red por horas/días.
    - Derecha (4 cols): **Desglose de flujo** — pozos interiores (`#F2F4F6`) mostrando `Importación de red`, `Exportación` y `Balance neto` con barras horizontales proporcionales.
  - **Fila 3 (12 cols)**: **Serie diaria de energía** — tabla con columnas `Fecha`, `Solar (kWh)`, `Consumo (kWh)`, `Red (kWh)`, `Autoconsumo (%)`, `Calidad` (`ok` / `derived · partial`).
- **Móvil**: Grid `2x2` de KPIs (`28px`), gráfico apilado, desglose de flujo y tabla resumida.

### 5.4 `Visitas` (Seguimiento de ubicaciones / lugares)
- **Cabecera**: Título `Visitas` + contador de pendientes (`3 pendientes`) + filtro (`Todas`, `Pendientes`, `Confirmadas`).
- **Grid Escritorio**:
  - **Fila 1 (3 KPIs de 4 cols)**: *Visitas totales*, *Lugares frecuentes*, *Pendientes de revisar* (destacado con badge `3`).
  - **Fila 2 (12 cols)**: **Listado de visitas detectadas** — tabla o lista estructurada con `Lugar / Zona`, `Fecha y hora`, `Duración`, `Estado` (`Pendiente`, `Confirmada`, `Descartada`) y acciones rápidas (`Confirmar` / `Editar`) con botones planos de borde `1px`.
- **Móvil**: Filtro en tabs horizontales, KPIs en fila compacta y cada visita como tarjeta individual con botones de acción en la parte inferior.

### 5.5 `Clima` (Telemetría meteorológica)
- **Cabecera**: Título `Clima` + subtítulo `Sevilla · Estación y Open-Meteo`.
- **Grid Escritorio**:
  - **Fila 1 (4 KPIs de 3 cols)**: *Temperatura actual* (`°C`), *Máxima / Mínima*, *Humedad relativa* (`%`), *Viento / Precipitación* (`km/h` · `mm`).
  - **Fila 2 (7 cols + 5 cols)**:
    - Izquierda (7 cols): **Evolución de temperatura (24h / 7d)** — gráfico SVG de línea suave con banda térmica mínima-máxima.
    - Derecha (5 cols): **Fuentes y calidad** — comparación discreta entre sensor local (Home Assistant) y `open_meteo` con badges de estado (`activo`, `derived · partial`).
  - **Fila 3 (12 cols)**: **Previsión / Histórica diaria** — tabla compacta con `Día`, `Mín`, `Máx`, `Lluvia`, `Fuente`.
- **Móvil**: Mismas secciones en columna única con gráfico SVG adaptado.

### 5.6 `Informes` (Resúmenes automáticos y exportación)
- **Cabecera**: Título `Informes` + botón primario `Generar informe` (`bg-[#00288E] text-white`).
- **Grid Escritorio**:
  - **Fila 1 (6 cols + 6 cols)**:
    - Izquierda: **Resúmenes por correo / digest** — configuración de frecuencia (`Semanal`, `Mensual`), próximo envío y estado (`Activo`).
    - Derecha: **Último resumen generado** — vista previa limpia de métricas clave del periodo.
  - **Fila 2 (12 cols)**: **Historial de informes** — tabla con `Periodo`, `Fecha de generación`, `Cobertura de datos` (badge), `Estado` y acción `Ver / Descargar`.
- **Móvil**: Tarjetas apiladas verticalmente, título de sección conciso para evitar saltos de línea innecesarios.

### 5.7 `Ajustes` (Conexiones, sensores y cuenta)
- **Cabecera**: Título `Ajustes` + subtítulo `Integraciones, umbrales y preferencias`.
- **Grid Escritorio (2 columnas de 6 cols + bloque inferior de 12 cols)**:
  - **Tarjeta 1 (6 cols)**: **Conexión Home Assistant** — URL de instancia (en `font-mono`), intervalo de sondeo (`60 s`), estado `activo` (`#006A61`) y botón `Probar conexión`.
  - **Tarjeta 2 (6 cols)**: **Sensores mapeados** — lista de entidades (potencia, solar, presencia, clima) con indicador de salud (`ok` / `missing`).
  - **Tarjeta 3 (12 cols)**: **Preferencias y privacidad** — zona horaria (`Europe/Madrid`), unidades (`Métrico · kWh · °C`), retención de datos y botón de `Cerrar sesión`.
- **Móvil**: Las 3 tarjetas apiladas en una sola columna con controles táctiles de al menos `40px` de alto.

---

## 6. Checklist final antes de dar por terminado el código

- [ ] ¿Se eliminaron todas las sombras (`box-shadow`) en tarjetas, botones y barras?
- [ ] ¿Todos los contenedores usan `#FFFFFF` sobre fondo `#F8F9FB` con borde `1px solid #C4C5D5`?
- [ ] ¿Todos los números, unidades y horas usan `Spline Sans Mono` o `tabular-nums` con coma decimal española?
- [ ] ¿Las insignias `derived · partial` usan `#FFEDE3` de fondo y `#6E3900` de texto (contraste >= 4.5:1)?
- [ ] ¿Funciona la navegación entre las 7 pantallas tanto con la barra lateral de escritorio como con el dock inferior de 5 elementos en móvil?
