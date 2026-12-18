# Especificación BL-IA08c — Parser de números de una colección de Tebeosfera

> Estado: **PROPUESTA para revisión (SDD paso 1)**. No se programa nada hasta su aprobación.
> Origen: decisión del PO del 2026-12-18 (autoriza redactarla con las capturas de los pilotos).
> Entrada de apoyo: `docs/design/resultado-E4-2-BL-IA08b.md`. Sin llamadas al modelo.

## 1. Problema

`services/tebeosfera.py::_parse_collection` lee solo el campo «Numeración» (presente en 3 de 10
colecciones del piloto 1) y guarda `numeros_slugs` sin filtrar. En las capturas:

- cada enlace `/numeros/…` aparece **duplicado** (p. ej. 67 enlaces, 35 distintos);
- hay 1–3 enlaces **ajenos** a la colección (otras colecciones, destacados);
- el número literal (ceros, letras, decimales) va **dentro del slug**, sin campo propio;
- no hay campo «Numeración» en 7 de 10 colecciones; el recuento de enlaces propios es la
  única señal, y procede **del mismo conjunto de registros** que el recuento declarado.

## 2. Principio rector (decisión del PO)

Tres conceptos distintos, que el parser **no mezcla**:

| Concepto | Qué acredita | ¿Lo emite el parser? |
|---|---|---|
| Colección cerrada | Ha terminado su publicación (año de fin) | Solo como dato observado (`anio_fin`) |
| Enumeración internamente consistente | El recuento declarado coincide con los registros recuperados | Sí: `consistencia_recuento` (diagnóstico local) |
| Enumeración exhaustiva acreditada | Evidencia suficiente para excluir números ausentes | **No.** Nunca |

Consecuencia: el parser **no produce `EXHAUSTIVA`**. Su salida máxima hacia el comprobador E4
es `PARCIAL` (presencia ⇒ compatible; ausencia ⇒ indeterminada). La consistencia del recuento
se queda en el diagnóstico local y **no se envía** al proveedor de IA (ADR 0032 §3.4).

## 3. Contrato

Función pura nueva `core/numeros_coleccion.py::analizar_numeros_coleccion(html: str, slug_coleccion: str) -> ObservacionColeccion`
(sin red, sin I/O; `_parse_collection` la usa y rellena `numeros_slugs` con los números propios y deduplicados).

```
ObservacionColeccion
  numeros: tuple[NumeroObservado, ...]     # propios, deduplicados, orden de aparición
  declarado: Declarado | None              # lo que dice el campo «Numeración», si existe
  consistencia_extremos: Consistencia      # §3.3: extremos declarados presentes entre los observados
  consistencia_recuento: Consistencia      # §3.3: solo frente a una cantidad EXPLÍCITA
  incidencias: tuple[Incidencia, ...]      # discrepancias y degradaciones (§3.4)
  cobertura: Cobertura                     # SIN_INDICIOS_DE_RECORTE | PARCIAL | INDETERMINADA (§3.5)

NumeroObservado: slug (str), literal (str | None), clave_biblio (str)
Declarado: texto (str), inicio (str | None), fin (str | None), cantidad (int | None)
```

### 3.1 Filtrado de enlaces ajenos
Un enlace `/numeros/<slug>.html` es **propio** si el slug de número empieza por el identificador
de la colección tras normalizar ambos con la misma función (minúsculas, sin acentos; `-`, `_` y
`.` equivalentes). La comparación es **insensible al formato del slug** (el piloto 1 exigió esto
en 3 de 10 colecciones). Un enlace ajeno se descarta y se cuenta (`ajenos`), nunca se mezcla.
Si la comparación no puede decidir (slug de colección vacío o inusual), el enlace va a
`dudosos`, no a `numeros`, y `cobertura` baja a `INDETERMINADA`.

### 3.2 Deduplicación y número literal
- Dedupe por **identificador bibliográfico** = slug de número normalizado (§3.1); se cuenta
  `duplicados_descartados`.
