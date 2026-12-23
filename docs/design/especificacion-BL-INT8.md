# Especificación BL-INT8 — Identificar serie, edición y número contra el catálogo, en modo sombra

> **Estado: PROPUESTA, sin aprobar** (2026-12-24). No se programa nada hasta que el PO apruebe §9.
> **Benchmark:** [`benchmark-BL-INT8-identificacion-conjunta.md`](benchmark-BL-INT8-identificacion-conjunta.md).
> **Depende de** BL-INT4 y BL-INT7b-1…3, fusionadas. No depende de la PR 1596.
> **Medido** en local sobre los 6.182 nombres guardados el 2026-12-21, con el código de `71ab00c6` para el resolutor. Sin tocar la Pi.
> **Datos:** nombres sintéticos (`Zorvak`); de la biblioteca, solo recuentos.

## 1. Qué se quiere saber

¿Cuántos archivos más identificaría ZascArr, y cuántos mal, si probara **todas** las lecturas razonables del nombre contra el catálogo en vez de una?

**Modo sombra:** se calcula la decisión nueva junto a la de hoy, se comparan y no se aplica ninguna. «Edición» es otra `Series` (ADR 0020), así que
identificar serie y edición es elegir la `Series` correcta entre las que comparten título.

## 2. Lo que ya se sabe: el techo

Recuento local de los 1.414 pendientes, con el resolutor completo:

| Situación | Pendientes |
|---|---:|
| El resolutor da el mismo número que hoy | 940 |
| Da un número donde hoy no hay, o uno distinto | 18 |
| No decide, pero ofrece algún número que hoy no se prueba | 109 |
| No decide y no aporta ningún número nuevo | 347 |

- **Las lecturas nuevas del número afectan, como mucho, a 127 pendientes (9 %).** Es un techo: cada uno necesita además que la serie esté en el catálogo.
- **La mayoría no depende del número.** En el embudo del 2026-12-02, 336 de 589 archivos sin vínculo no tenían ninguna serie candidata y 226 no tenían
  título o número. Son dos fotos distintas y no se suman.
- **Esta historia puede acabar en «no conectar».** Es un resultado válido: diría que el trabajo útil está en dar de alta series.

Por eso el informe dice, además de la mejora, **en qué paso se queda cada pendiente** (§3.4).

## 3. Contrato

### 3.1 Dónde vive

Se amplía `zascarr-interpretar`, que ya tiene la transacción `REPEATABLE READ, READ ONLY`, el `ROLLBACK` y los errores aislados. Sin herramienta nueva.

```text
zascarr-interpretar --registrados --sombra [--casos RUTA]
```

| Opción | Efecto |
|---|---|
| `--registrados` | La población son las filas de `files` que no están desaparecidas ni ignoradas, no una carpeta del disco |
| `--sombra` | Calcula las tres formas de §3.2 e imprime solo recuentos |
| `--casos RUTA` | Escribe los casos que cambian: id del archivo y decisión de cada forma, **sin nombres ni rutas**. Fichero nuevo, creado con permisos `600`; si ya existe, se niega |

La comparación es una función pura en `core/identificacion_sombra.py`. La decisión la sigue tomando `decidir_por_nombre`: no se escribe otro matcher.

### 3.2 Las tres formas que se comparan

| Forma | Qué hace |
|---|---|
| **A. Hoy** | `parsear_nombre` y `decidir_por_nombre`, como el importador |
| **B. Número** | Lo mismo, con el número `principal` del resolutor cuando lo hay |
| **C. Conjunta** | Prueba la lectura de hoy y cada lectura admisible contra el catálogo, y combina con §3.3 |

Lecturas admisibles: `principal` y `alternativas` con función de número editorial, número propio, tomo o candidato. Nunca un volumen, un año, una parte, una
posición ni un extremo de rango. Los valores repetidos se prueban una vez. **Máximo 4 lecturas por archivo**; si hay más, se cuenta como `demasiadas` y C se abstiene.

B y C cambian solo el número. Título, año, volumen, formato y las marcas de anual y especial son los de hoy, así que las guardas actuales (volumen, anual,
especial, ediciones y colecciones) siguen valiendo para cada lectura.

