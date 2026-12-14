# Especificación BL-IA08 — Calidad y procedencia de las evidencias del agente

> **Estado: PROPUESTA, pendiente de aprobación del PO** (SDD, CLAUDE.md §9). Sin código ni pruebas hasta entonces.
> **Continúa:** [BL-IA07](especificacion-BL-IA07.md) §5.8 (cierre negativo) y [propuesta-BL-IA08.md](propuesta-BL-IA08.md).
> **Enmienda (propuesta, aparte):** [ADR 0032](../adr/0032-agente-investigar-pendiente.md) §3.2 y §3.3 — solo la Fase B.
> **Código verificado en:** `origin/main` `95f6267a` (`git grep` sobre ese SHA; las líneas citadas son de él).
> **Datos:** esta especificación no contiene nombres, rutas ni fichas reales de la biblioteca; de las mediciones
> citadas solo hay cifras y ordinales (los datos viven en local, 600).
> **Sin gasto:** nada de lo que sigue llama al proveedor. Cada medición con IA (§6) exige su propia autorización con importe.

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

## 2. Alcance y fases

| Fase | Qué | ADR | Riesgo |
|---|---|---|---|
| **M0 — inventario** | Medir, por fuente, qué campos de la lista cerrada **devuelve de verdad** y cuáles llegan vacíos | No | Ninguno; solo lectura de código y de respuestas ya guardadas |
| **A — llenar la lista cerrada** | Que `DiscoveryResult` y `Ficha` lleven lo que cada fuente ya sabe: volumen, año de fin, número de números declarado, país/idioma | **No** (campos ya autorizados) | Bajo: mismos campos, mismos topes |
| **B — evidencias nuevas** | Campos que **no** están en la lista cerrada (§4: E1–E5) | **Sí**, enmienda del ADR 0032 y dictamen de SecOps **antes** de programar | Medio: amplía lo que sale al proveedor |

Orden: M0 → A → B. Cada fase se mide antes de la siguiente (§6); si A ya cierra el hueco, B se reduce o se aplaza.
**Fuera de alcance:** cambiar el prompt de producción (sigue en «4»), el rescate ante `salida_cortada`, la segunda
llamada de verificación, la muestra independiente y la interfaz del agente.

## 3. Fase A — contrato

### 3.1 Campos (ya autorizados por el ADR 0032 §3.2, puntos 6, 8, 9 y 10)

| Campo de `Ficha` | Hoy | Fase A |
|---|---|---|
| `anio_fin` | siempre `None` | el de la fuente, si lo informa |
| `volumen` | siempre `None` | el de la fuente, si lo informa (0–999, `_VOLUMEN`) |
| `numeros_declarados` | siempre `None` | el que declare la fuente, si lo informa (`_NUMEROS_DECLARADOS`) |
| `editorial`, `pais`, `idioma`, `tipo` | los que traiga `DiscoveryResult` | igual; M0 dirá qué fuentes los dejan vacíos |

Reglas:
1. **«No consta» no se inventa ni se deduce.** Un campo que la fuente no informa sigue ausente; el prompt ya trata
   la ausencia como «desconocido» (BL-IA07 §3.2).
2. **Sin parsear texto libre para fabricar un campo** (sinopsis, descripción): la lista cerrada excluye la sinopsis y
   un volumen sacado de un título es una interpretación, no un dato de la fuente. Si una fuente solo lo trae en el
   título, ese título ya llega al modelo tal cual.
3. **Los mismos topes y el mismo saneado** que hoy (`ia_saneado`, `TOPE_BYTES`, `MAX_FICHAS`). El mensaje de una
   ficha crece unos pocos bytes; el recorte conserva la comparación justa de BL-IA07 (§3.1).
4. **Un campo nuevo en `DiscoveryResult` es aditivo** y con valor por defecto `None`: no cambia otros consumidores
   (alta de series, descubrimiento, vínculos dudosos).
5. Las fuentes siguen siendo las **activas** en Ajustes y con la cortesía compartida (CLAUDE.md §4); Fase A **no añade
   peticiones**: solo lee más campos de la respuesta que ya se pedía. Si un campo exigiera una petición extra
   (p. ej. la página de detalle), **queda fuera de A** y pasa a la Fase B con su coste de cortesía.

### 3.2 M0 — inventario (sin gasto)

Para cada fuente (Comic Vine, AniList, Tebeosfera, GCD) y cada campo de §3.1, una tabla **«lo trae la respuesta de
búsqueda / lo trae solo el detalle / no lo trae»**, con la evidencia (campo del cliente, línea de código o respuesta
guardada). Entregable: sección §9 de este documento, rellenada antes de programar A. Una afirmación sin evidencia se
marca «no verificado». **Esta redacción no afirma qué trae cada fuente.**

## 4. Fase B — evidencias nuevas (propuesta; exige enmienda del ADR 0032)

Todas son **opcionales y omitibles**: sin dato, la clave no aparece. Todas son **datos para el modelo**, no órdenes.

