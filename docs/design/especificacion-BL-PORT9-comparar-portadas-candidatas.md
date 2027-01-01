# Especificación — BL-PORT9: comparar la portada del número con las candidatas de las fuentes

**Estado:** v1.3 (2026-12-29), aprobada por el PO. Implementada, medida y validada en Chrome 159;
fusionada en #1666 (`4ac610ec`) y desplegada en la Pi. El 500 de comparación se corrigió en #1668
(`a1fd9006`) y el desbordamiento del título de carpeta en #1669. La insignia automática es **solo
positiva**, con el umbral acreditado de 11/64; no se afirma falta de parecido.
**Base contrastada:** `origin/main` = `5c9c4c49` (2026-12-28, incluye BL-PORT8).
**Semilla:** conversación del PO del 2026-12-28; [BL-ALTA1](especificacion-BL-ALTA1.md);
[BL-PORT8](especificacion-BL-PORT8-miniatura-por-revisar.md).
**Notación:** EARS con palabras clave en español (CUANDO, MIENTRAS, SI/ENTONCES, DONDE); criterios
Given/When/Then; identificadores en inglés.
**Benchmark:** no hay una función equivalente de otra aplicación que copiar; la técnica se valida
con la medición de §6, no con una app de referencia.

---

## 0. Resumen ejecutivo

**Qué cambia.** En «Buscar edición en las fuentes» desde un archivo pendiente, las candidatas son
**series** y su portada es la de la serie. Esta historia enseña la portada del archivo y permite
pedir, para una candidata y a petición, la **portada del número concreto** (el número leído del
archivo) en la fuente de esa candidata. Si la comparación automática entre imágenes se acredita con
una medición previa, se añade una pista de parecido; nunca se preselecciona ni se reordena una
candidata.

**Lo que ya hay.** La búsqueda contextualizada (BL-ALTA1) devuelve candidatas con token firmado, sin
consultar más de lo que la persona pidió; la ficha del número ya sabe pedir el número en Comic Vine
y Fandom; BL-PORT8 ya extrae y cachea la portada local también de CBR/RAR; y `utils/cover.py` ya
tiene la caché y la descarga validada de portadas externas.

**Lo que no cambia.** `SeriesMatcher`, el enriquecedor, la búsqueda de candidatas, su orden, la
posibilidad de crear la serie y la vinculación no se tocan. La decisión sigue siendo de la persona:
esta historia aporta una prueba visual, no una elección automática.

**Entrega.** Una PR con `spec:`, `test:`, implementación mínima y `refactor:`. La comparación
automática (la insignia) tiene una puerta de medición; sin esa puerta, la entrega útil es enseñar las
dos portadas, no afirmar parecido.

---

## 1. Problema y hechos

### 1.1 Hechos verificados en `main` `5c9c4c49`

