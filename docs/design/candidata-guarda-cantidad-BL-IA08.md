# Candidata: guarda semántica sobre la cantidad declarada (BL-IA08a, resultado de M1)

> **Candidata a experimentación, no aprobada.** El prompt V4 sigue en producción. Sin llamadas al modelo, gasto ni cambios de producción. Solo cifras agregadas; las anotaciones y los casos viven en local (600).

## 1. Qué se midió

M1 (anotación sobre las 40 explicaciones de MA, a ciegas; D6) y M1-bis v2 (revisión no ciega del uso de la cantidad declarada, con las fichas candidatas a la vista).

| M1: explicaciones de acierto | Fase A antigua | Fase A enriquecida |
|---|---:|---:|
| Aciertos con explicación respaldada («sí») | 5 | 1 |
| Aciertos parcialmente respaldados | 7 | 9 |

**Limitación de M1:** la hoja ciega ocultaba la cantidad y las fichas alternativas; la rama enriquecida cita la cantidad con frecuencia y salió penalizada por el instrumento. **28 «parcial» no son 28 alucinaciones.**

**Denominadores correctos.** Hay 4 filas sin explicación, 2 por rama. Quedan 18 explicaciones por rama, y **citan de verdad una cantidad 0/18 de la rama antigua (su ficha no la lleva) frente a 8/18 (44,4 %) de la enriquecida.** Una primera selección de M1-bis usó una expresión regular imprecisa (contó «declara» del archivo) y se corrigió a mano.

## 2. Resultado definitivo de M1-bis v2 (8 explicaciones de la rama enriquecida que citan la cantidad)

| Uso de la cantidad | Casos |
|---|---:|
| Apoyo correcto | 6/8 |
| Existencia | 1/8 |
| No concluyente | 1/8 |
| Identidad | 0/8 |
| Incorrecto | 0/8 |

- **Las 4 propuestas que citan la cantidad la usan de forma aceptable** (apoyo correcto, «no contradice»). El abuso y el caso dudoso pertenecen a **abstenciones**.
- **Un abuso de existencia, en una abstención:** afirma que dos colecciones «admiten el número 21» apoyándose en sus recuentos (32 y 35 números), sin acreditarlo. **Una decisión prudente justificada con un razonamiento bibliográfico incorrecto** es la razón de conservar M1 como métrica independiente del acierto.
- **Un caso no concluyente** (abstención): el recuento es correcto, pero «encajan» podría implicar una inferencia de compatibilidad injustificada.
- **Dos abstenciones aplican la regla por su cuenta** («los recuentos 32/35 no bastan para distinguirlas»): ejemplos positivos.
- **Alcance:** 8 explicaciones de una sola rama son una muestra demasiado pequeña para acreditar la seguridad o el beneficio general del campo.

## 3. Decisión del PO (2026-12-14)

Mantener la cantidad declarada de la Fase A (sigue en `main`), conservar la guarda como candidata experimental y **no cambiar V4 en producción hasta medir**. La anotación oficial de M1 queda intacta y MA sigue cerrada como inconclusa. **BL-IA08a se da por cerrada con esta PR.**

## 4. Texto candidato (variante experimental de V4)

> La cantidad declarada de entregas de una colección es un recuento bibliográfico. Por sí sola no acredita su numeración, sus extremos, su continuidad ni la existencia o inexistencia de una entrega concreta. Una colección de cinco entregas puede tener numeración distinta de 1 a 5. No utilices ese recuento para confirmar, descartar o desempatar una edición por el número del archivo. Puedes citarlo como dato descriptivo cuando figure en la ficha.

## 5. Relación con E4 y BL-INT7

Es coherente con el comprobador determinista (`core/compatibilidad_numerica.py`), que ya trata la cantidad como `indeterminada` sin importar su valor:

| Evidencia disponible | Veredicto sobre el nº 21 |
|---|---|
| 35 entregas declaradas | indeterminada |
| 12 entregas declaradas | indeterminada |
| Lista parcial que contiene el 21 | compatible |
| Lista parcial que omite el 21 | indeterminada |
| Lista exhaustiva que omite el 21 | incompatible |

Y con el parser semántico de BL-INT7 (la función del número). La guarda es una regla de prompt; el comprobador la hace **determinista**.

## 6. Cómo se experimentaría (sin autorizar)

Una variante «V4 + guarda» frente a V4, sobre la misma captura, con investigación emparejada (la limitación que dejó inconclusa a MA). Requiere especificación, pruebas de la variante, **autorización con importe** y dictamen de SecOps sobre el SHA final si toca el prompt de producción (CLAUDE.md §5.8 y ADR 0032 §7). Hasta entonces, V4.

## 7. Banco de regresión de IA (cuando se especifique el experimento)

Se incorporarán equivalentes **sintéticos** de cuatro explicaciones: dos ejemplos positivos (la cantidad no basta para distinguir ni descartar), un ejemplo negativo (la cantidad usada como existencia de un número) y uno de ambigüedad semántica («encajan» por cantidad). Sin datos de la biblioteca.

## 8. Pendiente (sin autorizar)

Experimento «V4 + guarda» (especificación, importe y SecOps), E4-2, E4-3 y nuevas llamadas al modelo. Siguiente avance de interés: conectar las evidencias semánticas de BL-INT7 con el comprobador determinista de E4.
