# U55–U59 — Remates de la ronda de aceptación del 2027-01-01

Estado: escrita antes de programar; pendiente de la revisión del PO en la PR.

Origen: lo «observado y no corregido» de la [auditoría](auditoria-uat-2027-01-01.md) (§4). Perfiles simulados: no es una
prueba con personas. Mismas reglas comunes que [U44–U54](especificacion-U44-U54-ronda-uat.md).

## U55 — En el móvil, las tareas no tapan el menú ni el final de la página

Issue [1686](https://github.com/juanajok/zascarr/issues/1686) · P2 · XS

**Problema.** La pastilla «1 tarea» flota por encima del panel «Más» y de los últimos botones mientras dura una descarga.

**Contrato**

- **U55-C01.** Con el panel «Más» abierto, la pastilla no se ve ni recibe toques; al cerrarlo, vuelve.
- **U55-C02.** Al llegar al final de la página, ningún control queda debajo de la pastilla.
- **U55-C03.** En escritorio no cambia nada.

**Pruebas.** `tests/test_uat_remates.py` y `tests/test_uat_remates_pg.py`, con el criterio en el nombre.

## U56 — Deseados dice por qué no busca y sin jerga

Issue [1687](https://github.com/juanajok/zascarr/issues/1687) · P2 · S

**Problema.** Con el aviso legal sin aceptar, la pantalla dice «Próximo intento: ahora» aunque no se busca nada. «Cupo de política» no se entiende y «Buscar seleccionados» parece un enlace.

**Contrato**

- **U56-C01.** Con el aviso legal pendiente dice «Búsquedas en pausa hasta que aceptes el aviso legal» y ninguna fila anuncia un próximo intento.
- **U56-C02.** «Cupo de política» pasa a ser «Búsquedas automáticas», con las mismas cifras.
- **U56-C03.** «Buscar seleccionados» tiene aspecto de botón, sin ser el principal.

El límite por hora solo afecta a las búsquedas que completan series, no a los deseos pedidos a mano: el rótulo
completo es «Búsquedas automáticas para completar series».

**Pruebas.** `tests/test_uat_remates.py` y `tests/test_uat_remates_pg.py`, con el criterio en el nombre.

## U57 — La saga enseña antes su orden que el formulario

Issue [1688](https://github.com/juanajok/zascarr/issues/1688) · P2 · S

**Problema.** «Añadir un número» ocupa media pantalla antes de la lista de números.

**Contrato**

- **U57-C01.** El orden de lectura va antes que «Añadir un número», que queda plegado al final.
- **U57-C02.** Si al añadir hay un error, el formulario sale abierto con lo escrito.
- **U57-C03.** En una saga sin números, el formulario sale abierto.
- **U57-C04.** Tras añadir un número, el formulario sigue abierto para añadir otro.

**Pruebas.** `tests/test_uat_remates.py` y `tests/test_uat_remates_pg.py`, con el criterio en el nombre.

## U58 — Inicio lleva directo a registrar y la colección se edita con holgura

Issue [1689](https://github.com/juanajok/zascarr/issues/1689) · P2 · XS

**Problema.** El enlace del Inicio abre «Duplicados» por arriba, con el registro al final. El formulario «Datos y búsqueda» de una colección va apretado en una línea.

**Contrato**

- **U58-C01.** Los enlaces del Inicio para registrar llevan a `/ui/auditoria#registro`.
- **U58-C02.** En «Datos y búsqueda», cada etiqueta va sobre su campo.

**Pruebas.** `tests/test_uat_remates.py` y `tests/test_uat_remates_pg.py`, con el criterio en el nombre.

## U59 — La ficha de serie explica las marcas de los números

Issue [1690](https://github.com/juanajok/zascarr/issues/1690) · P2 · XS

**Problema.** «✓» marca los números que tienes sin leer, y los leídos van sin marca: se entiende al revés. Solo el lector de pantalla recibe la explicación.

**Contrato**

- **U59-C01.** Si hay algún número leído o empezado, una línea explica las marcas: «✓ sin leer · i leyendo · sin marca, leído».
- **U59-C02.** Sin ninguno leído ni empezado, la línea no aparece.
- **U59-C03.** Las marcas y sus textos para lector de pantalla no cambian (V1, BL-INF10).

**Pruebas.** `tests/test_uat_remates.py` y `tests/test_uat_remates_pg.py`, con el criterio en el nombre.