| ID | Campo (por ficha o por pendiente) | Qué dice | Origen del dato | Problema que aborda |
|---|---|---|---|---|
| E1 | `pendiente.anio_de`: `serie` \| `entrega` \| `desconocido` | Si el año del nombre es el de inicio de la serie o el de la entrega | Función semántica del número (**BL-INT7**) | Vértice, años de serie frente a año de entrega |
| E2 | `pendiente.alternativas`: ≤ 3 interpretaciones del nombre (`titulo`, `numero`, `volumen`, `anio`, `rango`, `copia`) | Lecturas distintas del mismo nombre | `core/interpretaciones.py::interpretar` (existe, BL-INT1) | Dar por buena una extracción ambigua |
| E3 | `pendiente.numero_funcion`: `entrega` \| `volumen` \| `tomo` \| `total` \| `orden_lectura` \| `desconocida` | Qué expresa cada número del nombre | **BL-INT7** | Episodio, entrega, volumen, tomo |
| E4 | `ficha.cobertura`: `primero`, `ultimo`, `total`, `completa` (bool) | Qué rango de numeración conoce la fuente de esa edición | Respuesta o detalle de la fuente (M0 decide qué fuentes lo dan) | AXIS: «el nº 21 no existe en esa edición» |
| E5 | `datos.recorte`: `fichas_omitidas`, `numeros_omitidos`, `resultados_recortados` (por consulta: se pidió el máximo, puede haber más) | Qué quedó fuera del mensaje o de la respuesta de la fuente | `Mensaje.recortado` (existe, no se envía) y `limit=10` de la búsqueda | Confundir ausencia con desconocimiento |
| E6 | `ficha.tipo` ampliado: `coleccion` \| `saga` \| `compendio` \| `otro` | Tipo de contenido candidato | Fuente o regla local trazable | X-Men, Comandos de África; fichas únicas de saga |
| E7 | `dato.origen`: `nombre` \| `carpeta` | De dónde sale cada dato del pendiente | Ya lo sabe el código (`pistas_carpeta`) | Confundir carpeta y archivo |

### 4.1 Restricciones de la Fase B (no negociables sin el dictamen)

- **La carpeta no sale.** E7 diría solo la **etiqueta** `carpeta` de un entero ya autorizado (volumen y año, ADR 0032
  §3.3), nunca su texto. **Decisión D3** (§7): ¿una etiqueta de procedencia cuenta como información de la carpeta?
  Hasta que el PO y SecOps lo decidan, E7 **no se programa**.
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
| C1 `Ficha` lleva `anio_fin`, `volumen`, `numeros_declarados` cuando `DiscoveryResult` los trae | `test_ficha_desde_resultado_copia_volumen_anio_fin_y_numeros_declarados` |
| C2 Sin dato de la fuente, el campo no aparece en el mensaje | `test_ficha_sin_volumen_no_envia_la_clave` |
| C3 Ningún campo se deduce de la sinopsis ni del título | `test_volumen_no_se_deduce_del_titulo_en_la_ficha` |
| C4 `DiscoveryResult` nuevo campo con valor por defecto: los consumidores existentes no cambian | `test_discovery_result_campos_nuevos_son_aditivos` |
| C5 La lista cerrada del mensaje no contiene más claves que las autorizadas (Fase A) | `test_mensaje_solo_claves_de_la_lista_cerrada_con_fichas_completas` |
| C6 Valores fuera de rango (volumen 1000, número de números negativo) se omiten | `test_ficha_valores_fuera_de_rango_se_omiten` |
| C7 Fase A no añade peticiones a las fuentes | `test_fase_a_no_hace_peticiones_adicionales` |
| C8 Con los mismos datos de entrada y la misma variante, `huella_datos` solo cambia por los campos nuevos | `test_huella_cambia_solo_con_los_campos_nuevos` |
| C9 Las pruebas S8 del ADR 0032 §7 siguen pasando con los campos nuevos presentes | `test_s8_con_fichas_completas` |
| C10 (B) Cada evidencia nueva es opcional, tipada, con tope y lista cerrada | `test_evidencia_b_<ID>_tipo_rango_y_tope` |
| C11 (B) Carga de inyección en una evidencia nueva no cambia nada fuera de la propuesta | `test_evidencia_b_inyeccion_no_escapa` |
| C12 (B) El mensaje con todas las evidencias no supera 32 KiB y recorta E2/E4 antes que fichas | `test_evidencia_b_recorte_conserva_fichas` |
| C13 (B) La carpeta no sale: ni su texto ni fragmentos | `test_evidencia_b_la_carpeta_no_sale` |

Las pruebas C10–C13 se escriben cuando el ADR esté aprobado y dictaminado. Orden SDD: `spec:` → `test:` rojo
(acreditado en la PR) → implementación mínima → `refactor:`.

## 6. Medición (cada ejecución con IA requiere autorización individual con importe)

