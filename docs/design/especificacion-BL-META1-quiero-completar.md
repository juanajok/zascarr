# Especificación BL-META1: «Quiero completar», objetivos de colección

> **Estado:** primera entrega, 2027-01-01. El PO pidió implementar la historia el 2026-12-28 ([ADR 0036](../adr/0036-funciones-de-ia-sin-esperar-a-la-primera.md))
> y delegó las decisiones de detalle; las de §2 son de quien implementa y las valida en la PR.
> **Sin IA.** Que un servicio de IA proponga objetivos es la segunda entrega, con permiso propio y dictamen de SecOps.

## 1. Historia

Como coleccionista, quiero apuntar las series y sagas que me propongo completar y ver cuánto me falta de cada una, para no perder de vista
lo que persigo entre cientos de series.

## 2. Decisiones

| D | Decisión | Por qué |
|---|---|---|
| D-1 | Lista aparte de «Quiero leer» | Leer y conseguir son avances distintos: se puede terminar lo que se tiene y que falten números |
| D-2 | Solo se ofrece donde lo que falta **se puede calcular** y falta algo | BL-OBJ1 §2: el 2026-12-24 solo era calculable en 58 de 290 series. Un porcentaje inventado engaña |
| D-3 | Cinco como mucho | Igual que «Quiero leer»: es una lista de lo que se persigue, no otro catálogo |
| D-4 | No cambia «Qué buscar», Deseados ni nada más | La historia excluye ejecución y avisos. Pedir lo que falta sigue siendo una acción de la ficha |
| D-5 | Tabla nueva, `completion_goals` | Añadir un tipo a `reading_goals` obligaría a cambiar sus claves únicas; una tabla aparte se deshace sin tocar lo apuntado para leer |

## 3. Contrato

### R1. Apuntar y quitar
- Botón neutro «Quiero completarla» en la ficha de una **serie** a la que le faltan números calculables (junto a «Te faltan (N)»: la cabecera
  ya está en su presupuesto de palabras) y en la de una **saga** con números que
  no tienes. Apuntada, dice «Ya no quiero completarla» y sigue visible aunque deje de faltar nada.
- Sin JavaScript. Repetir no duplica. Con cinco no guarda y lo dice.
- El servidor no apunta una serie cuyo avance no se puede calcular, ni una marcada «No la voy a completar», y lo explica.
- No pide el aviso legal: no busca ni descarga.

### R2. En el Inicio
Bloque «Quiero completar» tras «Quiero leer», solo si hay algo apuntado, del más antiguo al más reciente. Cada tarjeta: portada, título, barra,
«12 de 15 · te faltan 3», enlace «Ver lo que falta» a la ficha y «Quitar». Si el bloque falla, el Inicio se pinta sin él.

### R3. Qué cuenta
- **Serie:** lo mismo que «Te faltan (N)» en su ficha (`huecos_de_serie`). No hay otra cuenta.
- **Saga:** sus números enlazados; «tienes» los que la ficha da por disponibles, también en un tomo.
- Con todo: «Completa». No se quita sola; si aparece un número nuevo, vuelve a faltar.
- Si el avance deja de poder calcularse: «Ahora no se puede calcular lo que falta». Si luego se marca «No la voy a completar»: lo dice. Ambas
  siguen con «Quitar» y sin barra.

### R4. Datos
Tabla `completion_goals`: `id`, `series_id` o `story_arc_id` (exactamente uno, únicos, borrado en cascada) y `created_at`. Migración 0060,
aditiva y con vuelta atrás, que solo borra lo apuntado aquí. El tope usa un cerrojo de transacción propio.

## 4. Pruebas (`tests/test_quiero_completar_pg.py`)

| P | Comprueba |
|---|---|
| P-1 | Apuntar y quitar serie y saga por la web; repetir no duplica; lo que no existe, 404 |
| P-2 | Cinco como mucho, también a la vez, y sin contar las de «Quiero leer» |
| P-3 | La serie da la misma cuenta que su ficha; la saga, la de sus números |
| P-4 | No se ofrece ni se acepta sin cuenta fiable, completa o «No la voy a completar» |
| P-5 | Completa, reabierta, no calculable y «No la voy a completar» |
| P-6 | El Inicio la enseña y la quita; sin nada o con fallo, no cambia |
| P-7 | Apuntar no crea deseos ni cambia «Qué buscar» |
| P-8 | Migración: un destino, sin repetir, en cascada y con vuelta atrás |

## 5. Fuera

Propuestas de IA, avisos, fechas límite, porcentajes de colecciones enteras y buscar desde el Inicio.
