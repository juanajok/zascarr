# Especificación BL-IDENT1 — Una sola identidad para la descarga

**Estado:** aprobada por el PO el 2026-12-28; implementada en la rama `feat/bl-ident1`.
Pendiente de revisión y fusión; no desplegada.
**Base:** `main` en `246d83b5`. **Lote 1** del plan aprobado en la
[auditoría de búsquedas](auditoria-busquedas-2026-12-28.md) (§7 y §8). El ID es provisional.
**Referencia de problema:** auditoría §5.3 y H-05.

## 1. Historia

Como coleccionista, quiero que la identidad de una descarga —qué serie, qué número y qué edición
es— sea la misma en el ciclo automático, en «Buscar ahora», en el seguimiento y en «Los que haya
ahora», para no descargar un tomo o un recopilatorio como si fuera una grapa y para poder confiar
en el envío automático antes de abrirlo a más casos.

## 2. Problema

Hay tres reglas para decidir si un archivo es el deseado:

| Puerta | Función | Qué mira hoy |
|---|---|---|
| Envío automático | `core/identidad_descarga.py::es_seguro` | título/alias, edición, anual, obra única, volumen, número |
| «Buscar ahora» | `services/orchestrator.py::_motivo_de_apartado` + `_candidato_es_del_numero` | nombre, número, serie; **no** volumen, subtítulo ni obra única |
| Seguimiento | `services/seguimiento.py::casar_fichero` | título/alias, edición, anual/especial/pack, número; no volumen ni subtítulo |

Consecuencias comprobadas en la auditoría:

- `Absolute Batman T01 - 2025 [CBR] [FR]`, salido de Prowlarr en vivo, pasa `es_seguro` y el
  seguimiento como si fuera el número 1 de una serie americana. El parser interpreta `T01` como
  número de issue por una decisión tomada para el cómic europeo (`naming.py:50`); para una serie
  americana es un tomo.
- `One Piece 01 - Edición 3 en 1` pasa `es_seguro` y es rechazado por el seguimiento. Es un
  recopilatorio, no una grapa.
- `Vision` (2016), con el archivo sin número del foro, no debe convertirse en la grapa #1 ni
  cerrar los deseos 1–12. Es el caso de prueba de recopilatorios que fijó el PO.
- `Batman Vol 2 012` (volumen 1), `Batman - Hush 01` (subtítulo) y `Saga 2` (obra única) los
  rechaza `es_seguro`, pero «Buscar ahora» los puede enseñar como resultados normales.
- Los anuales son series `kind=annual`; hoy `es_seguro` los admite si el título lo dice, pero
  `casar_fichero` los rechaza siempre. El PO decidió admitirlos.

No se discute `BL-FILTRO1` (los nombres con puntos pasan el pre-filtro) ni la búsqueda de alias por
consulta (lote 2). Este lote arregla **el juicio sobre el archivo**, no la consulta a la fuente.

## 3. Alcance

**Dentro:**

- una única operación pura de identidad para las cuatro puertas anteriores;
- corregir los falsos positivos de `Tnn` fuera de la tradición que lo usa como número, los
  recopilatorios, los packs, los subtítulos y los volúmenes;
- admitir anuales cuando la serie es `annual` (y en el seguimiento);
- alinear el veredicto de «Buscar ahora» con el del ciclo, con un motivo visible;
- conservar el trato de obra única y el de las ediciones integrales de una obra única;
- pruebas de regresión con los casos de la auditoría y con `Absolute Batman #17` y `Vision (2016)`.

**Fuera:**

- **Alias en la consulta** e importación de alias de Comic Vine: lote 2.
- **Conservar el candidato** y el botón de envío: lote 3.
- **Automatizar el foro**: lote 4; este lote solo deja la identidad lista y manual.
- **«Ahora + salga»**, **RSS** y **cadencia**: lotes 5, 6 y 7.
- **Cobertura de packs** (cerrar varios deseos con un archivo): historia de paquetes, pendiente de
  lote. `Vision (2016)` se prueba aquí como archivo que **no** se convierte en grapa; cómo ofrecerlo
  como recopilatorio que cubre 1–12 es de esa historia.
- **Manga como unidad de tomo**: especificación aparte. Este lote solo rechaza un tomo como grapa.
- **Volumen en el título de la serie** («Batman Vol. 1»): deuda conocida; no se resuelve aquí.
- **Matcher de importación** (`LibraryAdopter`/`SeriesMatcher`): sigue con sus reglas actuales;
  no se le añade contexto de tradición en este lote.
