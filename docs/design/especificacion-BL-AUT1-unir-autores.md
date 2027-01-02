# Especificación BL-AUT1 (primera entrega): unir autores repetidos

> **Estado:** 2027-01-02. Issue #1739, encargada por el PO empezando por los autores. Las decisiones de §2 son de quien implementa y las valida
> en la PR. Sin IA. La segunda entrega, los personajes, está en §6.

## 1. Historia

Como coleccionista, quiero unir dos autores que son la misma persona, para ver juntas todas sus obras.

**Hoy:** «Frank Miller» y «Miller, Frank» son dos autores. Parten el filtro por autor de la Biblioteca y «Relacionadas en tu biblioteca».

## 2. Decisiones

| D | Decisión | Por qué |
|---|---|---|
| D-1 | El repetido no se borra: queda como **otro nombre** del que eliges (`creators.unido_a_id`) | Su nombre y su identidad en Comic Vine siguen reservados, así que una fuente que lo traiga encuentra al unido y no lo crea de nuevo. Evita una tabla de alias |
| D-2 | Sus créditos pasan al elegido y se anotan en el repetido | Todas las pantallas leen los créditos: ninguna tiene que saber de uniones |
| D-3 | Deshacer devuelve los créditos anotados. Los que lleguen después de unir se quedan en el elegido | No se sabe de cuál de los dos nombres vinieron |
| D-4 | Un solo nivel: quien ya tiene otros nombres puede recibir más, pero no unirse a un tercero sin deshacerlos antes | Encadenar uniones hace imposible deshacer una sola |
| D-5 | ZascArr propone los que tienen las mismas palabras en otro orden o con otra puntuación, y nunca une solo | «Juan Giménez» y «Juan Gimenez Martín» pueden ser dos personas |
| D-6 | No toca los archivos. El ComicInfo de un CBZ cambia solo si guardas sus datos, como hasta ahora | Unir es del catálogo |

## 3. Contrato

### R1. La página del autor: `/ui/autores/{id}`
Nombre, sus series con enlace, sus otros nombres con «Separar» y el buscador para unirlo a otro. Propone primero los parecidos (D-5). Se llega desde la
Biblioteca filtrada por un autor («Unir con otro autor»). La página de un nombre ya unido lleva a la del elegido.

### R2. Confirmar
Antes de unir se ven los dos, con sus series, y se elige qué nombre queda. Nada cambia hasta confirmar.

### R3. Unir y separar
En una sola transacción. Un crédito que ya tenían los dos no se duplica y, al separar, los dos lo conservan. Repetir la petición no cambia nada.
Un autor que no existe da 404; unir un autor consigo mismo o saltarse D-4 se rechaza y se explica.

### R4. Las fuentes
Comic Vine, Fandom y ComicInfo, al traer un nombre unido o su identidad, usan el elegido.

### R5. Buscar
El filtro por autor encuentra al elegido también por sus otros nombres y no ofrece los unidos.
Una búsqueda guardada o un enlace que apunte al repetido sigue funcionando: filtra por el elegido.

## 4. Pruebas (`tests/test_unir_autores_pg.py`)

| P | Comprueba |
|---|---|
| P-1 | Unir mueve los créditos sin duplicar y separar los devuelve, con créditos comunes |
| P-2 | Dos repetidos del mismo autor con el mismo crédito: separar uno y luego el otro |
| P-3 | Comic Vine, Fandom y ComicInfo usan el elegido; no nace un repetido |
| P-4 | Uno mismo, encadenar, repetir la petición y no existir |
| P-5 | Buscar por el otro nombre; propuestas con las mismas palabras; el filtro con el repetido lleva al elegido |
| P-6 | La página, la confirmación, unir y separar por la web; la Biblioteca enlaza; los nombres se escapan |
| P-7 | La migración sube y baja; bajarla separa a los unidos y devuelve sus créditos |

## 5. Fuera

Unir más de dos a la vez, y propuestas con IA.

## 6. Segunda entrega: personajes

**Hoy:** «Spider-Man» y «Spiderman» son dos personajes y parten el filtro y «Relacionadas», igual que los autores.

| D | Decisión | Por qué |
|---|---|---|
| D-7 | Mismas reglas y pantallas que los autores, con un solo código (`services/uniones.py`, `web/uniones.py`) | Dos copias se separarían con el tiempo |
| D-8 | También se proponen los que solo cambian en espacios o guiones («Spider-Man», «Spiderman»), en los dos casos | Es la variante más común en personajes |
| D-9 | No se proponen los que comparten solo una parte («Flash (Barry Allen)», «Flash (Wally West)») | Son personajes distintos. Se pueden buscar y unir a mano |
| D-10 | Si los dos salen en un número, el elegido conserva su marca de protagonista; al separar, cada uno recupera la suya | La unión no debe perder datos |

Contrato: R1 a R5 con `/ui/personajes/{id}` y el filtro por personaje. La única fuente que los crea es Comic Vine.

| P | Comprueba (`tests/test_unir_personajes_pg.py`) |
|---|---|
| P-8 | Unir y separar, con un número en común y su marca de protagonista |
| P-9 | Comic Vine usa el elegido, también si trae los dos nombres en un número |
| P-10 | Buscar, proponer y filtrar |
| P-11 | La web; un autor no se abre como personaje |
| P-12 | La migración sube y baja, y bajarla separa |