| # | Hecho | Evidencia |
|---|---|---|
| V1 | La búsqueda del asistente devuelve candidatas que son **series** (`DiscoveryResult`); `Candidata.portada` es la portada de la serie, no la de un número | `services/descubrimiento_grupo.py::Candidata`, `::_preparar`, `::_candidata`; `web/templates/_asistente_resultados.html` |
| V2 | La búsqueda de Fandom no trae portada de serie: `_search_fandom` pone `cover_url=None`; la tarjeta pinta el marcador | `services/discovery.py::_search_fandom` |
| V3 | La portada de la serie de una candidata no sirve para decidir un número concreto: una grapa `#12` no tiene por qué parecerse a la portada representativa de la serie | V1; sentido común del dominio |
| V4 | BL-PORT8 ya permite obtener la portada del archivo pendiente (ZIP y RAR) y la sirve en `/ui/pendientes/{file_id}/portada`, cacheada por `File.id` | `services/portada_numero.py::ruta_previa_de_archivo`; `web/pendientes.py::portada` |
| V5 | La búsqueda con alcance «un archivo» no enseña esa portada local; solo enseña las candidatas | `web/templates/_asistente_resultados.html`; `web/asistente_carpetas.py::buscar` |
| V6 | El número del archivo ya se lee con la regla de BL-ALTA1 y se clasifica como `acreditado`, `por_comprobar` o `sin_acreditar` | `services/vinculacion_previa.py::estado_del_numero_de_un_archivo` |
| V7 | En los clientes actuales solo **Comic Vine** y **Fandom** permiten pedir la portada de un número: `ComicVineClient.find_issue` devuelve `image_url`; `FandomClient.get_issue` devuelve `cover_url` | `services/comic_vine.py::find_issue`; `services/fandom.py::get_issue` |
| V8 | Tebeosfera no trae portada en `TebeosferaNumero`; AniList no trae portada de capítulo; GCD no trae portada en búsqueda (E7); los clientes de Metron y Open Library son de serie/obra, no de número | `services/tebeosfera.py::TebeosferaNumero`; `services/anilist.py`; `services/gcd.py`; `services/metron.py`; `services/open_library.py` |
| V9 | El CDN de Fandom (`static.wikia.nocookie.net`) ya está permitido por la SSRF y por la cortesía, pero **no** está en `_ALLOWED_COVER_HOSTS` de la búsqueda: una portada Fandom de número no se serviría por el proxy de descubrimiento | `utils/url_portada.py`; `utils/cortesia.py`; `web/discovery.py::_ALLOWED_COVER_HOSTS` |
| V10 | La pantalla de resultados mantiene un orden fijo por fuente y título y no marca ninguna candidata como mejor ni la preselecciona | `web/templates/_asistente_resultados.html`; BL-ALTA1 R3; BL-UX3 |
| V11 | Los tokens de candidata firman la fuente y el id externo, y en alcance «un archivo» el contexto firmado incluye el archivo | `services/tokens_revision.py::crear_token_candidata`, `::contexto_de_alcance` |
| V12 | No se ha medido la capacidad de un hash perceptual para distinguir portadas de número de este catálogo; las portadas variantes y los escaneos pueden dar parecido bajo sin que el vínculo sea falso | Sin medición; riesgo declarado |

**El caso.** El PO quiere decidir entre candidatas de varias fuentes usando las portadas. La portada
que hoy ve de cada candidata es la de la serie; la del número, que es la relevante, no está en la
respuesta de búsqueda y hay que pedirla a la fuente. El caso está acotado al archivo pendiente, no a
una carpeta entera.

---

## 2. Alcance

### 2.1 Dentro

- En la búsqueda con alcance **un archivo**, enseñar la portada local del archivo.
- Por candidata y **a petición**, pedir a su fuente la portada del número leído del archivo y
  enseñarla.
- Comparar la portada local con la del número mediante una huella perceptual sin dependencias
  nuevas; la pista automática de parecido solo se activa tras la medición de §6.
- Mostrar el resultado como información para la persona: sin reordenar, preseleccionar, ocultar ni
  crear nada.
- Los estados de error, ausencia, cortesía y fuente apagada con textos en español llano.
- Añadir el CDN de Fandom a la lista blanca de portadas de descubrimiento cuando sea la fuente de la
  candidata.
- Pruebas de servicio, de imagen, de web y la medición previa.

### 2.2 Fuera

- **Comparar la portada de la serie** con la del archivo como si fuera la del número. La portada de
  la candidata se conserva como identifica a la serie; no se sustituye.
- **Ordenar, preseleccionar o recomendar** una candidata. La ordenación de BL-UX3 y la decisión de
  la persona no cambian.
- **Llevar esta señal a `SeriesMatcher`, al enriquecedor o al orden de la búsqueda.** Es una ayuda
  de la pantalla de alta/vinculación, no una regla automática.
- **Alcance carpeta**: sin un archivo concreto no hay una portada del archivo con la que comparar.
- **Fuentes sin portada de número** en sus clientes actuales (Tebeosfera, AniList, GCD, Metron,
  Open Library). No se añaden endpoints nuevos.
- **OCR** o lectura de texto de la portada.
- **PDF/EPUB** como archivo local: no tienen extractor de portada hoy. El botón no se ofrece si no
  hay portada local.
- **Persistir** el resultado de la comparación ni la URL de la portada del número; solo se usan las
  cachés de imágenes ya existentes.
- **Comparar todas las candidatas de golpe** o consultar fuentes al pintar la búsqueda.
- **Una dependencia nueva**, una migración, JavaScript nuevo, un ajuste nuevo o un cambio legal.
- **Prometer que una portada distinta es una edición incorrecta**: una portada variante de la misma
  grapa no invalida el vínculo.

