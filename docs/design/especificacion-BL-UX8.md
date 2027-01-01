# Especificación BL-UX8: añadir y vincular un tomo sin número en tres pasos

**Estado:** aprobada por el PO el 2026-12-10, con D1 y D2 como se proponen. Código de referencia: `main` en
`573d1a7d`. Continúa [BL-UX3](especificacion-BL-UX3.md) (R3) con las dos opciones de
[BL-UX2](especificacion-BL-UX2.md) (R2 y R3).

**Benchmark (§13 de CLAUDE.md):** no aplica. No hay modelo de datos nuevo ni se mueven ficheros: se
encadenan el alta y la vinculación sin número que ya existen.

## Problema

Con un archivo cuyo nombre **no trae número** y una serie que no existe, BL-UX3 no ofrece crear y vincular.
Hoy son cinco pulsaciones: buscar, elegir la edición, «Crear serie vacía», abrir una de las dos opciones y
«Vincular». Con número son tres. Además la persona pasa por una pantalla que habla de una serie vacía.

Objetivo: **los mismos tres pasos** que con número.

## R1. Cuándo se ofrece

En la vista previa, con alcance **un archivo**, la serie **no existe todavía**, sin parecidas que decidir, y
el nombre del archivo **no trae número y no es un paquete**.

En los demás casos no cambia nada (con número, BL-UX3; paquete o número no válido, la pantalla de siempre;
«Usar esta serie», el recorrido de BL-UX2).

## R2. Qué se ve (D1)

> El nombre de este archivo no trae número. Se creará la serie «{título}» ({año}) en «{tradición}» y se
> vinculará «{nombre}». El archivo se queda en su sitio y conserva su nombre.

Dos botones, sin nada preseleccionado, cada uno con su efecto debajo:

| Botón | Efecto que se dice |
|---|---|
| **«Vincular como obra entera»** (principal) | «Un solo tomo: la serie queda como tomo único (completa).» |
| «Vincular como tomo suelto de la serie» | «Un especial o un tomo de una serie que tiene más.» |

- Debajo, el botón neutro **«Solo crear la serie»** (el recorrido de hoy) y la frase ««Solo crear la serie»
  no vincula ningún archivo.»
- Como en BL-UX3, con estos botones a la vista no se dice «Crear la serie no vincula ningún archivo» ni
  «Se creará una serie vacía».

## R3. Título y formato (D2)

- Por defecto: título de la publicación = título de la serie; formato = **novela gráfica**. La frase de cada
  botón lo dice: «Se guardará como novela gráfica.»
- Plegado «Cambiar título o formato»: campo «Título» (relleno) y selector «Formato» con los formatos que
  valen para **las dos** opciones: novela gráfica, tomo en rústica y tapa dura. Álbum, tomo de manga y
  ómnibus se eligen con «Solo crear la serie», como hoy.

## R4. Al confirmar

1. Se crea la serie (`AltaDeSerie.confirmar`, con su comprobante).
2. Se vincula con `vincular_sin_numero`, que vuelve a comprobar todo en su transacción (BL-UX2 R3).

- Son **dos operaciones seguidas**. Si la segunda falla, la serie queda creada y se dice «Se creó la serie
  «{título}», pero el archivo no se ha vinculado: {motivo} Sigue en «Por revisar».», con las dos opciones de
  BL-UX2 para reintentar, «Ver la ficha de la serie» y «Deshacer la creación de la serie».
- Repetir la confirmación no duplica nada; si el archivo ya está vinculado: «Ya estaba vinculado.»
- El archivo sale del comprobante firmado, nunca del formulario.
- Resultado: «Hecho. Se creó la serie «{título}» y se vinculó «{nombre}» como {obra entera | tomo suelto}.
  No se ha movido ni renombrado nada.», con «Ver la ficha de la serie», «Desvincular» y «Volver a
  «Por revisar»».

## Datos que toca

Solo al confirmar: `series`, `alta_operaciones`, `issues` y `files`, con los contratos de hoy. Sin migración
y sin tocar el disco.

## Decisiones para el PO

- **D1. Cómo se elige qué es.** Propuesta: **dos botones**, una pulsación cada uno, sin preselección; el de
  «obra entera» es el principal porque es el caso corriente al añadir una serie desde un solo tomo.
  Alternativa: dos casillas y un botón (cuatro pasos).
- **D2. Título y formato.** Propuesta: valores por defecto dichos en la frase y cambiables en un plegado.
  Alternativa: sin formato por defecto, y entonces hay que elegirlo (cuatro pasos).

## Pruebas

| Regla | Prueba |
|---|---|
| R1 | `test_sin_numero_la_vista_previa_ofrece_las_dos_vinculaciones` · `test_con_numero_paquete_o_serie_existente_no_se_ofrecen` |
| R2 | `test_nada_llega_preseleccionado_y_solo_hay_un_principal` · `test_no_se_dice_que_no_vincula_junto_a_los_botones` · `test_solo_crear_la_serie_sigue_sin_vincular` |
| R3 | `test_por_defecto_titulo_de_la_serie_y_novela_grafica` · `test_titulo_y_formato_cambiados_se_guardan` · `test_un_formato_que_no_vale_no_escribe_el_vinculo` |
| R4 (Postgres) | `test_la_obra_entera_crea_vincula_sin_mover_y_marca_tomo_unico` · `test_el_tomo_suelto_no_marca_la_serie` · `test_si_la_vinculacion_falla_queda_la_serie_con_salidas` · `test_repetir_no_duplica` · `test_el_archivo_sale_del_comprobante` · `test_el_resultado_permite_desvincular` |

Cambia `test_otros_casos_siguen_con_la_pantalla_de_hoy` (BL-UX3): su caso sin número pasa a esta historia; la
guarda se queda con el paquete (la serie existente la cubre BL-UX8).

## Fuera de alcance

- Escribir un número a mano.
- El archivo sin número que se añade a una serie **ya existente** (sigue en cinco pasos, BL-UX2).
