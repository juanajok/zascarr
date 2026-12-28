# Especificación — BL-PORT8: portada del archivo en «Por revisar» (propuesta)

**Estado:** v1.0 (2026-12-28), **aprobada por el PO el 2026-12-28**. Implementada en la rama
`portada-por-revisar` (spec `9edc1b47`, test `435a8739`, implementación `21a1cf1e`); pendiente de
revisión y despliegue.
**Base contrastada:** `origin/main` = `246d83b5` (2026-12-28).
**Semilla:** petición del PO del 2026-12-28; decisión D-6 de [BL-PORT3](especificacion-BL-PORT3.md);
[solución de la miniatura por número (BL-INF4)](especificacion-BL-INF4-portada-numero.md).
**Notación:** EARS con palabras clave en español (CUANDO, MIENTRAS, SI/ENTONCES, DONDE); criterios
Given/When/Then; identificadores en inglés.

---

## 0. Resumen ejecutivo

**Qué cambia.** Una tarjeta de «Por revisar» mostrará la portada del archivo cuando éste sea un
`.cbr`/`.rar` que de verdad sea RAR y el lector de RAR esté encendido. Para ello la tarjeta y su
endpoint usarán el servicio de miniatura por archivo que ya existe en
`services/portada_numero.py`: la misma caché de 240 px, el mismo lector de RAR y los mismos topes
que la vista previa de la ficha del número. Los CBZ/ZIP pasan también a servirse desde esa caché.

**Lo que ya no hay que construir.** El lector RAR, la caché por `File.id`, la invalidación por
huella (`tamaño` + `mtime`), la escritura atómica, el lock por archivo, el semáforo global de dos
generaciones, el presupuesto de extracción y la marca de fallo de RAR ya están hechos y probados
para la ficha del número (BL-INF4, `main` `246d83b5`). Esta historia solo los pone a disposición
de «Por revisar».

**Lo que no cambia.** PDF y EPUB siguen sin portada; `puede_tener_portada` y
`extract_cover_thumbnail` conservan su contrato ZIP-only; la portada de número y la de serie no
cambian; no hay migración, ajuste nuevo, dependencia nueva ni JavaScript nuevo; no se escribe en
la biblioteca.

**Entrega.** Una historia = una PR, con `spec:` (este documento y el cambio OpenSpec), `test:`
(rojo acreditado), implementación mínima y `refactor:`. La estimación y las pruebas concretas las
cierra quien implemente.

---

## 1. Problema y resultado deseado

### 1.1 Hechos verificados en `main` `246d83b5`

