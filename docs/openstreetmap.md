# Movilidad, restauración y OpenStreetMap

Objetivo: contar visitas a bares, restaurantes y cafeterías automáticamente y permitir corrección, incluyendo lugares ausentes o incorrectos en OSM. Usuario editor de OSM; ninguna contribución automática.

## Detección
- Entrada GPS de Pixel con instante de origen, lat/lon, accuracy, speed y zonas. No usar geocoded_location como verdad. No guardar datos de otras personas.
- Permanencia mínima 15 min, radio de búsqueda 50 m, precisión preferida <=50 m y tolerancia de hueco inicial 5 min (a validar). Conservar bruto 7 días.
- Formar parada por agrupación temporal-espacial de muestras distintas, Haversine, centro robusto y dispersión; usar velocidad como apoyo, no requisito. Exigir cobertura suficiente, separar paradas por desplazamiento confirmado. Respetar la incertidumbre: no contar una sola posición vieja durante 15 min como parada. No marcar fin exacto sin evidencia.
- Excluir casa, oficina, Pilates cuando la pertenencia sea fiable; si incertidumbre se solapa con una zona, revisar sin descartar automáticamente.
- <=15 m precisión, alta; 15–50 m media; 50–100 m baja; >100 m muy baja. Estos niveles no son garantía de identificación. GPS bajo techo puede ser insuficiente.
- Si no hay suficiente frecuencia de Companion, ajustar permisos/intervalos con el usuario o evaluar OwnTracks como alternativa, no instalarlo automáticamente.

## Identificación y persistencia
1. Consultar catálogo local corregido, luego caché. Corregir asociaciones, no solo nombres.
2. Si se permite enviar localización al proveedor, consultar Overpass por amenity=restaurant, cafe, bar, pub, fast_food (nodos, vías y relaciones). Obtener nombre, categoría, tipo/id, versión si disponible y geometría/centro; no asumir que el POI más cercano es el visitado.
3. Nominatim opcional para contexto/dirección puntual (preferentemente a petición del usuario), no identifica necesariamente el local correcto.
4. Puntuar candidatos por distancia, incertidumbre, categoría, coincidencia local, geometría si disponible y alternativas. No convertir categoría dudosa en visita confirmada. Umbrales de auto-confirmación conservadores, ajustables y evaluados con ejemplos reales.
5. Conservar parada sin coincidencia con estado pending; no perderla ni inventar nombre. Candidato único fuerte => probable hasta validar auto-confirmación. Confirmadas incluidas en KPI; mostrar probables y pendientes por separado.
6. Repeticiones en un día son visitas distintas si hubo salida/retorno confirmado; fusionar fragmentos del mismo episodio. Contar también establecimientos únicos, de forma separada.

## Interfaz de revisión
Detalle de visita con mapa, círculo de precisión, hora aproximada/duración, candidatos y causa de incertidumbre. Acciones: confirmar candidato, seleccionar otro, corregir nombre/categoría/ubicación, crear lugar privado, descartar (no restaurante, tránsito, error). Revisión esperada para evitar cambios simultáneos. Corrección local tiene prioridad, permite reutilizar local y recalcular periodos. No sobrescribir original OSM: guardar identidad y tags de origen separados de los personalizados. Guardar auditoría, no duplicar muestras.

## Contribuciones (por fases)
- MVP: enlace a editor iD centrado en coordenada revisada del **establecimiento**, no en punto GPS privado. El usuario comprueba lugar real y edita en OSM manualmente. No publicar automáticamente.
- Segunda fase: sugerir nota OSM desde interfaz oficial, con texto revisable y ubicación pública. Evitar datos personales o comentarios sobre visitas. Una nota no sustituye una edición si se conoce el dato.
- Tercera fase: OAuth 2.0 y API 0.6, credenciales personales y scopes mínimos vigentes (p. ej. write_api para edición, verificar write_notes si procede). Registrar aplicación, redirect URI HTTPS exacta, state anti-CSRF, PKCE si soportado/requerido; tokens cifrados fuera de browser. Crear propuesta de alta/corrección con tags OSM (amenity, name, etc.), fuente verificable, comprobación de duplicados y versión actual. Vista previa del diff, usuario confirma por separado, abrir changeset con comentario, enviar cambio, cerrar y conservar ID. Si conflicto de versión, recargar y pedir revisión; nunca reintentar publicación a ciegas. Probar primero en entorno de pruebas OSM si disponible. Revocación OAuth y botón de desconexión.
- Solo publicar información pública verificable y compatible con normas de OSM. No exportar coordenadas de casa/trabajo, fecha/hora de visita, trayectoria, identificadores de usuario HA ni datos inferidos por IA.

## Políticas y coste
OpenStreetMap datos abiertos ODbL, atribución visible «© OpenStreetMap contributors» con enlace https://www.openstreetmap.org/copyright. Los servidores no son ilimitados ni garantizados. Política Nominatim pública consultada: máximo absoluto 1 solicitud/s por aplicación, identificación específica User-Agent, caché; consultas periódicas masivas desaconsejadas. No autocomplete ni descarga sistemática. Habilitar consultas puntuales y proveedor configurable, no geocodificar cada punto. Si no se puede respetar su política, usar proveedor alternativo/autohospedado o revisión manual. No enviar información personal/confidencial a Nominatim público; si la ubicación implica información sensible, omitir consulta y revisar localmente.
Overpass: respetar límites de la instancia elegida, timeouts, caché, reintentos ante 429/5xx, no barridos ni consultas masivas. Verificar reglas de instancia antes de habilitar. Teselas: atribución, caché según cabeceras, no precargar ni descargar offline de servidor público; PWA no hace precache de teselas. Proveedor configurable. La licencia de datos abiertos no implica servicio gratuito garantizado. Ver docs/references.md.