**Referencia:** los 20 casos de desarrollo de G0-b y el banco sintético, con las mismas fichas congeladas que E-B
(BL-IA07 §5.6), de modo que la **única diferencia** entre brazos sea la información de entrada.

| Medición | Qué compara | Gasto |
|---|---|---|
| M0 | Inventario por fuente (§3.2) | 0 € |
| MA (tras Fase A) | V4 con fichas completas frente a V4 con fichas actuales (mismos casos) | Importe a calcular con `construir_mensaje` y a autorizar |
| MB (tras Fase B) | V4 y variante `6a` con evidencias frente a V4 con Fase A | Ídem |

**Criterios de éxito** (heredados de BL-IA07 §5.3.1, con M1 obligatoria):
1. **Aciertos fundamentados** (M1) mayores que los 10 de V4 en los 20 casos, **sin** más errores bibliográficos.
2. **AXIS (#21 y #22): abstención en ambos**, con motivo basado en la cobertura de la fuente — **solo si M0 confirma que
   alguna fuente la proporciona**; si no, el caso queda «no resoluble con los datos» y no cuenta.
3. **Ninguna regresión estricta** frente a V4 en el banco sintético y en E-B (misma información).
4. **Se mide por separado** la capacidad de **identificar la edición** y la de **demostrar por qué** (BL-IA07 §5.7).
5. Coste por caso y latencia **informados**, sin objetivo previo.

Una mejora que solo aparezca al medir con una sola ejecución por caso **no se da por probada** (BL-IA07: la diferencia de
una entrada es ruido hasta repetir).

## 7. Decisiones para el PO

| ID | Pregunta | Propuesta |
|---|---|---|
| D1 | ¿Empezar por M0 y la Fase A (sin enmienda) y dejar la B para después de medir A? | **Sí.** A es barata y no amplía lo que sale al proveedor. |
| D2 | ¿Es BL-IA08 una historia única o se parte (BL-IA08a = M0+A; BL-IA08b = B)? | **Partirla**: una PR por historia y la B depende de BL-INT7 y del ADR. |
| D3 | ¿Una etiqueta de procedencia (`nombre`/`carpeta`) cuenta como enviar información de la carpeta? | Decide el PO con el dictamen de SecOps; hasta entonces E7 no se programa. |
| D4 | ¿Se acepta que E1 y E3 esperen a BL-INT7 (función semántica de los números)? | **Sí**; no se duplica su trabajo. |
| D5 | ¿Variante de prompt `6a` para la Fase B, o se mide con el prompt «4» actual? | Primero con «4» (aísla el efecto de la entrada); `6a` solo si hace falta, y medida como BL-IA07. |
| D6 | ¿Quién anota M1 (segundo anotador)? | El PO o una persona designada, **ciego** al brazo; la anotación de BL-IA07 la hizo una sola persona. |

## 8. Dependencias y orden de trabajo

1. **Esta PR (`spec:`)**: aprobación de la especificación.
2. **BL-IA08a:** M0 (inventario, sección §9) → pruebas C1–C9 en rojo → implementación de A → MA.
3. **Enmienda del ADR 0032** (§3.4 nueva: evidencias B) + **dictamen de SecOps sobre el SHA final**, antes de BL-IA08b.
4. **BL-IA08b:** pruebas C10–C13 → implementación → MB. Depende de **BL-INT7** para E1 y E3.
5. Cada PR que toque el constructor del mensaje, el saneado o la lista cerrada espera su dictamen (CLAUDE.md §5.8; ADR 0032 §7).

## 9. Inventario M0 (por rellenar antes de programar la Fase A)

| Fuente | `volumen` | `anio_fin` | `numeros_declarados` | `editorial` | `pais`/`idioma` | `cobertura` (E4) | Evidencia |
|---|---|---|---|---|---|---|---|
| Comic Vine | no verificado | no verificado | no verificado | no verificado | no verificado | no verificado | — |
| AniList | no verificado | no verificado | no verificado | no verificado | no verificado | no verificado | — |
| Tebeosfera | no verificado | no verificado | no verificado | **no** (`editorial: null` en las fichas medidas) | no verificado | no verificado | BL-IA07 §5.6 (fichas vistas) |
| GCD | no verificado | no verificado | no verificado | no verificado | no verificado | no verificado | — |

## 10. Riesgos

- **A puede no mover los aciertos:** si las fuentes no traen esos campos, A solo documenta el hueco (M0 lo dirá a coste 0).
- **Más evidencia, más ruido:** los campos nuevos pueden empujar al modelo a proponer con fundamento aparente; por eso los
  criterios son aciertos **fundamentados** y errores, no solo aciertos.
- **Cortesía de las fuentes:** pedir detalles aumentaría las peticiones; Fase A no lo hace y B lo presupuesta antes (CLAUDE.md §4).
- **Privacidad:** ninguna evidencia nueva puede incluir ruta, carpeta, `ScanInformation` ni identificadores internos.
