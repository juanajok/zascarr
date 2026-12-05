# Especificación BL-ASIS1 — Elegir el formato al revisar una carpeta

> **Estado:** **aprobada por el PO el 2026-12-04**, con las propuestas de D1–D3 (§7).
> **Origen:** prueba del alta por carpeta del 2026-12-04 ([BACKLOG](../BACKLOG.md), nota «Cobertura del
> catálogo y prueba del alta por carpeta»).
> **Código de referencia:** `main` en `da54f218`.
> **Principio:** el sistema informa, la persona decide. No se deduce ni se sugiere ningún formato.

## 1. Problema

La revisión de una carpeta toma el formato de cada archivo **solo de su nombre**
(`services/vinculacion_previa.py`: `EDITION_KIND_A_FORMAT`; sin marcador, grapa). La pantalla no lo enseña
ni permite cambiarlo. En la prueba, 4 tomos sin marcador en el nombre quedaron anotados como grapa y hubo
que corregirlos uno a uno en «Editar el número».

Por lo leído en el código, ocurre algo parecido al reutilizar: si la serie ya tiene el número como tomo y el
archivo no lleva marcador, la revisión lo bloquea como «otra edición» (`colision_de_edicion`). No se ha
visto en la instalación real.

## 2. Alcance

- **Dentro:** un selector de formato en la revisión de la carpeta; su efecto en la evaluación, en el resumen
  y en los números que se creen; que se conserve al cambiar de página y en el borrador; el mismo campo
  opcional en `POST /api/revision/vinculacion/previsualizar`.
- **Fuera:**
  - Cambiar el formato de números que ya existen.
  - Un formato distinto por archivo.
  - Deducir o preseleccionar el formato a partir de la ficha de la fuente, el tamaño o las páginas.
  - La vinculación desde «Por revisar» (archivo a archivo), el importador y la actualización de la
    biblioteca.
  - El aviso de «Vol 1» (BL-ASIS2).
  - Migraciones: no hace falta ninguna.

## 3. Reglas

### R1. El selector

- Un solo selector por revisión, con «Según el nombre de cada archivo» (valor vacío, **por defecto**) y los
  ocho valores de `IssueFormat`, con las etiquetas que ya usa la revisión (`FORMATOS_LEGIBLES`).
- Con el valor por defecto, el comportamiento es **exactamente el de hoy**.
- Con un formato elegido, vale para **todos los archivos que evalúa la petición**, también los que llevan un
  marcador distinto en el nombre: manda la persona.

### R2. Efecto en la evaluación

El formato elegido sustituye al del nombre antes de evaluar, así que:

- un número que no existe se creará con ese formato;
- un número existente sin archivos y con ese formato se puede reutilizar, con la confirmación de publicación
  de hoy;
- un número existente con otro formato queda bloqueado como `colision_de_edicion`. Nunca se cambia el número
  existente.

Cambiar el selector vuelve a pedir la vista previa, y el token anterior desaparece con ella, como hoy al
editar un número. El token firma el formato de cada archivo (ya lo hace): **la confirmación no cambia** y
no admite un formato aparte.

No cambian los bloqueos que no dependen del formato (sin número, número repetido, paquete, especial, número
ambiguo, origen no encontrado).

### R3. Páginas y borradores (D1)

- La elección acompaña a toda la revisión de esa carpeta y serie: al pasar de página sigue puesta, se ve en
  cada una, y cada página se confirma con su propio token. Tras confirmar una página, «Seguir revisando
  esta carpeta» (o «Revisar de nuevo») la conserva. El enlace de resultado guardado (24 h) no la lleva.
- «Guardar borrador» la guarda y «Reanudar revisión» la recupera. Un borrador anterior, sin formato, se lee
  como «Según el nombre».
- Cambiar de serie o de carpeta empieza en «Según el nombre».
- Un borrador no vincula nada y caduca como hoy (7 días).

### R4. Entradas y errores

- Web: campo de formulario `formato`. API: `formato: IssueFormat | null`, opcional.
- Un valor que no esté en la lista: en la API, 422 `formato_no_valido`; en la web, aviso, sin token y sin
  aplicar ningún formato; en un borrador guardado, el formato se descarta.