- `literal`: el sufijo final del slug tras el último separador de colección, **sin normalizar
  valor**: `007` ≠ `7`, `12a` ≠ `12`, `22.1` ≠ `22`, `0` se conserva. `clave_biblio` es la
  clave única de dedupe; `literal` es lo que verá el comprobador.
- Si el resto del slug no encaja en el literal reconocible, el enlace **no** entra en `numeros`: es
  `slug_dudoso` y la cobertura baja a `INDETERMINADA` (§3.1bis). Sin `literal=None` (aclarado al implementar).
- Comprobación local sobre las capturas reales del piloto 1 (sin red, solo agregados): 8 de 10
  colecciones quedan `COMPLETA` y 2 `INDETERMINADA` por un único enlace de literal no reconocido;
  las 3 con «Numeración» salen `COINCIDE`.

### 3.3 Declarado frente a observado (enmienda del PO, 2026-12-19: extremos y recuento son indicadores distintos)
El campo «Numeración» da un **rango** («1 a 32») o un valor, no una cantidad; solo hay `cantidad`
si la ficha la dice explícitamente. `declarado.inicio/fin` son **cadenas literales** (admiten
`0`, `12a`); **nunca** se deduce una cantidad de `fin − inicio + 1`.

- Con **un solo valor** en «Numeración» (p. ej. «0») solo hay `inicio`; `fin=None` y los extremos solo pueden ser `SIN_DECLARACION` o `DISCREPA` (si el valor no figura). Encontrado al reanalizar la 3.ª época: «0» con 32 números no es un rango.
- `consistencia_extremos` (`COINCIDE` / `DISCREPA` / `SIN_DECLARACION`): los dos extremos declarados
  figuran entre los literales observados. Sin campo «Numeración» ⇒ `SIN_DECLARACION`. Incidencia
  `extremos_discrepantes` si falta alguno.
- `consistencia_recuento` (`COINCIDE` / `DISCREPA` / `SIN_DECLARACION`): compara **solo** una `cantidad`
  declarada de forma explícita con el nº de observados propios. Sin cantidad explícita ⇒ `SIN_DECLARACION`
  (aunque haya extremos). Incidencia `recuento_discrepante` si difiere.
Ninguno acredita que no falten números intermedios: la ausencia del 2, 3 y 4 entre un 1 y un 5
tampoco prueba que falten publicaciones (puede haber una discontinuidad editorial) (§2).

### 3.1bis Regla de «propio» (cierra A2)
Slug de número propio = prefijo de colección normalizado + separador + **literal**. Normalizar =
minúsculas, sin acentos, cada tramo de `-`, `_` o `.` colapsado, **separadores de los extremos
recortados** (los slugs de colección terminan a veces en `-`). El literal debe encajar en
`\d+(?:\.\d+)?[a-z]{0,2}` sobre el resto **sin normalizar**; si no encaja (p. ej. otra
colección que comparte raíz, `raiz_otra_3`) el enlace es `dudoso` y la cobertura baja a `INDETERMINADA`.

### 3.4 Incidencias (todas locales, sin datos de usuario)
`recuento_discrepante`, `enlaces_ajenos_descartados(n)`, `duplicados_descartados(n)`,
`literal_no_reconocido(n)`, `slug_dudoso(n)`, `posible_paginacion`, `posible_truncamiento`,
`sin_ficha`.

### 3.5 Paginación, truncamiento y resultados incompletos
Señales de que la lista puede estar incompleta → `cobertura = PARCIAL` o `INDETERMINADA`:
- enlace/control de paginación, «ver más», o parámetro de página dentro de la ficha;
- documento sin cierre (`</html>` ausente) o con el contenedor de la ficha vacío;
- `DISCREPA` con menos observados que declarados.
Sin señal alguna, `cobertura = SIN_INDICIOS_DE_RECORTE` (antes «completa»; enmienda del PO) **solo describe
la página recibida**: no acredita exhaustividad editorial ni que conozcamos toda la numeración (§2). Pasa a `PARCIAL` si
los extremos discrepan o la cantidad explícita es mayor que los observados. Revisadas las capturas (cierra A1): la palabra «paginación/páginas» de las fichas es el campo
de páginas del libro, **no** paginación de lista; no hay parámetros de página. Cuenta como
paginación solo un **enlace** (`<a>`) con `rel="next"`, con parámetro `pag|pagina|page|p` en el
`href`, o con texto «siguiente», «ver más» o «más resultados».