- **Creación automática de un número anual** al importar (`BL-INT9`): se mantiene como está; este
  lote admite el anual en la identidad y en el seguimiento. La creación del número anual, si no
  existe, queda para una decisión posterior.

## 4. Contrato

### 4.1. Una operación

`core/identidad_descarga.py` expone una operación pura, sin base de datos ni red:

```python
dictaminar(nombre: str, objetivo: ObjetivoDeDeseo) -> Dictamen
```

`Dictamen` tiene, como mínimo:

- `coincide: bool`: es el mismo criterio que `es_seguro` (el envío automático).
- `motivo: MotivoIdentidad | None`: `None` si coincide; si no, el primer motivo de la tabla.
- `numero: int | None`: número entero que el archivo declara, aunque el veredicto no coincida; sirve
  para enseñar «#17» en una fila de «Otros resultados».
- `motivo` no duplica los motivos de descarga (tamaño, nadie lo comparte, cliente apagado); esos
  siguen en `MotivoApartado` y se aplican después.

`es_seguro(nombre, objetivo)` se conserva como fachada de `dictaminar(...).coincide` para no romper
sus llamadores y pruebas. `ObjetivoDeDeseo` gana dos datos de la serie, con valor por defecto para
los llamadores existentes:

- `tradition: ComicTradition | None` (la de `Series.tradition`), y
- `kind: SeriesKind` (`regular`, `annual`, `special`, `one_shot`).

Si `tradition` es `None`, `Tnn` se comporta como tomo (fallo cerrado), no como issue. Los
llamadores que tienen `Series` deben pasar ambos datos.

### 4.2. Reglas

1. **Serie.** El nombre normalizado del archivo coincide con el título de la serie o con un
   `LocalAlias` activo. Si no, `OTRA_SERIE`. Se mantiene la comparación normalizada que ya usa la
   búsqueda; no se cambia la lista de alias en este lote. En un archivo anual, la serie se compara
   también sin el sufijo `Annual`/`Anual`, para que un `Batman Annual 01` pedido en «Batman» llegue
   al motivo `ANUAL` y no se confunda con una serie ajena.
2. **Edición y recopilatorio.** Si el nombre declara una edición que no es una grapa
   (`edition_kind`, `Tomo`, `Omnibus`, `Integral`, `Omnigold`, `Deluxe`, «3 en 1», «N en 1»,
   «Pack») o es un `Tnn` de una serie que no es `franco_belgian`, el motivo es `TOMO` o
   `RECOPILATORIO` y no coincide. La excepción es la obra única: se conserva el trato actual de
   `Watchmen Integral` (la edición integral de la propia obra se acepta); no se cambia.
3. **Tnn y tradición (D1).** `Tnn` solo es número de issue en una serie con tradición
   `franco_belgian`; en cualquier otra, o si la tradición no se conoce, es un tomo (`TOMO`). El
   parser no cambia de significado global; la interpretación vive en la identidad.
4. **Anual.** Un archivo `is_annual` coincide cuando la serie es `kind=annual` (o el título/alias lo
   declara); en una serie regular es `ANUAL` y no coincide. El seguimiento usará la misma regla y
   dejará de rechazar los anuales de una serie anual.
5. **Especial y pack.** Un `is_special` o `is_pack` no coincide: `ESPECIAL` o `PAQUETE`. La
   cobertura de un pack es de la historia de paquetes.
6. **Subtítulo y volumen.** Un subtítulo delante del número (`Batman - Hush 01`) es `SUBTITULO`; un
   volumen declarado distinto del de la serie es `VOLUMEN`. Un subtítulo detrás del número
   (`Batman 012 - El origen`) sigue siendo válido, como hoy. Si el volumen de la serie no se conoce,
   no se rechaza por volumen.
7. **Número.** Se compara como entero; `04` vale por 4. Sin número, `SIN_NUMERO`; con decimal o
   letra, `NO_ENTERO`; con otro entero, `OTRO_NUMERO`. Si el deseo pide un número no entero, anual o
   especial, o el objetivo está marcado `elige_persona`, nada es seguro: `ELIGE_PERSONA`.
8. **Obra única.** Se mantiene: si la serie es `one_shot`, se acepta un archivo sin número o con el
   número 1 de esa obra, y uno con otro número no coincide. El caso `Saga 2` no se envía solo. Un
   `Tnn` fuera de `franco_belgian` se rechaza antes (regla 3), incluso en una obra única.
