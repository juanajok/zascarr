# Especificación — BL-LECUX11: la rueda del ratón pasa página en «Pantalla» y «Doble»

> **Estado: APROBADA por el PO el 2026-12-03** con todas las propuestas de §6 (tanda 1 del
> benchmark de YACReader). Siguiente paso: pruebas en rojo (SDD + TDD, CLAUDE.md §9).
> **Base contrastada:** `origin/main` `d9a0d030` (2026-12-03), rama `feat/lecux11-rueda`.
> **Tarjeta:** [#1379](https://github.com/juanajok/zascarr/issues/1379). **Origen:** idea V5 de
> [`benchmark-yacreader-2026-12-02.md`](benchmark-yacreader-2026-12-02.md) §4.2.

## 0. Resumen

En escritorio, con la página ajustada (zoom 1×), la rueda no hace nada en «Pantalla» ni en
«Doble» (`lector.js:617-628`: solo amplía con Ctrl o desplaza la imagen ampliada). Se propone
que pase página. La WebUI de YACReader acumula ≥ 50 px de `deltaY` y espera 250 ms entre pasos;
se adapta ese contrato sin copiar código.

## 1. Alcance

**Entra:** el oyente `wheel` de `#lector-lienzo` en `lector.js`, el texto de «Cómo leer» y las
pruebas.
**No entra:** «Ancho» (la rueda sigue desplazando la página de forma nativa), el zoom con Ctrl y
el desplazamiento de la imagen ampliada (sin cambios), el gesto horizontal del panel táctil.

## 2. Contrato

Para cada evento `wheel` sobre el lienzo, en este orden:

1. Ctrl/Meta → zoom (como hoy).
2. `zoom > 1` → desplaza la imagen (como hoy).
3. Modo «Ancho» o página de fin abierta → no se intercepta (nativo).
4. Modo «Pantalla» o «Doble» con zoom 1×:
   - `preventDefault()`.
   - `deltaY` se normaliza a píxeles (`deltaMode` 1 = líneas × 16; 2 = páginas × alto del
     lienzo) y se **suma** a un acumulador; si cambia de signo, el acumulador reempieza.
   - Cuando `|acumulador| ≥ 50` y han pasado **≥ 250 ms** desde el último paso por rueda:
     `deltaY > 0` → avanzar; `< 0` → retroceder. El acumulador vuelve a 0.
   - El sentido de lectura (RTL) **no** cambia el significado: rueda abajo = siguiente página.
   - **En la última página, la rueda no abre la página de fin** (D-2): se queda en la última.
     En la primera, retroceder no hace nada (como `ir()`).

## 3. Requisitos (EARS)

- **R-1** CUANDO se gira la rueda hacia abajo ≥ 50 px acumulados en «Pantalla» o «Doble» con
  zoom 1×, el lector avanzará una vista.
- **R-2** CUANDO se gira hacia arriba ≥ 50 px, retrocederá una vista.
- **R-3** MIENTRAS no hayan pasado 250 ms desde el último paso por rueda, la rueda no pasará
  otra página (la inercia del panel táctil no salta varias).
- **R-4** SI el modo es «Ancho», hay zoom > 1, Ctrl/Meta o la página de fin está abierta,
  ENTONCES el comportamiento es el de hoy.
- **R-5** SI la vista contiene la última página, ENTONCES la rueda hacia abajo no hace nada.
- **R-6** El texto de «Cómo leer» menciona la rueda.

## 4. Criterios de aceptación

| CA | Dado | Cuando | Entonces |
|---|---|---|---|
| CA-1 | «Pantalla», pág. 3, zoom 1× | `deltaY` 100 | Pág. 4, evento cancelado |
| CA-2 | Igual | 5 eventos de 20 px seguidos | Una sola página (al pasar de 50) |
| CA-3 | Igual | 2 eventos de 100 px separados 100 ms | Una página; con 300 ms, dos |
| CA-4 | «Doble», vista 2+3 | Rueda abajo | Vista siguiente (4+5) |
| CA-5 | «Ancho» | Rueda abajo | Sin cambio de página, evento no cancelado |
| CA-6 | Zoom 2× | Rueda | Desplaza la imagen como hoy |
| CA-7 | Última página | Rueda abajo | Sigue en la última; la página de fin no se abre |
| CA-8 | RTL, pág. 3 | Rueda abajo | Pág. 4 |
| CA-9 | `deltaMode` = 1, `deltaY` = 3 | Rueda | Cuenta 48 px: no pasa; con 4 líneas, pasa |
| CA-10 | Regresión | Suite del lector | Verde |

## 5. Pruebas (`tests/test_lector_js.py`, reloj simulado)

`test_rueda_pasa_pagina_en_pantalla` (CA-1), `test_rueda_acumula_hasta_el_umbral` (CA-2),
`test_rueda_espera_entre_pasos` (CA-3), `test_rueda_en_doble_pasa_la_vista` (CA-4),
`test_rueda_en_ancho_es_nativa` (CA-5), `test_rueda_con_zoom_desplaza_la_imagen` (CA-6),
`test_rueda_no_abre_la_pagina_de_fin` (CA-7), `test_rueda_en_rtl_abajo_es_siguiente` (CA-8),
`test_rueda_normaliza_lineas_a_pixeles` (CA-9).
**Rojo esperado:** CA-1–CA-4 y CA-7–CA-9 fallan (hoy no pasa página); CA-5 y CA-6 ya pasan.

## 6. Decisiones para el PO

- **D-1 (propuesta: 50 px / 250 ms).** Los umbrales de la WebUI de YACReader; provisionales
  hasta probarlos con un ratón y un panel táctil reales.
- **D-2 (propuesta: no abre el fin).** La página de fin solo se abre con una intención clara
  (LEC3, decisión D); la inercia de un panel táctil no lo es. Se abre con flecha, botón o
  Espacio, como hoy.
- **D-3 (propuesta: rueda abajo = siguiente también en RTL).** La rueda es vertical; atarla al
  sentido confundiría.
- **D-4 (propuesta: P2).**

## 7. Datos que toca

Ninguno nuevo; cada paso guarda el progreso como cualquier `ir()`.

## 8. Seguridad

Sin superficie nueva. No toca §5.8.
