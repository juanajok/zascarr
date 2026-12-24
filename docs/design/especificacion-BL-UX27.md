# BL-UX27 · Ajustes: lo apagado, plegado (H10)

**Estado:** aprobada el 2026-12-24 dentro del encargo del PO de seguir de forma autónoma; él no ha revisado este texto
línea a línea. Las decisiones tomadas en su nombre están en «Decisiones».

## Problema

Ajustes medía 14.030 px a 375 px de ancho el 2026-12-17 (hallazgo H10). Medido de nuevo con `main` en `6fbc820a` y datos
simulados (dos discos; Comic Vine, Prowlarr y Transmission encendidos): **13.740 px y 1.633 palabras**. Buena parte son
formularios de servicios que la persona no usa y nueve desplegables para repartir tradiciones entre discos.

| Tarjeta | Alto a 375 px | Tarjeta | Alto a 375 px |
|---|---|---|---|
| Discos | 1.432 | Transmission | 890 |
| Investigar con IA | 1.396 | Foro | 882 |
| Fuentes de metadatos | 947 | aMule | 634 |
| Avisos | 936 | Metron | 570 |

## Contrato

- **R1.** Comic Vine, Metron, Prowlarr, Transmission, aMule, Foro, Blog o RSS y Avisos: si el servicio está **apagado**, su
  formulario va dentro de un `<details>` cerrado. El título y la frase de la tarjeta siguen a la vista. El resumen dice
  «Configurar {servicio}»; en Avisos, «Configurar los avisos»; en Blog o RSS, «Configurar el blog o RSS»; en Foro,
  «Configurar el foro».
- **R2.** Si está **encendido**, la tarjeta se pinta como hoy, sin `<details>` añadido.
- **R3.** Cuando la casilla que lo enciende está en la propia tarjeta, el resumen añade «· desactivado». Esa marca
  desaparece al marcar la casilla, para no contradecir lo recién guardado. Comic Vine y Metron se encienden en otra
  tarjeta, así que no la llevan.
- **R4.** En Discos, el reparto de tradiciones va en un `<details>` cerrado, «Repartir las tradiciones entre los discos».
  La lista de discos, con las tradiciones que tiene cada uno, sigue a la vista.
- **R5.** Los `id` de las tarjetas siguen fuera de lo plegado: todo enlace `/ui/ajustes#…` llega a un título visible.
  Hasta 860 px de ancho, el destino se detiene por debajo de la cabecera fija (71 px): antes paraba a 16 px y la cabecera
  tapaba el título (fallo anterior, hallado en el navegador).
- **R6.** Todos los campos, textos, botones, rutas y destinos de HTMX se conservan. Los resúmenes miden 44 px de alto.

**No cambia:** `web/ajustes.py`, Seguridad, «Investigar con IA», el índice, rutas, ajustes guardados ni migraciones. Sin
JavaScript.

## Decisiones

- **Por qué lo apagado y no todo.** Plegar también lo encendido escondería lo que la persona viene a tocar. Además, un
  enlace a una tarjeta cerrada no la abre en todos los navegadores.
- **Por qué no una página por sección.** Cambiaría rutas y enlaces de otras pantallas para un hallazgo de prioridad baja.
- **Seguridad e IA quedan fuera.** Lo que toca la contraseña actual o la IA espera el dictamen de SecOps (CLAUDE.md §3.2 y
  §5.8). Plegar la tarjeta de IA quitaría unos 1.200 px más: queda como propuesta.

## Pruebas (`tests/test_ajustes_plegado_ux27.py`)

| Regla | Prueba |
|---|---|
| R1 | `test_un_servicio_apagado_va_plegado_con_su_titulo_a_la_vista` |
| R2 | `test_un_servicio_encendido_se_pinta_abierto` |
| R3 | `test_la_marca_desactivado_solo_donde_esta_su_casilla`, `test_la_marca_se_oculta_al_marcar_la_casilla` |
| R4 | `test_el_reparto_por_discos_va_plegado_y_los_discos_no` |
| R5 | `test_ninguna_ancla_de_tarjeta_queda_dentro_de_lo_plegado`, `test_en_movil_la_cabecera_no_tapa_el_destino` |
| R6 | `test_plegado_o_no_estan_los_mismos_campos_y_acciones`, `test_los_resumenes_miden_44_px` |

## Comprobado con el código final

Mismos datos simulados que en «Problema». A 375 px: **10.353 px y 1.208 palabras** (−25 % y −26 %), sin desbordes a 375 ni a
320 px. aMule, Foro y Blog o RSS pasan a 165 px cada una. Los resúmenes miden 44 px (66 si ocupan dos líneas). La marca
«· desactivado» desaparece al marcar la casilla, y los enlaces a cinco secciones paran a 88 px, bajo la cabecera de 71.

A 1280 px, una tarjeta plegada conserva el alto de sus vecinas de fila y queda con hueco debajo.

**Sin comprobar:** la Pi, un lector de pantalla real y guardar contra una base de datos desde el navegador.
