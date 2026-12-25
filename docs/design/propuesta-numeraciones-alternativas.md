# Varias numeraciones editoriales para una misma publicación

**Estudio de modelo · 14 de diciembre de 2026 · base `e0863c82` (`main`).**
Documento hermano de [la propuesta de publicación, contenido y lectura](propuesta-publicacion-contenido-lectura.md) (§2, «Identidad editorial») y complemento de la [enmienda J de BL-INT7](especificacion-BL-INT7.md) (§3.3 y §14).
**Solo documentación.** Ninguna entidad, columna, migración ni cambio de código queda comprometido. Los ejemplos son sintéticos («Zorvak», «Quendel», «Tavira»). La validación humana 0B sigue abierta.

## 0. Qué existe, qué se estudia y qué es futuro

| Estado | Contenido |
|---|---|
| **Existe hoy** | `Issue.issue_number` (texto, anulable), `Issue.volume`, `Issue.sort_order` (orden del catálogo), restricción única `(series_id, issue_number, volume)` (`models/__init__.py:720`); ADR 0016 (publicación sin número) y ADR 0020 (otra edición = otra serie); posesión por grapa con `numero_de_grapa` (`services/series.py`); posición personal en `ReadingListItem`. 7a (BL-INT7) **solo observa** cifras secundarias en el nombre, con función `sin_atribuir`. |
| **Se propone estudiar** | Que una publicación pueda tener **varias numeraciones**, cada una con ámbito, procedencia y estado de acreditación (§2); medir el riesgo de §4 antes de decidir nada. |
| **Futuro, sin comprometer** | Cualquier almacenamiento (§6), el uso de una numeración alternativa en el matcher, Duplicados o Mejoras, y su UI. |

## 1. Problema

La investigación bibliográfica de 0B halló que **una misma serie puede tener varias numeraciones editoriales legítimas** a la vez:

- **de portada**: la que la editorial imprime en la cubierta;
- **acumulada**: cuenta todos los números desde el primero, aunque la serie reinicie;
- **de etapa**: reinicia con cada etapa o relanzamiento dentro de la misma cabecera.

Hoy el sistema tiene **un solo texto** (`issue_number`) y presupone que dos archivos que resuelven al mismo número de una serie son **copias de la misma publicación**. Ese supuesto es el que 0B pone en duda: dos archivos con el mismo número escrito y distinto número secundario pueden ser **publicaciones diferentes**.

## 2. Entidad conceptual: Publicación y sus numeraciones

«Publicación» es hoy `Issue`. Aquí se describe lo que una publicación **sabría** de sí misma, sin decidir dónde se guarda.

| Numeración | Qué responde | Ejemplo sintético |
|---|---|---|
| **Principal** | La que identifica la publicación dentro de su serie en ZascArr; la que hoy es `issue_number`. | «3» |
| **De portada** | Lo impreso en la cubierta. Puede coincidir con la principal o no. | «03» |
| **Acumulada** | Posición contando desde el primer número de la cabecera. | «122» |
| **De etapa** | Posición dentro de una etapa que reinicia. | «etapa 2, n.º 3» |
| **Identificadores externos** | Claves de catálogo (ya existen en columnas paralelas por fuente; CLAUDE.md §12). | `comic_vine_id` |

Cada numeración guarda, siempre, tres cosas (son metadatos de la numeración, no del archivo):

- **Ámbito**: de qué es posición (la serie completa o una etapa concreta) y, si es etapa, cuál. «3» sin ámbito no es comparable con otro «3».
- **Procedencia**: *observada en el nombre* (lo que dijo el parser, 7a), *declarada por la persona* o *acreditada por fuente* (catálogo o referencia con identificador). Una observación no se convierte en declaración ni en acreditación por repetirse.
- **Estado de acreditación**: `sin_atribuir` (se vio la cifra, no se sabe qué sistema es), `candidata` (una regla de vocabulario cerrado sugiere el sistema; es una hipótesis), `declarada`, `acreditada`. Vocabulario alineado con el de BL-INT7 §3.1, que lo fija en su especificación, no aquí.