---

## 3. Contrato

### 3.1 Portada local en la búsqueda

- La búsqueda con `archivo` enseña, en sus resultados, la portada de ese archivo. Usa el mismo
  endpoint `/ui/pendientes/{file_id}/portada` y la misma regla que la tarjeta de «Por revisar»
  (`puede_tener_previa`, sin E/S) para decidir si pinta la `<img>`; sin portada queda el marcador.
- No se consulta ninguna fuente para pintar esa portada local. Su extracción, si toca, es la de
  BL-PORT8 y se cachea.
- Con alcance carpeta no se añade portada local ni acción de comparación.
- La portada local no cambia el resto de la búsqueda ni la lista de candidatas.

### 3.2 Cuándo se ofrece la comparación de una candidata

- Solo en la búsqueda con **un archivo**.
- Solo si el archivo tiene un número utilizable: el mismo número que ya muestra/lee BL-ALTA1
  (`acreditado` o `por_comprobar`), no un paquete, un especial ni un archivo sin número. Si el
  número es `por_comprobar`, se indica que es el número leído y que está por confirmar; no se
  inventa ni se pide otro.
- Solo si la fuente de la candidata está entre las que pueden dar la portada del número (§3.3). Las
  demás no muestran la acción.
- La acción no se muestra cuando la ausencia de portada local es **conocida** sin E/S (PDF/EPUB,
  ZIP no-tebeo, etc.), cuando la fuente no puede dar la portada del número, cuando está apagada o
  sin configurar, o cuando el número no es utilizable. Si la portada local parecía posible pero al
  obtenerla no hay, el resultado lo dice (§3.6); no se promete que exista. La decisión de ofrecer el
  botón usa la configuración vigente y el predicado de BL-PORT8, sin abrir conexiones.

### 3.3 Fuentes de la portada del número

| Fuente | Portada del número | Cómo |
|---|---|---|
| Comic Vine | Sí | `ComicVineClient.find_issue(volume_id, numero)` → `image_url`; `volume_id` es el id externo de la candidata |
| Fandom DC / Marvel | Sí | `FandomClient.get_issue("<página de la serie> <numero>")` → `cover_url`; la página de número se construye como en el enriquecedor |
| Tebeosfera | No | `TebeosferaNumero` no trae portada; no se añade |
| AniList | No | solo portada de la serie; no hay portada de capítulo |
| GCD | No | la búsqueda no trae portada (E7); no se añade |
| Metron | No | el cliente actual trabaja con series; no se añade portada de número |
| Open Library | No | la portada es de obra/tomo; no hay número |

- La consulta usa el **cliente de esa fuente**, no una URL arbitraria: el cliente aplica su
  configuración, su clave y su cortesía. Si la fuente no responde o pide espera, se muestra el
  estado de hoy; no se convierte en «no se parece».
- La URL de la portada devuelta por el cliente pasa por la lista blanca de host y por
  `utils/url_portada.py` (SSRF) antes de descargarse; la imagen se sirve por el proxy existente
  `/ui/descubrir/portada`, nunca con hotlinking.
- Para Fandom se añade `static.wikia.nocookie.net` a la lista blanca de portadas de descubrimiento
  de las dos fuentes Fandom. La lista sigue siendo por fuente; no se abre a URLs del usuario.
- Si la fuente no tiene ese número, si el número no tiene portada o si la portada no pasa la
  validación, no hay imagen y se dice en el resultado; no se muestra una portada de otra serie.

### 3.4 Contrato HTTP de la comparación

```
POST /ui/pendientes/carpetas/asistente/comparar-portada
  clave, archivo, candidata_comparar (token firmado de la candidata)
→ 200 text/html (fragmento de la tarjeta, `Cache-Control: no-store`)
```

- Valida el token de candidata con el mismo contexto firmado de la búsqueda (incluye el archivo);
  un token de otra búsqueda, de otro archivo o caducado devuelve el aviso de «búsqueda caducada».
- Comprueba que el archivo sigue pendiente y que su número es utilizable; si no, aviso sin consultar
  fuentes. Verifica que la fuente de la candidata es una de las que dan portada de número.
- La petición es de lectura para la base de datos: no crea series, no crea/vincula archivos, no
  escribe metadatos. Solo puede escribir en las cachés de imágenes existentes.
