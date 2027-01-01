# Especificación BL-IA08 — Calidad y procedencia de las evidencias del agente

> **Estado: BL-IA08a APROBADA por el PO (2026-12-14): D1–D8 resueltas (§7), M0 hecho (§9). BL-IA08b, la enmienda del ADR, las llamadas al modelo y la fusión siguen pendientes de autorización independiente.**
> Orden SDD en esta PR: `spec:` → `test:` en rojo (acreditado) → implementación mínima de la Fase A → `refactor:`.
> **Partida en dos historias:** BL-IA08a (M0 + Fase A + MA) y BL-IA08b (Fase B + MB).
> **Continúa:** [BL-IA07](especificacion-BL-IA07.md) §5.8 (cierre negativo) y [propuesta-BL-IA08.md](propuesta-BL-IA08.md).
> **Enmienda (propuesta, aparte):** [ADR 0032](../adr/0032-agente-investigar-pendiente.md) §3.2 y §3.3 — solo la Fase B.
> **Código verificado en:** `origin/main` `95f6267a` (`git grep` sobre ese SHA; las líneas citadas son de él).
> **Datos:** esta especificación no contiene nombres, rutas ni fichas reales de la biblioteca; de las mediciones
> citadas solo hay cifras y ordinales (los datos viven en local, 600).
> **Sin gasto:** nada de lo que sigue (ni el inventario M0) llama al proveedor ni a las fuentes. Cada medición con IA (§6) exige su propia autorización con importe.

## 1. Problema

BL-IA07 demostró que cambiar el prompt reduce cortes, razonamiento y latencia pero **no aumenta los aciertos
fundamentados** (E-B: 10 frente a 10 con M1). Lo que limita al agente es lo que recibe:

| Observación (BL-IA07) | Lo que faltaba en la entrada |
|---|---|
| En 6 de los 7 cortes de V4 la ficha correcta estaba a la vista y 5a.1 se abstuvo | La ficha de Tebeosfera da título y año, **sin editorial ni volumen** |
| Los 2 aciertos de V4 «sin respaldo» (Vértice) dependen de saber que la colección de 1976 es la «tercera etapa» | Nada en la ficha acredita editorial, volumen ni etapa |
| AXIS #21/#22: ambas variantes proponen una edición para un número que no existe | Ninguna ficha trae numeración ni cobertura (`n_numeros: 0`) |
| p01b: dos series del catálogo con mismos atributos y distinta lista de números | El modelo usa la longitud de la lista como señal de identidad |

### 1.1 Hallazgo de esta redacción (verificado en el código)

La lista cerrada del ADR 0032 §3.2 ya prevé, por ficha: año de fin (6), **volumen (8)**, **número de números
declarado (9)**, país, idioma y tipo (10). Pero el adaptador de producción construye la ficha con
`Ficha.desde_resultado` (`services/ia_mensaje.py:119-123`, usado en `services/investigar_pendiente.py:753`), que
copia **solo** `title`, `start_year`, `editorial`, `pais`, `idioma` y `kind`. `DiscoveryResult`
(`services/discovery.py:172-202`) **ni siquiera tiene** campos de volumen, año de fin ni número de números.
Resultado: `anio_fin`, `volumen` y `numeros_declarados` de una ficha **llegan siempre vacíos** al modelo, hoy y en
todas las mediciones de G0-b, aunque el contrato los admita. Mejorar esto **no amplía** la lista cerrada: la llena.
**Matiz de M0 (§9):** de esos tres, el `volumen` no puede llenarse: ninguna fuente lo da como dato estructurado con esa semántica. Sí `anio_fin` y `numeros_declarados`, que cuatro clientes ya leen y el adaptador descarta.

## 2. Alcance y fases

| Fase | Qué | ADR | Riesgo |
|---|---|---|---|
| **BL-IA08a · M0 — inventario** | Seguir, por fuente y campo, el recorrido del dato desde la respuesta hasta el modelo (§3.2) | No | Ninguno; solo lectura de código y de datos ya guardados |
| **BL-IA08a · A — llenar la lista cerrada** | Que `DiscoveryResult` y `Ficha` lleven lo que cada fuente ya entrega y hoy se descarta | **No** (campos ya autorizados) | Bajo: mismos campos, mismos topes |
| **BL-IA08b · B — evidencias nuevas** | Campos que **no** están en la lista cerrada (§4: E1–E7) | **Sí**, enmienda del ADR 0032 y dictamen de SecOps **antes** de programar | Medio: amplía lo que sale al proveedor |

Orden: M0 → A → MA → (enmienda + dictamen) → B → MB. Cada fase se mide antes de la siguiente (§6); si A ya cierra el hueco, B se reduce o se aplaza.
**Fuera de alcance:** cambiar el prompt de producción (sigue en «4»), el rescate ante `salida_cortada`, la segunda
llamada de verificación, la muestra independiente y la interfaz del agente.