### 3.6 Degradación segura
Cualquier excepción o HTML ilegible ⇒ `ObservacionColeccion` con `numeros=()`,
`cobertura=INDETERMINADA`, incidencia `sin_ficha`. Nunca se lanza al llamador. El adaptador al
comprobador E4 convierte `PARCIAL` solo si `cobertura != INDETERMINADA`; si no, evidencia
`desconocida`.

## 4. Reutilización (matcher determinista y agente)
El módulo vive en `core/` (sin dependencias de red ni de BD); `services/tebeosfera.py` solo
lo invoca. El mismo `ObservacionColeccion` alimenta el adaptador de BL-IA08b
(`numeracion_a_comprobador`) para ambas vías, de modo que **una incompatibilidad acreditada
significa lo mismo** pida quien la pida. Cambios en `TebeosferaColeccion`: campos nuevos con
valor por defecto; `numeros_slugs` conserva su tipo (tupla de str), ahora filtrado y sin duplicados.

## 5. Fuera de alcance
Fetch de fichas individuales de número; cualquier regla de exhaustividad; envío al agente;
cambios en prompts; escritura en BD.

## 6. Pruebas (una por criterio; nombres definitivos en el commit `test:`)

| ID | Criterio |
|---|---|
| P1 | Enlaces duplicados ⇒ un solo número por identificador |
| P2 | Enlaces ajenos se descartan y se cuentan; no entran en `numeros` |
| P3 | Slug de colección con otro formato (guion/subrayado/acentos) sigue casando |
| P4 | Literal conservado: `007`, `0`, `12a`, `22.1` sin normalizar |
| P5 | Literal no reconocible ⇒ `slug_dudoso`, fuera de `numeros`, cobertura `INDETERMINADA` |
| P6 | `consistencia_extremos` y `consistencia_recuento` independientes, con su incidencia; extremos 1 y 5 sin cantidad ⇒ extremos `COINCIDE`, recuento `SIN_DECLARACION` |
| P7 | `inicio/fin` como cadenas; la cantidad no se deduce del rango |
| P8 | Señal de paginación real ⇒ `PARCIAL`; texto «página» de cabecera no |
| P9 | HTML truncado o ficha vacía ⇒ `INDETERMINADA`, sin excepción |
| P10 | HTML ilegible o vacío ⇒ `sin_ficha`, sin excepción |
| P11 | **Nunca** se produce exhaustividad: ninguna entrada hace que el resultado sea `EXHAUSTIVA` |
| P12 | Colección cerrada con 32 del 1 al 32: 21 compatible por presencia; 33, 0, 12.1, 24b indeterminadas (vía comprobador E4) |
| P13 | Regresión piloto 1: fixtures sintéticos con la forma de las 10 colecciones (duplicado ×2, 1–3 ajenos, 3 con slug de otro formato, 3 con «Numeración», 7 sin) |
| P14 | `numeros_slugs` de `_parse_collection` filtrado y deduplicado; resto de campos intactos |
| P15 | Pureza: el módulo no importa red, BD ni `services` |
| P16 | Regresión de consumidores de `numeros_slugs` (`tebeosfera.get_numero_de_coleccion`, `propuestas_comicinfo._slug_de_numero`): una variante o extra (`…_variante_1`) ya no se confunde con el número 1 |
| P17 | La cobertura se llama `SIN_INDICIOS_DE_RECORTE`; no existe `COMPLETA` |

Los fixtures son **sintéticos** (nada de HTML de Tebeosfera en el repo: derechos sui generis).

## 7. Puntos abiertos para revisión
- A1 y A2 cerrados (§3.5, §3.1bis).
- **A3.** Si `ObservacionColeccion` debe exponerse en `/estado` o solo en diagnóstico.

