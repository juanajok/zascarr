# Especificación BL-UX2: terminar un tomo sin número desde «Buscar edición en las fuentes»

**Estado:** aprobada el 2026-12-08 (D1 a D3, con dos ajustes de R3). Origen: hallazgo A1 de la
[revisión UX del 2026-12-08](revision-ux-coleccionista-2026-12-08.md). Código de referencia: `main` en
`9236b415`.

**Reabre la D4 de [BL-ALTA1](especificacion-BL-ALTA1.md)** («número por confirmar: no se ofrece vincular
desde aquí»), solo para el archivo cuyo nombre no trae número y no es un paquete.

**Benchmark (§13 de CLAUDE.md):** no aplica. La publicación sin número (ADR 0016) y la obra única
(ADR 0022) ya existen; se ofrecen en un sitio donde faltaban.

## Problema

Tras añadir o elegir la serie, un archivo sin número se queda en «Por revisar» con «falta confirmar su
número», aunque nunca lo tendrá. Desde la tarjeta quedan dos salidas, y ninguna es buena:

- «Es un tomo único» crea **otra serie**, además de la que se acaba de añadir.
- «Elegir otra serie» → «Vincular como especial sin número» dice «No mueve ni renombra el archivo», pero
  **sí lo mueve** a la carpeta «Especiales» (desde `2ec18ecc`, 2026-11-16).

## R1. Cuándo se ofrece

En la pantalla que sigue a «Añadir esta serie» o «Usar esta serie», con alcance «un archivo», cuando el
archivo sigue pendiente, **su nombre no trae número** y no es un paquete.

En los demás casos no cambia nada (con número acreditado, «Revisar el vínculo de este archivo»; paquete o
número no válido, el aviso de hoy).

## R2. Qué se ofrece

Texto: «El nombre de este archivo no trae número. ¿Qué es?». Dos opciones plegadas, ninguna abierta:

| Opción | Cuándo sale | Efecto | Formatos |
|---|---|---|---|
| «Es la obra entera (un solo tomo)» | La serie es normal o de tomo único y no tiene publicaciones (o solo una sin número y sin archivos) | Publicación sin número, y la serie queda marcada como tomo único | Novela gráfica, tomo en rústica, tapa dura, álbum, tomo de manga |
| «Es un especial o un tomo suelto de la serie» | La serie no es de tomo único | Publicación sin número; la serie no cambia | Novela gráfica, tomo en rústica, tapa dura, ómnibus |

Cada opción tiene un campo «Título», relleno con el de la serie y editable, el formato, la frase de
efecto y su botón «Vincular». La frase es: «El archivo se vincula sin moverlo ni renombrarlo.», y en la
primera se añade «La serie queda como tomo único (completa).»

Nunca se inventa un `#1`. Si no sale ninguna opción, se dice «Esta serie ya tiene su tomo vinculado.»

## R3. Al confirmar

- Se vuelve a comprobar todo en la transacción: archivo pendiente, sin asignación en curso, presente en
  disco, sin número en el nombre, y serie que existe y admite la opción. Si algo cambió, no se escribe
  nada y se dice qué pasó.
- En «la obra entera», si la serie ya tiene una única publicación sin número y sin archivos, se reutiliza
  aunque se cambie el título, y se le guardan el título y el formato elegidos: el tomo único queda con una
  sola publicación.
- En «especial o tomo suelto», una publicación sin número, sin archivos y con el mismo título se reutiliza
  en vez de duplicarla.
- El archivo guarda cómo se vinculó, para que «Desvincular» (ficha de la serie) funcione. Desvincular no
  quita la marca de tomo único: se quita en la ficha, como hoy.
- El resultado sustituye al paso del alta (así no queda a la vista el «Deshacer» del alta).
- Resultado: «Vinculado. No se ha movido ni renombrado nada.», con «Desvincular» (solo quita el
  vínculo), «Ver la ficha de la serie» y «Volver a «Por revisar»».

## R4. El texto de «Elegir otra serie» dice la verdad

«No mueve ni renombra el archivo…» pasa a «Mueve el archivo a la carpeta «Especiales» de la serie y crea
la publicación sin número.» El comportamiento no cambia.

## Datos que toca

Solo al confirmar: `issues` (una fila o ninguna), `files.issue_id` y sus metadatos, y `series.kind` en la
primera opción. Sin migración y sin tocar el disco.

## Pruebas

| Regla | Prueba |
|---|---|
| R1 | `test_sin_numero_se_ofrece_elegir_que_es` · `test_con_numero_paquete_o_numero_no_valido_no_se_ofrece` · `test_usar_una_serie_sin_numero_ofrece_lo_mismo` |
| R2 | `test_las_dos_opciones_llegan_plegadas` · `test_las_opciones_dependen_de_la_serie` |
| R3 (Postgres) | `test_la_obra_entera_vincula_sin_mover_y_marca_tomo_unico` · `test_el_especial_vincula_sin_mover_y_no_cambia_la_serie` · `test_si_algo_cambio_no_se_escribe_nada` · `test_desvincular_y_repetir_no_duplica_la_publicacion` · `test_el_resultado_ofrece_desvincular` |
| R4 | `test_elegir_otra_serie_avisa_de_que_el_especial_se_mueve` |

Cambian dos pruebas ya fijadas de BL-ALTA1, por D1: `test_sin_numero_acreditado_…` y
`test_usar_una_serie_existente_…` dejan de exigir «falta confirmar su número» para los nombres sin número
(también el especial sin número); lo siguen exigiendo para el paquete.

## Fuera de alcance

- Escribir un número a mano en este paso.
- El número de pulsaciones y el orden de las candidatas (lote 2).
- Que «Es un tomo único» de la tarjeta avise si ya hay una serie con ese título.
- La pantalla de revisión de vinculación: no se toca, así que apenas hay solape con BL-RD1 (#1359).

## Decisiones del PO (aprobadas el 2026-12-08)

- **D1.** Ofrecer vincular aquí al archivo sin número (cambia la D4 de BL-ALTA1). Propuesta: sí.
- **D2.** Que «la obra entera» marque la serie como tomo único, porque sin la marca podría aparecer
  incompleta. Propuesta: sí, dicho junto al botón.
- **D3.** En «Elegir otra serie», corregir el texto (propuesta) o dejar de mover el archivo.