| # | Hecho | Evidencia |
|---|---|---|
| V1 | La tarjeta decide si pinta una `<img>` con `con_portada = puede_tener_portada(...)` | `web/pendientes.py:172` |
| V2 | `puede_tener_portada` solo devuelve `True` para `.cbz`/`.zip` (o un `.cbr` cuyo contenido guardado sea un ZIP clasificado como tebeo). Un RAR devuelve `False`; también PDF, EPUB y un `.cbr` sin `formato_contenido` | `utils/cover.py:179-187`, `core/formato_contenedor.py::puede_dar_portada` |
| V3 | El endpoint de la tarjeta llama a `extract_cover_thumbnail`, que solo lee ZIP; no tiene caché en disco; el `ETag` es el `mtime` del archivo de la biblioteca | `web/pendientes.py:678-691`, `utils/cover.py:217` |
| V4 | Por eso una tarjeta con RAR real pinta solo el marcador con la inicial, y el servidor no intenta la extracción | V1-V3; prueba vigente `tests/test_pendientes_tarjeta.py::TestAusenciaConocida` |
| V5 | El censo de la Pi de #418 (2026-11-05/06) contó 1.094 `.cbr`: 1.041 eran RAR y 53 ZIP | [BL-PORT3](especificacion-BL-PORT3.md), V12 |
| V6 | Se decidió no resolverlo en BL-PORT3 (D-6): habría costado un `unar` por tarjeta y la ruta de «Por revisar» no tenía caché de disco | [BL-PORT3](especificacion-BL-PORT3.md), D-6 |
| V7 | Después se añadió la miniatura por archivo de BL-INF4: ZIP y RAR, 240 px, caché `<covers>/v3/numero/<file_id>.jpg`, huella por tamaño y `mtime`, lock por archivo, semáforo de 2, presupuesto de 6 s, marca de fallo de RAR y respecto a `LECTOR_RAR_ENABLED` | `services/portada_numero.py`, [BL-INF4](especificacion-BL-INF4-portada-numero.md) |
| V8 | Hoy solo la usan la ficha del número y sus rutas de imagen, no las tarjetas de «Por revisar» | `web/series.py:2148`, `:2185`, `:2203`; `web/pendientes.py:678-691` |
| V9 | La carpeta de caché se llama `numero`, pero la clave estable ya es el **archivo** (`File.id`), no el número | `services/portada_numero.py::_camino`, `_archivos_del_numero`; BL-INF4 §3.3 |
| V10 | `con_portada` promete no tocar el disco al pintar la lista; la lista puede tener 50 tarjetas por página | `web/pendientes.py:170-173`; prueba `tests/test_pendientes_tarjeta.py::test_el_predicado_no_distingue_mayusculas_ni_toca_el_disco` |
| V11 | La prueba vigente compara el predicado con el extractor ZIP para todas las extensiones, y exige ausencia de `<img>` para `.cbr` | `tests/test_pendientes_tarjeta.py:78-87` y siguientes |

**El caso reportado.** En la conversación del 2026-12-28 el PO explica que, en «Por revisar», la
mayoría de los números no muestran portada, y que ver la portada del archivo del disco ayudaría a
contrastarla con la de las fuentes. No se ha levantado un censo nuevo de sus pendientes: la causa
comprobada en el código es V1-V4, y el censo histórico de V5 respalda que el caso dominante es el
`.cbr` RAR.

### 1.2 Resultado deseado

| Objetivo | Métrica | Umbral |
|---|---|---|
| O-1 Ver la portada del pendiente | Un pendiente `.cbr`/`.rar` RAR, con el lector encendido, muestra la imagen del archivo | 100 % de los RAR sanos probados; el marcador sigue debajo |
| O-2 No repetir trabajo | Segunda petición del mismo archivo sale de la caché | 0 extracciones; 0 peticiones al lector de RAR |
| O-3 No abrir lo que ya se sabe que no tiene portada | PDF, EPUB y ZIP no-tebeo siguen sin `<img>` ni petición | 0 peticiones por tarjeta en esos casos |
| O-4 Coste acotado | La tarjeta no abre el archivo al renderizar; la extracción corre en la misma cola y con los mismos topes de BL-INF4 | 0 E/S de archivo en `_card`; semáforo 2; presupuesto 6 s |
| O-5 Sin efectos laterales | No se escribe en la biblioteca, no se añade dependencia, JS ni migración | 0 archivos nuevos fuera de la caché de portadas |
| O-6 Configuración | Con `LECTOR_RAR_ENABLED=false` no se pinta la portada de un RAR ni se lanza el lector | 0 subprocesos; al encenderlo, la portada aparece sin tocar el archivo |
| O-7 Fallos honestos | Un fallo de contenido se recuerda; un fallo de entorno o de presupuesto no se convierte en «no tiene portada para siempre» | Marcas según §3.5 |

---

## 2. Alcance

### 2.1 Dentro

- Un predicado **sin E/S** `puede_tener_previa` que responde si merece la pena pedir la miniatura
  de un archivo, incluyendo un RAR candidato cuando el lector está encendido.
- Una función de servicio `ruta_previa_de_archivo` que obtiene la miniatura cacheada de un
  `File.id` suelto, sin exigir que pertenezca a un número.
