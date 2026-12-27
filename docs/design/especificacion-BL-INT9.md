# BL-INT9 — El número que pediste entra en su serie

> **Estado:** propuesta, **sin aprobar**. Sin código. Contrastada con `7df8cecc`.
> **Antes:** [benchmark](benchmark-BL-INT9-numeros-que-faltan.md), con los ensayos y las cifras. Los nombres son inventados.
> **Cambia lo previsto:** [BL-MATCH3](especificacion-BL-MATCH3.md) anunciaba aquí una acción de «completar catálogo». Se propone no hacerla (D-5).

## 1. Historia

*Como coleccionista, quiero que un número que he pedido entre en su serie cuando llega, y que el asistente me avise si un número no existe en la serie, para
completarla sin vigilarla y sin crear números inventados.*

**Hoy**, si a «Zorvak» le falta el 11 y lo pides, `Zorvak #11.cbz` se descarga, va a «Por revisar» y el deseo sigue abierto hasta que lo organizas a mano. Pasa
siempre que la serie ya tiene otros números, con el ajuste «Crear el número al importar» encendido o apagado.

## 2. Qué se reutiliza

| Pieza que ya existe | Para qué |
|---|---|
| `Wishlist.series_id` y `Wishlist.numero` | Saber qué se pidió |
| `es_seguro` y `Orchestrator._objetivo_de` | Comprobar que el nombre es lo pedido. Es la misma regla que decide qué se descarga solo |
| `Importer._crear_issue_de_serie_vacia` | Crear el número después de mover el archivo, con su cerrojo y su vuelta atrás |
| `empieza_despues` (BL-MATCH3) | Descartar un año anterior a la serie |
| `lista_vigente` y `contar` (BL-NUM1) | Saber si la fuente tiene el número |
| `Senal` y las tres selecciones del asistente | Dejar fuera un archivo dudoso sin escribir otra regla |

Sin tablas, migraciones, ajustes ni dependencias nuevas, y sin peticiones de red.

## 3. Parte A: importar un número pedido

El número se crea y el archivo se vincula solo si se cumple **todo**:

| Regla | Condición |
|---|---|
| **R1** | El lector ha decidido una serie por título exacto y esa serie no tiene ese número |
| **R2** | Hay un deseo en «Descargando…» de **esa** serie y **ese** número. Un deseo por la serie entera no vale (D-3) |
| **R3** | `es_seguro` acepta el nombre para ese deseo. Quedan fuera anuales, paquetes, tomos, números con letra, otro título u otro volumen |
| **R4** | El año del nombre, si lo hay, no es anterior a la serie según `empieza_despues` |
| **R5** | Si hay lista de la fuente, contiene el número. Sin lista, no se exige |
| **R6** | Si el archivo trae `ComicInfo.xml` con número, es el mismo que el del nombre |

Qué pasa entonces:

| Regla | Efecto |
|---|---|
| **R7** | El número se crea como grapa y con origen «importador», igual que hoy en una serie vacía. El archivo va a la carpeta de la serie |
| **R8** | El deseo se cierra al terminar la importación, con `check_completions`, que no cambia |
| **R9** | Si dos importaciones coinciden, o alguien crea el número mientras tanto, no se duplica: se usa el que haya |
| **R10** | Si no se puede crear, el archivo acaba en «Por revisar», como hoy |
| **R11** | Si falla cualquier condición, todo sigue como hoy: «Por revisar» y deseo abierto |

No depende del ajuste «Crear el número al importar» (D-2), que sigue sirviendo solo para series sin números.

## 4. Parte B: el asistente dice si el número existe

Al elegir la serie de una carpeta, cada archivo con un número **entero** que la serie aún no tiene se compara con la lista guardada:

| Regla | Situación | Texto en la fila | Selección |
|---|---|---|---|
| **R12** | La lista lo tiene | «Comic Vine tiene este número en la serie.» | Sin cambios (D-4) |
| **R13** | La lista no lo tiene | «Comic Vine no tiene este número en la serie: puede ser de otra edición o estar mal leído.» | No entra en la propuesta, en «Marcar todos» ni en «Marcar los N archivos de «T»» |
| **R14** | No hay lista, o la mayoría de tus números están fuera de ella | Nada | Sin cambios |

- **R15.** El archivo de R13 se puede marcar a mano. Si la persona **escribe** el número, manda ella, como hoy.
- **R16.** Si queda fuera al marcar por título, se dice por qué: «Comic Vine no tiene ese número en la serie.»
- **R17.** R13 es una señal más, `numero_fuera_de_la_fuente`, de severidad «conflicto». Se firma con la selección, como las demás.
- **R18.** Un número con letra o decimal no recibe ningún texto: la fuente los escribe de muchas formas.