- No acepta `url`, `fuente` ni `id_externo` del formulario: salen del token firmado y del archivo.
- Si la fuente está apagada, sin clave o no es la adecuada, no se llama al cliente; se informa.
- El fragmento va a una zona única de la candidata; no sustituye la lista ni recarga la página.

### 3.5 La comparación de imágenes

- La portada local se obtiene con `ruta_previa_de_archivo` (BL-PORT8) y la de la fuente con el
  cliente y la caché de portadas existentes.
- Si falta una de las dos imágenes, no hay comparación; el resultado dice qué falta.
- Si las dos se pueden leer, se calcula una huella perceptual de 64 bits (dHash en gris, 9×8, sin
  ampliar) con Pillow y se compara por distancia de Hamming. No se añade un modelo ni una
  dependencia.
- **Umbral acreditado**: `coincide` si la distancia es ≤ 11/64. Lo fija la medición de §6; el
  máximo sin falsos positivos de la muestra era 15/64, pero 11/64 acierta lo mismo y deja más
  margen. La ausencia de insignia **no** descarta la candidata ni afirma que no se parezca.
- Solo se afirma coincidencia si la medición previa acredita el umbral. Si la medición no se
  acredita, no se implementa la insignia; la entrega sigue enseñando las dos portadas para que la
  persona compare.
- El resultado no modifica la lista, el orden, las acciones de alta/vinculación ni la selección de
  la candidata.

### 3.6 Estados y textos del resultado

| Estado | Texto visible |
|---|---|
| Número `acreditado` | La acción se ofrece con el número leído del archivo; sin texto adicional |
| Número `por_comprobar` | La acción se ofrece indicando que el número es el leído y está por confirmar |
| Portada local ausente | `Este archivo no tiene una portada que comparar.` |
| Fuente sin número | `Esta fuente no tiene el nº {n}.` |
| Fuente con número sin portada | `Esta fuente no tiene la portada del nº {n}.` |
| Sin coincidencia o sin datos (insignia solo positiva) | No se muestra insignia; se siguen enseñando las dos portadas. No se afirma que no se parezcan. |
| Coincidencia (solo si hay insignia) | `La portada coincide con la del nº {n}.` |
| Fuente apagada o sin configurar | El texto de estado de fuente de hoy; no se consulta |
| Fuente ocupada o en espera | El texto de cortesía de hoy, con la espera si la hay |
| Error de la fuente | `No se ha podido consultar esta fuente. Vuelve a intentarlo.` |
| Token caducado o de otro alcance | El aviso de búsqueda caducada de hoy |

La acción visible es un botón secundario **`Comparar con la portada del nº {n}`** (nunca
`.primary`). Mientras trabaja se muestra un indicador `Comparando portada…`. Cuando hay imagen de la
fuente, se enseña su portada con `ui.portada` y el texto alternativo `Portada del nº {n} en
{fuente}`.

---

## 4. UX

- En la cabecera de los resultados con un archivo, la portada local, el nombre del archivo y el
  número leído si existe. La portada de la candidata (serie) sigue donde está: no se cambia por la
  del número. La del número aparece en el resultado de la comparación, etiquetada.
- Cada candidata de una fuente compatible lleva la acción `Comparar con la portada del nº {n}` en
  una zona propia, sin anidar formularios. Es secundaria; la acción principal de la candidata
  (añadir/usar) no cambia.
- La comparación se hace **a petición**. Nada se consulta al pintar la lista y no hay una acción
  global que lance todas las comparaciones. El resultado muestra juntas la portada local y la del
  número de la fuente; no afirma parecido.
- La persona sigue viendo todas las candidatas en el orden fijo de siempre; ninguna se marca como
  mejor, se preselecciona ni se oculta. La insignia de parecido, si existe, es una pista más.
- Si la medición no acredita la insignia, el resultado se limita a enviar y enseñar la portada del
  número de la fuente; el texto no afirma parecido.
- No se añade texto nuevo al botón principal de la candidata ni a la garantía de que no se crea
  nada.

---

## 5. Rendimiento y coste