- El endpoint `GET /ui/pendientes/{file_id}/portada` sirviendo esa miniatura desde la caché.
- La tarjeta de «Por revisar» usando el nuevo predicado (`con_portada`) y manteniendo el marcador,
  `loading="lazy"` y la ausencia de `onerror`.
- Pruebas del predicado, del servicio, del endpoint y de la tarjeta; actualización a propósito de
  las pruebas ZIP-only que hoy exigen ausencia de `<img>` en un RAR.
- Documentación de la decisión en esta especificación y en OpenSpec.

### 2.2 Fuera

- **PDF y EPUB**: no tienen extractor. Leer la portada de un EPUB (su OPF) o de un PDF exigiría
  otra historia y, en PDF, probablemente una dependencia nueva. Si los pendientes del PO resultan
  ser mayoritariamente PDF/EPUB, esta historia no los cubre.
- **La portada de la fuente y la comparación visual**: un pendiente aún no tiene número asignado,
  así que no hay una portada de fuente «de ese número» asociada. Buscarla y mostrarla junto a la
  del archivo exige resolver la publicación y consultar la fuente; es otra pieza de UI.
- **Pre-generar miniaturas al registrar o al abrir la página**: se genera solo cuando el
  navegador pide la imagen, como hoy.
- **Cambiar el lector de RAR, sus topes, sus marcas o el interruptor**; **convertir CBR a CBZ**.
- **Miniaturas en «Pendientes por carpeta» o «Pendientes sueltos»**: hoy no usan esta tarjeta.
- **Un ajuste nuevo en Ajustes**; el interruptor existente del lector de RAR es el único mando.
- **Limpiar o migrar la caché de portadas**; **renombrar** la carpeta `covers/v3/numero`.
- **Cambiar `puede_tener_portada` o `extract_cover_thumbnail`** ni la portada de número o serie.

---

## 3. Contrato

### 3.1 Predicado de la tarjeta

```
puede_tener_previa(ruta: str | Path,
                   formato_contenido: dict | None = None,
                   *,
                   lector_rar: bool = True) -> bool
```

Vive en `services/portada_numero.py` y **no abre ni hace `stat`** de la ruta.

1. Si `puede_tener_portada(ruta, formato_contenido)` es `True`, devuelve `True` (mismo caso ZIP
   que hoy).
2. Si `lector_rar` es `False`, devuelve `False`.
3. Si la extensión no es `.cbr` ni `.rar`, devuelve `False`.
4. Si no hay `formato_contenido`, o su `firma` falta o es `ilegible`, devuelve `True`: no se sabe,
   y con el lector encendido merece la pena pedirla.
5. Si la `firma` guardada es `rar`, devuelve `True`.
6. En cualquier otro caso (por ejemplo, un `.cbr` guardado como ZIP no-tebeo), devuelve `False`.

No se consulta `.cb7`, `.7z`, `.pdf`, `.epub` ni un archivo sin extensión. `.rar` se incluye porque
`EXTENSIONES_RAR` de `utils/portada_rar.py` lo admite y `portada_de_rar` ya sabe tratarlo; no se
añade ninguna extensión nueva.

La tarjeta llama al predicado con `lector_rar = get_settings().lector_rar_enabled`; no comprueba
que `unar` esté instalado (eso es E/S y el endpoint lo trata como fallo de entorno, §3.5).

### 3.2 Endpoint

```
GET /ui/pendientes/{file_id}/portada
```

- **200** `image/jpeg`, ancho máximo 240 px (nunca amplía), cuerpo de la caché.
  `ETag` = `mtime_ns` de la miniatura cacheada; `Cache-Control: private, max-age=86400`;
  `X-Robots-Tag: noindex` (lo pone `utils/cover.py::cached_image_response`).