### 3.3 Cómo combina C

Un **destino** es una publicación que existe: serie y número del catálogo.

| Regla | Situación | Resultado |
|---|---|---|
| **C-1** | Todas las lecturas que llegan a un destino llegan al mismo | Ese destino |
| **C-2** | Llegan a destinos distintos | `ambigua`; no elige, aunque uno sea el de hoy |
| **C-3** | Ninguna llega a un destino | El resultado de A |
| **C-4** | Alguna lectura falla por un error técnico | `error`; no se compara |

- **El catálogo solo apoya.** Que un número no exista no descarta la lectura: puede faltar en el catálogo.
- **Sin puntos ni pesos**, como en BL-INT7b. Con C-2, C puede perder un destino que A tenía: se cuenta como `pierde`, no se esconde.

### 3.4 Qué se informa

**Comparación con A**, para B y para C, separando pendientes y vinculados:

| Clase | Significado |
|---|---|
| `igual` | Mismo resultado |
| `gana` | A no tenía destino y ahora lo hay |
| `pierde` | A tenía destino y ahora no |
| `otra_serie` / `otro_numero` | Los dos tienen destino y no coinciden |

**Paso en el que se queda cada pendiente**, el primero que falla: `sin_titulo`, `sin_serie`, `varias_ediciones`, `guarda`, `sin_numero`,
`numero_no_en_catalogo` o `identificado`. Una obra sin número cuya única serie candidata tiene una sola publicación sin número se cuenta aparte, como
`obra_entera_posible`; no se propone destino.

**Cada cifra lleva sus archivos y sus carpetas.** Los archivos de una carpeta no son observaciones independientes.

**Contraste con los vínculos**, separando los puestos a mano del resto. Es concordancia, no acierto: parte del catálogo se creó con esos mismos archivos y hay
vínculos erróneos conocidos (BL-VINC1).

**Cabecera obligatoria:** huella de los identificadores, huella de los módulos que deciden y tamaño del catálogo. Sin ella no hay informe (S-11 de BL-INT7b).

### 3.5 Qué no hace

- No escribe en la base de datos, no abre archivos y no consulta fuentes externas.
- No se ejecuta en el importador ni en la app, y no enseña nada al coleccionista.
- No cambia el matcher, el importador, «Por revisar» ni E4.
- No lee ComicInfo: los archivos identificados así se miden por el nombre, y el informe lo dice.
- No agrupa carpetas para decidir ni usa los vínculos de los hermanos.

## 4. Cómo se sabrá si mejora

1. **Ejecución** en la Pi, solo lectura, con autorización expresa para esa tanda.
2. **Hoja ciega** con todos los casos en que C gana, pierde o cambia de destino. Si pasan de 60, una muestra de 60 por carpetas, con semilla fija. No
   dice qué forma propone cada respuesta. La hoja es privada y no entra en el repositorio.
3. **Adjudicación** humana. Si es técnica o simulada, se dice y no se cuenta como humana.

| Id | Criterio para proponer la conexión | Tipo |
|---|---|---|
| G-1 | Ninguna escritura: los recuentos de `series`, `issues` y `files` no cambian | duro |
| G-2 | La forma A coincide con lo que decide el importador por el nombre | duro |
| G-3 | Ningún caso adjudicado en que A acierte y C proponga otro destino | duro |
| G-4 | C gana al menos **30 pendientes en 10 carpetas**, con 95 % de aciertos en los adjudicados | propuesta (D-3) |
| G-5 | La biblioteca entera se mide en menos de 3 minutos en la Pi | propuesta; el embudo tardó 22 s |

**Si no se cumple G-4, no se conecta** y el siguiente trabajo sale del recuento por pasos. Si se cumple, conectar es **otra especificación**.

## 5. Privacidad y seguridad

- La consola da solo recuentos. Los errores registran el tipo, nunca el mensaje.
- `--casos` guarda identificadores internos. Los nombres se cruzan después en local, con la captura privada.
- Ejecutarlo en la Pi exige que la versión desplegada lo incluya; desplegar es una decisión aparte.

## 6. Pruebas (SDD + TDD)

