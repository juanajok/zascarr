# ADR 0035: las cinco funciones de IA ya no esperan al acierto de la primera

- Estado: **Decidido por el PO** · 2026-12-28. Sin dictamen de SecOps todavía.
- **Enmienda** el punto 12 del [ADR 0031](0031-asistente-ia-opcional.md) («ninguna otra función se especifica hasta superar el umbral»).

## Contexto

El ADR 0031 condicionaba cualquier otra función de IA a que las propuestas para pendientes alcanzaran
≥ 90 % de acierto y < 5 % de errores con confianza alta. G0 no se alcanzó y G0-b (ADR 0032) sigue sin veredicto.
El 2026-12-28 el PO pide implementar cinco capacidades de la épica #1297 que necesitan un modelo externo:
completar por contenido (BL-COMP1), redescubrir (BL-REDESC1), itinerarios (BL-ITIN1), relaciones de
conocimiento (BL-GRAF1) y objetivos de colección (BL-META1).

## Decisión

1. Se pueden especificar y programar sin esperar a ese umbral. **Activarlas sigue siendo de la persona**,
   función a función.
2. Todo lo demás del ADR 0031 queda igual: apagado por defecto, proveedor externo sin preconfigurar, lista
   declarada de datos y saneado único, tope de gasto con reserva previa, solo propone, sin navegación del
   modelo, sin nada que busque o valore descargas, y sin ejecución proactiva.
3. Cada función que envíe **datos nuevos** pide su propio permiso, distinto del de «Investigar con IA» y
   ligado al proveedor: si cambia la dirección, se vuelve a pedir.
4. G2 sigue midiendo «Investigar pendiente»; esta decisión no la da por superada.

## Consecuencias

- Se amplía lo que puede salir de la instalación (p. ej. qué series has leído y cuándo), antes de tener
  medida la utilidad de ninguna función de IA. Es el riesgo que se asume.
- SecOps dictamina cada PR que envíe datos nuevos antes de fusionarla.
