# Especificación BL-UX1: arreglos de la revisión UX (lote 1)

**Estado:** propuesta, pendiente de aprobación. Origen:
[revisión UX del 2026-12-08](revision-ux-coleccionista-2026-12-08.md), hallazgos A2, A3, C1, C2 y C5.

Sin cambios de modelo de datos, de archivos ni de rutas.

## R1. La búsqueda interactiva en AniList no devuelve contenido para adultos (A2)

- La búsqueda que hace la persona («Descubrir» y los asistentes) pide a AniList `isAdult: false`.
  Comprobado en vivo el 2026-12-08 con un término genérico: el argumento filtra.
- **No cambia** el enriquecimiento de las series que ya tienes (si alguien tiene un manga adulto, sigue
  recibiendo sus datos) ni la ficha pedida por identificador.

## R2. «Es un tomo único» ofrece todas las tradiciones (A3)

- El desplegable ofrece las 10 tradiciones con las mismas etiquetas que la Biblioteca, incluida
  «Tebeo español».
- La opción preseleccionada sigue siendo «Grapa americana» (hoy «Cómic americano», el mismo valor).

## R3. «Pendientes por carpeta» se lee de un vistazo (C1)

- Resumen: «N pendientes sin serie: X en C carpetas y Y sueltos.» (en singular, «1 pendiente»). Los que
  ya tienen serie sugerida no entran en N: solo si hay alguno se añade «Otros M ya tienen una serie
  sugerida.»
- Desaparece «N pendientes visibles».
- Queda un solo camino de vuelta (la miga «Por revisar ›»); se quita el segundo enlace «Volver».
  La pantalla de error conserva el suyo.
- «Contexto declarado» deja de abrir la pantalla: pasa dentro de «¿De dónde salen estos datos?».

## R4. Duplicados no habla de un registro que ya está hecho (C2)

Entrada: «ZascArr mira tu disco y te enseña lo repetido o lo que parece incompleto. **Solo mira: no
borra, no mueve y no renombra nada.**»

## R5. Deseados sin «release» ni estados que se contradicen (C5)

- Motivo: «Se encontraron resultados, pero ninguno coincide con este número de esta serie.»
- Acción: «Si en las descargas la serie se llama de otra forma, asigna un archivo suyo una vez en «Por
  revisar» y ZascArr aprenderá el nombre.»
- Las filas ya guardadas con el motivo antiguo se muestran con el nuevo y conservan su causa, sin
  migración.
- La etiqueta «Sin resultados» pasa a «Última búsqueda: sin resultados», para que no contradiga a
  «Por buscar».

## Pruebas

| Regla | Prueba |
|---|---|
| R1 | `test_la_busqueda_de_anilist_excluye_adultos` · `test_el_detalle_por_id_no_filtra` |
| R1 | `test_el_enriquecimiento_de_anilist_no_filtra` |
| R2 | `test_el_tomo_unico_ofrece_todas_las_tradiciones` |
| R3 | `test_carpetas_resume_en_una_frase` · `test_carpetas_tiene_un_solo_camino_de_vuelta` |
| R4 | `test_duplicados_no_habla_del_catalogo` |
| R5 | `test_el_motivo_antiguo_se_muestra_con_el_texto_nuevo` · `test_sin_resultados_dice_que_es_la_ultima_busqueda` |

Cambian pruebas ya fijadas sobre el resumen de carpetas, todas por el texto de R3:

- `test_carpetas_tarjeta_y_procedencia_conserva_registros` (#205) pasa de «3 pendientes visibles» a «3
  pendientes sin serie»: sigue protegiendo que se diga «pendientes» y no «registros».
- En `test_web_carpetas_pg.py`, cuatro comprobaciones de «N por revisar: … + …» pasan a la frase nueva,
  y la del presupuesto de texto cuenta 11 palabras en vez de 18 (el límite sigue siendo 20).

## Fuera de alcance

El tomo sin número del asistente (A1), el orden de las candidatas y la tarjeta de «Por revisar»: lotes
2 y 3.