9. **Cero ambigüedad de vista.** Toda causa que hace `coincide=False` produce un `motivo` no nulo.
   Por tanto, un resultado que «Buscar ahora» pinta como normal tiene que coincidir también en el
   ciclo. Si dos reglas aplican, manda el orden de §4.2.1.
10. **Alias.** Aceptar un alias activo no cambia la consulta (lote 2). Si el alias no está activo,
    el archivo es `OTRA_SERIE`, aunque el título normalizado se parezca.

### 4.2.1. Orden de comprobación

Manda el primer paso que aplique. La rama de obra única se cierra en el paso 5; no sigue a número.
Si `objetivo.elige_persona` es verdadero, se contesta `ELIGE_PERSONA` antes de mirar el archivo.

1. Serie/alias (si no, `OTRA_SERIE`).
2. Pack o especial (`PAQUETE`, `ESPECIAL`).
3. Anual: si el archivo es anual y la serie no es anual, `ANUAL`.
4. `Tnn` fuera de `franco_belgian`: `TOMO`.
5. Si `unica` y el deseo es de serie: subtítulo; si el número no es `""` ni `1`, `OTRO_NUMERO`;
   si es `""` o `1`, coincide. **Fin de la rama.**
6. Edición o recopilatorio (`TOMO`, `RECOPILATORIO`).
7. Si no hay número entero: `SIN_NUMERO` o `NO_ENTERO`.
8. Subtítulo (`SUBTITULO`).
9. Volumen conocido distinto (`VOLUMEN`).
10. Número entero distinto del pedido (`OTRO_NUMERO`); si coincide, `coincide`.
11. `elige_persona` (si no se contestó antes, `ELIGE_PERSONA`).

La partición entre 5 y 6 es la que conserva el trato actual de la obra única (`Watchmen Integral`
se acepta; `Saga 2` no) y, a la vez, elimina el falso positivo de un `Tnn` no franco-belga también
en una obra única.

### 4.3. Motivos y grupo visible

Propuesta de motivos; el nombre exacto del enum y del grupo puede ajustarse al implementar. La
vista conserva los grupos actuales de «Otros resultados» y añade uno nuevo:

| Motivo de identidad | Grupo en «Otros resultados» | Título visible |
|---|---|---|
| `OTRA_SERIE` | `OTRA_SERIE` | Otra serie |
| `TOMO`, `RECOPILATORIO`, `PAQUETE` | `TOMO` | Tomo o recopilatorio |
| `SUBTITULO`, `VOLUMEN`, `ANUAL`, `ESPECIAL`, `ELIGE_PERSONA` | `EDICION` (nuevo) | Otra edición o versión |
| `SIN_NUMERO` | `SIN_NUMERO` | Sin número en el nombre |
| `OTRO_NUMERO`, `NO_ENTERO` | `OTRO_NUMERO` | Otro número |

El pre-filtro de relevancia (`_relevantes`) sigue produciendo `SIN_EL_NOMBRE` cuando no
corresponde; no se toca su regla.

El motivo visible del deseo no cambia de naturaleza: si solo hay opciones que no pasan la
identidad (edición dudosa, pack de una serie entera), el deseo sigue en «Necesita que elijas» y su
acción remite a «Otros resultados»; no se convierte en «ninguno coincide con este número de esta
serie» cuando no había un número pedido.
Los «Otros resultados» se siguen plegando y limitando a 5 por grupo. El texto de la cabecera no
cambia; el grupo nuevo se añade a la lista y a sus pruebas.

La comprobación de «no hay nada que separe un número de una serie» no se duplica en la vista: la
vista llama a `_motivo_de_apartado`, que llama a `dictaminar`.

### 4.4. Casos de aceptación

Objetivo: la serie y el número pedido; se indica la tradición y el `kind` cuando importan. El
motivo es el de §4.3; `—` significa que coincide.