| Caso | Coste |
|---|---|
| Pintar la búsqueda | Sin consultas nuevas a fuentes; la portada local se pide como imagen y ya estaba cacheada o se genera como en BL-PORT8 |
| Comparar una candidata CV | Una consulta a `find_issue` (cortesía compartida) + descarga/caché de la portada |
| Comparar una candidata Fandom | Una consulta a `get_issue` (cortesía de la wiki) + descarga/caché de la portada |
| Repetir la comparación | La imagen ya descargada sale de la caché; la consulta de la URL en la fuente puede repetirse (no se persiste) |
| Fuentes que no dan portada de número | Cero consultas; no se ofrece la acción |

No hay una comparación en lote. Cada acción corresponde a una candidata y una persona la inicia.
La descarga y la caché de portadas externas mantienen el semáforo, los topes y la validación de H1.
La extracción de la portada local puede costar lo de BL-PORT8 la primera vez; después es caché.

---

## 6. Medición previa a la insignia automática

La insignia «coincide» no se implementa a ciegas. Antes de activarla se hace una medición de solo
lectura:

- **Muestra**: archivos ya vinculados a un número con identificador de Comic Vine o Fandom que
  tengan portada local y portada del número accesible. Se busca un mínimo de 20 pares correctos y
  20 pares incorrectos (el mismo archivo contra portadas de otros números/series). Si no hay
  suficientes, se informa del tamaño real y no se saca una conclusión general.
- **Medida**: distribución de distancias de Hamming entre la portada local y la del número correcto
  y entre la local y las incorrectas. Se prueba el umbral con más aciertos correctos que no produzca
  ningún falso positivo en los pares incorrectos de la muestra.
- **Decisión**: si existe un umbral con 0 falsos positivos y al menos un acierto correcto, se
  propone como umbral en esta especificación. Si no, no se publica la insignia automática; la
  historia entrega solo la comparación visual. El resultado se documenta en
  `docs/design/medicion-BL-PORT9-...md` con fechas, tamaño y cifras.
- **Límite**: la muestra no demuestra que el umbral acierte en toda la biblioteca; por eso la
  insignia nunca preselecciona ni descarta una candidata.

**Resultado (2026-12-28):** 40 números, todos de Comic Vine (Fandom no apareció en la muestra);
39 pares correctos y 1.482 incorrectos. 31 correctos con distancia ≤ 11 y ninguno incorrecto ≤ 15;
el umbral conservador propuesto es **11/64**, con 0 falsos positivos. Ocho correctos quedan lejos
(26–43) y se solapan con los incorrectos. Detalle en
[la medición](medicion-BL-PORT9-2026-12-28.md). La insignia positiva está implementada.

Esta medición no se ejecuta sobre la biblioteca real sin permiso y sin decir antes qué se va a leer.
Es una lectura de portadas y metadatos, sin escritura.

---

## 7. Criterios de aceptación

| # | Criterio |
|---|---|
| AC-01 | Con un archivo, la búsqueda enseña su portada local (o su marcador si no la tiene) y no consulta fuentes para pintarla; con alcance carpeta no se añade. |
| AC-02 | La acción `Comparar con la portada del nº {n}` aparece solo con un número utilizable y una fuente que pueda dar la portada del número; no aparece con paquete, especial, sin número, fuente sin soporte ni fuente apagada. |
| AC-03 | La acción consulta al cliente de la fuente de la candidata, con el número leído del archivo, y no acepta URL, fuente ni id externo del formulario; respeta apagado, claves, cortesía y errores. |
| AC-04 | La portada del número se descarga y se sirve por la caché y el proxy existentes, con la lista blanca de host; Fandom puede servir su CDN; no hay hotlinking. |
| AC-05 | El resultado distingue los estados de disponibilidad (fuente sin número, fuente sin portada, archivo sin portada, error, cortesía), muestra la coincidencia cuando la insignia la acredita y nunca presenta un error ni la ausencia de insignia como «no se parece». |
| AC-06 | La insignia de coincidencia usa el umbral acreditado de 11/64; si no se alcanza o no se pueden leer las dos imágenes, no se muestra ninguna pista de falta de parecido. |
| AC-07 | La comparación no cambia el orden fijo, la selección, las acciones de alta/vinculación ni la lista de candidatas; ninguna candidata se preselecciona ni se oculta. |
| AC-08 | No se toca `SeriesMatcher`, el enriquecedor, la búsqueda de candidatas ni el resultado de BL-ALTA1; no hay migración, dependencia ni JavaScript nuevos; no se escribe en la base ni en la biblioteca. |
| AC-09 | Los tokens de candidata de otro archivo, contexto o caducados se rechazan sin consultar fuentes; un archivo que ya no está pendiente tampoco se consulta. |
| AC-10 | La medición de §6 se entrega como documento, con muestra, cifras y decisión go/no-go. |

