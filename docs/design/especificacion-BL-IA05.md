# BL-IA05 — «Investigar pendiente»: aprovechar mejor lo que ya hay

**Estado:** **aprobada por el PO el 2026-12-11**, con la propuesta de D1. C3 no se programa hasta que SecOps
dictamine la enmienda al ADR 0032 (§5). Épica BL-IA (#1297). SDD + TDD (CLAUDE.md §9).

## 1. Problema

Sobre la muestra de 92 casos de G0-b, con la anotación corregida (análisis exploratorio, no es el informe
oficial):

| | Botón | Agente actual | Agente sin razonamiento (descartado) |
|---|---|---|---|
| Aciertos | 22 | 44 | 34 |
| Errores / propuestas | 1 / 23 | 32 / 76 (42 %) | 52 / 86 (60 %) |

El objetivo (ADR 0032 §6) es un error ≤ 5 %. Tres cosas observadas:

- el modelo **no recibe** el volumen ni el año que solo constan en la carpeta (`Superman Vol. 3`);
- se le ofrecen series de **otro volumen** que el que declara el archivo (`Vol2` frente a una serie de
  volumen 1; `v3` frente a una de volumen 4);
- las instrucciones no dicen que una traducción es otra edición ni que se abstenga ante un empate.

**Qué esperar.** Estos cambios **no bastan** para llegar al 5 %. De los 32 errores actuales, 12 son de una
misma serie cuya ficha correcta no se distingue con estos datos y 8 son casos que el PO anotó como
indeterminables. Lo que sí pueden corregir está sobre todo en los casos de volumen. Si no se alcanza el
objetivo, el siguiente paso a valorar es enviar la portada y la página de créditos (historia aparte).

## 2. Alcance

| | Cambio | Sale algún dato nuevo |
|---|---|---|
| C1 | Instrucciones al modelo (`VERSION_PROMPT` «2») | No |
| C2 | Descartar en la Pi las candidatas de otro volumen | No (salen menos) |
| C3 | Volumen y año sacados de la carpeta | **Sí: dos enteros** |

Fuera de alcance: imágenes; rellenar país e idioma de las fichas; descartar por números que faltan;
cambiar el botón, la búsqueda en fuentes, los topes o el razonamiento.

## 3. Contrato

### 3.1 C3 — Pistas de la carpeta

Función pura en `core/`, `pistas_de_carpeta(carpeta, nombre, analisis) -> (volumen, anio)`.

- Solo se mira la **carpeta inmediata** (`EntradaInvestigacion.carpeta`), nunca otra superior: a
  `volumen_para_la_guarda` se le pasa `Path(carpeta) / nombre`, nunca la ruta completa (SecOps, a).
- Solo si la carpeta pasa `carpeta_utilizable` (sin rutas ni valores de la instalación; SecOps, b).
- Solo si **la carpeta habla de la serie del archivo** (`core/volumen.habla_de(carpeta, analisis.titulo)`).
  Una carpeta de orden de lectura (`Flash (1987)` con un tebeo de Justice Society) no da nada.
- **Volumen:** el del nombre si lo hay; si no, el de la carpeta con `volumen_para_la_guarda` (reconoce
  «Vol» y «v», no «Tomo»; un año no es un volumen).
- **Año:** el del nombre si lo hay; si no, el único año de cuatro cifras **entre paréntesis** de la carpeta,
  entre 1900 y 2099 (el mismo rango que dice el ADR; SecOps, c). Si hay dos o más distintos, ninguno.
- El resultado alimenta **solo** `pendiente.volumen`, `pendiente.anio` y el descarte de §3.2. No cambia
  `Analisis`, la búsqueda en fuentes ni el botón.
- El nombre de la carpeta sigue sin salir, ni entero ni en parte.

### 3.2 C2 — Descarte local

Antes de construir el mensaje y antes de decidir sin modelo (`sin_modelo`):

- **Serie del catálogo:** se descarta si el archivo tiene volumen, la serie declara uno
  (`volumen_explicito(serie.volumen, serie.titulo)`) y son **distintos**.
- **Ficha:** se descarta con la misma regla (`volumen_explicito(ficha.volumen, ficha.titulo)`), o si su
  identificador es el que guarda una serie del catálogo descartada.
- Si el archivo o la candidata no declaran volumen, **no se descarta nada**.
- El año **no** descarta: el del archivo puede ser el de publicación del número, no el de inicio.
- Una candidata descartada no recibe referencia `r…`, así que no se puede proponer. Si no queda ninguna, el
  recorrido es el de hoy cuando no hay candidatas.
- El registro anota **cuántas** se descartaron, sin títulos ni identificadores.

### 3.3 C1 — Instrucciones

Se añaden a `PROMPT_SISTEMA`, sin ningún dato de la biblioteca:

> Una traducción publicada es una edición distinta de la original. Si «pendiente» trae volumen o año, no
> propongas una referencia que los contradiga. Si dos o más referencias encajan y ningún dato las
> distingue, abstente. Una abstención es preferible a una propuesta dudosa.

`VERSION_PROMPT` pasa a «2».

**D1 (decidida por el PO el 2026-12-11).** Una **traducción de aficionados**, que no es ninguna edición
publicada, se identifica con la edición original que traduce, porque conserva su numeración. A las
instrucciones se añade:

> Una traducción hecha por aficionados no es una edición publicada: corresponde a la edición original.

Límite conocido: las fichas casi nunca traen país ni idioma, así que la regla de la traducción tendrá un
efecto limitado.

## 4. Pruebas (primero en rojo)

| | Criterio |
|---|---|
| P1 | `Superman Vol. 3` + `Superman #01.cbr` → volumen 3 en el mensaje |
| P2 | Carpeta que no habla de la serie → ni volumen ni año |
| P3 | Dos años distintos en la carpeta → sin año; «Tomo 2» → sin volumen; `v2016` → sin volumen |
| P4 | El volumen y el año del nombre mandan sobre los de la carpeta |
| P5 | El mensaje no contiene ninguna palabra de la carpeta que no estuviera ya en el nombre del archivo, y `pendiente` solo lleva las claves previstas (SecOps, e) |
| P5b | Con «Vol» solo en una carpeta superior, o en una carpeta que no pasa `carpeta_utilizable`, no se deriva nada |
| P5c | El aviso de Ajustes dice que el volumen y el año pueden salir de la carpeta (SecOps, d) |
| P6 | Serie de volumen 1 y archivo `Vol2` → la serie no va en el mensaje, ni la ficha con su identificador |
| P7 | Sin volumen en el archivo o en la candidata → no se descarta |
| P8 | `sin_modelo` no devuelve una candidata descartada |
| P9 | Proponer una referencia descartada es imposible (no existe) |
| P10 | El mensaje de sistema lleva las reglas de §3.3 y `VERSION_PROMPT` es «2» |
| P11 | `entrada_desde_pendiente` y `entrada_desde_foto` dan el mismo mensaje |
| P12 | El botón da las mismas propuestas que antes |

## 5. Privacidad: enmienda al ADR 0032

El §3.2 del ADR dice hoy que el año y el volumen se derivan «del nombre, no de la carpeta» y que la carpeta
nunca sale. La enmienda permite **solo** estos dos enteros derivados de la carpeta inmediata, con las
condiciones de §3.1; el nombre sigue prohibido. El aviso de Ajustes se revisa para que lo diga. **SecOps
dictamina el SHA final de la enmienda antes de programar C3**, y el de la PR antes de fusionarla
(ADR 0032 §7, CLAUDE.md §5.8). C1 y C2 no cambian la lista.

## 6. Cómo se mide

- Los 92 casos ya usados sirven para **comprobar que no se rompe nada**, no para acreditar la mejora: las
  reglas se han diseñado mirándolos.
- La cifra que cuenta se mide sobre una **muestra nueva** de pendientes no usados, anotada a ciegas por el
  PO antes de ejecutar, con las equivalencias entre fuentes resueltas, y con la revisión ciega sellada.
- Los umbrales de G0-b no cambian.
- Ninguna llamada al proveedor sin autorización expresa del PO, con el gasto estimado.