**La posición personal de lectura sigue siendo independiente.** El puesto 51 de una lista no es una numeración editorial: vive en la entrada de lista y no se promueve a numeración ni al revés (propuesta madre, §2 «Organización personal»; BL-INT7 §5.2).

## 3. Relación con lo que ya está decidido

- **`Issue.issue_number` textual.** Se conserva tal cual. La numeración principal es el nombre conceptual de lo que ya guarda. Las demás serían información **adicional** y no sustituyen ni reinterpretan el campo; el sufijo oficial («43A») sigue siendo parte del texto.
- **ADR 0020 (otra edición = otra serie).** Se respeta. Una numeración alternativa **no** crea edición: una acumulada y una de portada de la *misma* línea editorial son dos formas de contar la misma publicación. Si la etapa 2 es una línea editorial con su propia numeración, el coleccionista ya puede modelarla como otra serie (ADR 0020). Este estudio solo cubre el caso en que la editorial mantiene **una cabecera** y la persona quiere una serie. Los datos de la Pi del ADR 0020 (0 series con varios `volume`, 0 números repetidos con formatos distintos) indican que **el caso no se ha medido** como frecuente; se necesita una medición propia antes de pagar un modelo (§10).
- **ADR 0016 (publicación sin número).** Compatible: una publicación puede carecer de principal y tener, por ejemplo, solo acumulada. Hoy los `NULL` no cuentan como grapa ni como hueco; esa regla no cambia aquí.
- **Propuesta madre.** Las numeraciones pertenecen a «¿qué se publicó?» (identidad editorial), no a «¿qué contenido conservo?» ni a «¿cómo lo organizo?». No hay interacción obligatoria con la etapa 1A (etiqueta local en la entrada de lista) ni con C-bis-1.

## 4. Riesgo concreto: dos publicaciones tratadas como copias

Hoy ocurre, por construcción, lo siguiente (a verificar con datos sintéticos, no con la biblioteca real):

1. Serie «Zorvak» con dos publicaciones distintas que comparten número de portada «3» (por ejemplo, la etapa 1 y la etapa 2 mantenidas por la persona en la misma serie).
2. La restricción `(series_id, issue_number, volume)` **impide dos `Issue` con la misma terna**. La persona solo puede conservar ambas si distingue `volume` o forzar otro texto.
3. Si no lo hace, el matcher resuelve ambos archivos al **mismo `Issue`**: el segundo llega como «otro archivo del mismo número».
4. Los consumidores que parten de «varios archivos para un `Issue`» los tratan como **copias**: Duplicados y vínculos dudosos, Mejoras (compara calidad entre archivos del mismo número), cobertura de huecos y posesión (un solo «3» poseído), y las listas de lectura (una entrada, un destino).

Consecuencias posibles: una **mejora** propuesta que sustituiría una publicación por otra; una carpeta de «duplicados» que llevaría a retirar un archivo que no es copia; un hueco que parece cubierto y no lo está. Nada de esto cambia por la mera observación de 7a: el riesgo existe **hoy**, y 7a lo hace visible sin actuar sobre él (enmienda J).

## 5. Qué cambia y qué no en los recuentos de números poseídos

**No cambia** (mientras no se decida otra cosa): la regla de `numero_de_grapa`; solo una grapa (`SINGLE_ISSUE`) con número entero ocupa el hueco de su número; ómnibus, anuales y decimales no tapan huecos; los `NULL` no cuentan. Una numeración secundaria **no** ocupa huecos de la principal ni de ninguna otra.

**Podría cambiar, y solo con decisión posterior:**

- que dos archivos con distinta numeración secundaria dejen de colapsar en un único número poseído. Esto *sube* el recuento de poseídos si antes eran «uno solo», y obliga a recalcular «n de m números» con un total que pueda estar en otro sistema de numeración (la «m» del catálogo puede ser acumulada y la «n» de la persona, de portada);
- que el total esperado declare con qué numeración se mide. Sin eso, no se puede decir «completa».

