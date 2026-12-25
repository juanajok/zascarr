# U26 — Por revisar elige la acción principal según lo que hay

Estado: implementada y probada en la corrección de la ronda (2026-12-20); pendiente de revisión del PO antes de fusionar.

## Problema

Con 5 pendientes y 0 carpetas con contexto, «Por revisar» destaca en amarillo «Revisar por
carpeta». Al pulsarlo se llega a «0 en 0 carpetas + 5 sueltos»; el camino útil («Ver los
pendientes sueltos») es un enlace secundario. La cabecera pide «busca la serie correcta y confirma
el número», pero ninguna de las 5 tiene sugerencia; y el filtro «Solo con sugerencia» deja una
pantalla vacía con el contador 5 en el menú. Son tres formas de prometer una acción que no está
disponible en el estado actual.

## Contrato

- **U26-C01.** Si hay pendientes y **ninguna** carpeta con contexto, la acción principal de
  «Por revisar» es «Ver los pendientes sueltos (N)» y enlaza a `/ui/pendientes/sueltos`; no se
  muestra «Revisar por carpeta» como principal (puede quedar como enlace secundario si conserva
  sentido). Si hay al menos una carpeta con contexto, se conserva «Revisar por carpeta» como
  principal. Si no hay pendientes, no hay acción principal vacía.
- **U26-C02.** El texto de entrada no promete «confirma el número». En la integración con `main`
  se conserva la cabecera de BL-UX10 R4, «Empieza por carpeta: resuelves varios con una sola
  decisión.»; la explicación larga que prometía confirmar el número ya no está.
- **U26-C03.** Cuando `solo_sugerencia=1` no deja ningún pendiente, la pantalla dice cuántos hay
  en total y cuántos con el filtro («0 de 5 pendientes con sugerencia»), muestra un chip de filtro
  activo y una acción explícita «Quitar filtro» que vuelve a `/ui/pendientes`. El contador de la
  barra lateral sigue siendo 5.
- **U26-C04.** No se añade estado, migración ni escritura. El mismo filtro y el mismo recuento se
  usan en la barra, Inicio y Por revisar.

## Pruebas de aceptación

| Criterio | Prueba |
|---|---|
| U26-C01 | `tests/test_pendientes.py::TestAccionPrincipalDeCarpetas::test_sin_carpetas_prioriza_sueltos_y_dice_cuantos` y `::test_con_carpetas_mantiene_carpetas_como_principal`; `tests/test_pendientes_navegacion_pg.py::TestEnlaceACarpetas::test_sin_carpetas_prioriza_los_sueltos_con_su_total` y `::test_la_lista_no_espera_al_recuento_y_el_enlace_ya_funciona_sin_el`. El estado vacío lo cubre `::test_sin_pendientes_no_devuelve_fragmento`. |
| U26-C02 | `tests/test_bl_ux10.py::test_cabecera_de_una_linea` y `tests/test_web_u205_glosario.py::test_por_revisar_usa_pendientes_y_no_archivos`: la cabecera vigente no promete confirmar un número. |
| U26-C03 | `tests/test_pendientes.py::test_si_el_filtro_queda_vacio_se_puede_quitar`: con 5 pendientes y 0 sugerencias, aparecen «0 de 5 pendientes con sugerencia», el chip activo y «Quitar filtro»; el menú sigue mostrando 5. |
| U26-C04 | Pruebas existentes de `ReviewService`, `test_web_pendientes.py` y `test_web_css_320.py`: no hay escritura nueva ni migración. |

## Fuera de alcance

- Cambiar la definición de «carpeta con contexto» o el cálculo de sugerencias.
- Añadir un asistente nuevo o reordenar los grupos.
- Quitar el filtro «Solo con sugerencia».

## Notas de implementación

- El recuento diferido decide la acción principal. Sin carpetas con contexto, sustituye el
  enlace por «Ver los pendientes sueltos (N)»; con carpetas, mantiene «Revisar por carpeta (N)».
  El enlace secundario a sueltos vive en «Más formas de revisar» (BL-UX10 R4).
- El filtro vacío muestra «0 de N pendientes con sugerencia», el chip activo y «Quitar filtro».
- Tras integrar con `main`, la cabecera es la de BL-UX10 R4; se conserva y no se reintroduce la
  explicación larga.
- Pruebas: `tests/test_pendientes.py::TestAccionPrincipalDeCarpetas`,
  `tests/test_pendientes.py::test_si_el_filtro_queda_vacio_se_puede_quitar` y
  `tests/test_pendientes_navegacion_pg.py::TestEnlaceACarpetas::test_sin_carpetas_prioriza_los_sueltos_con_su_total`.
