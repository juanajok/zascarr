# Especificación — BL-LECUX12: ajustes de imagen recordados por serie

> **Estado: APROBADA por el PO el 2026-12-03** con todas las propuestas de §6 (tanda 1 del
> benchmark de YACReader). Siguiente paso: pruebas en rojo (SDD + TDD, CLAUDE.md §9).
> **Base contrastada:** `origin/main` `d9a0d030` (2026-12-03), rama `feat/lecux12-imagen-por-serie`.
> **Tarjeta:** [#1380](https://github.com/juanajok/zascarr/issues/1380). **Origen:** idea V6 de
> [`benchmark-yacreader-2026-12-02.md`](benchmark-yacreader-2026-12-02.md) §4.2.

## 0. Resumen

Brillo, contraste, sepia e invertir se guardan hoy en una sola clave de `localStorage`
(`zascarr.lector.imagen`, `lector.js:147-187`) y valen para todo el lector. Un escaneo oscuro
suele serlo en toda su serie: al saltar a otra serie hay que reajustar y, al volver, otra vez.
YACReader los guarda por archivo en su BD; aquí se guardan **por serie en este dispositivo**,
sin BD ni migración.

## 1. Alcance

**Entra:** `lector.html` (`data-serie="{{ serie.id }}"` en la raíz y el texto de ayuda del grupo
«Imagen»), `lector.js` (carga y guardado), pruebas.
**No entra:** guardar en el servidor, sincronizar entre dispositivos, filtros nuevos.

## 2. Contrato

- Clave por serie: `zascarr.lector.imagen.serie.<id de la serie>`, mismo JSON que hoy
  (`brillo`, `contraste`, `sepia`, `invertir`), con la misma validación (`numeroAcotado`, booleanos
  estrictos).
- **Al abrir:** se usa la clave de la serie; si no existe, la clave general
  `zascarr.lector.imagen` (lo que la persona ya tenía); si tampoco, valores neutros.
- **Al cambiar un ajuste:** se guarda **solo** en la clave de la serie. La clave general no se
  escribe más (queda como valor heredado para las series que no tienen los suyos).
- **«Restablecer imagen»:** guarda valores neutros **en la serie** (no vuelve al general).
- Sin `data-serie` (no debería ocurrir) o sin `localStorage`: comportamiento de hoy.
- Texto de ayuda: «Solo afecta a la imagen y se guarda para esta serie en este dispositivo.»

## 3. Requisitos (EARS)

- **R-1** CUANDO la serie tiene ajustes guardados, el lector los aplicará al abrir.
- **R-2** SI la serie no tiene ajustes y existe la clave general, ENTONCES se aplicarán los
  generales.
- **R-3** CUANDO se cambia un ajuste, se guardará en la clave de la serie y no en la general.
- **R-4** CUANDO se pulsa «Restablecer imagen», la serie quedará con valores neutros aunque
  exista la clave general.
- **R-5** SI el JSON guardado está roto o fuera de rango, ENTONCES se usan los valores acotados o
  neutros, como hoy.

## 4. Criterios de aceptación

| CA | Dado | Cuando | Entonces |
|---|---|---|---|
| CA-1 | Serie A con brillo 20 guardado | Abre un número de A | Brillo 20 |
| CA-2 | Serie B sin ajustes, general con contraste −10 | Abre un número de B | Contraste −10 |
| CA-3 | Serie B | Sube el brillo a 15 | Se escribe la clave de B; la general no cambia |
| CA-4 | Serie A con brillo 20 | Abre B (sin ajustes, sin general) | Valores neutros |
| CA-5 | Serie B con general sepia | «Restablecer imagen» | B neutro; al reabrir B sigue neutro |
| CA-6 | Clave de la serie con brillo 999 | Abre | Brillo 40 (acotado) |
| CA-7 | La plantilla | Se pinta | `data-serie` con el id y el texto de ayuda nuevo |
| CA-8 | Regresión | Suite del lector | Verde |

## 5. Pruebas

`test_imagen_se_recuerda_por_serie` (CA-1), `test_imagen_sin_ajustes_de_serie_usa_los_generales`
(CA-2), `test_cambiar_imagen_escribe_solo_la_serie` (CA-3),
`test_imagen_de_otra_serie_no_se_aplica` (CA-4), `test_restablecer_imagen_deja_la_serie_neutra`
(CA-5), `test_imagen_de_serie_se_acota` (CA-6) en `test_lector_js.py` (arnés con `localStorage`
en memoria); `test_lector_lleva_la_serie_para_la_imagen` (CA-7) en `test_lector.py`.
**Rojo esperado:** CA-1, CA-3–CA-5 y CA-7 fallan; CA-2 y CA-6 pasan ya con la clave general.

## 6. Decisiones para el PO

- **D-1 (propuesta: por serie, no por número ni por archivo).** Lo que suele compartir el
  escaneo es la serie; por archivo multiplicaría claves sin ganancia clara.
- **D-2 (propuesta: la general queda como heredada).** Nadie pierde sus ajustes al actualizar;
  la general deja de escribirse.
- **D-3 (propuesta: «Restablecer» deja neutra la serie).** Volver al general sería sorprendente.
- **D-4 (propuesta: solo en el dispositivo).** Sin BD: coherente con el texto de hoy.
- **D-5 (propuesta: P2).**

## 7. Datos que toca

Solo `localStorage` del navegador: una clave por serie que se ajuste (≈ 80 bytes cada una).

## 8. Seguridad

El id de la serie es un UUID del servidor, sin datos personales; no sale del navegador. No toca
§5.8.