| Id | Prueba | Cubre |
|---|---|---|
| P1 | `test_a_es_la_decision_del_importador` | §3.2 A, G-2; con Postgres |
| P2 | `test_b_solo_cambia_el_numero` | §3.2 B |
| P3 | `test_c_un_solo_destino_lo_propone` | C-1 |
| P4 | `test_c_destinos_distintos_no_elige` | C-2, también si uno es el de hoy |
| P5 | `test_c_sin_destino_devuelve_lo_de_hoy` | C-3 |
| P6 | `test_un_error_no_se_compara` | C-4 |
| P7 | `test_numero_que_falta_en_el_catalogo_no_descarta_la_lectura` | §3.3 |
| P8 | `test_volumen_anio_parte_y_rango_no_son_admisibles` | §3.2 |
| P9 | `test_mas_de_cuatro_lecturas_se_abstiene` | §3.2 |
| P10 | `test_las_guardas_actuales_valen_para_cada_lectura` | Volumen, anual, especial, ediciones y colecciones |
| P11 | `test_clases_y_pasos_son_excluyentes_y_suman_el_total` | §3.4 |
| P12 | `test_obra_entera_posible_no_propone_destino` | §3.4 |
| P13 | `test_cada_recuento_lleva_archivos_y_carpetas` | §3.4 |
| P14 | `test_sin_huellas_no_hay_informe` | §3.4 |
| P15 | `test_no_escribe_nada_y_termina_en_rollback` | §3.5, G-1 |
| P16 | `test_la_salida_no_lleva_nombres_rutas_ni_titulos` | §5 |
| P17 | `test_casos_se_crea_con_0600_y_no_pisa_un_fichero` | §3.1 |
| P18 | `test_poblacion_sin_desaparecidos_ni_ignorados` | §3.1 |
| P19 | `test_importador_y_app_no_importan_la_sombra` | §3.5 |
| P20 | `test_las_opciones_actuales_no_cambian_su_salida` | `--carpeta`, `--banco`, `--contrastar` |

## 7. Ejemplos sintéticos

Catálogo: `Zorvak` (2001), con los números 1 a 6, y `Zorvak Vol. 2` (2015), con los números 1 a 20.

| Nombre | A. Hoy | C. Conjunta |
|---|---|---|
| `Zorvak Vol. 2 #12.cbr` | `Zorvak Vol. 2`, 12 | igual |
| Una lectura dudosa, 3 o 40, y solo existe el 3 | sin destino | número 3 (C-1); a comprobar en la hoja |
| Una lectura dudosa, 3 o 5, y existen los dos | sin destino | `ambigua` (C-2) |
| `Quendel 4.cbr`, sin esa serie en el catálogo | sin serie | igual; se cuenta en `sin_serie` |

## 8. Riesgos

- **Acertar por casualidad.** Los números bajos existen en casi cualquier serie, así que una lectura mala puede encontrar destino. Por eso la hoja ciega incluye
  todas las ganancias y G-3 es un criterio duro.
- **Optimismo con los vinculados.** Un archivo vinculado encuentra su propia publicación. A, B y C comparten ese sesgo; la mejora se juzga con los pendientes.
- **Muestra pequeña.** El techo son 127 pendientes; las conclusiones por familia serán débiles.

## 9. Decisiones para el PO

| Id | Pregunta | Recomendación |
|---|---|---|
| **D-1** | ¿Usar el identificador BL-INT8, reservado para «evaluación conjunta de interpretaciones»? La copia traducida que hereda la decisión del original (M9) quedaría fuera | **Sí**; M9, en otra historia |
| **D-2** | ¿Incluir la forma B, que solo cambia el número? | **Sí**: separa lo que aporta el número de lo que aporta el catálogo, y casi no cuesta |
| **D-3** | ¿Umbral de 30 pendientes en 10 carpetas y 95 % de aciertos? | **Sí**, fijado antes de medir; por debajo no compensa mantener otra vía de decisión |
| **D-4** | ¿Contar `obra_entera_posible` sin proponer destino? | **Sí**: el 2026-12-02 se estimaron unos 30 archivos; si se confirma, será una historia propia |
| **D-5** | ¿Permitir `--casos`, con identificadores y sin nombres? | **Sí**: sin él no se puede preparar la hoja ciega |