## 3. Fase A — contrato

### 3.1 Campos (ya autorizados por el ADR 0032 §3.2, puntos 6, 8, 9 y 10)

| Campo de `Ficha` | Hoy | Fase A |
|---|---|---|
| `anio_fin` | siempre `None` | el de la fuente, si lo informa (GCD y, según D7, la fila de Tebeosfera) |
| `volumen` | siempre `None` | **sin cambio**: ninguna fuente lo informa con la semántica del campo (§9); queda previsto por si una fuente futura lo da (0–999, `_VOLUMEN`) |
| `numeros_declarados` | siempre `None` | el recuento que declare la fuente (Comic Vine, Tebeosfera; GCD sin verificar; AniList no, D8) (`_NUMEROS_DECLARADOS`); **es una cantidad, no numeración (C16)** |
| `editorial`, `pais`, `idioma`, `tipo` | los que traiga `DiscoveryResult` | igual; M0 (§9): Tebeosfera y GCD dejan la editorial vacía (Tebeosfera solo con D7) |

Reglas:
1. **«No consta» no se inventa ni se deduce.** Un campo que la fuente no informa sigue ausente; el prompt ya trata
   la ausencia como «desconocido» (BL-IA07 §3.2).
2. **Sin parsear texto libre para fabricar un campo** (sinopsis, descripción): la lista cerrada excluye la sinopsis y
   un volumen sacado de un título es una interpretación, no un dato de la fuente. Si una fuente solo lo trae en el
   título, ese título ya llega al modelo tal cual.
3. **Extracción estructural de Tebeosfera (D7).** Tanto la editorial como el año de fin, solo en resultados de tipo **colección** (nunca saga) y con un patrón
   estricto sobre el título de la fila: `…(AAAA, EDITORIAL)` con el **último** paréntesis, opcionalmente seguido de un
   sufijo `-SUBCOLECCION-`. `AAAA` es un año de 1800 a 2100; la editorial no lleva `,` `/` `;` `(` `)` ni es solo dígitos
   y mide ≤ 60 caracteres. **Ante cualquier duda, campo ausente.** El año de fin sale **solo** de una línea del texto de
   la fila que sea exactamente un intervalo `AAAA a AAAA` con fin ≥ inicio; nada más se interpreta como fin.
4. **Los mismos topes y el mismo saneado** que hoy (`ia_saneado`, `TOPE_BYTES`, `MAX_FICHAS`). El mensaje de una
   ficha crece unos pocos bytes; el recorte conserva la comparación justa de BL-IA07 (§3.1).
5. **Un campo nuevo en `DiscoveryResult` es aditivo** y con valor por defecto `None`: no cambia otros consumidores
   (alta de series, descubrimiento, vínculos dudosos).
   **Aislamiento (C17):** `DiscoveryResult.editorial` **no cambia** para ninguna fuente. La editorial leída del catálogo de
   Tebeosfera va en un campo propio, `editorial_catalogo`, que solo lee `Ficha.desde_resultado`; `asociar_fuente`,
   `descubrimiento_grupo` y el resto de consumidores siguen viendo `editorial = None` para Tebeosfera. Aprovecharla en ellos
   (incluido el matcher determinista) es una decisión **independiente**, fuera de esta historia.
6. Las fuentes siguen siendo las **activas** en Ajustes y con la cortesía compartida (CLAUDE.md §4); Fase A **no añade
   peticiones**: solo lee más campos de la respuesta que ya se pedía. Si un campo exigiera una petición extra
   (p. ej. la página de detalle), **queda fuera de A** y pasa a la Fase B con su coste de cortesía.

### 3.2 M0 — inventario (sin gasto; primer entregable efectivo de BL-IA08a)

Para cada fuente (Comic Vine, AniList, Tebeosfera, GCD — las de `FUENTES_IA`) y cada campo, la tabla de §9 fija cinco cosas:

| Estado | Significado |
|---|---|
| **Transmitido** | Ya llega al agente. |
| **Descartado** | La respuesta de búsqueda ya lo contiene o el cliente ya lo lee, pero un adaptador lo pierde. |
| **Por ampliación de consulta** | Se obtendría en **la misma petición** pidiendo otros campos (clientes que eligen los campos solicitados). |
| **Solo en el detalle** | Exige una petición adicional (coste de cortesía, CLAUDE.md §4). |
| **Desconocido o ausente** | No se ha acreditado su disponibilidad. |

Además, por campo: **cobertura observada** (fichas que realmente lo traen, con su denominador y de qué dato guardado sale)
y **semántica** (qué significa exactamente en la fuente).

