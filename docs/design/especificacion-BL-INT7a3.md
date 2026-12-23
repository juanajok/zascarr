# Especificación BL-INT7a.3 — «de M» sin primer número no es siempre un total (hallazgo H-11)

> **Estado: BORRADOR para revisión del PO (2026-12-23).** Corrección mínima de `core/numeracion.py` (7a), pedida por el PO.
> Sin cambios en `parse_comic_filename`, matcher, importador ni E4. Nombres sintéticos; de la biblioteca, solo recuentos.
> **Origen:** [`especificacion-BL-INT7b.md`](especificacion-BL-INT7b.md) §14 (H-11), §14.1 y Q-16.

## 1. Problema

`_RE_N_DE_M` admite que falte el primer número para reconocer `Zorvak 01 (de 05)`. Por eso `Zorvak 70 The Spirit of 2000` da una entrega con
«total 2000», y el año del título deja de verse como año.

## 2. Casos legítimos revisados antes de tocar nada

Medición de solo lectura sobre los 6.182 nombres ya guardados. Entregas `D11-N-DE-M`:

| Forma | Archivos | ¿Legítima? |
|---|---:|---|
| Con primer número (`6 de 9`, `(2de4)`) | 70 | sí; no se toca |
| Sin primer número, `Zorvak 01 (de 05)` | 5 | sí |
| Sin primer número, `Zorvak #1(de2)` | 2 | sí |
| Sin primer número, `… The Spirit of 2000` | 2 | **no** |

§14.1 de 7b contaba 5 legítimas y 72 con primer número. El recuento correcto es 7 y 70: las dos `#1(de2)` estaban mal clasificadas. Las siete
van justo detrás de un paréntesis de apertura, así que la corrección propuesta las respeta.

## 3. Contrato

Sin primer número, «de M» / «of M» es `entrega` **solo si** va justo tras `(` o `[` (se admiten espacios) **y** M no es un año (1900-2099). Si no:

| M | Lectura nueva | Ejemplo |
|---|---|---|
| es un año | la que ya da 7a a cualquier año: `anio`, o `anio-en-titulo` si va antes del número | `Zorvak 70 The Spirit of 2000`, `Zorvak (de 2000)` |
| no es un año | `candidato`, `sin_atribuir`, regla `CAND-DE-M`, literal solo la cifra | `Zorvak de 6`, `Zorvak 70 La noche de 12` |

- **Q-16, opción recomendada:** la cifra que no es un año queda sin atribuir. No se afirma ni un total ni un número. **Pendiente de que el PO la
  confirme.** No hay ningún archivo así en la biblioteca.
- La cifra queda reservada, como hoy: ninguna fase posterior la convierte en número escrito ni en numeración secundaria.
- Con primer número nada cambia, tampoco `Zorvak 3 de 2000`, que sigue siendo una entrega (límite conocido; ningún archivo así).
- El `70` de `Zorvak 70 The Spirit of 2000` sigue descartado por su forma. Recuperarlo es tarea de 7b.

## 4. Pruebas

| Id | Prueba | Aserción |
|---|---|---|
| C-A3-01 | `test_a3_de_anio_en_titulo_es_anio` | sin entrega; `2000` es `anio`; el `70` no cambia |
| C-A3-02 | `test_a3_total_entre_parentesis_se_conserva` | `(de 05)`, `(de2)`, `[de 05]`, `( de 5)`: misma entrega y mismo número que antes |
| C-A3-03 | `test_a3_con_primer_numero_no_cambia` | `3 of 12`, `(2de4)`, `Tomo 3 de 5`, `3 de 2000` |
| C-A3-04 | `test_a3_un_anio_nunca_es_total_sin_primer_numero` | `(de 2000)`, `#5 (de 1998)` |
| C-A3-05 | `test_a3_cifra_que_no_es_anio_queda_sin_atribuir` | Q-16: `candidato` `CAND-DE-M`; ni entrega ni número escrito |
| C-A3-06 | `test_a3_no_desplaza_al_numero_escrito` | `La noche de 12 #5` y `La noche de 12 05` siguen dando 5 |
| C-A3-07 | `test_a3_anio_del_titulo_antes_del_numero` | `La sombra de 2000 #5`: `anio-en-titulo`, número 5 |
| C-A3-08 | `test_a3_7b_no_elige_el_anio_ni_pierde_numeros` | 7b: el año del parser queda protegido (`C-anio`); `Zorvak de 6` sigue indeterminada y conserva el 6 |

**Aceptación al medir:** en los 6.182 nombres cambian solo los 2 defectuosos, y ninguna resolución de 7b elige otro número.

## 5. Medición (2026-12-23)

Mismos 6.182 nombres, antes y después. Solo lectura, en local.

| | Resultado |
|---|---|
| Nombres cuya observación de 7a cambia | 2, los defectuosos: `2000` pasa de total a año |
| Entregas legítimas que cambian | 0 de 77 |
| Resoluciones de 7b | mismos totales (5.066 `unica`, 179 `preferida`, 937 `indeterminada`); ningún número elegido cambia |
| Muestra de 68 | igual: 43 coincidentes, 0 discrepantes, 1 sin el número entre las alternativas |
| Archivos con `CAND-DE-M` | 0 |

**Lo que no arregla:** en esos 2 archivos el número real (el `70` del ejemplo) sigue descartado por su forma. Antes 7b ofrecía el 2000 como
alternativa, que era falsa; ahora no ofrece ningún número. El parser vigente sigue dando 2000: esta corrección no lo toca.
