# Candidata: guarda semántica sobre la cantidad declarada (BL-IA08a, resultado de M1)

> **Candidata a experimentación, no aprobada.** El prompt V4 sigue en producción. Sin llamadas al modelo, gasto ni cambios de producción. Solo cifras agregadas; las anotaciones y los casos viven en local (600).

## 1. Qué se midió

M1 (anotación del PO sobre las 40 explicaciones de MA, a ciegas; D6) y M1-bis (revisión no ciega del uso de la cantidad declarada).

| M1: explicaciones de acierto | Fase A antigua | Fase A enriquecida |
|---|---:|---:|
| Aciertos con explicación respaldada («sí») | 5 | 1 |
| Aciertos parcialmente respaldados | 7 | 9 |

**Limitación de M1:** la hoja ciega ocultaba la cantidad y las fichas alternativas; la rama enriquecida cita la cantidad con frecuencia y salió penalizada por el instrumento. **28 «parcial» no son 28 alucinaciones.**

**Corrección de una cifra previa (2026-12-14):** una primera selección de M1-bis usó una expresión regular imprecisa (contó «declara» del archivo). Revisadas a mano, **citan de verdad una cantidad 8 de las 18 explicaciones de la rama enriquecida y ninguna de las 20 de la rama antigua** (cuya ficha no la lleva).

## 2. Hallazgos de M1-bis (anotación auxiliar, pendiente de la v2)

- **Sin uso como identidad** en lo anotado; la mayoría la usa como apoyo («no contradice»).
- **Un abuso claro de existencia:** una abstención afirma que dos colecciones «admiten el número 21» apoyándose en sus recuentos (32 y 35 números). **Una decisión prudente justificada con un razonamiento bibliográfico incorrecto** es la razón de conservar M1 como métrica independiente del acierto.
- Dos explicaciones **ya aplican la regla por su cuenta** («los recuentos 32/35 no bastan para distinguirlas»).
- Faltaban las fichas candidatas en las abstenciones; la hoja v2 las incluye.

## 3. Decisión del PO (2026-12-14)

Mantener la cantidad declarada de la Fase A (sigue en `main`) y **no cambiar V4 en producción hasta medir** la guarda.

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

## 7. Pendiente

M1-bis v2 (8 explicaciones, con fichas de las abstenciones); cruce final con las ramas; decisión sobre experimentar la guarda.