| Archivo | Objetivo | `dictaminar` | Motivo |
|---|---|---|---|
| `Absolute Batman T01 - 2025 [CBR] [FR]` | Absolute Batman, americana, #1 | no | `TOMO` |
| `Batman T02.cbz` | Batman, americana, #2 | no | `TOMO` |
| `Asterix T01 - Asterix el Galo.cbz` | Astérix, franco-belga, #1 | sí | — |
| `One Piece 01 - Edición 3 en 1 (Planeta).cbr` | One Piece, americana, #1 | no | `RECOPILATORIO` |
| `One Piece v05.cbz` | One Piece, manga, #5 | no | `TOMO` |
| `Batman 01-12.cbz` | Batman, americana, #12 | no | `PAQUETE` |
| `Batman Vol 2 012.cbz` | Batman, volumen 1, #12 | no | `VOLUMEN` |
| `Batman - Hush 01.cbz` | Batman, #1 | no | `SUBTITULO` |
| `Batman 012 - El origen.cbz` | Batman, #12 | sí | — |
| `Batman Annual 01.cbz` | Batman, regular, #1 | no | `ANUAL` |
| `Batman Annual 01.cbz` | Batman Annual (`kind=annual`), #1 | sí | — |
| `Watchmen Integral.cbz` | Watchmen, obra única | sí | — |
| `Saga 2 (2012).cbz` | Saga, obra única | no | `OTRO_NUMERO` |
| `Batman The New 52.cbz` | Batman, serie entera / número 52 | no | `OTRA_SERIE` |
| `Absolute Batman 17 [HenryKabuto CRG].cbz` | Absolute Batman, #17 | sí | — |
| `La.Vision.-.King.&.Walta.&.Bellaire.[jbabylon5][18.Aniversario.CRG].cbr` | Vision (2016), #1 o #12 | no | `SIN_NUMERO` |
| `Batman 012.cbz` con `LocalAlias` `La Patrulla-X` | X-Men, #12 | sí | — (el alias se acepta; la consulta es del lote 2) |

El último caso no es una prueba de consulta a la fuente: es la prueba de que la identidad sigue
aceptando un alias activo. La búsqueda por alias es el lote 2.

**Vision (2016).** El archivo real del foro no tiene número y trae un subtítulo de autoría. No se
puede saber solo por el nombre que sea la obra completa; por eso no coincide, aparece en «Otros
resultados» y no se envía. La regla que permita que un archivo cubra los deseos 1–12 con
confirmación es la historia de paquetes, fuera de este lote. Si el PO quiere llamarlo
«recopilatorio» ya en este lote, hay que abrir el archivo o añadir una señal que no existe hoy en
el nombre; no se propone adivinarla.

### 4.5. Llamadores

- `Orchestrator._objetivo_de`: pasa `tradition` y `kind` de `Series`.
- `Orchestrator._motivo_de_apartado`: usa `dictaminar` y traduce a `MotivoApartado`; deja de tener
  una regla propia de número/serie.
- `Orchestrator._candidato_es_del_numero`: si se conserva como función pública para pruebas, es una
  fachada de `dictaminar`; no puede contradecirlo.
- `seguimiento.casar_fichero`: usa `dictaminar`; devuelve el número solo si coincide; admite
  anuales de series anuales; sigue rechazando tomos, recopilatorios, packs, especiales y números
  no enteros.
- `quiero.buscar_numeros` y `es_seguro`: usan la misma operación; no se crea una cuarta regla.
- `acredita_el_numero`: sigue usando `es_seguro` y sus restricciones propias (año, volumen,
  `ComicInfo.xml`); no se le añade la creación de anuales en este lote.

### 4.6. Datos y textos

- **Sin migración** y sin dependencias nuevas. `Series.tradition`, `Series.kind` y `LocalAlias` ya
  existen. `ObjetivoDeDeseo` gana campos con valor por defecto; no se guarda nada nuevo.
- **Textos visibles:** se añade el grupo «Otra edición o versión» en «Otros resultados». Los demás
  textos no se tocan. La causa de un deseo («Necesita que elijas») no cambia; su acción sigue
  siendo abrir «Otros resultados».
- **Seguridad:** no se añaden peticiones, credenciales ni URLs; no cambia el aviso legal.

## 5. Pruebas

Primero en rojo. Archivo nuevo `tests/test_identidad_unica.py` (puro) y ampliaciones en
`tests/test_ciclo_deseados.py`, `tests/test_seguimiento_casar.py` y `tests/test_apartados.py`.

