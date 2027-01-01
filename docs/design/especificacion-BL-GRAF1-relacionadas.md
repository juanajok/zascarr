# Especificación BL-GRAF1 (primera entrega): relacionadas en tu biblioteca

> **Estado:** 2027-01-01. El PO pidió la historia el 2026-12-28 ([ADR 0036](../adr/0036-funciones-de-ia-sin-esperar-a-la-primera.md)) y delegó los
> detalles; las decisiones de §2 son de quien implementa y las valida en la PR. **Sin IA:** las propuestas de relaciones nuevas son otra entrega,
> con confirmación, procedencia, permiso propio y dictamen de SecOps.

## 1. Historia

Como coleccionista, quiero ver qué otras series mías tienen que ver con esta y por qué, para redescubrir lo que ya tengo.

**Hoy:** «Más en tu biblioteca» enseña cuatro series cualesquiera con «Mismo autor» o «Mismo género». No dice qué autor, no ordena y no
tiene en cuenta sagas ni personajes. Una misma serie puede salir dos veces.

## 2. Decisiones

| D | Decisión | Por qué |
|---|---|---|
| D-1 | Se relaciona por **saga, autor y personaje**; el género solo rellena | Son hechos registrados y concretos. «Mismo género» une series que no tienen nada más en común |
| D-2 | Autor es quien firma guion o dibujo en las dos series | Un rotulista o un traductor comunes no relacionan dos obras para quien lee |
| D-3 | Universo y serie madre quedan fuera | Las columnas existen, pero ningún código las rellena: nunca saldría nada |
| D-4 | Se calcula al abrir la ficha; no se guarda. Sin migración | Son datos que ya están; guardarlos obligaría a mantenerlos al día |
| D-5 | No se fusionan nombres parecidos | «Frank Miller» y «Miller, Frank» son dos autores hasta que alguien los una |

## 3. Contrato

### R1. Qué series
Otras series con algún archivo disponible que compartan una saga, un autor (D-2) o un personaje. Cada serie sale una vez, con todas sus razones.
Orden: las que comparten saga, luego autor, luego personaje; a igualdad, las que comparten más cosas, y por título. Ocho como mucho. Si hay menos de
cuatro, se completa hasta cuatro con series del mismo género.

### R2. Por qué
Cada tarjeta nombra la razón: «Saga: …», «Autor: …» o «Autores: …», «Personaje: …» o «Personajes: …», «Género: …». Dos nombres como mucho por
razón y «y N más».

### R3. Tirar del hilo
Debajo, enlaces «Todo lo de …» a la Biblioteca filtrada por ese autor o personaje, solo si lo comparten dos o más series de R1. Seis como mucho, autores antes.

### R4. Coste
Una consulta. El bloque se carga después de la ficha, como «Sagas», para no retrasarla (#1729). Sin relaciones no queda ningún bloque.

## 4. Pruebas (`tests/test_relacionadas_pg.py`)

| P | Comprueba |
|---|---|
| P-1 | Saga, autor y personaje: orden, una tarjeta por serie y sus razones |
| P-2 | No salen la propia serie, las que no tienen archivo disponible ni las que solo comparten rotulista |
| P-3 | El género solo rellena hasta cuatro |
| P-4 | «Todo lo de …» con dos o más, y el enlace filtra la Biblioteca |
| P-5 | Topes de series, nombres y enlaces; una sola consulta |
| P-6 | La ficha lo pide aparte y no lo calcula; sin relaciones, la respuesta va vacía; una serie que no existe da 404 |

## 5. Fuera

Propuestas de IA, editar relaciones a mano, unir autores repetidos, universos y fichas propias de autor o personaje.
