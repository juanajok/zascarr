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
- **U26-C02.** El texto de entrada no promete «confirma el número» cuando la página no trae
  ninguna sugerencia: dirá «Si hay una sugerencia, confírmala; si no, elige una serie o número,
  marca tomo único o ignora». Con sugerencias, el texto actual sigue siendo válido.
- **U26-C03.** Cuando `solo_sugerencia=1` no deja ningún pendiente, la pantalla dice cuántos hay
  en total y cuántos con el filtro («0 de 5 pendientes con sugerencia»), muestra un chip de filtro
  activo y una acción explícita «Quitar filtro» que vuelve a `/ui/pendientes`. El contador de la
  barra lateral sigue siendo 5.
- **U26-C04.** No se añade estado, migración ni escritura. El mismo filtro y el mismo recuento se
  usan en la barra, Inicio y Por revisar.

## Pruebas de aceptación

| Criterio | Prueba |
|---|---|
| U26-C01 | `test_pendientes_principal_sueltos_si_no_hay_carpetas` y `test_pendientes_principal_carpetas_si_hay`: con la misma consulta de datos, la primera comprueba el enlace principal a sueltos con N; la segunda que sigue «Revisar por carpeta». También el estado vacío sin principal. |
| U26-C02 | `test_pendientes_texto_sin_sugerencia_no_promete_confirmar`: con 0 sugerencias, el HTML no contiene «confirma el número» como instrucción principal; con sugerencias, el texto actual se conserva. |
| U26-C03 | `test_filtro_sugerencia_vacio_muestra_0_de_n_y_quitar`: con 5 pendientes y 0 sugerencias, aparecen «0 de 5 pendientes con sugerencia», el chip activo y el enlace «Quitar filtro»; el menú sigue mostrando 5. |
| U26-C04 | Pruebas existentes de `ReviewService`, `test_web_pendientes.py` y `test_web_css_320.py`: no hay escritura nueva ni migración. |

## Fuera de alcance

- Cambiar la definición de «carpeta con contexto» o el cálculo de sugerencias.
- Añadir un asistente nuevo o reordenar los grupos.
- Quitar el filtro «Solo con sugerencia».

## Notas de implementación

- El recuento diferido decide la acción principal. Sin carpetas con contexto, devuelve
  «Ver los pendientes sueltos (N)»; con carpetas, mantiene «Revisar por carpeta (N)».
- El filtro vacío muestra «0 de N pendientes con sugerencia», el chip activo y «Quitar filtro».
- Pruebas: `tests/test_pendientes.py::TestAccionPrincipalDeCarpetas`,
  `tests/test_pendientes.py::test_si_el_filtro_queda_vacio_se_puede_quitar` y
  `tests/test_pendientes_navegacion_pg.py::TestEnlaceACarpetas::test_sin_carpetas_prioriza_los_sueltos_con_su_total`.