## 8. Casos reales de la revisión del PO (2026-12-19)
Dos de las diez capturas dan `INDETERMINADA` por un literal rechazado: `variante_1` y `extra_1`.
Distinción bibliográfica que se conserva para el modelo futuro (no se implementa aquí): **registros
bibliográficos**, **números editoriales distintos** y **variantes/extras** son cantidades distintas; una
variante puede compartir número con otra publicación y un extra puede tener numeración propia. Hoy el parser
los trata como `slug_dudoso` (degradación segura); clasificarlos exige su propia especificación.

## 9. Enmienda del PO tras el piloto 2 (2026-12-20)
El piloto 2 mostró que 5 de 12 colecciones nuevas no se leían bien y que «1 al 32» se interpretaba mal.

**Clases de registro** (`Clase`). Cada enlace propio se clasifica por el resto del slug tras el prefijo de colección; solo `ORDINARIO` entra en `numeros` y en la evidencia hacia el comprobador. El resto va a `otros` con su literal **conservado** y sus cifras, sin atribuir significado:

| Resto del slug | Clase | Notas |
|---|---|---|
| `\d+(\.\d+)?[a-z]{0,2}` | `ORDINARIO` | como hasta ahora |
| vacío, o el slug es el de la colección | `SIN_LITERAL` | **no** acredita que carezca de número editorial: puede ser una limitación del identificador; cobertura `INDETERMINADA` |
| empieza por `variante` | `VARIANTE` | posible variante, separada de la numeración ordinaria |
| empieza por `extra` | `EXTRA` | posible extra o suplemento |
| empieza por `especial` | `ESPECIAL` | marcador de especial; cifras conservadas |
| `\d+([-_.]\d+)+` | `COMPUESTO` | `N_N`, `N_N-N`: estructura conservada, **sin generar números intermedios**; cobertura `INDETERMINADA` |
| otro | `DESCONOCIDA` | `slug_dudoso` y `formas_dudosas` como antes; cobertura `INDETERMINADA` |

`VARIANTE`/`EXTRA`/`ESPECIAL` no bajan la cobertura por sí solos (no ocultan números ordinarios); sí quedan como incidencias con su recuento.

**«1 al 32»**: el separador del rango admite «a», «al», «–» y «-»; ambos extremos se reconocen.

**Diagnóstico para revisar la pertenencia** (el piloto 2 perdió 14 números de una colección por prefijo divergente): la observación conserva `enlaces` (todos los slugs de número únicos, como los veía el parser anterior) y `ajenos` (los descartados). Con ellos, fuera de la red, se revisa el criterio de «propio» **sin aceptar enlaces ajenos de forma indiscriminada**. El criterio no cambia hasta ver esos datos.

**Regresión de `propuestas_comicinfo`** (prioritaria): pruebas comparativas del parser anterior (todos los enlaces `/numeros/` únicos) y del nuevo sobre los mismos HTML sintéticos, que acreditan (a) qué números legítimos dejan de resolverse (prefijo divergente: pérdida conocida, prueba `xfail(strict)` hasta corregir el criterio) y (b) qué resoluciones antiguas eran coincidencias incorrectas (variante, extra o enlace ajeno con el mismo sufijo).

Pruebas nuevas: P18 (reescrita: `formas_dudosas` solo de clase desconocida), P20 «al», P21 clases, P22 literal vacío no acredita ausencia de número, P23 compuesto sin números intermedios, P24 especial con cifras, P25 `enlaces`/`ajenos`, P26 comparativa anterior/nueva, P27 pérdida conocida (`xfail`).

**Comparativa real (local, sin red, solo agregados).** Sobre las 10 capturas del piloto 1, para los números 0 a 59 de cada colección, `_slug_de_numero` con la lista del parser anterior (enlaces `/numeros/` únicos **dentro de la ficha**) y con la nueva da el mismo resultado en 600 de 600 casos (143 resueltos iguales, 457 sin resolver en ambas): ni se pierde ningún número legítimo ni se corrige ninguna coincidencia incorrecta. La pérdida conocida está en las colecciones del piloto 2 (prefijo divergente), que se estudiarán con la repetición dirigida. Nota: una comparación que cuente enlaces de **toda la página** (menús, destacados) da falsas diferencias; el parser siempre ha mirado solo la ficha.