- **304** si `If-None-Match` coincide con el `ETag`.
- **404** `Cache-Control: no-store` si el archivo no existe en la base, está marcado ausente, la
  ruta no está en disco, no hay miniatura, el lector está apagado o el turno/presupuesto no
  alcanzó. Sin 500 y sin exponer ruta ni detalle técnico al coleccionista.

La ruta no cambia. El endpoint deja de llamar directamente a `extract_cover_thumbnail` y pasa a
obtener un `Path` de la caché mediante `ruta_previa_de_archivo`.

### 3.3 Servicio y caché

```
ruta_previa_de_archivo(db, file_id, *, ancho=ANCHO_PREVIA, settings=None) -> Path | None
```

- Consulta `File.id`, `File.file_path` y `metadata->formato_contenido`, sin exigir número ni serie,
  y ignora filas con `is_missing = true`. Antes de esperar la generación, libera la conexión igual
  que `ruta_previa` (rollback cuando la sesión lo permite).
- Reutiliza **la misma** caché y la misma clave que BL-INF4:
  `covers/v3/numero/<file_id>.jpg` (240 px). El nombre `numero` es histórico; la clave es el
  archivo. Un archivo que después se asigna a un número reutiliza su miniatura.
- Huella positiva `<file_id>.jpg.json` y negativa `<file_id>.jpg.sin-portada.json`; la miniatura
  solo vale si tamaño y `mtime` coinciden con el archivo actual.
- Escritura atómica (temporal en la carpeta + `os.replace`), lock por `(file_id, ancho)` y el
  semáforo global `_GENERACIONES` de dos generaciones.
- `MAX_PIXELES_PREVIA` (12 Mpx) y `PRESUPUESTO_PREVIA_S` (6 s) son los de BL-INF4. Esta historia no
  los cambia.
- `ruta_previa` (la del número) conserva su firma y su comportamiento; comparte el núcleo de
  generación con la nueva función para no duplicar la lógica de caché, RAR, locks y marcas.
- No se escribe nada en la carpeta de la biblioteca ni junto al archivo original.

### 3.4 Generación

1. ZIP por contenido: `extract_cover_thumbnail(path, formato, ancho=240, max_pixeles=...)`.
2. RAR por firma: `portada_de_rar(path, covers, ancho=240, max_pixeles=...)`, con el turno único y
   los lectores ya existentes (`unar` y, si está encendido, el segundo lector).
3. Con `LECTOR_RAR_ENABLED=false` no se llama a `lsar`/`unar`/`bsdtar`; un RAR no se intenta.
4. Para un pendiente hay un único archivo: no se recorren alternativas de un número.
5. La miniatura generada se guarda y se sirve; en la petición siguiente se comprueba la huella
   antes de extraer.

### 3.5 Fallos y ausencia

- **Fallo de contenido del RAR** (cifrado, multivolumen, ilegible, sin imágenes, paquete, demasiado
  grande, tiempo): la marca de RAR de `utils/portada_rar.py` es la fuente de verdad. Para un RAR
  pendiente **no se escribe** además la huella negativa genérica `.sin-portada.json`: la marca de
  RAR ya evita reintentos y conserva su caducidad de 24 h para `tiempo`.
- **Fallo de entorno de un RAR candidato**: lector apagado, `lsar`/`unar` ausente, lector ocupado o
  error inesperado no escriben ninguna huella negativa; la petición siguiente lo vuelve a intentar.
- **Presupuesto agotado** (`estado["agotado"]`): no se escribe ausencia; el archivo puede caber
  mañana.
- **ZIP sin portada** (corrupto, sin imágenes, clase no-tebeo): conserva la huella negativa
  genérica actual, que se invalida por tamaño/`mtime`.
- **Ruta ausente**: no se escribe ausencia; cuando el archivo vuelva (disco de red, restauración)
  se vuelve a intentar. Si la fila está `is_missing`, el servicio devuelve `None` sin generar.
- El servicio no lanza `ErrorRar` hacia el endpoint: devuelve `None`; el endpoint responde 404.

