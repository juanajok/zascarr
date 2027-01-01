# Resultado del piloto 2 (E4-2b) — numeraciones irregulares

> Solo lectura, 0 € de IA, sin llamadas al modelo. Solo **agregados**: los identificadores, slugs y respuestas se quedan en local (`~/zascarr-g0b/cap-a/e4-2b*`, 0600; ≤ 30 días). Tebeosfera tiene derechos sui generis: nada de su contenido en el repositorio.
> Preparado por la sesión de coordinación; los dictámenes de las reglas los fija el PO.

## 1. Coste y muestra
- **40 peticiones de 60** (26 + 14 de repetición dirigida), 0 errores, sin parada. Comic Vine 20, Tebeosfera 20; 3 reanálisis sin red.
- 20 objetivos: 5 volúmenes de Comic Vine (28 a 159 números) y 15 colecciones de Tebeosfera (12 nuevas + 3 controles ya capturados).
- La repetición volvió a pedir 10 de esos objetivos (8 de Tebeosfera y 2 de Comic Vine) tras corregir mi parser.

## 2. Dictamen por regla (provisional, del PO; recuento tras corregir los artefactos de lectura)
| Regla | Contraejemplo acreditado | Sin contraejemplo | No concluyente |
|---|---:|---:|---:|
| R-a registros = números ordinarios | 5 | 5 | 10 |
| R-b extremos declarados = límites editoriales | 2 | 8 | 10 |
| R-c cerrada ⇒ exhaustiva | 0 | 4 | 16 |
| R-d1 numeración entera consecutiva | 0 | 16 | 4 |
| R-d2 empieza en 1 | 2 | 14 | 4 |

- **R-a** (contradicción directa): 5 colecciones con variante, extra o especial entre sus registros. No prueba que falten entregas; prueba que los registros no equivalen a números ordinarios.
- **R-b**: **refutada para Comic Vine** en 2 de 5 volúmenes con la enumeración completa (103 de 103 y 158 de 158): `first_issue`/`last_issue` no son el menor y el mayor número de su propia enumeración (p. ej. declarados 31 a 100 frente a observados 1 a 103). Esos extremos **no deben usarse como límites editoriales ni para descartar números** (`limites_editoriales=False`). En Tebeosfera, inconclusa.
- **R-c**: sin contraejemplo; inconclusa en la práctica (16 de 20): ningún cierre está acreditado por una fuente independiente.
- **R-d1**: sin contraejemplo en los casos evaluables (no apareció ningún decimal ni sufijo). Los 4 inconclusos tienen registros sin literal o compuestos.
- **R-d2**: refutada con 2 colecciones que empiezan en **0** (secuencias enteras consecutivas del 0 al 13 y del 0 al 31).

## 3. Hallazgos nuevos
1. **Variante, extra y especial** existen como registros propios (5 colecciones).
2. **Registros sin literal** (3 colecciones): publicaciones únicas cuyo identificador no lleva número. No se concluye que no tengan número editorial.
3. **Numeración compuesta `N_año`** en una publicación periódica (12 registros): otro sistema de numeración; no se interpreta.
4. **Comic Vine**: la paginación a 100 se agotó sin pendientes ni duplicados en los 5 volúmenes (únicos = total declarado); los extremos de la fuente no coinciden con la enumeración en 2 de 5.
5. **Prefijo de número divergente** (slug de colección con un editor y slugs de número con otro): una colección con declarado «0 a 13» y 14 enlaces. Resuelto con **pertenencia por acuerdo con lo declarado** (cuatro condiciones, sin aceptar ajenos de forma indiscriminada).
6. **El recuento declarado y el de registros no coinciden** cuando hay variantes o extras (6 y 19 declarados frente a 7 y 20 registros en los controles).

## 4. Artefactos propios, corregidos con SDD
- «1 al 32» se leía mal (3 colecciones con falsos «extremos discrepantes»).
- Mi parser descartaba números legítimos de una colección con prefijo divergente.
- Un valor único en «Numeración» se trataba como rango de un solo número.
- Los registros sin literal producían falsos «extremos discrepantes».
La comparativa del parser anterior y el nuevo sobre las 10 capturas del piloto 1 es idéntica en 600 de 600 casos.

## 5. Lagunas de cobertura (sin candidatos locales; para una investigación posterior)
Decimales (22.1, 0.5, 1.5) · sufijos oficiales de portada (12A, 12B) · huecos documentados · numeración acumulada documentada.

## 6. Qué no se concluye
- **EXHAUSTIVA sigue bloqueada.** Ningún indicador de consistencia de recuento o de extremos acredita exhaustividad editorial.
- No se generaliza a Tebeosfera el comportamiento de una muestra de 15 colecciones.
- La separación en cuatro dimensiones del modelo de evidencia (registro bibliográfico, literal, clase de publicación, sistema de numeración) queda como entrada de BL-INT7b; no se implementa aquí.