**Regla de prudencia:** ninguna cifra mostrada al coleccionista cambia hasta que exista una especificación con comparación antes/después sobre el catálogo (propuesta madre §8, punto 4).

## 6. Alternativas y coste (sin comprometer ninguna)

| Alternativa | Qué sería | Ventaja | Coste o límite |
|---|---|---|---|
| **A. Solo metadatos** | Guardar las numeraciones observadas y su procedencia en `Issue.metadata_` (JSONB, ya usado para `sin_numero`, `cubierto_por_tomo`) y en la salida del parser | Sin migración; reversible; 7a ya produce el dato | No se puede consultar bien en SQL ni imponer unicidad; los consumidores no lo ven salvo que se les enseñe; se pierde ámbito si no hay disciplina de esquema |
| **B. Campo(s) en `Issue`** | Columnas como acumulada o etapa | Simple; visible a las consultas | Migración sobre `issues`; fija un vocabulario (¿cuántos sistemas?) antes de medir; sin sitio para ámbito, procedencia ni estado, que son por numeración |
| **C. Tabla de numeraciones** | Filas `(publicación, sistema, valor, ámbito, procedencia, estado)` | Modelo fiel: varias por publicación, trazabilidad, ámbito de etapa | Migración y un join más en cada consumidor que la use; riesgo de sobrediseño si el caso es raro |
| **D. Otra serie por etapa** | No modelar nada: usar ADR 0020 | Cero código; ya soportado | Obliga a la persona a partir una cabecera; no resuelve la acumulada ni el problema de copias dentro de una misma serie |

**Hipótesis de trabajo (no decisión):** empezar por **A** como fase de observación (aprovechando 7a) y **D** como salida documentada para el coleccionista; reservar **C** para cuando una medición sobre datos sintéticos y 0B demuestre que hay publicaciones que **no** se pueden separar con A+D. **B** se descarta como primera opción: compromete un vocabulario sin ámbito ni procedencia. Esta preferencia no está medida y no autoriza migración.

## 7. Casos sintéticos

| Caso | Datos | Lo que el diseño debe permitir | Error que hay que impedir |
|---|---|---|---|
| **Doble numeración portada/acumulada** | «Zorvak #03 (acumulado 122)» y «Zorvak #122» | Dos observaciones. Es *posible* que sean la misma publicación; solo la confirmación la une | Igualarlas por parecer la misma cifra, o dar por poseído el 122 al tener el 3 |
| **Mismo número de portada, distinto secundario** | «Zorvak #03 (99)» y «Zorvak #03 (122)» | Dos publicaciones candidatas distintas, sin relación de copia | Tratarlas como copias; proponer a una como «mejora» de la otra; retirar una como duplicada |
| **Reinicio de etapa** | «Quendel #01 (etapa 2)» y «Quendel #24 (etapa 1)» | Dos observaciones con ámbito de etapa distinto; ningún orden deducido | Deducir que la etapa 2 va después, o que el 1 está en el hueco 1 de la etapa 1 |
| **Secundaria sin función** | «Tavira #07 (31)» | Conservar la cifra como `sin_atribuir` | Atribuirle acumulada o etapa por la posición del paréntesis |
| **Total en otro sistema** | Catálogo dice 150 números acumulados; la persona tiene del 1 al 40 de portada | Mostrar «40 de 150» solo si se acredita el sistema del total; si no, «no se puede calcular» | Calcular huecos 41–150 con sistemas distintos |

## 8. Consumidores a revisar (solo enumeración)

Obtenido con `git grep` sobre `origin/main` (`e0863c82`). `issue_number` aparece en unos **70 ficheros de `src`**; la lista es de **lectura**, no una propuesta de cambio. Agrupados por la pregunta que responden:

