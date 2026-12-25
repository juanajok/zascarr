# Solicitud de autorización CAP-A (BL-IA08a) — NO EJECUTADA

> **Estado: preparada, sin ejecutar.** Pide autorización para consultar fuentes de terceros; **no** llama al proveedor de IA (0 €).
> Especificación: [especificacion-BL-IA08.md](especificacion-BL-IA08.md) §6.2. No contiene textos de consulta ni datos de la biblioteca: solo recuentos.

## 1. Qué se pide

Capturar la respuesta cruda de cada fuente para un **conjunto cerrado de consultas**, para construir offline las dos
representaciones de ficha (actual y enriquecida) que compara MA. Se ejecutaría como E-B: en el contenedor `zascarr-orquestador`
de la Pi, en `/tmp/g0b3` (única escritura autorizada allí), con `docker exec -d`, y se borraría el directorio al terminar.

## 2. Consultas únicas por fuente

**21 textos distintos**, los mismos para las cuatro fuentes: 10 deterministas de producción para los 20 casos de desarrollo
(`boton_variantes.variantes`, 2–3 por caso, calculadas sin red) y 11 conservadas de E-B (las no compartidas entre variantes).
De las 102 búsquedas reales de E-B, las otras 80 **no son recuperables** (su texto no se guardó): MA lo trata como se
indica en la especificación (§6.2): una consulta del modelo que no esté en la captura **no sale** a ninguna fuente, se registra y
se responde «sin resultados capturados» en ambos brazos.

## 3. Peticiones y tiempo (por política de cortesía vigente)

| Fuente | Peticiones nominales | Máximas con reintentos | Intervalo mínimo | Tiempo nominal | Tiempo máximo |
|---|---:|---:|---|---:|---:|
| Comic Vine | 21 | 63 (3 intentos) | 1,0 s | ~0,5 min | ~3 min |
| AniList | 21 | 63 (3 intentos) | 1,5 s | ~0,5 min | ~2 min |
| Tebeosfera | 42 (colecciones + sagas) | 168 (hasta 3 escalones de consulta más corta, 1 intento) | 2,5 s | ~2 min | ~7 min |
| GCD | 21 (1 página) | 126 (3 páginas × 2 intentos) | cuota anónima **30/hora** | ~50 min | **~5 h** |
| **Total** | **105** | **420** | | | |

GCD manda sobre el tiempo: se ritma a **≤ 25 peticiones por hora** y se **corta** al llegar a su tope o a una respuesta de
límite; no se espera ni se reintenta fuera de la política. Las demás fuentes terminan en minutos. **Tope duro de la
solicitud: 420 peticiones**; al superarlo la ejecución se detiene.

## 4. Qué se conserva

| Dato | Para qué | Notas |
|---|---|---|
| Cuerpo de cada respuesta, tal como llegó | Reconstruir las fichas, actual y enriquecida, y repetirlo sin volver a consultar | **Sin** URL de petición, cabeceras ni clave de Comic Vine (la clave viaja en la consulta) |
| `DiscoveryResult` resultante por (fuente, texto) | Congelar ambas representaciones antes de comparar | Sin portada descargada |
| Estado por (fuente, texto): `ok`, `sin_resultados`, `limite_de_cortesia`, `fallo`, `incompleta` | Evitar comparaciones contaminadas | Ver §6 |
| Recuentos de peticiones y tiempos | Verificar la solicitud | |

## 5. Ubicación, permisos y caducidad

- **Ubicación:** `~/zascarr-g0b/cap-a/` en este equipo (fuera del repositorio; los datos de la biblioteca nunca van al repositorio).
  En la Pi solo existe `/tmp/g0b3` mientras dura la captura y se borra al traerla.
- **Permisos desde la creación:** directorio `0700` y ficheros `0600` creados con `os.open(..., 0o600)`, no corregidos después.
- **Caducidad:** las respuestas **crudas** se borran al cerrar MA y, como máximo, a los **30 días**; se conservan las fichas congeladas
  y los recuentos (lo necesario para reproducir la medición). El borrado se anota.

## 6. Errores y respuestas incompletas

- Un par (fuente, texto) que falle, llegue incompleto o choque con el límite queda marcado `fallo`/`incompleta`/`limite_de_cortesia`
  y **no se sustituye ni se reintenta fuera de la política**.
- En MA, un caso cuya edición esperada dependa de un par marcado así se declara **«incompleto»** y se **excluye de los dos brazos**; no se
  mide con datos mejores en uno que en otro.
- Una fuente apagada en Ajustes no se consulta: no es un fallo (CLAUDE.md §6).

## 7. Lo que no hace

Sin llamadas al proveedor de IA, sin consultas fuera del conjunto cerrado, sin tocar la base de datos ni la biblioteca de la Pi,
sin cambios en producción, sin imprimir credenciales. La captura corre en un proceso aparte del servicio: **no comparte el
espaciado en proceso** con la app (CLAUDE.md §4); se lanza fuera de un ciclo del importador y el ritmo es el de la política.

## 8. Decisión que se pide

Autorizar CAP-A con: **21 textos, 105 peticiones nominales (tope 420)**, GCD a ≤ 25/hora, escritura solo en `/tmp/g0b3` de la Pi y
`~/zascarr-g0b/cap-a/` aquí, y la caducidad de §5. **Pendiente**: la Fase A y sus pruebas deben estar fusionables antes de lanzarla
(la captura no depende del código de A, pero MA sí).
