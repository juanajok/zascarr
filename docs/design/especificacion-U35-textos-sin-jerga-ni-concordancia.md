# U35 — Textos sin jerga, sin «1 pendientes» y sin remitir a quien instaló

Estado: aprobada por el PO al fusionar la PR #1663 (squash `bd922268`); desplegada en la Pi el 2026-12-29 (`bd92226`).

## Problema

La ronda masiva encontró varios textos visibles que no cumplen el glosario o la concordancia:

- El paso de series del Inicio decía «Tienes peticiones suyas en Deseados.»: el antecedente de
  «suyas» es «series», no la persona.
- La ayuda de Deseados solo nombraba Prowlarr y el foro, aunque la propia app anuncia blogs/RSS
  en otros avisos.
- La insignia de Deseados decía «1 deseados sin resultados»; las tarjetas de carpeta y el
  asistente decían «1 pendientes»; y Completitud decía «Te faltan 1».
- La tarjeta de especial decía que el archivo dejaría de estar en `_Unsorted`, un nombre interno.
- El aviso de versión desconocida mandaba consultar con quien instaló la versión, aunque el pie de
  la misma página ya muestra la versión actual.
- La ayuda del lector solo nombraba teclado, rueda y deslizamiento; la pista de primera vez sí
  habla de tocar los lados.

## Contrato

- **U35-C01.** En el paso «Sigues N series» el detalle habla de «estas series», no de «suyas».
- **U35-C02.** «¿Cómo funciona?» de Deseados nombra Prowlarr, el foro y los blogs/RSS configurados
  como fuentes del ciclo y de «Buscar ahora».
- **U35-C03.** El texto para lectores de pantalla de la insignia de Deseados usa singular cuando
  hay un deseo: «1 deseo sin resultados». El texto de tres o más deseos no cambia.
- **U35-C04.** Las tarjetas de carpeta y el asistente escriben «1 pendiente» cuando hay uno;
  para más de uno conservan «N pendientes».
- **U35-C05.** Completitud escribe «Te falta 1» cuando falta un número y conserva «Te faltan N»
  para N mayor que uno. La etiqueta del servicio y la ficha usan la misma regla.
- **U35-C06.** La tarjeta de especial no muestra `_Unsorted`: dice que el archivo dejará de estar
  en Por revisar.
- **U35-C07.** El estado «no se puede comprobar» del aviso de versión no remite a quien instaló
  para saber la versión; el texto conserva que se puede seguir usando ZascArr.
- **U35-C08.** La ayuda «Cómo leer» del lector menciona tocar los lados, además de flechas,
  espacio, rueda y deslizar. La pista de primera vez y su ocultación no cambian.

## Pruebas de aceptación

| Criterio | Prueba |
|---|---|
| U35-C01 | `tests/test_primeros_pasos.py::test_el_detalle_de_las_series_habla_de_estas_series`. |
| U35-C02 | `tests/test_deseados_ux24.py::test_la_ayuda_de_deseados_menciona_blog_rss`. |
| U35-C03 | `tests/test_nav_insignias_ux21.py::test_ux21_el_texto_para_lector_dice_que_cuenta_si_hay_uno`. |
| U35-C04 | `tests/test_web_carpetas_pg.py::TestSinLogicaPropia::test_la_vista_pinta_lo_que_devuelve_el_servicio_sin_recalcular` y `tests/test_asistente_carpetas_pg.py::TestTerminologiaPendientes::test_un_solo_pendiente_concuerda`. |
| U35-C05 | `tests/test_coleccion.py::test_falta_uno_usa_singular` y `tests/test_ficha_serie_ux18.py::test_ux18_completitud_singular`. |
| U35-C06 | `tests/test_pendientes.py::TestLaAsignacionSeRotulaOrganizar::test_no_muestra_la_carpeta_interna_unsorted` comprueba que `_Unsorted` no se cuela en el texto visible. |
| U35-C07 | `tests/test_aviso_version.py::test_estado_muestra_aviso_solo_lectura_sin_acciones` (se amplía la prueba HTTP existente). |
| U35-C08 | `tests/test_lector.py::TestUatp03AsaYFoco::test_la_ayuda_menciona_tocar_los_lados`. |

## Fuera de alcance

- Renombrar URLs, valores persistidos ni `ComicTradition`/`ClaseZip`.
- Cambiar el mensaje exacto de etiquetas de Biblioteca (BL-ETQ1b) o el filtro de género.
- Añadir un botón de ayuda global.
- Las observaciones de maquetación (panel de filtros, títulos truncados, barra de secciones).

## Notas de implementación

- Los cambios son de texto y de una condición de singular; no hay datos, esquema, rutas ni
  JavaScript nuevos.
- `services/coleccion.py::EstadoColeccion.etiqueta` y la plantilla de la ficha comparten la regla
  de singular.
- El aviso de versión del servidor (`_aviso_version.html`) y el texto local del poll en
  `estado.html` conservan el mismo contenido.
