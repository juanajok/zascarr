# Especificación BL-WK1: marcar los números que tengo en papel

> **Estado:** 2027-01-02. Issue #339. Especificación sin código, pendiente de que el PO valide las decisiones de §2.

## 1. Historia

Como coleccionista que también compra en papel, quiero marcar los números que tengo en papel, para que ZascArr no me los cuente como faltantes ni los busque.

**Hoy:** ZascArr solo sabe que tienes un número si hay un archivo. Lo que está en la estantería sale en «Te faltan» y, si la serie busca lo que falta, se pide.

## 2. Decisiones

| D | Decisión | Por qué |
|---|---|---|
| D-1 | La marca se guarda en la serie, como lista de números (`series.numeros_en_papel`), no en la ficha del número | Un número que te falta no suele tener ficha. Crearla solo para marcarlo llenaría el catálogo de fichas vacías |
| D-2 | «En papel» es un estado aparte. No cuenta como archivo: ni «En tu biblioteca», ni lectura, ni descarga al dispositivo | No hay nada que abrir. Mezclarlos haría mentir a las pantallas que ofrecen «Leer» |
| D-3 | Una serie está completa si cada número está en archivo o en papel | No te falta nada. La ficha dice cuántos hay de cada uno |
| D-4 | Lo que está en papel no se pide solo, con ninguna política. La serie tiene una casilla, apagada: «Buscar también la copia digital de lo que tengo en papel» | Criterio 3 de la issue |
| D-5 | Pedir a mano un número en papel sí funciona | Es un gesto expreso: quieres el archivo |
| D-6 | Si llega el archivo de un número en papel, cuenta como archivo y la marca se conserva | Sigues teniendo el papel. Si luego falta el archivo, vuelve a «en papel» y no a «te falta» |
| D-7 | Solo números enteros de grapa | Es lo que cuentan los huecos. Anuales, especiales y tomos quedan fuera (§6) |

D-1 y D-2 van al ADR 0037, porque cambian qué significa «tener» un número.

## 3. Contrato

### R1. Marcar
En la ficha de la serie, «Tengo números en papel» abre una página con un campo que admite números y rangos: «1-50, 53». Sirve también si no se conoce el total de la serie.
Un texto que no se entiende, un número fuera de rango o más de 1.000 números a la vez se rechazan sin guardar nada, y se explica.

### R2. Revisar y confirmar
Antes de guardar se ve la lista de números y, aparte, cuáles:
- ya estaban marcados;
- tienes también en archivo;
- no figuran en la lista de números de la serie, si se conoce.

Nada cambia hasta confirmar. Repetir la petición no cambia nada.

### R3. La ficha de la serie
Un bloque «En papel (N)» junto a «Te faltan» y «En tu biblioteca». El resumen dice «50 números en total — 12 en tu biblioteca, 30 en papel, te faltan 8».
Un número con archivo y marca sale solo en «En tu biblioteca».

### R4. Huecos
«Te faltan», el filtro de la Biblioteca, el Inicio, las colecciones, «Quiero completar» y la API de huecos dejan de contar lo que está en papel.
El cálculo en Python y el del filtro en SQL dan siempre lo mismo.

### R5. Búsqueda
Con la casilla de D-4 apagada, no piden números en papel:
- la política de la serie ni la de su colección, tampoco «Todos»;
- el seguimiento de números nuevos;
- «Pedir los números que faltan» de una saga.

Al marcar, lo pedido por la política que aún no ha empezado se retira, igual que al cambiar de política. Una descarga en marcha sigue, y los deseos pedidos a mano no se tocan: la revisión de R2 avisa de ambos.
Con la casilla encendida, la política pide esos números, pero siguen saliendo como «en papel».

### R6. Quitar la marca
Desde la misma página, con el mismo campo y la misma revisión. El número vuelve a contar según tenga archivo o no. No cambia nada más.

### R7. Sin efectos en el disco
Ninguna de estas acciones crea, mueve ni borra archivos.

### R8. Quitar o reasignar la serie
Retirar la serie de ZascArr borra sus marcas, y la confirmación dice cuántas son. Asociarla a otra edición las conserva.

## 4. Datos

Una migración añade a `series` la lista `numeros_en_papel` (vacía) y la casilla `papel_tambien_digital` (apagada). Bajarla **pierde las marcas**: no hay dónde guardarlas.
Van en la fila de la serie para que la ficha no necesite más consultas.

## 5. Pruebas (`tests/test_numeros_en_papel_pg.py`, con PostgreSQL real)

| P | Comprueba | Criterio |
|---|---|---|
| P-1 | Revisar no guarda; confirmar sí; repetir no duplica; las entradas no válidas no guardan nada | 1 |
| P-2 | Un número en papel no falta en la ficha, el filtro, el Inicio, las colecciones, «Quiero completar» ni la API | 2 |
| P-3 | Python y SQL coinciden con archivo, papel, los dos y ninguno; con total y con lista de números | 2 |
| P-4 | Con las políticas «lo que falta» y «Todos», el seguimiento y la saga no piden; con la casilla, la política sí | 3 |
| P-5 | Al marcar se retira lo de la política sin empezar; lo manual y lo que está en marcha siguen | 3 |
| P-6 | Quitar la marca deja el número como estaba y no toca fichas, lecturas ni archivos | 4 |
| P-7 | Una carpeta de prueba queda idéntica tras marcar y quitar | 5 |
| P-8 | Llega el archivo y luego desaparece: «En tu biblioteca» y después «en papel» | D-6 |
| P-9 | Retirar la serie avisa de las marcas; la migración sube y baja | R8 |

Además, recorrido en la máquina virtual a 375 y 1280 px.

## 6. Fuera

Anuales, especiales y tomos en papel; dónde está guardado, su estado o los préstamos; códigos de barras; importar una lista de Whakoom (#338); y las marcas en la exportación a hoja de cálculo.
