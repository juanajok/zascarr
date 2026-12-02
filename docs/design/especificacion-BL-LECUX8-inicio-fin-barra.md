# Especificación — BL-LECUX8: Inicio y Fin con el foco en la barra del lector

> **Estado: APROBADA por el PO el 2026-12-02**, con las cuatro propuestas de §6 (D-1 Inicio/Fin
> atraviesan la barra con las excepciones de las flechas, D-2 Espacio sin cambios, D-3 asa fuera de
> alcance, D-4 P2). Siguiente paso: pruebas en rojo (SDD + TDD, CLAUDE.md §9).
> **Base contrastada:** `origin/main` `ac3b1497` (2026-12-02), rama `fix/lecux8-inicio-fin`.
> **Origen:** verificación manual de BL-LECUX7 (#1364, PR #1365) el 2026-12-02: desde la página 4,
> con el foco en «Opciones», Fin no hizo nada y la siguiente ← llevó a 2–3.
> **Tarjeta:** [#1370](https://github.com/juanajok/zascarr/issues/1370) (BL-LECUX8, épica BL-LECUX #1067).
> **Notación:** requisitos EARS en español (CUANDO, MIENTRAS, SI/ENTONCES); criterios
> Given/When/Then; pruebas con nombre en español.
> **Benchmark (CLAUDE.md §13):** no aplica; es un arreglo de teclado acotado, sin modelo de datos,
> ficheros, seguridad ni ciclo de búsqueda.

---

## 0. Resumen

En el lector, las teclas **Inicio** y **Fin** llevan a la primera y a la última página. Hoy solo
funcionan con el foco en la zona de lectura, en las flechas laterales o en el cuerpo; con el foco
en cualquier control de la barra superior («Opciones», «Volver al número», un modo del menú…) se
ignoran en silencio, mientras que las flechas y AvPág/RePág sí pasan de página desde ahí
(regla UATP-09 P1). El arreglo da a Inicio y Fin el mismo trato que a esas teclas, con las mismas
excepciones para los controles que las usan de forma nativa.

## 1. Alcance

### 1.1 Entra

- `src/zascarr/static/lector.js`, manejador `keydown` de `document` (hoy `:812-829`): la lista de
  teclas que atraviesan la barra.
- Pruebas en `tests/test_lector_js.py`.

### 1.2 No entra

- **Espacio** con el foco en la barra: sigue activando el botón enfocado (comportamiento nativo).
- La **página de fin** (FR-20 / AC-15 de BL-LEC-fin): allí Inicio y Fin siguen sin hacer nada.
- El **asa** (`#lector-asa`), que está fuera de la barra: con el foco en ella tampoco funcionan las
  flechas. Se anota como observación (§6, D-3), no se cambia aquí.
- Endpoints, BD, plantillas, textos visibles y CSS: sin cambios.

## 2. Comportamiento actual (en `ac3b1497`)

```text
enBarra        = foco dentro de #lector-barra (incluye el menú «Opciones», que cuelga de ella)
controlDeTexto = foco en input, select, textarea o summary
teclaDePagina  = ArrowLeft | ArrowRight | PageUp | PageDown
si el foco no está en el lienzo, ni en una flecha lateral, ni en el body,
   y NO (enBarra y no controlDeTexto y teclaDePagina)  → return (la tecla no se toca)
```

Home y End no están en `teclaDePagina`, así que con el foco en la barra caen en el `return`.
El navegador tampoco hace nada útil con ellas: la página del lector no se desplaza y un botón o un
enlace no tienen uso nativo de esas teclas. Resultado: la tecla «se pierde».

Excepciones que ya existen y se mantienen: en `input[type=range]` (brillo, contraste) Inicio y Fin
llevan el control a su mínimo y su máximo de forma nativa; en los `checkbox`, el `summary` «Cómo
leer» y cualquier campo de texto, la tecla se deja al navegador.

## 3. Requisitos (EARS)

- **R-1** CUANDO el foco está en un elemento de la barra que no es control de texto y se pulsa
  **Inicio**, el lector irá a la página 1 (`ir(1)`) y evitará la acción por defecto.
- **R-2** CUANDO el foco está en un elemento de la barra que no es control de texto y se pulsa
  **Fin**, el lector irá a la última página (`ir(total)`) y evitará la acción por defecto.
- **R-3** R-1 y R-2 valen también con el menú «Opciones» abierto y el foco en uno de sus botones;
  el menú no se cierra (igual que hoy con las flechas).
- **R-4** SI el foco está en un control de texto (`input`, `select`, `textarea`, `summary`),
  ENTONCES Inicio y Fin no se interceptan (no se llama a `preventDefault` ni cambia la página).
- **R-5** Espacio con el foco en la barra no cambia de página ni se intercepta.
- **R-6** Con la página de fin abierta, Inicio y Fin siguen sin actuar (sin cambios).
- **R-7** En modo «Doble», `ir(1)` e `ir(total)` muestran la vista que contiene esa página
  (BL-LECUX7); no hay lógica nueva de maquetación.
- **R-8** El sentido (`ltr`/`rtl`) no afecta a Inicio y Fin: Inicio es siempre la página 1.

## 4. Criterios de aceptación

| CA | Dado | Cuando | Entonces |
|---|---|---|---|
| **CA-1** | Lector en «Pantalla», página 3 de 6, foco en «Opciones» | Inicio | Página 1; `preventDefault` llamado |
| **CA-2** | Igual, página 3 de 6 | Fin | Página 6 |
| **CA-3** | Foco en «← Volver al número» (enlace de la barra), página 3 | Fin | Página 6; no se navega |
| **CA-4** | Menú «Opciones» abierto, foco en «Doble página» | Inicio | Página 1; el menú sigue abierto |
| **CA-5** | Modo «Doble», 10 páginas, foco en «Opciones», en la vista 4–5 | Fin, después Inicio | Vista que contiene la 10; después la 1 |
| **CA-6** | Foco en el control de brillo (`input[type=range]`) | Inicio / Fin | No se interceptan; la página no cambia |
| **CA-7** | Foco en el `summary` «Cómo leer» | Fin | No se intercepta; la página no cambia |
| **CA-8** | Foco en «Opciones», página 3 | Espacio | La página no cambia; no se intercepta |
| **CA-9** | Sentido `rtl`, foco en «Opciones», página 3 de 6 | Inicio | Página 1 |
| **CA-10** | Regresión: lo que ya funcionaba | Flechas en la barra, Inicio/Fin en el lienzo, AC-15 en la página de fin | Sin cambios (las pruebas existentes siguen en verde) |

## 5. Pruebas

En `tests/test_lector_js.py`, sobre el arnés de teclado existente (`teclado = run(true)`, helper
`tecla(key, target)` y la barra simulada con `parent = lector-barra`).

| Prueba | CA |
|---|---|
| `test_inicio_y_fin_con_foco_en_la_barra_cambian_de_pagina` (regresión nombrada por el mecanismo) | CA-1, CA-2 |
| `test_fin_con_foco_en_el_enlace_volver_va_a_la_ultima` | CA-3 |
| `test_inicio_con_el_menu_abierto_no_lo_cierra` | CA-4 |
| `test_inicio_y_fin_en_la_barra_respetan_la_vista_doble` | CA-5 |
| `test_inicio_y_fin_en_un_deslizador_son_nativos` | CA-6 |
| `test_fin_en_el_resumen_de_ayuda_es_nativo` | CA-7 |
| `test_espacio_en_la_barra_activa_el_boton_y_no_pasa_pagina` | CA-8 |
| `test_inicio_en_la_barra_con_sentido_rtl_va_a_la_primera` | CA-9 |
| Suite existente de `test_lector_js.py` y `test_lector.py` | CA-10 |

### 5.1 Rojo esperado

CA-1–CA-5 y CA-9 fallan hoy porque la página no cambia (la tecla cae en el `return` del filtro).
CA-6–CA-8 y CA-10 pasan ya en rojo: fijan que el arreglo no rompe las excepciones.

### 5.2 Implementación prevista (orientativa)

Añadir `Home` y `End` a la condición de teclas que atraviesan la barra (renombrando
`teclaDePagina` a algo como `teclaDeNavegacion`) y actualizar el comentario UATP-09. Una línea de
lógica; sin cambios en las ramas que ejecutan `ir(1)` / `ir(total)`.

### 5.3 Verificación manual (después del verde)

En la app real, con teclado: Tab hasta «Opciones», Fin → última página; abrir el menú, Tab hasta
un modo, Inicio → página 1 con el menú abierto; en el control de brillo, Inicio/Fin mueven el
deslizador y no la página. Chromium y Firefox.

## 6. Decisiones para el PO

- **D-1 (propuesta: sí).** Inicio y Fin atraviesan la barra **con las mismas excepciones que las
  flechas** (controles de texto, deslizadores, desplegables, `summary`). Alternativa descartada:
  que no actúen con el menú «Opciones» abierto; sería una regla distinta para teclas hermanas.
- **D-2 (propuesta: no se toca).** Espacio sigue activando el botón enfocado de la barra.
- **D-3 (propuesta: fuera de alcance).** El asa (`#lector-asa`) no deja pasar ninguna tecla de
  navegación (tampoco las flechas). Si se quiere cambiar, tarjeta aparte.
- **D-4 (propuesta: P2).** Prioridad P2: no bloquea la lectura (las flechas funcionan), pero da
  una lectura falsa y afecta a quien lee solo con teclado.

## 7. Datos que toca

Ninguno: sin endpoints, BD, progreso guardado ni textos. Solo el filtro de teclas de `lector.js`.

## 8. Seguridad

Sin superficie nueva: no hay entradas de usuario, peticiones ni almacenamiento. No toca
`services/seguridad.py`, `web/ajustes.py` ni `services/reautenticacion.py` (CLAUDE.md §5.8).