- El resto de la entrada no cambia (esquemas explícitos; sin asignación masiva).

## 4. Dónde se ve y qué dice

| Dónde | Texto |
|---|---|
| Etiqueta del selector, antes de la lista de archivos | `Formato de los números` |
| Primera opción | `Según el nombre de cada archivo` |
| Ayuda junto al selector | `Solo cambia cómo se anotan los números que se creen. No toca los archivos.` |
| Resumen «Se vincularán», cada archivo (D2) | `{archivo} — número {N} · {formato}` |
| Aviso ante un valor no válido (web) | `Ese formato no es válido: elige uno de la lista.` |

La fila bloqueada por otra edición conserva su texto de hoy, que ya dice el formato existente.

## 5. Datos que toca

- `issues.format` **solo al crear** un número en la vinculación (columna que ya se escribe).
- `files.metadata.vinculo.formato` (ya se escribe) lleva el elegido.
- `revision_borradores.datos` (JSONB) gana una clave opcional `formato` por página.
- No se tocan archivos, rutas, nombres ni números existentes.
- Deshacer o desvincular funciona como hoy.

## 6. Pruebas (una por criterio)

| Criterio | Prueba |
|---|---|
| R1 por defecto igual que hoy | `test_sin_formato_elegido_manda_el_nombre` |
| R1 el elegido manda sobre el marcador del nombre | `test_el_formato_elegido_vale_para_todos_los_archivos` |
| R1 un valor vacío equivale a no elegir | `test_formato_vacio_es_segun_el_nombre` |
| R2 el número se crea con el formato elegido | `test_vincular_crea_los_numeros_con_el_formato_elegido` (Postgres) |
| R2 reutiliza un número sin archivos del mismo formato | `test_formato_elegido_reutiliza_el_tomo_sin_archivos` (Postgres) |
| R2 nunca cambia el formato de un número existente | `test_formato_elegido_distinto_del_existente_bloquea_y_no_lo_cambia` (Postgres) |
| R2 el token firma el formato; cambiarlo da otro token | `test_el_token_firma_el_formato_elegido` |
| R3 se conserva al cambiar de página | `test_el_formato_acompana_al_cambio_de_pagina` |
| R3 se conserva al seguir tras confirmar | `test_seguir_revisando_conserva_el_formato` |
| R3 se guarda y se recupera en el borrador | `test_borrador_conserva_el_formato` |
| R3 un borrador sin formato se lee como hoy | `test_borrador_antiguo_sin_formato` |
| R4 valor no válido en API y web | `test_formato_no_valido_en_la_api`, `test_formato_no_valido_en_la_web_no_deja_token` |
| §4 selector, ayuda y resumen con formato | `test_la_revision_muestra_el_selector_y_el_formato_de_cada_archivo` |

## 7. Decisiones del PO (aprobadas el 2026-12-04: las tres propuestas)

- **D1. Alcance de la elección.** Propuesta: toda la revisión de la carpeta (R3). Alternativa: solo la página
  evaluada, como las marcas y los números; es más coherente con ellos, pero en carpetas de más de 100
  archivos hay que repetirla.
- **D2. Formato en el resumen.** Propuesta: mostrarlo siempre, también con «Según el nombre», para ver antes
  de confirmar cómo quedará cada número.
- **D3. API.** Propuesta: añadir el campo opcional a la previsualización. Alternativa: solo web.

## 8. Aceptación en la instalación real

Con permiso para cada escritura, copia reciente y vista previa: una carpeta de tomos sin marcador en el
nombre; elegir «tomo en rústica», comprobar el resumen, vincular y ver el formato en la ficha de cada número.
Se informa PASS / FAIL / NOT RUN con cifras agregadas.

## 9. Observado y no incluido

Al leer el código parece que una publicación **elegida a mano** entre varias (H1) con un formato distinto del
firmado se omitiría al confirmar como `colision_de_edicion`. No está probado y esta historia no lo cambia; si
las pruebas lo confirman, se anota como defecto aparte.
