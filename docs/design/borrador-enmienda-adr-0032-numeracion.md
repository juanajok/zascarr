> **SUPERADO (2026-12-15):** la enmienda propuesta está redactada en [ADR 0032 §3.4](../adr/0032-agente-investigar-pendiente.md). Este borrador se conserva por el razonamiento.

# Borrador de enmienda del ADR 0032 — veredicto de numeración (BL-IA08b)

> **BORRADOR DOCUMENTAL (2026-12-14). No modifica el ADR 0032 ni el contrato de producción.** Requiere aprobación del PO y dictamen de SecOps sobre el SHA final
> (CLAUDE.md §5.8, ADR 0032 §7) antes de redactarse como enmienda y antes de programar nada (E4-3, que además espera a BL-INT7).

## 1. Qué se quiere

Que, para cada ficha de fuente, el proveedor de IA pueda recibir **el veredicto estructurado** que calcula el motor determinista
(`core/compatibilidad_numerica.py`, E4-1) sobre si el número del archivo es compatible con esa ficha, en lugar de tener que deducirlo de datos crudos.

## 2. Cambio mínimo propuesto a §3.2 (lista cerrada)

Se añade **un solo punto** a «De cada ficha recuperada por el código»:

> 11. **Compatibilidad numérica**, solo cuando el número del archivo está confirmado como entrega editorial: tres valores de vocabulario cerrado
> (`compatible`, `incompatible`, `indeterminada`), el **fundamento** (uno de los siete o más del vocabulario cerrado del comprobador) y un booleano de cobertura completa.

(La numeración de los puntos siguientes se desplaza.)

## 3. Lo que NO cambia ni se añade

- **No salen listas de números de la fuente**, ni extremos, ni cantidades nuevas: solo el veredicto. (Tras la revisión del PO, los extremos no acreditan nada por sí solos; no hay motivo para enviarlos.)
- Ningún texto libre de terceros: solo valores de un vocabulario cerrado, validados por el código antes de salir; un valor fuera de vocabulario se omite (falla cerrado).
- «Nunca salen»: la carpeta y las consultas derivadas de ella, rutas, sinopsis, URL, identificadores internos y datos de infraestructura siguen igual.
- Tope de 32 KiB y orden de recorte: el veredicto añade unas decenas de bytes por ficha; el tope **no se amplía** y se recorta como hoy. Hay que medir el efecto con la captura (en BL-IA08a, enriquecer añadió 388–794 bytes por caso).
- El modelo **sigue proponiendo**; la decisión es de la persona (ADR 0031).

## 4. El validador, aparte

Impedir que una propuesta que contradice una incompatibilidad acreditada llegue al coleccionista es una **restricción determinista del lado del servidor**, no un dato hacia el proveedor:
no cambia §3.2, pero sí la sección «La propuesta y la decisión» (§5) y debe describirse allí: solo actúa con `incompatible`, función confirmada y fundamento acreditado, y convierte la propuesta en una abstención con motivo visible.
Hasta que BL-INT7 confirme la función del número, el validador queda apagado o limitado a los casos que el parser ya trata sin ambigüedad.

## 5. Riesgos y cómo se cierran

| Riesgo | Cierre |
|---|---|
| Un falso `incompatible` bloquea una propuesta correcta | Descarte solo con enumeración exhaustiva **no vacía** o límites editoriales acreditados (hoy ninguna fuente da ninguno de los dos): en la práctica, el validador casi no actuará hasta E4-2; pruebas E4-C1…E4-C11 |
| El modelo trata `compatible` como identidad de la edición | El veredicto es una evidencia, no una identificación; la regla del prompt lo dirá y MB lo medirá |
| El veredicto cambia con el orden de las fuentes | Resuelto en E4-C8/C9 (resultado independiente del orden) |
| Datos de otra edición | Resuelto en E4-C5/C11 (ámbito) |

## 6. Orden de trabajo si el PO lo aprueba

1. Enmienda redactada y aprobada (+ SecOps). 2. BL-INT7 (función del número). 3. E4-2 (peticiones adicionales) con su autorización. 4. E4-3: veredicto en el mensaje y validador, con su especificación, pruebas en rojo y dictamen.
Ninguna de estas piezas se programa con este borrador.
