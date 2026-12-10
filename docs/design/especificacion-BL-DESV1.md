# Especificación BL-DESV1: «Desvincular» una publicación sin número no dice «#None»

**Estado:** aprobada por el PO el 2026-12-10 (D1 y D2 como se proponen). Origen: prueba en la Pi de BL-UX2 (2026-12-10).
Código de referencia: `main` en `6cfe2ae0`.

**Benchmark (§13 de CLAUDE.md):** no aplica (arreglo de texto; sin cambio de comportamiento ni de datos).

## Problema

En la Pi se vinculó un archivo como publicación sin número (BL-UX2, ADR 0016). Al abrir «Desvincular»
de ese archivo, la confirmación dice:

> El #None se queda en la serie, pero sin archivo: aparecerá entre los números que te faltan.

Dos fallos en la misma frase (`_desvinculacion_panel.html:71-72`):

1. **«#None».** La plantilla pinta `#{{ p.numero.numero }}` sin mirar si hay número; `issue_number` es
   `None` en una publicación sin número. Lo mismo en la variante «con N archivos más» (línea 72).
2. **«aparecerá entre los números que te faltan» es falso para ella.** Los huecos de la ficha
   (`services/series.py::huecos_de_serie` → `compute_missing_issues(total_issues, poseídos)`) son los
   enteros de 1 al total que no tienes. Una publicación sin número **nunca** entra ahí: sin archivo,
   sigue en la ficha bajo «Sin número», y nada más. En una serie de tomo único, quedarse sin archivo
   deja la serie como «no se puede calcular» («sin publicación con archivo disponible»), tampoco como
   un número que falta.

BL-UX2 hace que ahora se llegue más a esta pantalla.

## Barrido de otros `#{{ … numero }}` en la desvinculación

| Sitio | ¿Puede pintar `None`? |
|---|---|
| `_desvinculacion_panel.html:32` (resultado) | No: `{% if r.numero %}`. |
| `_desvinculacion_panel.html:56` («Vinculado a») | No: `{% if p.numero.numero %}`. Pero sin número queda solo el título de la serie: ver R2. |
| `_desvinculacion_panel.html:71-72` («Qué pasará») | **Sí** (el fallo). |
| `_desvinculacion_panel.html:73-74` (lecturas y deseos: «de este número», «si el número se queda sin archivo») | No pinta `None`, pero habla de «número» de algo que no lo tiene: ver R3. |
| `_desvinculacion_lote_panel.html:68` | No: `{% if e.numero %}`. |
| `_retirada_panel.html:107` | No: ya dice «Sin número». |

## Reglas

Se considera **sin número** el número cuyo `issue_number` es `None`, vacío o solo espacios. El servicio
(`DesvinculacionDeArchivo._numero_afectado`) lo entrega ya normalizado a `None` y añade el **título de la
publicación** (`Issue.title`, `None` si no tiene o está vacío) a `NumeroAfectado` (campo nuevo `titulo`).
Para un número con número, nada cambia.

**R1. Viñeta «Qué pasará», sin número.** (Vocabulario: «publicación sin número», el de ADR 0016 y el de la
ficha de la serie, `series_detail.html:204`; ver D1.)

| Caso | Texto exacto |
|---|---|
| Se queda sin archivos, con título | La publicación sin número «Alfa» se queda en la serie, pero sin archivo. |
| Se queda sin archivos, sin título | La publicación sin número se queda en la serie, pero sin archivo. |
| Le quedan N archivos, con título | La publicación sin número «Alfa» se queda en la serie con N archivo(s) más, que no cambian. |
| Le quedan N archivos, sin título | La publicación sin número se queda en la serie con N archivo(s) más, que no cambian. |

Sin «aparecerá entre los números que te faltan» (no es verdad, ver Problema 2).

**R2. «Vinculado a», sin número.** `{{ serie }} · Sin número · «Alfa»` (o `{{ serie }} · Sin número`
sin título), como el chip de la ficha («Sin número · título»). Con número no cambia (`Serie · #12`).

**R3. Lecturas y deseos, sin número.** «de este número» → «de esta publicación»; «si el número se queda
sin archivo» → «si la publicación se queda sin archivo». Con número no cambia.

**R4. Con número, todo igual.** Las frases de hoy («El #12 se queda en la serie, pero sin archivo:
aparecerá entre los números que te faltan.», etc.) no cambian (ver D2).

**R5. Ningún texto de la desvinculación pinta «None»** ni `#` sin número detrás.

## Pruebas (en rojo antes del arreglo)

En `tests/test_desvinculacion_ui_pg.py` (Postgres real, GET `/ui/series/{id}/archivos/{file_id}/deshacer`),
con una publicación sin número creada como la deja BL-UX2 (`issue_number NULL`, `title` «Alfa»):

1. `test_desvincular_sin_numero_no_pinta_none` — ni «None» ni «#None» ni «# » en el texto visible; dice
   «La publicación sin número «Alfa» se queda en la serie, pero sin archivo.» (R1, R5).
2. `test_desvincular_sin_numero_no_promete_aparecer_entre_los_que_faltan` — no aparece «números que te
   faltan» (R1).
3. `test_desvincular_sin_numero_y_sin_titulo_no_deja_comillas_vacias` — sin título: «La publicación sin
   número se queda en la serie, pero sin archivo.» y sin ««»» (R1).
4. `test_desvincular_sin_numero_con_otro_archivo_dice_cuantos_quedan` — «La publicación sin número «The
   Fall» se queda en la serie con 1 archivo más, que no cambian.» (R1).
5. `test_desvincular_numero_vacio_se_trata_como_sin_numero` — `issue_number = ''`: mismo texto que 1 (R1).
6. `test_desvincular_sin_numero_vinculado_a_dice_sin_numero` — «Vinculado a» lleva «Sin número · «The
   Fall»» (R2).
7. `test_desvincular_sin_numero_lecturas_y_deseos_hablan_de_la_publicacion` — con una lectura y un deseo
   abierto: «de esta publicación», «si la publicación se queda sin archivo», y no «de este número» (R3).
8. Las de hoy con número (`test_la_vineta_del_numero_depende_de_si_se_queda_sin_archivos`,
   `test_enseña_lo_que_pasara_sin_escribir_nada`) siguen pasando sin cambios (R4).

## Decisiones para el PO

- **D1. Cómo se llama.** Propuesta: «publicación sin número» (ADR 0016; ya en la ficha de la
  serie). Tensión: el glosario §14.1 reserva «publicación» a correspondencias y a la fecha de la
  ficha; si se aprueba, se añade a la fila **publicación** el contexto «publicación sin número (ADR 0016)»,
  que ya existe en la ficha. Alternativa: «El tebeo sin número «Alfa»» (como el botón «Ver tebeo» de
  la ficha), que no toca el glosario pero mezcla objeto y unidad bibliográfica.
- **D2. Mismo fallo con número, fuera de alcance.** «aparecerá entre los números que te faltan» tampoco es
  verdad para un número con número que no cuenta en los huecos: decimales o especiales («12.5»,
  «Annual 1»), series sin total conocido o cuyo total no son grapas, tomo único y series marcadas «no la
  voy a completar». Propuesta: dejarlo para una historia aparte (habría que preguntar a `huecos_de_serie`
  si el número cuenta) y no mezclarla con este arreglo de texto.