**Criterios de revisión:** no se añade un ajuste nuevo; no se cambia `LEGAL.md` (las portadas siguen
siendo de sus titulares y de uso privado); no se cambia la plantilla de la ficha del número ni la de
la tarjeta de «Por revisar»; el botón no es `.primary`; no se introduce un endpoint de API pública
nuevo.

---

## 8. Pruebas previstas

1. Servicio de consulta de la portada del número:
   - Comic Vine: candidata con id de volumen + número → `find_issue` con los argumentos correctos y
     `image_url`; número no encontrado → sin imagen.
   - Fandom DC/Marvel: candidata con slug + número → `get_issue` con la página construida igual que
     en el enriquecedor; número sin portada → sin imagen.
   - Fuentes no soportadas, apagadas o sin configuración → sin consulta.
   - Estado de cortesía y error → estado distinguible, sin «no se parece».
   - Token de otro archivo/contexto/caducado y archivo no pendiente → rechazo sin red.
2. Imagen:
   - Misma imagen a distinta escala/calidad → coincidencia con el umbral de prueba.
   - Imagen distinta → sin insignia; no se afirma falta de parecido.
   - Imagen corrupta o ausente → estado sin imagen.
   - No se amplía ni se toca la biblioteca.
3. Web:
   - La búsqueda con archivo pinta portada local; sin archivo, no.
   - La acción aparece solo en los casos de AC-02.
   - El fragmento de comparación pinta la portada de la fuente por el proxy y el estado/verdict
     correcto; no cambia el orden ni la lista de candidatas.
   - Fandom puede servir su portada; un host no permitido no se descarga.
   - La candidata sigue ofreciendo las mismas acciones de alta/vinculación.
4. Medición:
   - Documento con muestra y cifras; NO RUN mientras no se ejecute con permiso.
5. Regresión:
   - Las pruebas de BL-ALTA1, BL-PORT8 y del descubrimiento de candidatas siguen en verde.
   - `ruff check src/`.

---

## 9. Decisiones del PO (aprobadas el 2026-12-28 con las recomendaciones)

- **D1. A petición por candidata, no en bloque.** Propuesta: una acción por candidata, solo cuando
  la persona la pulsa. Alternativa: comparar todas al pintar la búsqueda; sumaría una consulta por
  candidata y fuente, con la cortesía y la espera que eso implica. *Recomendación:* a petición.
- **D2. Qué se muestra como resultado. Decisión del PO (2026-12-29): solo la coincidencia
  positiva.** La medición no acreditó la rama negativa: 8/39 portadas correctas quedaban lejos y
  se solapaban con las incorrectas. La insignia solo dice «coincide» cuando la distancia es ≤ 11/64;
  en el resto no se muestra nada y no se afirma «no se parece». Las dos portadas siguen visibles y
  ninguna candidata se descarta ni se reordena.
- **D3. Antes de la insignia, medir.** Propuesta: la insignia automática queda supeditada a la
  medición de §6; si no acredita el umbral, se quedan las dos portadas. Alternativa: implementar la
  insignia con un umbral inicial sin medir. *Recomendación:* medir.
- **D4. Solo número, solo un archivo.** Propuesta: comparar la portada del número con la del
  archivo, en alcance de un archivo; no usar la portada de la serie ni la carpeta entera.
  *Recomendación:* aceptarlo; es lo que evita comparar imágenes que no corresponden.
- **D5. Número `por_comprobar`.** Propuesta: permitir la comparación con el número leído, indicando
  que está por confirmar; no con paquetes, especiales o sin número. Alternativa: solo con número ya
  acreditado. *Recomendación:* permitir los dos, porque también ayuda a confirmar el número.

---

## 10. Límites y supuestos

- Solo Comic Vine y Fandom ofrecen hoy la portada del número; el resto de fuentes no la dan. Si el
  PO solo tiene activas otras fuentes, la acción no aparecerá.