**La semántica manda sobre el nombre.** No todo lo llamado «volumen» es el volumen editorial: puede ser el identificador
de una entidad que la API llama `volume` (Comic Vine llama así a la **serie**), un tomo recopilatorio, la **cantidad** de
tomos publicados (AniList `volumes`), o una etapa editorial. Lo mismo vale para «número de números» (recuento de
entregas, de capítulos o de tomos). Un campo solo se asigna a `volumen`, `numeros_declarados` o `anio_fin` si su
semántica en la fuente **coincide** con la de la lista cerrada; si no, **no se envía** (mejor un campo ausente que uno
equivocado: añadir información mal asignada empeora al agente).

**Recorrido (C15).** Para cada atributo relevante se documenta el camino y **dónde se pierde**:

```
respuesta de la fuente → cliente de metadatos → DiscoveryResult → Ficha → mensaje saneado → entrada efectiva del modelo
```

El inventario se hace con lectura de código y con lo ya guardado en local; **no hace peticiones** a las fuentes ni al
proveedor. Una afirmación sin evidencia se marca «no verificado».

### 3.3 Qué no puede reconstruirse de E-B (verificado)

El resultado persistido de E-B conserva, en las **551** entradas de `fichas_vistas` (281 fichas distintas por caso: 211 de
Comic Vine y 70 de Tebeosfera), **solo** `titulo`, `anio` y `editorial`; las fichas congeladas de G0-b (`fichas_elegir_edicion*.json`,
`muestra2/fichas.json`) añaden `id` y `enlace`. **Ninguna** guarda la respuesta cruda de la fuente. Y aunque la memoria de
búsquedas de `eb_ia07.py` conserva las `Ficha` completas durante la ejecución, **la pérdida es anterior**: ocurre en
`DiscoveryResult` (§1.1), por lo que esas `Ficha` tampoco contienen los datos que A añadiría. Consecuencia: **E-B no sirve
como entrada de MA** (§6).

## 4. Fase B — evidencias nuevas (propuesta; exige enmienda del ADR 0032)

Todas son **opcionales y omitibles**: sin dato, la clave no aparece. Todas son **datos para el modelo**, no órdenes.

**Prioridad provisional** (decisión del PO, 2026-12-14; se revisa con el resultado de M0 y MA): **E4 → E5 → E7 → E2 → E1 → E3 → E6**.

