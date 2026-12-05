# Especificación — BL-LECUX13: título completo del número en la pestaña

> **Estado: APROBADA por el PO el 2026-12-03** con todas las propuestas de §6 (tanda 1 del
> benchmark de YACReader). Siguiente paso: pruebas en rojo (SDD + TDD, CLAUDE.md §9).
> **Base contrastada:** `origin/main` `d9a0d030` (2026-12-03), rama `feat/lecux13-titulo`.
> **Tarjeta:** [#1381](https://github.com/juanajok/zascarr/issues/1381). **Origen:** idea V7 de
> [`benchmark-yacreader-2026-12-02.md`](benchmark-yacreader-2026-12-02.md) §4.2.

## 0. Resumen

`lector.html:2` pone `Leer — {serie}`. Con dos números de la misma serie abiertos, o en el
historial del navegador, no se distinguen. YACReader 10.6.0 muestra serie, volumen, número y
título. Se adopta con el vocabulario del glosario (§14: «#12», «vol. 2»).

## 1. Alcance

**Entra:** el bloque `title` de `lector.html` y una prueba.
**No entra:** el `h1`/identidad visible de la barra (ya muestra serie y número), el resto de
pantallas.

## 2. Contrato

Formato: `Leer — {serie}[ vol. {V}][ #{número}]`, donde:

- `{serie}` es `serie.title` tal cual.
- `vol. {V}` aparece solo si `serie.volume` tiene valor **y** el título no lleva ya el volumen
  (`core.volumen.volumen_explicito` desde el título); así «Batman Vol 2» no sale «Batman Vol 2
  vol. 2».
- `#{número}` aparece si `numero.issue_number` tiene valor.
- Sin serie (estado de error): `Leer — ZascArr`, como hoy.

Ejemplos: «Leer — Mortadelo y Filemón #123», «Leer — Batman vol. 2 #12», «Leer — Batman Vol 2
#12», «Leer — Akira».

## 3. Requisitos (EARS)

- **R-1** El título de la pestaña del lector incluirá el número cuando lo haya.
- **R-2** CUANDO la serie tiene volumen y su título no lo menciona, se añadirá «vol. V».
- **R-3** El texto se escapa como cualquier variable de plantilla (autoescape de Jinja).

## 4. Criterios de aceptación

| CA | Dado | Entonces |
|---|---|---|
| CA-1 | Serie «Mortadelo y Filemón», número «123», sin volumen | `<title>Leer — Mortadelo y Filemón #123</title>` |
| CA-2 | Serie «Batman», volumen 2, número «12» | `Leer — Batman vol. 2 #12` |
| CA-3 | Serie «Batman Vol 2», volumen 2, número «12» | `Leer — Batman Vol 2 #12` |
| CA-4 | Número sin `issue_number` | `Leer — {serie}` |
| CA-5 | Título con `<` o `&` | Escapado |

## 5. Pruebas (`tests/test_lector.py`)

`test_titulo_de_la_pestana_lleva_serie_y_numero` (CA-1),
`test_titulo_de_la_pestana_anade_el_volumen` (CA-2),
`test_titulo_de_la_pestana_no_repite_el_volumen` (CA-3),
`test_titulo_de_la_pestana_sin_numero` (CA-4), `test_titulo_de_la_pestana_se_escapa` (CA-5).
**Rojo esperado:** CA-1–CA-3 fallan; CA-4 y CA-5 pasan ya.

## 6. Decisiones para el PO

- **D-1 (propuesta: sin el título del número).** YACReader añade el título del episodio; aquí se
  deja fuera para que la pestaña no se corte antes del número.
- **D-2 (propuesta: «Leer —» delante).** Mantiene el orden actual y el patrón de las demás
  pantallas; al revés («#12 — Batman») se vería antes el número, pero rompe la coherencia.
- **D-3 (propuesta: P2).**

## 7. Datos que toca / 8. Seguridad

Ninguno; solo plantilla, con autoescape. No toca §5.8.