## 10. Resultado de la repetición dirigida y criterio de pertenencia (2026-12-20)
La repetición (14 peticiones; acumulado 40) mostró que la pérdida de la 2.ª época no era un enlace ajeno: el slug de colección usa un editor (`…_acyt_-2_epoca-`) y los de número otro (`…_tebeosfera_-2_epoca-_N`), con los 14 números 0 a 13 que declara «Numeración: 0 a 13».

**Pertenencia por acuerdo con lo declarado** (nuevo; **no** acepta ajenos de forma indiscriminada). Se aplica solo si «Numeración» declara inicio y fin y estos no figuran entre los ordinarios ya reconocidos. Un grupo de enlaces descartados se adopta como propio **solo si cumple las cuatro condiciones**:
1. comparten el mismo prefijo (slug sin su último tramo numérico);
2. son al menos 2 y todos sus literales son ordinarios;
3. el menor y el mayor literal (comparación exacta con `Decimal`) **son** el inicio y el fin declarados;
4. el prefijo y el slug de la colección comparten al menos el 60 % de sus fragmentos (índice de Jaccard sobre los tramos normalizados).
Si dos grupos cumplen, **no se adopta ninguno** (incidencia `pertenencia_ambigua`). Un grupo adoptado deja la incidencia `pertenencia_por_acuerdo_con_declarado` con su tamaño. Es una segunda señal independiente de la primera (la estructura del slug frente al campo declarado).

**Registros sin literal, compuestos o desconocidos y los extremos**: si hay alguno, el contraste de extremos y el de cierre se vuelven `no_concluyente` (en `E4-2b`, R-b y R-c): el extremo declarado puede ser justamente ese registro sin literal (tres especiales de una sola publicación).

Pruebas nuevas: P28 adopción por acuerdo; P29 sin declarado no se adopta; P30 extremos distintos no se adopta; P31 dos grupos no se adopta ninguno; P32 prefijo poco parecido no se adopta; P33 la pérdida conocida (P27) pasa a verde; X26 R-b y R-c no concluyentes con registros sin literal, compuestos o desconocidos.

**Hallazgo sobre Comic Vine**: en 2 de 5 volúmenes con enumeración completa (103 de 103 y 158 de 158), `first_issue` y `last_issue` **no** son el menor y el mayor número de su propia enumeración (declarados 31 a 100 frente a observados 1 a 103; declarados 114 a 158 frente a 1 a 158). Los extremos de esa fuente no deben usarse como límites editoriales (`limites_editoriales=False`), y menos para descartar números.

## 11. Condiciones del dictamen de SecOps sobre la pertenencia por acuerdo (2026-12-20)
Casos sintéticos en los que la regla del §10 aceptaba enlaces que **no** son de la colección. Tres condiciones, cada una con prueba en rojo:
- **C1.** No se adopta nada si ya hay algún número ordinario propio (caso B: se mezclarían los números 1 y 2 de dos colecciones).
- **C2.** Los fragmentos **con alguna cifra** (año, volumen, `v2`) del slug de la colección (año, volumen) deben ser **idénticos** en el prefijo del grupo; solo pueden cambiar los no numéricos, como el editor (caso A: otro año es otra edición, ADR 0020).
- **C3.** No se adopta si la ficha declara una **cantidad** distinta del tamaño del grupo (caso F). Un grupo adoptado no da una cobertura mejor que `PARCIAL`, salvo que sus literales sean enteros consecutivos de principio a fin (caso D: dos enlaces con extremos 1 y 50 no acreditan nada intermedio).
Pruebas: P34 (A), P35 (B), P36 (D), P37 (F) y P38 (el caso legítimo sigue adoptándose).
