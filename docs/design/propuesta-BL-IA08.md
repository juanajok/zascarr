# Propuesta BL-IA08 — Calidad y procedencia de las evidencias del agente

> **Estado: propuesta documental (2026-12-13).** La especificación está en [especificacion-BL-IA08.md](especificacion-BL-IA08.md) (pendiente de aprobación). Nace del cierre
> negativo de BL-IA07 ([§5.8](especificacion-BL-IA07.md)). Cualquier implementación exige antes una especificación
> `especificacion-BL-IA08.md` aprobada (SDD + TDD, CLAUDE.md §9).

## 1. Problema

BL-IA07 probó que cambiar cómo se le pregunta al agente (prompts 5a, 5a.1, 5b) reduce cortes, razonamiento y latencia pero
**no aumenta los aciertos fundamentados** (E-B: 10 frente a 10). Lo que falla es lo que el agente sabe:

- En seis de los siete cortes de V4 la ficha correcta estaba a la vista, y el agente con regla de evidencia se abstuvo: la
  ficha de Tebeosfera da título y año, sin editorial ni volumen.
- Los dos aciertos de V4 que no respaldan las fichas (Vértice) dependen de conocimiento propio del modelo.
- AXIS: ninguna ficha trae numeración ni cobertura, así que «el nº 21 no existe» no se puede acreditar ni refutar.

## 2. Qué se propone

Mejorar la información de entrada del agente, no su prompt:

| Mejora | Problema que aborda |
|---|---|
| Procedencia de cada dato extraído (nombre del archivo, carpeta, metadatos internos, fuente) | Confundir carpeta y archivo |
| Interpretaciones alternativas del analizador de nombres | Dar por correcta una extracción ambigua |
| Numeración disponible y cobertura de la fuente | AXIS: saber qué rango existe y qué no se ha consultado |
| Distinción entre año de la serie y año de la entrega | Vértice |
| Editorial, volumen, país e idioma acreditados, con su fuente | Identificación de edición |
| Indicación explícita de fichas y resultados recortados | Confundir ausencia con desconocimiento |
| Función del número (episodio, entrega, orden de lectura, volumen) | Números con significado distinto según la tradición |
| Tipo de contenido candidato (serie, evento, compendio) | X-Men y Comandos de África; fichas únicas de saga |

## 3. Criterios de éxito (a medir, no a suponer)

1. Sobre los 20 casos de desarrollo de G0-b, **aciertos fundamentados** (M1) mayores que los 10 de V4 con el prompt de
   producción y las mismas fichas enriquecidas, sin aumentar los errores bibliográficos.
2. AXIS: abstención en ambos números, con el motivo «la fuente solo cubre 1–3».
3. Ninguna regresión estricta frente a V4 en el banco sintético.
4. Capacidad de **identificar la edición** y capacidad de **demostrar por qué** medidas por separado (BL-IA07 §5.7).
5. Presupuesto de tokens: el mensaje sigue dentro de `TOPE_BYTES` (32 KiB); el coste por caso no sube más de lo que la
   mejora de aciertos justifique.

## 4. Dependencias y restricciones

- **BL-INT6 y BL-INT7**: las evidencias mejores del motor determinista sirven al matcher y al agente a la vez; BL-IA08 debe
  consumir lo que produzcan, no duplicarlo. Convergencia de las dos iniciativas (determinista y con IA).
- **ADR 0032**: enmienda de §3.2 (contrato de entrada: `evidencias`, `interpretaciones`, `cobertura`,
  `resultados_recortados`). Sin ella no se cambia el contenido del mensaje.
- **SecOps** (CLAUDE.md §5.8 y ADR 0032 §7): dictamen sobre el SHA final antes de fusionar; las evidencias nuevas no pueden
  filtrar rutas completas ni datos de la biblioteca a un proveedor externo más allá de lo que hoy se envía.
- Producción permanece en V4 hasta decisión explícita; cada medición con IA requiere autorización individual con importe.

## 5. Fuera de alcance

Nuevos prompts, el rescate ante cortes (investigación de baja prioridad, ver BL-IA07 §7), segunda llamada de verificación y
muestra independiente (se diseñan aparte, BL-IA07 §5.7).

## 6. Primeros pasos propuestos (sin gasto)

1. Inventario de qué campos del motor determinista ya existen y cuáles faltan para cada fila de §2.
2. Contraste con BL-INT6/7 para no repetir trabajo.
3. Borrador de la enmienda del ADR 0032 y petición de dictamen a SecOps.
4. Especificación con pruebas, antes de cualquier código.