| Criterio | Prueba |
|---|---|
| Tnn americano no es número | `test_t01_americano_es_tomo` |
| Tnn franco-belga sí | `test_t01_francobelga_es_numero` |
| Tnn sin tradición falla cerrado | `test_t01_sin_tradicion_no_es_seguro` |
| Recopilatorio no es grapa | `test_3_en_1_no_es_seguro` · `test_recopilatorio_es_tomo` |
| Pack no es grapa | `test_pack_no_se_vende_como_grapa` |
| Volumen/subtítulo salen de «normal» | `test_volumen_discreto_no_es_normal` · `test_subtitulo_no_es_normal` |
| Anual en serie anual sí; en regular no | `test_anual_vale_para_la_serie_de_anuales` · `test_anual_no_vale_para_serie_regular` |
| Anual en seguimiento | `test_seguir_anual_de_serie_anual` |
| Obra única sin cambios | `test_obra_autoconclusiva` (actual, ampliada) |
| Vision no se envía | `test_vision_archivo_entero_no_es_grapa` |
| Absolute Batman #17 | `test_absolute_batman_17_es_seguro` |
| Vista y ciclo coinciden | `test_motivo_de_apartado_y_es_seguro_no_se_contradicen` (con el mismo nombre y objetivo) |
| Alias activo sigue valiendo | `test_alias_confirmado_es_seguro` (actual) · `test_alias_aprobado_no_es_consulta` (solo identidad) |
| New 52 no sale como normal | `test_new_52_no_es_normal` |
| Sin cadenas mágicas | `test_motivos_y_grupos_exhaustivos` (una prueba recorre el enum y su grupo) |

Se adaptan los tests existentes que hoy dependen de que `One Piece 3 en 1` o `Batman T02` pasen
`es_seguro`, y los que esperan los grupos de «Otros resultados». Se conservan los casos de
`Watchmen Integral`, `Saga`, `Batman 012 - El origen` y el alias.

## 6. Decisiones para el PO

- **D1. `Tnn` según tradición.** *Recomendación:* es número solo en una serie `franco_belgian`; en
  cualquier otra (o sin tradición) es tomo. Es lo que arregla `Absolute Batman T01` y lo que el
  parseo actual documenta para Astérix. Alternativa: aplicar la regla de tradición solo cuando el
  nombre no diga otra cosa; aumenta el riesgo de repetir el falso positivo.
- **D2. Grupo nuevo.** *Recomendación:* añadir «Otra edición o versión» para volumen, subtítulo,
  anual/especial no aplicable y elección de persona. Alternativa: meterlas en «Tomo o
  recopilatorio» o «Otra serie», que diría otra cosa.
- **D3. Anuales al importar.** *Recomendación:* en este lote admitir el anual en búsqueda y
  seguimiento; la creación automática del número anual al importar sigue su propia historia
  (`BL-INT9`). Si se quiere en este lote, la especificación debe ampliarse antes de programar.
- **D4. Vision como «recopilatorio».** *Recomendación:* no adivinar por el nombre; el archivo no
  coincide, se ve en «Otros resultados» y la cobertura de 1–12 se decide en la historia de paquetes.
  Alternativa: añadir una señal en el archivo (abrir el CBZ) en ese lote, no aquí.
- **D5. Precedencia de motivos.** *Recomendación:* el orden de §4.2.1: serie → pack/especial →
  anual → Tnn → rama de obra única → edición/recopilatorio → número ausente → subtítulo → volumen →
  número → elección. Si dos reglas aplican, manda la primera. La vista usa exactamente el mismo
  resultado.

## 7. Implementación y verificación (2026-12-28)

- `dictaminar` y `Dictamen` viven en `core/identidad_descarga.py`; `es_seguro` es su fachada.
  `orchestrator`, `seguimiento` y `quiero` usan la misma operación.
- `MotivoIdentidad` se traduce a `MotivoApartado` en `services/apartados.py`; el grupo nuevo es
  «Otra edición o versión».
- Pruebas nuevas y ajustadas: `tests/test_identidad_unica.py`, `test_apartados.py`,
  `test_seguimiento_casar.py`, `test_ciclo_deseados.py`, `test_orchestrator.py`,
  `test_ciclo_deseados_pg.py`.
- Verificación: 228 pruebas unitarias dirigidas, 31 de ciclo con Postgres, 167 de QUIERO/INT9
  con Postgres y 91 de web/foro/QUIERO, todas en verde. Las pruebas del ciclo y de la vista recogen los casos
  `Absolute Batman #17`, `Vision (2016)`, `T01` americano/franco-belga, `3 en 1`, `Batman Annual` y
  `Batman The New 52`.
- **Desplegado** en la Pi el 2026-12-29 (`main@b3910f3`); la comprobación tras desplegar es:
  - `Absolute Batman T01` ya no se ofrece como #1; el archivo #17 del foro sigue siendo aceptado
    por la identidad (la automatización del foro es el lote 4).
  - `Vision` (2016) no se envía como grapa; su caso queda para la historia de paquetes.
  - Los deseos con «Necesita que elijas» no cambian de estado por el mero cambio de motivo.

Con este lote cerrado, el siguiente es el de alias (lote 2), no el de automatizar el foro.
