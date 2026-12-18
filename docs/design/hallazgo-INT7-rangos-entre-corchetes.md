# Hallazgo: un rango entre corchetes no se reconoce como rango (BL-INT7a / BL-INT7a.1)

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
cuyo nombre lleva un rango dentro de corchetes (3 vinculados). En ninguno 7a.1 emite `rango`; en 2 el
`numero_escrito` coincide con una de las dos cifras del rango y en los otros 2 el parser vigente
no da número. Formas: `[a #a-a a]` (3) y `[a-a #a-a a]` (1).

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
