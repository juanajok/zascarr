# Especificación — BL-LECUX9: guardar el progreso al cerrar u ocultar el lector

> **Estado: APROBADA por el PO el 2026-12-03** con todas las propuestas de §6 (tanda 1 del
> benchmark de YACReader). Siguiente paso: pruebas en rojo (SDD + TDD, CLAUDE.md §9).
> **Base contrastada:** `origin/main` `d9a0d030` (2026-12-03), rama `feat/lecux9-progreso-keepalive`.
> **Tarjeta:** [#1377](https://github.com/juanajok/zascarr/issues/1377). **Origen:** idea V2 de
> [`benchmark-yacreader-2026-12-02.md`](benchmark-yacreader-2026-12-02.md) §4.2.
> **Notación:** EARS; criterios Given/When/Then; pruebas con nombre en español.

## 0. Resumen

`guarda()` (`lector.js:304`) envía `POST {progreso}` con un `fetch` normal en cada cambio de
página. Si la persona pasa página y cierra la pestaña, vuelve atrás o el móvil congela la
pestaña en ese instante, el navegador puede cancelar la petición: el número reabre en una
página anterior. YACReader (WebUI) lo resuelve con `fetch(..., {keepalive: true})` y guardando
otra vez al ocultar la pestaña. Se adopta la idea; ni una línea de su código.

## 1. Alcance

**Entra:** `lector.js` (`guarda()` y dos oyentes nuevos), `tests/test_lector_js.py`.
**No entra:** el endpoint `POST /ui/leer/{id}/progreso` (sin cambios de contrato), la BD, los
textos y la página de fin. `navigator.sendBeacon` queda descartado (D-2).

## 2. Contrato

- `guarda()` envía la misma petición que hoy (método, cabecera, cuerpo `pagina=N`,
  `credentials: "same-origin"`) **más `keepalive: true`**.
- El lector recuerda la última página **confirmada** por el servidor (`respuesta.ok`).
  Empieza valiendo `data-pagina` del servidor (lo que ya está guardado).
- Al ocultarse la página (`visibilitychange` con `document.visibilityState === "hidden"`) o al
  descargarse (`pagehide`), SI la página actual (`pagina`, la que pidió la persona) no es la
  confirmada, ENTONCES se llama a `guarda()` una vez.
- Un guardado al ocultar no se repite si la página no ha cambiado desde el último envío al
  ocultar (no se dispara dos veces por `visibilitychange` + `pagehide` seguidos).

## 3. Requisitos (EARS)

- **R-1** CUANDO el lector guarda el progreso, la petición llevará `keepalive: true`.
- **R-2** CUANDO la respuesta del guardado es `ok`, la página enviada pasa a ser la confirmada.
- **R-3** CUANDO la pestaña pasa a oculta o se descarga y la página actual no está confirmada,
  el lector enviará el progreso una vez.
- **R-4** SI la página actual ya está confirmada, ENTONCES ocultar o descargar no envía nada.
- **R-5** SI el guardado falla (red o respuesta no `ok`), ENTONCES la página no se confirma y el
  siguiente ocultado vuelve a intentarlo; nunca se muestra un error (igual que hoy).
- **R-6** Sin `fetch` con `keepalive` (navegador antiguo), el lector funciona igual que hoy: la
  opción se ignora sin romper nada.

## 4. Criterios de aceptación

| CA | Dado | Cuando | Entonces |
|---|---|---|---|
| CA-1 | Lector en la pág. 3 | Pasa a la 4 | Un `POST` con `pagina=4` y `keepalive: true` |
| CA-2 | Pasó a la 4 y el servidor aún no respondió | La pestaña se oculta | Un `POST` más con `pagina=4` |
| CA-3 | La 4 ya está confirmada | La pestaña se oculta | Ningún `POST` |
| CA-4 | Abre el número y no pasa página | La pestaña se oculta | Ningún `POST` (la página del servidor ya está guardada) |
| CA-5 | Pasó a la 4, sin confirmar | `visibilitychange` oculto y después `pagehide` | Un solo `POST` adicional |
| CA-6 | El guardado de la 4 falló | La pestaña se oculta | Un `POST` con `pagina=4` |
| CA-7 | Regresión | Pruebas existentes del lector y BL-LECUX7 (`repintar no guarda progreso`) | Siguen en verde |

## 5. Pruebas (`tests/test_lector_js.py`)

| Prueba | CA |
|---|---|
| `test_guardar_progreso_usa_keepalive` | CA-1 |
| `test_ocultar_la_pestana_reenvia_la_pagina_sin_confirmar` (regresión nombrada por el mecanismo) | CA-2 |
| `test_ocultar_con_la_pagina_confirmada_no_envia_nada` | CA-3, CA-4 |
| `test_ocultar_y_descargar_seguidos_envian_una_vez` | CA-5 |
| `test_ocultar_tras_un_guardado_fallido_lo_reintenta` | CA-6 |

El arnés simula `fetch` con promesas controladas (resolver `ok`, rechazar o dejar pendiente) y
dispara `visibilitychange`/`pagehide` en `document`/`window`.
**Rojo esperado:** CA-1, CA-2, CA-5 y CA-6 fallan hoy (no hay `keepalive` ni oyentes);
CA-3 y CA-4 pasan ya (no se envía nada) y fijan que el arreglo no guarda de más.

## 6. Decisiones para el PO

- **D-1 (propuesta: sí).** Guardar también al ocultar, no solo `keepalive`: cubre el móvil, que
  congela la pestaña sin descargarla.
- **D-2 (propuesta: no).** No usar `sendBeacon`: no admite `credentials` ni respuesta, y
  `fetch` + `keepalive` cubre lo mismo con la misma petición de hoy.
- **D-3 (propuesta: P1).** Prioridad P1: pérdida silenciosa de progreso, arreglo XS.

## 7. Datos que toca

Ninguno nuevo: el mismo `POST` de progreso, a lo sumo una vez más por ocultado.

## 8. Seguridad

Sin superficie nueva: misma URL, mismo origen y credenciales. `keepalive` no cambia CORS ni
cookies. No toca los ficheros de CLAUDE.md §5.8.
