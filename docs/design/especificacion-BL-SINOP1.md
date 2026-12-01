# BL-SINOP1 — La sinopsis de una serie se guarda como texto, no como HTML

> **Estado:** aprobada por el PO el 2026-12-01 con las propuestas D1–D4 (C18 incluido).
> **Enmienda del mismo día, aprobada por el PO:** «Completar datos» de un **número** (C19). La
> primera versión solo nombraba la consolidación de números (D4) y dejaba fuera esta vía.
> **Hecha:** fusionada en #1353 (`868cb8f8`) y **aceptada en la Pi el 2026-12-01** (resultado al
> final de §7). Tarjeta: [#1354](https://github.com/juanajok/zascarr/issues/1354).
> **Corrección del 2026-12-01 (BL-SINOP2):** D4 y C18 solo cubrieron el adaptador de Comic Vine; la
> consolidación de números desde Fandom seguía guardando entidades y se cerró en
> [BL-SINOP2](especificacion-BL-SINOP2.md).
> **Base:** `main` en `aaae447c`. **Antecedente:** [#1186](https://github.com/juanajok/zascarr/issues/1186)
> (F4a) y su lote L1 en [`calidad-dato-2026-11-20.md`](calidad-dato-2026-11-20.md).

## 1. Problema

El coleccionista abre «Editar la ficha» y ve la sinopsis llena de `<p>` y de enlaces a Comic Vine.
Caso real: una serie de la biblioteca con 13.083 caracteres de HTML. La ficha lo disimula porque
limpia al pintar; «Editar la ficha», la API y OPDS entregan lo guardado.

#1186 limpió lo que escribe el enriquecimiento automático (`enricher.py`) y L1 limpió lo ya
guardado **de los números**. Las series quedaron fuera y hay más vías de escritura.

### 1.1 Vías que escriben la sinopsis de una serie

| Vía | Hoy | Evidencia |
|---|---|---|
| Enriquecimiento automático (`enricher.py`) | Limpia | Código |
| Consolidación de fuentes (`normalizadores.py` → `aplicador.py`) | Guarda HTML | Reproducido el normalizador; la escritura, leída |
| Alta desde Descubrir (`tokens_revision.candidata_firmable` → `alta_serie.py`) | Firma HTML | Reproducida la firma; la escritura, leída |
| Relleno de huecos (`relleno_huecos.aplicar_relleno`) | Guarda HTML | Reproducido |
| Completar datos con confirmación (`enriquecimiento_plan.py`) | Propone y guarda lo que da la fuente, sin limpiar | Leído |
| El mismo plan, sinopsis de cada **número** (`construir_campos_issue`) | Propone HTML y guarda lo propuesto | Reproducida la propuesta; la escritura, leída |
| «Editar la ficha» y `PATCH`/`POST /api/series` | Guarda lo que escribe la persona o el cliente | Leído |

La reproducción usa HTML inventado, sin red ni base de datos.

### 1.2 Dos efectos que condicionan la solución

- **El alta recorta a 1.000 caracteres antes de limpiar.** Con una etiqueta larga al principio, el
  recorte la parte y al limpiar no queda texto (reproducido: resultado vacío). Hay que limpiar
  **antes** de recortar.
- **`texto_plano` no se puede aplicar a cualquier texto.** Une los párrafos en uno y convierte
  `A <3 B` en `A` (reproducido). Solo se aplica a un texto que cumple el criterio de HTML de F4a
  (`parece_html`): entidades conocidas o etiquetas.

No se ha contado cuántas series de la instalación real están afectadas.

## 2. Reglas

- **R1. Una sola función.** `sinopsis_de_fuente(valor) -> str | None`, en `utils/texto_html.py`:
  - sin valor, o solo espacios → `None`;
  - sin HTML según el criterio de F4a → el mismo texto, sin los espacios de los extremos
    (conserva párrafos y signos);
  - con HTML → `texto_plano(valor)`, o `None` si no queda texto.

  El criterio de F4a pasa a vivir junto a la función y `services/limpiar_sinopsis.py` lo importa:
  no hay dos patrones.
- **R2. Todo texto que viene de una fuente pasa por R1** antes de comparar, recortar, firmar o
  guardar: consolidación (normalizadores), candidata firmable (antes del recorte a 1.000), relleno
  de huecos (antes de su recorte) y el plan de «Completar datos» (antes de decidir si añade,
  conserva o propone sustituir), tanto para la sinopsis de la serie como para la de cada número.
  El enriquecimiento automático pasa a usar la misma función en las series.
- **R3. El alta limpia también al guardar**, para cubrir un permiso firmado antes de actualizar.
- **R4. Lo que escribe una persona no se toca:** «Editar la ficha» y la API guardan lo recibido.
- **R5. Limpieza de lo ya guardado, a demanda.** El comando existente admite `--series`:

  ```
  python -m zascarr.cli.limpiar_sinopsis --series
  python -m zascarr.cli.limpiar_sinopsis --series --apply --limite 100
  ```

  - Sin `--apply` no escribe: cuenta pendientes, protegidas y manuales y enseña una muestra.
  - Sin `--series` el comando hace exactamente lo de hoy (números).
  - `--apply` trata como mucho `--limite` filas, en una transacción.
  - **Protegida:** `locked_fields` contiene `description`. **Manual:** `metadata_source = 'manual'`
    o `metadata.manual.description`. Ninguna se cambia.
  - El original se guarda en `series.metadata["sinopsis_original"]`; si ya existe, no se pisa.
  - El `UPDATE` exige que la sinopsis siga siendo la leída y que la fila siga sin protección.
  - Repetirlo no reescribe nada. No cambia identidad, volumen, bloqueos ni archivos. La fecha de
    actualización de la fila sí cambia.
  - Ni la actualización ni el arranque lo ejecutan. No hay migración.

## 3. Salidas y errores

- **Textos visibles en la web:** ninguno nuevo.
- **Salida del comando:** la de L1; con `--series` dice «Sinopsis de series con HTML pendientes: N.
  Protegidas: N; manuales: N.» y cada línea de muestra lleva `series_id` (también en `--json`).
- **Errores:** los de L1 (`--limite` menor que 1 o `--muestra` negativo → código 2).
- **Datos que toca:** `series.description` y `series.metadata.sinopsis_original` (solo `--apply`).
  R2 y R3 cambian lo que se escribe a partir de ahora, no filas existentes.
- **Límite aceptado:** una vista previa de «Completar datos» firmada antes de actualizar aplica el
  texto que se enseñó, aunque lleve HTML, mientras no caduque. Lo limpia después el comando de R5
  (series) o el de L1 (números), si la fila no está protegida ni es manual.
- **Efecto secundario aceptado:** un plan de consolidación abierto durante la actualización puede
  salir como caducado una vez, porque cambia el valor propuesto.

## 4. Pruebas (una por criterio)

| # | Criterio | Prueba |
|---|---|---|
| C1 | R1 limpia etiquetas y entidades | `test_sinopsis_de_fuente_limpia_etiquetas_y_entidades` |
| C2 | R1 no altera texto plano con párrafos, `<`, `>` o `<3` | `test_sinopsis_de_fuente_no_toca_texto_plano` |
| C3 | R1 devuelve `None` si no queda texto | `test_sinopsis_de_fuente_sin_texto_es_none` |
| C4 | Consolidación: el candidato de cada fuente sale limpio | `test_consolidacion_propone_sinopsis_limpia` |
| C5 | Alta: la candidata se firma limpia | `test_candidata_firma_sinopsis_limpia` |
| C6 | Alta: se limpia antes de recortar a 1.000 | `test_candidata_limpia_antes_de_recortar` |
| C7 | Alta: un permiso con HTML se guarda limpio | `test_alta_con_permiso_antiguo_guarda_texto` |
| C8 | Relleno de huecos guarda texto | `test_relleno_guarda_sinopsis_limpia` |
| C9 | «Completar datos»: HTML equivalente a lo guardado es «se conserva» | `test_plan_compara_sinopsis_limpia` |
| C10 | R4: la edición a mano guarda lo escrito | `test_edicion_manual_no_limpia` |
| C11 | Vista previa con `--series` no escribe y cuenta los tres grupos | `test_series_vista_previa_no_escribe` (Postgres) |
| C12 | `--apply` limpia y guarda el original | `test_series_aplicar_guarda_original` (Postgres) |
| C13 | Protegidas y manuales no cambian (las tres señales) | `test_series_respeta_protegidas_y_manuales` (Postgres) |
| C14 | La segunda pasada no reescribe ni pisa el original | `test_series_es_idempotente` (Postgres) |
| C15 | Una sinopsis cambiada o protegida entre la lectura y el `UPDATE` no se pisa | `test_series_no_pisa_cambio_concurrente` (Postgres) |
| C16 | Se respeta `--limite` | `test_series_respeta_limite` (Postgres) |
| C17 | Sin `--series`, los números como antes y ninguna serie cambia | `test_sin_series_solo_numeros` (Postgres) |
| C18 | La consolidación de números guarda texto (D4) | `test_consolidacion_de_numero_guarda_texto` |
| C19 | «Completar datos» de un número propone texto: HTML equivalente a lo guardado es «se conserva» y, si no hay sinopsis, se añade limpia | `test_plan_de_numero_propone_sinopsis_limpia` |

C1, C4–C9, C18 y C19 deben fallar antes de implementar. C2, C3, C10 y C17 protegen comportamiento y pueden
nacer en verde, salvo por la función o la opción que aún no existen.

## 5. Decisiones para el PO

| # | Decisión | Propuesta | Alternativa y coste |
|---|---|---|---|
| D1 | HTML pegado a mano en «Editar la ficha» | No tocarlo (R4) | Limpiarlo al guardar: cambiaría sin avisar lo que escribió la persona |
| D2 | Cómo se limpia lo guardado | Comando, como L1 | Botón en la web con vista previa: más cómodo para quien no abre terminales; pantalla, textos y pruebas aparte |
| D3 | Párrafos | Como hoy en el enriquecimiento y en L1: un solo párrafo; el original queda guardado | Conservar párrafos: función nueva y criterio distinto del de los números |
| D4 | La consolidación de **números** (`adaptadores_issue.py` → `aplicador_issue.py`) tampoco limpia (leído, no reproducido), así que puede volver a ensuciar lo que arregló L1 | Incluirla, con prueba `test_consolidacion_de_numero_guarda_texto` (C18) | Dejarla para otra historia |

## 6. Fuera de alcance

- La descripción de las sagas (`StoryArc`), que también se guarda como llega (leído).
- La copia acotada de la ficha de la fuente que la consolidación conserva como evidencia.
- El comprobador del límite de 10.000 caracteres del formulario de un número.

**Benchmark (CLAUDE.md §13):** no se han consultado referencias externas. Se propone construir
sobre lo propio (#1186 y L1) por ser el cierre de un defecto ya diagnosticado. Si el PO quiere la
ficha comparativa antes, se hace antes de programar.

## 7. Aceptación en la Pi (después de desplegar)

1. Vista previa con `--series` (solo lectura): anotar pendientes, protegidas y manuales.
2. Con autorización del PO, y con una copia de seguridad reciente, aplicar por lotes.
3. Comprobar: pendientes a 0; protegidas y manuales sin cambios; una ficha limpiada se edita y no
   muestra etiquetas.

Cada comando se enseña antes de ejecutarlo. El paso 2 **escribe** en la base de datos y necesita
un permiso aparte del de lectura.

**Resultado (2026-12-01, con #1353 desplegada en la Pi).** La ayuda del comando desplegado muestra
`--series`. Antes de aplicar, el PO confirmó que había hecho una copia de seguridad (no se comprobó
aparte) y autorizó la escritura.

| Criterio | Resultado |
|---|---|
| Vista previa con `--series` | **PASS**: 38 pendientes, 0 protegidas, 0 manuales; sin escribir |
| Aplicar por lotes | **PASS**: un lote; 38 leídas, 38 limpiadas, 0 sin cambio, 0 cambiadas por otro proceso |
| Pendientes después | **PASS**: 0 |
| Una ficha limpiada en «Editar la ficha», sin guardar | **PASS**: 0 etiquetas o entidades; de 13.083 a 5.754 caracteres, en un párrafo (D3); el volumen declarado se conserva |
| Protegidas y manuales sin cambios | **NOT RUN** en la Pi (no había ninguna); lo cubre C13 |
| Vías de entrada nuevas (alta, consolidación, relleno, «Completar datos») con una fuente real | **NOT RUN** en la Pi; las cubren sus pruebas |

La ficha comprobada se comparó por formato y longitud, no frase por frase con el original.