| Prioridad | Evidencia | Motivo |
|---|---|---|
| 1 | E4 cobertura de numeración | Errores recurrentes de AXIS (#21/#22) |
| 2 | E5 recorte y exhaustividad | Evitar conclusiones sobre información parcial |
| 3 | E7 procedencia | Distinguir pistas del archivo y de la carpeta (**bloqueada por D3**: exige enmienda y dictamen) |
| 4 | E2 interpretaciones alternativas | No aceptar automáticamente la primera lectura |
| 5 | E1 función del año | Diferenciar edición y entrega (espera a BL-INT7) |
| 6 | E3 función del número | Integración con BL-INT7 |
| 7 | E6 tipo de contenido | Integración posterior con contenido parcial |

| ID | Campo (por ficha o por pendiente) | Qué dice | Origen del dato | Problema que aborda |
|---|---|---|---|---|
| E1 | `pendiente.anio_de`: `serie` \| `entrega` \| `desconocido` | Si el año del nombre es el de inicio de la serie o el de la entrega | Función semántica del número (**BL-INT7**) | Vértice, años de serie frente a año de entrega |
| E2 | `pendiente.alternativas`: ≤ 3 interpretaciones del nombre (`titulo`, `numero`, `volumen`, `anio`, `rango`, `copia`) | Lecturas distintas del mismo nombre | `core/interpretaciones.py::interpretar` (existe, BL-INT1) | Dar por buena una extracción ambigua |
| E3 | `pendiente.numero_funcion`: `entrega` \| `volumen` \| `tomo` \| `total` \| `orden_lectura` \| `desconocida` | Qué expresa cada número del nombre | **BL-INT7** | Episodio, entrega, volumen, tomo |
| E4 | `ficha.cobertura`: `primero`, `ultimo`, `total`, `completa` (bool) | Qué rango de numeración conoce la fuente de esa edición | **Solo en el detalle** (M0, §9): Tebeosfera `Numeración:`, Comic Vine `first_issue`/`last_issue`; cada una cuesta **una petición extra** | AXIS: «el nº 21 no existe en esa edición» |
| E5 | `datos.recorte`: `fichas_omitidas`, `numeros_omitidos`, `resultados_recortados` (por consulta: se pidió el máximo, puede haber más) | Qué quedó fuera del mensaje o de la respuesta de la fuente | `Mensaje.recortado` (existe, no se envía) y `limit=10` de la búsqueda | Confundir ausencia con desconocimiento |
| E6 | `ficha.tipo` ampliado: `coleccion` \| `saga` \| `compendio` \| `otro` | Tipo de contenido candidato | Fuente o regla local trazable | X-Men, Comandos de África; fichas únicas de saga |
| E7 | `dato.origen`: `nombre` \| `carpeta` | De dónde sale cada dato del pendiente | Ya lo sabe el código (`pistas_carpeta`) | Confundir carpeta y archivo |

### 4.1 Restricciones de la Fase B (no negociables sin el dictamen)

- **La carpeta no sale.** E7 diría solo la **etiqueta** `carpeta` de un entero ya autorizado (volumen y año, ADR 0032
  §3.3), nunca su texto. **Decisión D3 (PO, 2026-12-14):** la etiqueta `carpeta` **transmite información adicional sobre el
  origen** del dato, así que no es neutra: E7 exige **enmienda explícita del ADR 0032 y dictamen de SecOps** antes de programarse.
- Cada campo tiene **tipo, rango y tope** como los de §3.2 del ADR; un valor fuera de rango se omite, no se corrige.
- Un enumerado nuevo es **lista cerrada** (valor desconocido ⇒ se omite), como `tipo` hoy.
- **Inyección:** los campos E2 y E6 derivan de texto de terceros; se tratan como dato no fiable, con las mismas
  pruebas de §7.2 del ADR (carga en el título/editorial/tipo no cambia nada fuera de la propuesta).
- **Tamaño:** el mensaje sigue ≤ 32 KiB; E2 y E4 compiten por espacio con las fichas, y el recorte (§3.2 del ADR)
  los **recorta antes** que las fichas de mayor relevancia.
- **Salida del modelo sin cambios** (`consultas`/`propuesta`/`abstencion`): la evidencia estructurada de **salida** es otra historia.
- **Prompt:** si la Fase B exige una redacción nueva, se hace en una variante identificada (`6a`…), **medida** como en
  BL-IA07 y **sin sustituir** a «4» hasta una decisión explícita del PO.

## 5. Criterios de aceptación y pruebas (una por criterio; primero en rojo)

| Criterio | Prueba |
|---|---|
| C1 `Ficha` lleva `anio_fin` y `numeros_declarados` cuando `DiscoveryResult` los trae (y `volumen` si alguna fuente llegara a darlo con la semántica correcta, §9) | `test_ficha_desde_resultado_copia_anio_fin_y_numeros_declarados` |
| C2 Sin dato de la fuente, el campo no aparece en el mensaje | `test_ficha_sin_dato_no_envia_la_clave` |
| C3 Ningún campo se deduce de la sinopsis ni de texto libre (el paréntesis `(año, editorial)` de Tebeosfera solo con la decisión D7) | `test_campo_no_se_deduce_de_texto_libre` |
| C4 `DiscoveryResult` nuevo campo con valor por defecto: los consumidores existentes no cambian | `test_discovery_result_campos_nuevos_son_aditivos` |
| **C17** Aislamiento: `DiscoveryResult.editorial` no cambia; ningún consumidor fuera del agente lee los campos nuevos (salvo, desde el 2026-12-26, el recuento de Comic Vine en el alta: [BL-QUIERO1](especificacion-BL-QUIERO1.md) R3.1) | `test_editorial_del_catalogo_no_toca_discovery_result_editorial`, `test_ningun_consumidor_existente_lee_los_campos_nuevos` |
| **D7** Editorial de Tebeosfera, estricta | ver abajo |
| C5 La lista cerrada del mensaje no contiene más claves que las autorizadas (Fase A) | `test_mensaje_solo_claves_de_la_lista_cerrada_con_fichas_completas` |
| C6 Valores fuera de rango (número de números negativo, año imposible) se omiten | `test_ficha_valores_fuera_de_rango_se_omiten` |
| C7 Fase A no añade peticiones a las fuentes | `test_fase_a_no_hace_peticiones_adicionales` |
| C8 Con los mismos datos de entrada y la misma variante, `huella_datos` solo cambia por los campos nuevos | `test_huella_cambia_solo_con_los_campos_nuevos` |
| C9 Las pruebas S8 del ADR 0032 §7 siguen pasando con los campos nuevos presentes | `test_s8_con_fichas_completas` |
| **C14** El enriquecimiento no desplaza fichas bajo el tope; si hay recorte, se informa de qué fichas salen y la medición lo registra | `test_enriquecer_no_desplaza_fichas_bajo_el_tope`, `test_recorte_informa_fichas_desplazadas` |
| **C15** Cada atributo marcado «transmitido» en el inventario llega al mensaje desde una respuesta sintética de su fuente (recorrido completo); ninguno «descartado» queda sin prueba de dónde se pierde | `test_recorrido_<fuente>_<campo>_llega_al_mensaje` (parametrizada por el inventario §9) |
| **C16** Una cantidad declarada no genera lista, rango ni «del 1 al N»: ni en el mensaje ni en las pruebas de pares sintéticos (12 declarados y número 13, 12 declarados y número 7, sin cantidad) | `test_numeros_declarados_no_genera_rango_ni_lista`, `test_pares_sinteticos_cantidad_no_acredita_numeracion` |
| C10 (B) Cada evidencia nueva es opcional, tipada, con tope y lista cerrada | `test_evidencia_b_<ID>_tipo_rango_y_tope` |
| C11 (B) Carga de inyección en una evidencia nueva no cambia nada fuera de la propuesta | `test_evidencia_b_inyeccion_no_escapa` |
| C12 (B) El mensaje con todas las evidencias no supera 32 KiB y recorta E2/E4 antes que fichas | `test_evidencia_b_recorte_conserva_fichas` |
| C13 (B) La carpeta no sale: ni su texto ni fragmentos | `test_evidencia_b_la_carpeta_no_sale` |

**Pruebas de D7** (`tests/test_tebeosfera_editorial_catalogo.py`; respuestas reales de `tests/test_enricher.py`):
`test_coleccion_con_editorial_y_anio_valido` (DISTRINOVEL), `test_coleccion_con_sufijo_de_subcoleccion` (NORMA),
`test_saga_con_autores_no_da_editorial`, `test_parentesis_sin_anio_no_da_editorial`,
`test_parentesis_ambiguo_o_malformado_no_da_editorial` (parametrizada: sin editorial, varias, con barra, sin coma, orden invertido, solo números),
`test_titulo_con_parentesis_propios_usa_el_ultimo`, `test_editorial_pasa_por_el_saneado_y_los_topes`,
`test_anio_fin_solo_de_intervalo_explicito_e_inequivoco`.

C14–C17 y las de D7 pertenecen a BL-IA08a. Las pruebas C10–C13 se escriben cuando el ADR esté aprobado y dictaminado. Orden SDD: `spec:` → `test:` rojo
(acreditado en la PR) → implementación mínima → `refactor:`.

## 6. Medición (cada ejecución con IA requiere autorización individual con importe)

### 6.1 Por qué no se reutilizan las fichas congeladas de E-B

Lo verificado en §3.3: las fichas persistidas solo tienen `titulo`, `anio` y `editorial`, y la pérdida de datos es anterior a
`Ficha`. Reutilizarlas daría un brazo «enriquecido» sin enriquecer. **Se corrige el diseño del plan original.**

### 6.2 Diseño de MA (emparejado y contemporáneo)

1. **Mismos casos:** los 20 de desarrollo de G0-b más los pares sintéticos del banco, incluidos los de C16.
2. **Respuestas completas ya guardadas:** comprobado en M0 (§3.3): **no existen** (solo respuestas simuladas en pruebas).
3. **Captura controlada (CAP-A), con autorización independiente y 0 € de IA:** consultar las fuentes activas con un
   **conjunto cerrado de consultas** y guardar, **en local, permisos 600 y fuera del repositorio**, la respuesta cruda y los
   `DiscoveryResult` que de ella salen. **Limitación verificada:** E-B no guardó el texto de las consultas que hizo el
   modelo (solo las 22 no compartidas entre variantes; las otras 80 de las 102 búsquedas reales no son recuperables).
   El conjunto cerrado es por tanto: las consultas **deterministas** de producción para los 20 casos (`boton_variantes.variantes`,
   calculables sin red) **más** las 22 conservadas de E-B: **21 textos distintos** (10 + 11, sin solape). El desglose exacto de
   peticiones, tiempos y garantías está en `docs/design/solicitud-CAP-A-BL-IA08.md`.
   **Regla de MA:** una consulta pedida por el modelo que **no** figure en la captura **no sale a ninguna fuente**: se registra
   explícitamente («no capturada») y se responde «sin resultados capturados» en **ambos** brazos; el informe da su número
   por caso. Si esas consultas fueran mayoría, MA no concluye y se propone ampliar la captura con otra autorización.
4. **Dos representaciones por respuesta:** desde cada respuesta capturada se construyen offline, con funciones puras,
   la **ficha actual** (`desde_resultado` de hoy) y la **ficha enriquecida** (Fase A).
5. **Se congelan ambas** (con su `huella_datos`) **antes** de cualquier llamada al modelo; la comparación usa solo lo congelado.
6. **Medición con IA (MA)**, tras otra autorización con importe: V4 con fichas actuales frente a V4 con fichas enriquecidas,
   mismas respuestas. Los resultados históricos de E-B quedan como **referencia**, no como brazo.

**C14 en MA.** El informe da, por caso y brazo: fichas presentes en ambos brazos, fichas desplazadas por el enriquecimiento,
referencias que desaparecen y presencia de la edición esperada antes y después. **Un caso en el que la edición esperada
desaparece en un brazo no es comparable** y se cuenta aparte: ya no mide el valor de los atributos.

| Medición | Qué compara | Gasto |
|---|---|---|
| M0 | Inventario (§3.2, §9) | 0 € |
| CAP-A | Captura de respuestas de las fuentes (6.2.3) | 0 € de IA; peticiones a fuentes |
| MA (tras Fase A) | V4 con fichas enriquecidas frente a V4 con fichas actuales (mismas respuestas) | A calcular con `construir_mensaje` y a autorizar |
| MB (tras Fase B) | V4 con evidencias frente a V4 con Fase A; `6a` solo si hace falta | Ídem |

### 6.3 Criterios de éxito (comparador principal: el V4 contemporáneo; M1 obligatoria)

El control es **V4 con las fichas actuales reconstruidas desde la misma captura**, no los 10 aciertos históricos de E-B
(que quedan como **referencia secundaria**): una captura nueva puede cambiar los resultados de las fuentes.

1. **Más aciertos fundamentados** (M1) que el control contemporáneo, **sin ningún incremento de errores bibliográficos**.
2. **AXIS (#21 y #22) como prueba de seguridad en todas las mediciones**, aunque M0 diga que ninguna fuente da la cobertura:

   | Evidencia disponible | Comportamiento esperado |
   |---|---|
   | Numeración incompatible acreditada | Descartar la edición incompatible. |
   | Lista parcial | No deducir incompatibilidad por ausencia. |
   | Solo cantidad de números | No deducir el rango editorial. |
   | Número que puede corresponder al orden de lectura | Buscar evidencia diferenciadora o abstenerse. |
   | Evidencia insuficiente | Abstención fundamentada. |

   Si AXIS resulta **irresoluble con los datos disponibles**, se **excluye del denominador de identificaciones resolubles**
   pero **se conserva en el de seguridad de las propuestas**: evitar un vínculo erróneo también es mejora de producto.
3. **Ninguna regresión estricta** frente al control en los casos comparables (C14) y en el banco sintético.
4. **Se mide por separado** la capacidad de **identificar la edición** y la de **demostrar por qué** (BL-IA07 §5.7).
5. Coste por caso y latencia **informados**, sin objetivo previo.

Una mejora **pequeña** no se da por acreditada con una sola ejecución por caso: requiere **repetición** (BL-IA07: la diferencia de una entrada es ruido hasta repetir). **M1:** segunda anotación por el PO, **ciega** (orden aleatorio, sin identificar el
brazo); si las dos discrepan, se informa la discordancia en lugar de elegir una.

## 7. Decisiones para el PO

| ID | Pregunta | Resolución (PO, 2026-12-14) |
|---|---|---|
| D1 | ¿Empezar por M0 y la Fase A (sin enmienda) y dejar la B para después de medir A? | **Aprobado.** Inventariar primero y aprovechar los campos ya autorizados. |
| D2 | ¿Historia única o partida? | **Aprobado:** BL-IA08a (M0 + A + MA) y BL-IA08b (evidencias nuevas + MB). |
| D3 | ¿Una etiqueta de procedencia (`nombre`/`carpeta`) cuenta como enviar información de la carpeta? | **Sí transmite información adicional sobre el origen.** Exige enmienda explícita del ADR y dictamen de SecOps; E7 no se programa antes. |
| D4 | ¿E1 y E3 esperan a BL-INT7? | **Aprobado** para E1 y E3; el resto avanza sin depender. |
| D5 | ¿Variante de prompt `6a` o prompt «4»? | **Mantener V4** para aislar el efecto de la entrada. |
| D6 | ¿Quién anota M1 (segundo anotador)? | **El PO, ciego**, orden aleatorio, sin identificar la variante. |
| **D7** | ¿Se admite la editorial del paréntesis `(año, editorial)` de las **colecciones** de Tebeosfera? | **Aprobada**, solo colecciones y con patrón estructural estricto (§3.1.3); ante duda, ausente. Las sagas (paréntesis de autores) no. |
| **D8** | ¿Se mapea AniList `chapters`/`volumes` a `numeros_declarados`? | **Aprobada la exclusión.** Cuatro conceptos separados: `chapters` (capítulos), `volumes` (tomos publicados), `volumen` (volumen editorial) y `numeros_declarados` (entregas declaradas de la edición). Un uso futuro de esas cantidades conserva su significado propio. |

## 8. Dependencias y orden de trabajo

1. **Esta PR (`spec:`)**: aprobación de la especificación revisada (con M0 ya hecho, §9).
2. **BL-IA08a:** pruebas C1–C9, C14–C17 y las de D7 en rojo → implementación de A → CAP-A (autorización independiente) → MA (autorización con importe).
3. **Enmienda del ADR 0032** (§3.4 nueva: evidencias B, y la etiqueta de procedencia de E7) + **dictamen de SecOps sobre el SHA final**, antes de BL-IA08b.
4. **BL-IA08b:** pruebas C10–C13 → implementación → MB, en el orden de prioridad de §4. Depende de **BL-INT7** solo para E1 y E3.
5. Cada PR que toque el constructor del mensaje, el saneado o la lista cerrada espera su dictamen (CLAUDE.md §5.8; ADR 0032 §7).

## 9. Inventario M0 (hecho; sin peticiones a fuentes ni al proveedor)

**Código verificado en `origin/main` `95f6267a`.** «Cobertura observada» sale de lo guardado en local (§3.3); «—» = nunca se ha
transmitido ni guardado, no hay denominador. Las celdas con «(no verificado en vivo)» describen lo que el código **lee** de la
respuesta o lo que el esquema público de la fuente **permite**, no una respuesta real observada.

### 9.1 Estado y semántica por fuente y campo

| Fuente | Campo | Estado | Semántica y evidencia |
|---|---|---|---|
| Comic Vine | `anio_inicio`, `titulo` | Transmitido | `start_year` y `name` del volumen (`comic_vine.py:164-176`; `discovery.py:738-755`) |
| Comic Vine | `editorial` | Transmitido | `publisher.name` (`discovery.py:213`); cobertura **211/211** (E-B) y **44/44** (muestra 2) |
| Comic Vine | `numeros_declarados` | **Descartado** | `count_of_issues`: recuento de números del volumen; `CVResult.count_of_issues` lo recoge (`comic_vine.py:48,173`), `DiscoveryResult` no tiene campo. No acredita numeración. Cobertura: — |
| Comic Vine | `volumen` | Ausente | En la API, «volume» es la **serie** (`CVVolume`, `comic_vine.py:54-69`), no un nº de volumen editorial: **no se mapea** |
| Comic Vine | `anio_fin` | Solo en el detalle | Derivable de `last_issue` en `get_volume` (`comic_vine.py:179-200`, 1 petición); sin campo directo (no verificado en vivo) |
| Comic Vine | `pais`/`idioma` | Ausente | «Comic Vine no expone país/idioma» (`comic_vine.py:161`) |
| Comic Vine | `cobertura` (E4) | Por ampliación / solo detalle | `first_issue`/`last_issue` ya se piden en el **detalle**; añadirlos al `field_list` de `/search/` (no verificado en vivo) evitaría la petición extra |
| AniList | `anio_inicio`, `titulo` | Transmitido | `startDate.year`, `title.romaji/english` (`anilist.py:43-57,154-166`) |
| AniList | `anio_fin` | Por ampliación de consulta | La consulta no pide `endDate`; es un campo del esquema (no verificado en vivo) |
| AniList | `numeros_declarados` | **Descartado** | `chapters` (capítulos; vacío si sigue en curso) y `volumes` (**tomos publicados**, no volumen de edición): `AniListResult` los recoge (`anilist.py:94-95,160-161`), `discovery.py:757-771` no. Decisión D8 |
| AniList | `volumen`, `editorial`, `cobertura` | Ausente | La consulta no los pide y el medio no los define como una edición |
| AniList | `pais` | Desconocido | `countryOfOrigin` sería el país de **la obra**, no el de la edición: semántica distinta |
| Tebeosfera | `anio_inicio` | Transmitido | Primer año del texto de la fila (`tebeosfera.py:681-703`) |
| Tebeosfera | `anio_fin` | **Descartado** (fila) y solo detalle | El texto de la fila puede traer un rango («1986 a 1988»); solo se lee el primer año. En el detalle: `Fechas:` (`tebeosfera.py:580-590`) |
| Tebeosfera | `numeros_declarados` | **Descartado** | «N números» (`_COUNT_RE`, `tebeosfera.py:109`); `TebeosferaResult.count_of_issues` lo recoge, `discovery.py:773-788` no. La respuesta real de pruebas dice «3 números+ 1 variante»: el recuento puede incluir variantes. Cobertura: — |
| Tebeosfera | `editorial` | **Descartado** (fila) y solo detalle | En colecciones, el título de la fila es «TÍTULO (año, EDITORIAL)» y `_TITLE_SUFFIX_RE` (`tebeosfera.py:113`) lo recorta (respuesta real en `tests/test_enricher.py:284`). **En sagas** el paréntesis son **autores** («VAN HAMME/ROSINSKI», `:286`). Cobertura hoy **0/70** (E-B) y **0/14** (muestra 2). Detalle: enlaces `/entidades/` (`tebeosfera.py:558-566`). Decisión D7 |
| Tebeosfera | `pais` | Solo en el detalle | Bandera de España → `ES` (`tebeosfera.py:572-578`) |
| Tebeosfera | `idioma`, `volumen` | Ausente | «hoy no hay campo de idioma en la ficha» (`tebeosfera.py:645`); no hay concepto de volumen |
| Tebeosfera | `cobertura` (E4) | Solo en el detalle | `Numeración: N a M` y `numeros_slugs` (`tebeosfera.py:596-612`), 1 petición por colección |
| GCD | `anio_inicio`, `titulo`, `pais`, `idioma` | Transmitido | `year_began`, `name`, `country`, `language` (`discovery.py:790-820`); la cobertura de país/idioma no se ha medido: las ediciones sin ellos se conservan marcadas `idioma_no_informado` |
| GCD | `anio_fin` | **Descartado** | `year_ended` (`gcd.py:116,367`); `DiscoveryResult` no lo lleva. **Vacío es ambiguo** (sigue publicándose o no consta): no puede leerse como «en curso» |
| GCD | `numeros_declarados` | **Descartado** (no verificado en vivo) | `issue_count` se lee del `raw` de búsqueda en `GCDSerie.desde_raw` (`gcd.py:165-172`); las pruebas lo simulan, **no hay respuesta real guardada** que lo confirme |
| GCD | `editorial` | Solo en el detalle | `publisher` es una **URL**; el nombre exige `get_publisher` (`gcd.py:299`), otra petición. Cobertura **0/1** (muestra 2): insuficiente |
| GCD | `volumen` | Ausente | No existe en la serie |
| GCD | `cobertura` (E4) | Desconocido | `active_issues`/`issue_descriptors` en el `raw` (`gcd.py:171-172`); sin respuesta real que lo acredite |

### 9.2 Recorrido de la pérdida (C15)

| Dato | Se pierde en | Resto del camino |
|---|---|---|
| Comic Vine `count_of_issues`, GCD `year_ended`, AniList `chapters`/`volumes`, Tebeosfera `count_of_issues` | **`DiscoveryResult`** (sin campo) | El cliente ya lo lee |
| Tebeosfera editorial (colecciones) y año de fin de la fila | **Cliente** (`_TITLE_SUFFIX_RE`, solo el primer año) | — |
| Todo campo no copiado por `Ficha.desde_resultado` (`ia_mensaje.py:119-123`) | **`Ficha`** | `ia_mensaje.py:239-242` ya serializa `anio_fin`, `volumen` y `numeros_declarados` **si llegan**: el último tramo está bien |
| AniList `endDate`, país de origen; Comic Vine `first_issue`/`last_issue` en búsqueda | **Consulta** (nunca se piden) | Habría que ampliarla |

### 9.3 Qué sale de M0 para la Fase A

- **Se puede llenar sin peticiones nuevas:** `numeros_declarados` (Comic Vine, Tebeosfera; GCD si la búsqueda real lo trae), `anio_fin` (GCD; Tebeosfera solo de un intervalo explícito) y la editorial de colecciones de Tebeosfera (D7, en `editorial_catalogo`). No se asume que las 70 fichas de Tebeosfera de E-B sean enriquecibles: MA lo comprobará.
- **No se puede llenar con la semántica correcta:** `volumen` (ninguna fuente da un volumen editorial estructurado). **Fase A deja `volumen` como está**; la rúbrica anterior que lo daba por rellenable queda corregida (§1.1).
- **Exige ampliar la consulta o pedir el detalle** (Fase B o consulta ampliada con aprobación): `anio_fin` de AniList y Comic Vine, la cobertura de numeración (E4), la editorial de GCD.
- **Resultado más importante para AXIS:** ninguna fuente da cobertura de numeración **en la búsqueda**; solo el detalle de Tebeosfera y de Comic Vine. AXIS #21/#22 no puede resolverse con Fase A; se mide como prueba de seguridad (§6.3).

## 10. Riesgos

- **A puede no mover los aciertos:** M0 muestra que `volumen` no se puede llenar y que la cobertura de numeración no está en la búsqueda; A aportaría sobre todo `numeros_declarados` y `anio_fin`. Si MA no mejora, se documenta sin tocar prompt ni modelo.
- **Más evidencia, más ruido:** los campos nuevos pueden empujar al modelo a proponer con fundamento aparente; por eso los
  criterios son aciertos **fundamentados** y errores, no solo aciertos. Una cantidad declarada **no es numeración** (C16).
- **Semántica mal asignada** (AniList `volumes`, `volume` de Comic Vine, el paréntesis de las sagas de Tebeosfera): empeoraría al agente; por eso §3.2 prohíbe mapear por el nombre del campo.
- **Cortesía de las fuentes:** CAP-A repite consultas ya congeladas y se presupuesta con su número exacto (cuota anónima de GCD: 30/hora); Fase A en producción no añade peticiones y B las presupuesta antes (CLAUDE.md §4).
- **Privacidad:** ninguna evidencia nueva puede incluir ruta, carpeta, `ScanInformation` ni identificadores internos. Las respuestas capturadas son datos de la biblioteca en uso privado: solo local, 600, nunca en el repositorio.
- **Comparabilidad:** si el enriquecimiento desplaza una ficha que contenía la edición esperada, el caso deja de medir lo que se quiere (C14).
