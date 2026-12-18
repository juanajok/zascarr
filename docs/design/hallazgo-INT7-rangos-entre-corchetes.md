# Hallazgos de la medición de 7a.1: rangos entre corchetes y títulos que terminan en cifra (BL-INT7a / BL-INT7a.1)

> Estado: **defecto reproducido, sin corregir**. Este documento solo lo registra; la corrección
> necesita especificación aprobada (SDD + TDD) y decisión del PO sobre dónde se hace.
> Fecha: 2026-12-18. Código de referencia: `main` en `ac7e1a2f` (BL-INT7a.1 ya fusionada).
> Los nombres son sintéticos («Zorvak»); no hay nada de la biblioteca real en este fichero.

## 1. Qué pasa

El mismo texto se trata distinto según vaya entre paréntesis o entre corchetes:

| Nombre sintético | Parser vigente | 7a y 7a.1 |
|---|---|---|
| `Zorvak (ABC #1-5 USA).cbz` | sin número, marcado como paquete | `rango` «1-5» (regla `D10-RANGO`), sin `numero_escrito` |
| `Zorvak [ABC #1-5 USA].cbz` | sin número, **no** marcado como paquete | `numero_escrito` = **1**; el «5» queda `descartado` (`etiqueta-con-cifra`, regla `P7A-ETIQUETA`) |
| `Zorvak [#1-5].cbz` | sin número | `numero_escrito` = **1**; el «5» `descartado` |
| `Zorvak #1-5 USA.cbz` | sin número | `rango` «1-5», sin `numero_escrito` (correcto) |

El defecto no lo introdujo 7a.1: 7a ya daba el mismo resultado para los dos primeros casos
(comprobado contra `numeracion.py` en `ac7e1a2f^1`). 7a.1 lo mantiene.

## 2. Por qué es un defecto

- **Rompe R4** de la especificación de BL-INT7: el extremo de un rango no pasa a ser, solo,
  el número editorial. Aquí el extremo inicial se promociona y el final se tira como «etiqueta».
- **Pierde información**: el rango deja de existir como expresión y la otra cifra se descarta
  con un motivo que no es el suyo.
- **Es incoherente**: la misma expresión cambia de función solo por el tipo de delimitador.
- El parser vigente tampoco lo trata como paquete, así que no hay una lectura «correcta» previa
  que proteger.

## 3. Alcance medido (solo agregados)

Medición de solo lectura del 2026-12-18 sobre la población presente en ese momento: **4 archivos**
cuyo nombre lleva un rango dentro de corchetes (3 vinculados). En ninguno 7a.1 emite `rango` y en los 4 da
`numero_escrito`; el parser vigente da ese mismo número en 2 y ninguno en los otros 2. Formas: `[a #a-a a]` (3) y `[a-a #a-a a]` (1).

Es un caso marginal, pero es el primer ejemplo medido de que 7a.1 conserva una promoción de
extremo; conviene cerrarlo antes de que 7b lo trate como evidencia.

## 4. Resultado deseado (propuesta, pendiente de aprobación)

1. Un rango dentro de corchetes se reconoce igual que dentro de paréntesis (`rango`, `D10-RANGO`).
2. Ningún extremo pasa a `numero_escrito` por sí solo (R4).
3. Una etiqueta con cifra (`[CRG]`, `[ABC]`) sigue sin ser número; solo cambia el tratamiento del
   rango contenido.
4. Pruebas de regresión con los cuatro nombres sintéticos de la sección 1 más el contraste con
   paréntesis, y una metamórfica: sustituir `( )` por `[ ]` en un grupo que contiene un rango no
   cambia la función de las cifras.

Dónde se corrige (una ampliación `BL-INT7a.2` o dentro de 7b) lo decide el PO. Hasta entonces, el
comportamiento actual queda como **conocido y no deseado**, distinto de «resultado aprobado».

---

# Segundo hallazgo: un título que termina en cifra se lee como rango decreciente

> Estado: **comportamiento actual conocido, no deseado en este caso**. Lo resuelve BL-INT7b con
> evidencia de carpeta; BL-INT7a.2 solo añade las pruebas de reconocimiento. Nombres sintéticos.

## 5. Qué pasa

Medición real de solo lectura (2026-12-18): de los 51 archivos que 7a daba con `numero_escrito` y 7a.1
no, **27 (el 52,9 %) pertenecen a una sola carpeta** y siguen el patrón `Zorvak 99 - 01`,
`Zorvak 99 - 02` … `Zorvak 99 - 27`. Los 27 están vinculados y el parser vigente coincide con 7a en todos.

7a.1 los lee como rango decreciente ambiguo (`AMB-RANGO-DECRECIENTE`, Enmienda N de la
especificación de BL-INT7a.1): conserva las dos cifras como `candidato` y no da `numero_escrito`.
La hipótesis más sólida es otra: «Zorvak 99» es el título, el guion separa título y número, y
01…27 es la numeración.

| Nombre sintético | Resultado actual de 7a.1 (`main`, `ac7e1a2f`) | Serie reconocida |
|---|---|---|
| `Zorvak 99 - 04` | dos `candidato` (`AMB-RANGO-DECRECIENTE`), sin `numero_escrito` | «Zorvak 99» |
| `Zorvak 99 - 99` | `numero_escrito` 99 | «Zorvak 99» |
| `Zorvak 99 - 100` | `rango` 99–100 | «Zorvak 99» |

El reconocimiento del título y el de los rangos pueden dar lecturas incompatibles entre sí. El módulo
devuelve la misma serie en los tres casos, lo que ya contradice las lecturas de rango.

## 6. Por qué no se corrige mirando solo el nombre

Un nombre aislado no distingue `[Título 99] - [Número 04]` de `[Título] [Rango 99 - 04]`. Lo que sí
distingue es el conjunto: en la carpeta, la primera cifra permanece constante y la segunda progresa
de forma correlativa. Esa es una pista de contexto, y el contexto lo resuelve 7b.

## 7. Qué se decidió (2026-12-18)

- 7a.1 **no se revierte**.
- Los otros 24 cambios de los 51 (14 «Tomo», 4 número propio de especial, 3 rango, 2 prefijo
  candidato, 1 codificación de URL) se aceptan como cambios de representación, pendientes de resolución
  semántica en 7b.
- La regla de cifras terminales del título (contraste con título reconocido, título del catálogo,
  repetición de la cifra fija en la carpeta, variación de la segunda cifra y marcadores editoriales
  explícitos) se incorpora a la especificación de BL-INT7b, con pruebas negativas para que un rango
  auténtico no se convierta en título de serie. **Sin excepciones para ningún título concreto.**
- La corrección de los corchetes y las pruebas de regresión de títulos terminados en cifra van en
  BL-INT7a.2 (solo reconocimiento).
- La aceptación definitiva de los 27 casos queda pendiente de la resolución contextual.