**Límite conocido.** La lista se relee cada 7 días. Un número recién publicado puede salir como inexistente unos días; se marca a mano.

## 5. Pruebas

Primero en rojo. Ficheros nuevos: `test_int9_importar_pedido_pg.py` y `test_int9_asistente_pg.py`.

| Regla | Prueba |
|---|---|
| R1, R7, R8 | `test_numero_pedido_entra_en_su_serie_y_cierra_el_deseo` (con el ajuste encendido y apagado) |
| R1 | `test_titulo_parecido_no_crea_numero` |
| R2 | `test_sin_deseo_va_a_por_revisar` · `test_deseo_de_la_serie_entera_no_basta` · `test_deseo_de_otra_serie_o_numero_no_basta` · `test_deseo_que_no_se_esta_descargando_no_basta` |
| R3 | `test_nombre_dudoso_no_crea_numero` (anual, paquete, tomo, letra, otro título, otro volumen) |
| R4 | `test_anio_anterior_a_la_serie_no_crea_numero` |
| R5 | `test_numero_fuera_de_la_lista_no_se_crea` · `test_sin_lista_basta_el_deseo` |
| R6 | `test_comicinfo_con_otro_numero_no_crea` |
| R9 | `test_dos_importaciones_no_duplican_el_numero` · `test_se_usa_el_numero_creado_mientras_tanto` |
| R10 | `test_si_falla_la_creacion_va_a_por_revisar` |
| R11 | Las de `test_b23_flujo_pg.py`, sin cambios |
| R12, R14 | `test_dice_si_la_fuente_tiene_el_numero` · `test_sin_lista_no_dice_nada` · `test_con_mayoria_fuera_no_dice_nada` |
| R12 | `test_confirmado_no_marca_mas_que_hoy` |
| R13, R17 | `test_fuera_de_la_lista_no_entra_en_ninguna_seleccion` · `test_la_senal_se_firma` |
| R15 | `test_fuera_de_la_lista_se_marca_a_mano` · `test_numero_escrito_por_la_persona_manda` |
| R16 | `test_explica_por_que_queda_fuera` |
| R18 | `test_numero_con_letra_no_recibe_texto` |

## 6. Aceptación

1. Las pruebas en verde, tras acreditar el rojo, y las suites afectadas también. Una sola PR con las dos partes.
2. **Antes de fusionar, una medición de solo lectura en la Pi, con autorización aparte.** Dirá cuántos vínculos actuales contradice la lista y cuántos deseos
   abiertos tienen ya su archivo en «Por revisar». Si la lista contradice más del 1 % de los vínculos de series con lista (umbral provisional), se revisa R13 con el PO.
3. Después de desplegar, el PO pide un número que le falte y comprueba que entra en su serie y que el deseo se cierra.

## 7. Fuera de alcance

- Recuperar los archivos pedidos que ya estén en «Por revisar». La medición dirá si merece la pena.
- Cerrar un deseo que aún se está buscando cuando dejas tú el archivo. Hoy tampoco se cierra.
- Los 42 archivos con serie y sin número que no salen en «Por revisar». Siguen en «Pendientes por carpeta», donde la serie aparece sugerida.
- Enlazar series con Comic Vine o pedir la lista de las que no tienen total (D4 de BL-NUM1).
- Números con letra, anuales y especiales; crear series; seguir cada descarga por su identificador.
- Que `Vol. 2` restrinja las ediciones compatibles (M5 del [corpus](especificacion-corpus-regresion-parser.md)). Lo cubre en parte BL-MATCH1; el resto queda pendiente.

## 8. Decisiones del PO

| Id | Decisión | Recomendación |
|---|---|---|
| **D-1** | Alcance | **Las dos partes en una PR.** La A se repite con cada descarga; la B es pequeña y evita crear números inventados |
| **D-2** | ¿La parte A depende del ajuste «Crear el número al importar»? | **No.** El ajuste viene apagado y habla de series sin números. Aquí el número lo has pedido tú. Alternativa: exigirlo encendido |
| **D-3** | ¿Qué deseos valen? | **Solo los que están en «Descargando…»**, que son los que ZascArr cierra hoy (BL-CICLO1, R2). Alternativa: cualquiera abierto, para los archivos que dejes tú; obliga a cambiar también el cierre, o ZascArr volvería a descargar el mismo número |
| **D-4** | ¿Un número confirmado por la fuente se marca solo? | **No.** Mantiene lo decidido en BL-INT12: la propuesta automática es estricta. Marcaría 18 archivos más, pero solo ahorra un clic por carpeta y puede meter un cruce en la serie equivocada |
| **D-5** | ¿Se hace la pantalla «completar catálogo»? | **No.** Hoy serviría a 25 archivos de una serie, y el asistente ya los resuelve en 8 pasadas |