---

## 4. UX

- La tarjeta no cambia de forma: marcador de `ui.portada` con la inicial **siempre**, `<img>` encima
  solo cuando `con_portada` es verdadero, `loading="lazy"` y sin `onerror`. No se añade texto.
- En una tarjeta RAR con el lector encendido se verá la portada del archivo; mientras no llegue, o
  si falla, se ve el marcador. No hay spinner ni diálogo nuevo.
- En una tarjeta PDF, EPUB o ZIP conocido no-tebeo no hay `<img>` ni petición, como hoy.
- Con `LECTOR_RAR_ENABLED=false` un `.cbr` RAR no pide imagen; un `.cbr` que la base ya sabe que es
  ZIP-tebeo sigue pidiéndola (la decisión no depende del lector de RAR).
- La primera carga de una página con muchos CBR puede tardar más en llenar las miniaturas: las
  imágenes van llegando de dos en dos y se cachean. El HTML de la página no se bloquea ni espera a
  la extracción.
- No se pide la portada de la fuente ni se muestra comparación lado a lado (fuera de alcance, §2.2).

---

## 5. Rendimiento en la Pi

| Caso | Coste objetivo |
|---|---|
| HTML de la página | Sin E/S de archivos: el predicado es puro; no se abre ni se hace `stat` de los pendientes |
| Miniatura cacheada | Una consulta corta + `stat` de la caché; sin extracción |
| Primer CBZ | 10–50 ms de extracción habitual, con el semáforo de 2 |
| Primer CBR (RAR) | 0,3–3 s habitual, acotado a 6 s; el turno del lector es único |
| Repetición | Caché HTTP (304) o de disco; sin volver a extraer |
| Disco | La miniatura de 240 px reutiliza la de BL-INF4 (≈20 KB por archivo); no se duplica por estar en «Por revisar» |

La primera carga de una página de 50 CBR no genera 50 extracciones simultáneas: el navegador pide
solo las imágenes visibles (`loading="lazy"`) y el servicio encola como mucho dos generaciones.
El presupuesto de 6 s es por generación, no por página. Una petición que no cabe responde 404 sin
marcar ausencia; recargar la página lo reintenta.

---

## 6. Criterios de aceptación

| # | Criterio |
|---|---|
| AC-01 | `puede_tener_previa` devuelve `True` para un `.cbr`/`.rar` RAR o desconocido con el lector encendido y `False` con el lector apagado; para ZIP/ZIP-tebeo conserva lo de `puede_tener_portada`; para PDF/EPUB y ZIP no-tebeo devuelve `False`. No hace E/S. |
| AC-02 | La tarjeta de un pendiente RAR, con el lector encendido, contiene `<img loading="lazy" src="/ui/pendientes/{id}/portada">` además del marcador; con el lector apagado, o en PDF/EPUB/ZIP no-tebeo, no contiene `<img>` ni petición. No aparece `onerror`. |
| AC-03 | `GET /ui/pendientes/{id}/portada` de un pendiente RAR devuelve 200 `image/jpeg` y deja la miniatura en `covers/v3/numero/<file_id>.jpg`; una segunda petición no vuelve a extraer. |
| AC-04 | La imagen cacheada se sirve con `ETag` de la caché, `Cache-Control: private, max-age=86400`; con `If-None-Match` responde 304; sin portada responde 404 con `Cache-Control: no-store`. |
| AC-05 | Si el archivo falta, está marcado ausente, no tiene portada o no se pudo generar, la respuesta es 404 (nunca 500) y no queda una ausencia falsa que impida reintentar. |
| AC-06 | Cambiar el archivo (tamaño o `mtime`) invalida la miniatura y la huella negativa; la siguiente petición vuelve a extraer. |
| AC-07 | Con `LECTOR_RAR_ENABLED=false`, sin `unar`/`lsar`, con el lector ocupado o con el presupuesto agotado no se escribe huella negativa; al corregir la condición la petición siguiente puede generar la portada. |
| AC-08 | Un fallo de contenido de RAR queda en la marca de RAR; la petición siguiente no reintenta mientras la marca siga vigente. Un `tiempo` caduca a las 24 h. |
| AC-09 | La extracción no escribe en la biblioteca ni modifica el archivo original; los únicos ficheros nuevos son los de la caché de portadas. |
| AC-10 | `puede_tener_portada`, `extract_cover_thumbnail`, `ruta_previa` y la portada de número/serie conservan su contrato; las pruebas de BL-INF4, de portada de número/serie y de la tarjeta ZIP siguen en verde; la prohibición antigua de RAR en «Por revisar» se sustituye por la de BL-PORT8. |
| AC-11 | La miniatura de un pendiente se reutiliza si el archivo pasa a un número: `ruta_previa` encuentra la misma caché por `File.id` y no vuelve a extraer. |

