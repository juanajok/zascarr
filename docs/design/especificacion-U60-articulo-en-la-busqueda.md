# U60 — La búsqueda encuentra la serie aunque el artículo no vaya delante

Estado: escrita antes de programar; pendiente de la revisión del PO en la PR.

Issue [1692](https://github.com/juanajok/zascarr/issues/1692) · P2 · XS. Completa [U49](especificacion-U44-U54-ronda-uat.md).

**Problema.** «sandman the» no encuentra «The Sandman», y «Espada del Inmortal, La 1997» tampoco encuentra su serie. El título se guarda sin el artículo inicial o pospuesto, pero la búsqueda de U49 solo lo quita de lo escrito si va en una de esas dos posiciones; en cualquier otra exige encontrarlo.

**Contrato**

- **U60-C01.** Un artículo (the, el, la, los, las, le, les, il, lo, die, der, das) en cualquier posición no impide encontrar la serie si hay más palabras.
- **U60-C02.** Una búsqueda hecha solo de artículos se comporta como hasta ahora.
- **U60-C03.** Las demás palabras y el año siguen siendo obligatorios.
- **U60-C04.** La normalización que enlaza archivos con series no cambia.

**Decisión.** El artículo escrito se ignora en vez de buscarse en el título original: los resultados pueden incluir alguna
serie de más («fury the» encuentra también «Fury»), pero nunca se pierde la buscada. Es lo que ya ocurre al escribirlo
delante. La lista es la de `core/matcher.py`, para que título y búsqueda no se separen.

**Pruebas.** `tests/test_uat_busqueda_pg.py`, con el criterio en el nombre.