- La portada local es la primera página del archivo según BL-PORT8; si el archivo no empieza por la
  portada (o es un PDF/EPUB sin extractor), no hay comparación.
- Las portadas variantes son la principal fuente de falsos negativos: el resultado nunca descarta la
  candidata.
- La consulta de la URL del número en la fuente no se persiste; la imagen sí se cachea. Repetir la
  acción puede volver a pedir la ficha a la fuente.
- La comparación no se integra en la búsqueda automática ni en el enriquecedor; no se toma ninguna
  decisión por ella.
- La medición de §6 se ejecutó el 2026-12-28: 31/39 correctas con 0 falsos positivos a umbral
  11/64, pero 8 correctas lejanas. La muestra es solo de Comic Vine. Ver
  [la medición](medicion-BL-PORT9-2026-12-28.md).
- La fuente puede devolver una portada de baja resolución o una edición distinta de la que el
  archivista considera; la ausencia de insignia no es prueba de un vínculo incorrecto.

---

## 11. Estado de implementación (2026-12-29)

- Implementado: portada local en los resultados de un archivo; consulta de la portada del número
  por candidata (Comic Vine y Fandom); CDN de Fandom en la lista blanca de descubrimiento; el
  fragmento de comparación con las dos portadas, los mensajes de ausencia, fuente apagada,
  cortesía y error, y la **insignia positiva** (`coincide`) con umbral 11/64. No hay insignia
  negativa ni texto de «no se parece».
- Medido: 2026-12-28 en la Pi; ver [la medición](medicion-BL-PORT9-2026-12-28.md). Umbral
  conservador 11/64; 0 falsos positivos en 1.482 pares incorrectos. Muestra solo de Comic Vine.
- Fusionada y desplegada: PR #1666 (`4ac610ec`), 2026-12-29. La validación destapó y se corrigió
  el 500 por leer `archivo_row.file_name` caducado tras el rollback de la previa (#1668,
  `a1fd9006`).
- Validación en Chrome 159 headless sobre la Pi (`a1fd9006`): PASS del resultado con coincidencia
  real a 1280/375/320 px y en claro/oscuro; el chip y las didascalias miden 14 px; las dos imágenes
  cargan; no sale «no se parece»; con Tab se llega al botón y el foco se ve. El caso sin insignia
  no se repitió en navegador porque el pendiente de prueba dejó de estar pendiente; las pruebas
  cubren el estado.
- Hallazgo previo de esa validación: a 320/375 la página del asistente se ensanchaba a ~464 px por
  el `h2` con la ruta de carpeta (`.titulo-frase`), no por el bloque de portadas. Corregido en
  #1669 con `overflow-wrap: anywhere` y prueba en `tests/test_web_css_320.py`.
- Pruebas dirigidas: `tests/test_portada_comparacion.py`, `tests/test_portada_fuente.py`,
  `tests/test_alta_desde_archivo_pg.py` (`TestPortadaDelArchivoYCandidatas`),
  `tests/test_web_discovery.py` (CDN Fandom), `tests/test_medir_portadas_candidatas.py` y
  `tests/test_web_css_320.py`; más las suites de BL-ALTA1, portadas y pendientes.

## 12. Referencias

- [BL-ALTA1](especificacion-BL-ALTA1.md): «Buscar edición en las fuentes», candidatas de serie,
  número acreditado y tokens con alcance de archivo.
- [BL-PORT8](especificacion-BL-PORT8-miniatura-por-revisar.md): portada local cacheada del
  archivo, también para RAR.
- `services/descubrimiento_grupo.py`, `web/asistente_carpetas.py`, `web/templates/_asistente_resultados.html`.
- `services/comic_vine.py::find_issue`, `services/fandom.py::get_issue`,
  `services/enricher.py` (construcción de la página de número Fandom).
- `services/vinculacion_previa.py::estado_del_numero_de_un_archivo`.
- `services/portada_numero.py`, `utils/cover.py`, `utils/url_portada.py`, `web/discovery.py`.
- `tests/test_asistente_carpetas.py` (o el archivo de pruebas del asistente que corresponda),
  `tests/test_comic_vine.py`, `tests/test_fandom.py`, `tests/test_cover.py`.
- [Validación BL-PORT9 (2026-12-29)](validacion-BL-PORT9-2026-12-29.md).