**Criterios de revisión (sin prueba de comportamiento propia):** no se añade dependencia a
`pyproject.toml`, no se añade JavaScript nuevo, no hay migración, no se cambia la plantilla
(`_tarjeta_pendiente.html` ya pinta la `<img>` con `con_portada`) y no se cambia `config.py`.

---

## 7. Pruebas previstas

1. `tests/test_portada_numero.py`
   - `test_puede_tener_previa_rar_zip_y_lector`: ZIP, ZIP-tebeo, ZIP no-tebeo, RAR guardado, RAR
     desconocido, PDF/EPUB, `.cb7`, lector encendido y apagado; no debe leer ni hacer `stat`.
   - `test_ruta_previa_de_archivo_genera_y_cachea`: ZIP real; segunda llamada sin extracción.
   - `test_ruta_previa_de_archivo_genera_un_rar`: RAR simulado con el lector encendido.
   - `test_ruta_previa_de_archivo_invalida_por_huella`: mismo `file_id`, archivo cambiado.
   - `test_ruta_previa_de_archivo_lector_apagado_sin_marca`.
   - `test_ruta_previa_de_archivo_sin_herramienta_sin_marca`.
   - `test_ruta_previa_de_archivo_presupuesto_agotado_sin_marca`.
   - `test_ruta_previa_de_archivo_rar_roto_marca_y_no_reintenta`.
   - `test_ruta_previa_de_archivo_no_escribe_en_biblioteca`.
   - `test_la_previa_del_numero_reutiliza_la_del_archivo`: un `file_id` cacheado por
     `ruta_previa_de_archivo` se sirve desde `ruta_previa` sin volver a extraer.
2. `tests/test_pendientes_tarjeta.py`
   - RAR con lector encendido pinta `<img>`; con lector apagado no.
   - PDF, EPUB y CBZ/ZIP no-tebeo siguen sin `<img>`.
   - El predicado de la tarjeta sigue sin tocar el disco.
   - Se actualiza a propósito la prueba que hoy exige ausencia de `<img>` para `.cbr` (V11).
   - `tests/test_portada_rar.py::TestSinEfectosColaterales::test_pendientes_no_importa_el_lector`
     deja de exigir que «Por revisar» no mencione el lector: ahora exige que no lo importe ni
     extraiga directamente, y que delegue en `ruta_previa_de_archivo` (AC-27 revisado por BL-PORT8).
3. `tests/test_pendientes.py::TestPortada`
   - 200/304/404, cabeceras, `ETag` de la caché, cuerpo JPEG y caso RAR desde el endpoint
     (`test_un_cbr_rar_se_sirve_desde_la_cache`).
4. Pruebas existentes que deben seguir pasando (salvo las dos expectativas que BL-PORT8 cambia a
   propósito, ya citadas):
   - `tests/test_portada_numero.py` (BL-INF4).
   - `tests/test_portada_rar.py` y `tests/test_portada_primer_legible.py` (BL-PORT3).
   - `tests/test_portada_serie*` / `tests/test_web_series*` de portada de serie.