- **Identidad y restricción**: `models/__init__.py` (`UniqueConstraint("series_id","issue_number","volume")`), `services/edicion_manual.py`, `services/especiales.py`, `services/tomo_sin_numero.py`, `services/obra_unica.py`.
- **Matcher y vinculación** (resuelven un nombre a un `Issue` por número textual normalizado): `core/matcher.py` (`ltrim(issue_number,'0') = ltrim(:num,'0')`), `services/vinculacion.py`, `vinculacion_previa.py`, `vinculacion_en_sitio.py`, `asignacion.py`, `review.py`, `library_adopter.py`, `importer.py`, `sugerencia_carpeta.py`.
- **«Mismo número ⇒ copias»**: `services/library_audit.py`, `apartado_duplicados.py`, `enlace_duplicados.py`, `vinculos_dudosos.py`, `archivos_por_numero.py`, `calidad.py` y `upgrades.py` (Mejoras), `web/mejoras.py`, `discrepancias.py`.
- **Posesión y huecos**: `services/series.py` (`numero_de_grapa`, `numeros_poseidos_por_serie`, `huecos_de_serie`), `disponibilidad.py`, `inicio.py`, `seguimiento.py`, `relleno_huecos.py`, `enricher.py`, `orchestrator.py`, `wishlist`.
- **Orden y lectura**: `sort_order` en `importer.py`, `series.py`, `lector.py`, `exportar.py`, `exportacion_kavita.py`, `api/opds.py`; `listas_lectura.py`, `listas_cbl.py`, `core/cbl.py`, `arcos.py`.
- **Interpretación del nombre**: `core/interpretaciones.py`, `core/inventario_parcial.py`, `utils/naming.py`.
- **Presentación**: `web/series.py`, `web/pendientes.py`, `web/auditoria.py`, `web/lector.py` y plantillas `issue_detail.html`, `datos_numero.html`, `editar_numero.html`, `mejoras.html`, `_tarjeta_pendiente.html`.

Pregunta para cada uno en una futura especificación: «¿qué hace si dos archivos del mismo `Issue` proceden de publicaciones distintas?».

## 9. Pruebas que exigiría una futura especificación

Una por criterio (CLAUDE.md §9, SDD + TDD), con datos sintéticos y sin biblioteca real:

1. Dos nombres con el mismo número escrito y distinto secundario **no** producen relación de copia en parser, Duplicados ni Mejoras.
2. Una cifra secundaria sin regla queda `sin_atribuir`; con regla de vocabulario cerrado queda `candidata`, nunca `acreditada`.
3. Una numeración observada no pasa a declarada ni acreditada sin acción de la persona o fuente con identificador.
4. Los recuentos de poseídos y huecos son **idénticos antes y después** sobre un catálogo sintético sin numeraciones alternativas (regresión de `numero_de_grapa`).
5. Con total en otro sistema, el resultado es «no se puede calcular», no un hueco inventado.
6. La posición de lista no escribe ni lee numeraciones editoriales, y viceversa.
7. Operación repetida e idempotente; restaurar el estado previo no pierde la numeración principal.
8. Equivalencia con ADR 0020: una serie partida por etapa produce las mismas cifras que hoy.
9. Cada consumidor de §8 que cambie tiene su prueba de caso «mismo número, publicaciones distintas».

## 10. Benchmark (CLAUDE.md §13, proporcional)

Se reutiliza lo existente; no se hace exploración externa nueva.

- [Modelo CV/GCD](benchmark-modelo-cv-gcd.md): separación entre publicación e historia y números por fuente.
- [Identidad editorial](benchmark-identidad-editorial.md) y [contenido parcial](benchmark-contenido-parcial.md): cómo tratan Kapowarr, Mylar3 y Suwayomi la relación número-archivo.
- [ADR 0020](../adr/0020-edicion-y-colecciones-ccm.md): datos de uso de la Pi.

**Falta** (no hecho aquí): comprobar, con la versión fijada de cada referencia, si alguna distingue numeración de portada y acumulada o solo guarda un texto; qué hace cuando dos archivos colisionan en número; y medir en la propia biblioteca, bajo autorización y sin publicar nombres, cuántas series tienen cifras secundarias. Decide el PO; nada de lo anterior inferir de la UI.

## 11. Fuera de alcance

Código, migraciones, matcher, consumidores, UI, acceso a la Pi o a la biblioteca, y cualquier cambio en BL-INT7 distinto de enlazar este estudio.