5. `ruff check src/` y la suite completa con el directorio temporal en el disco raíz
   (`pytest --basetemp=<ruta en el disco raíz>`).

La verificación en navegador real (una página con muchos CBR y una con CBZ, clic y recarga) queda
para después de desplegar en la Pi; no se declara hecha con estas pruebas.

---

## 8. Decisiones para el PO

- **D1. Solo la lista principal de «Por revisar».** Las vistas «Pendientes por carpeta» y
  «Pendientes sueltos» no muestran tarjetas y no cambian. *Recomendación:* aceptarlo; añadir
  miniaturas allí exige rediseñar esas listas y es otra historia.
- **D2. PDF y EPUB fuera.** La historia resuelve el caso RAR/CBR. Si el censo real del PO muestra
  muchos PDF/EPUB, se necesitará una historia aparte (EPUB es un ZIP y podría leer su OPF; PDF
  exigiría una dependencia). *Recomendación:* aprobar esta historia sin PDF/EPUB y medir después
  el censo de formatos de los pendientes.
- **D3. Sin comparación con la portada de la fuente.** El pendiente no tiene número; resolver la
  publicación y consultar la fuente es otra pieza. *Recomendación:* dejar para una historia de
  identificación, no mezclarla con esta.
- **D4. Sin pre-generación.** La portada se genera cuando el navegador pide la imagen; la primera
  vez puede tardar. *Recomendación:* aceptarlo; respeta la Pi y la cola del lector, y la caché
  hace que solo se pague una vez.

---

## 9. Supuestos, límites y medición pendiente

- El lector de RAR está encendido por defecto (`LECTOR_RAR_ENABLED=true`) y, con la imagen actual,
  `unar`/`lsar` están presentes; si no, la tarjeta no pinta imagen y el endpoint devuelve 404.
- Se conserva la limitación conocida de `unar` con ciertos RAR 5 sólidos; el segundo lector
  (`bsdtar`) ya está en el camino de BL-PORT3/BL-LEC6 y no se cambia aquí.
- No se ha medido el tiempo de la primera carga de una página real con 50 CBR en la Pi. La
  medición de aceptación se hará tras desplegar: contar extracciones, tiempo visible y aciertos de
  caché en una página de pendientes mixta (CBZ + CBR + PDF/EPUB).
- El `formato_contenido` guardado puede estar viejo si el archivo se sustituyó a mano; el servicio
  decide con la firma real al extraer y la tarjeta puede pedir una imagen que acabe en 404. El
  marcador sigue siendo la degradación.
- La caché de 240 px y su tamaño no se cambian; si la limpieza de `covers/` es un problema, es
  otra historia.
- `puede_tener_previa` no puede distinguir un `.cbr` ZIP de un `.cbr` RAR cuando no hay
  `formato_contenido`; con el lector encendido pide la imagen y el servicio resuelve por firma.

---

## 10. Referencias

- [BL-PORT3](especificacion-BL-PORT3.md): portada de los CBR; V12 (censo), D-6 (miniaturas en «Por
  revisar»), FR-23/AC-27 (el camino antiguo no cambia en esa historia).
- [BL-INF4](especificacion-BL-INF4-portada-numero.md): miniatura por archivo, caché, RAR, topes,
  semáforo y marcas.
- [BL-U12](benchmark-U12-pendientes-escala.md): tarjeta de «Por revisar», ausencia
  conocida, `loading="lazy"` y no pedir lo que se sabe que dará 404.
- `services/portada_numero.py`, `web/pendientes.py`, `web/series.py`, `utils/cover.py`,
  `utils/portada_rar.py`, `web/templates/_tarjeta_pendiente.html`.
- `tests/test_portada_numero.py`, `tests/test_pendientes_tarjeta.py`,
  `tests/test_web_portada_numero.py`, `tests/test_portada_rar.py`.
