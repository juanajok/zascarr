# Especificación BL-UX30: dos textos de la búsqueda por identificador

**Estado:** 2026-12-24. El PO aceptó corregirlos tras verlos en el informe de la Pi. Benchmark (§13 de CLAUDE.md): no
aplica, es un arreglo de texto.

## Problema (visto en la Pi, `/ui/descubrir/identificador`)

1. Al encontrar la ficha salen dos avisos que dicen lo mismo: «Encontrada por identificador en Comic Vine, sin buscar por
   título. Confírmala tú…» y «Encontrada por identificador en comic_vine.». El segundo enseña el nombre interno de la
   fuente, que A2 y U20 prohíben en pantalla.
2. Si la fuente no da la ficha, tras el aviso sale «Sin coincidencias en .»: el recuento de la búsqueda por título, sin
   ninguna fuente que nombrar.

## Contrato

1. Con la ficha encontrada, queda solo el primer aviso. Los demás («falta un identificador o título válido», falta de
   firma) no cambian.
2. Sin ficha, no se pinta el recuento. El aviso y el estado de la fuente siguen diciendo qué ha pasado.
3. La búsqueda por título conserva su «Sin coincidencias en Comic Vine, AniList…».
4. El servicio no escribe un motivo cuando encuentra la ficha: no hay nada que explicar.

## Pruebas

| Criterio | Prueba |
|---|---|
| 1 | `test_web_descubrir_identificador.py::test_encontrada_se_dice_una_vez_y_con_el_nombre_de_la_fuente` |
| 2 | `test_web_descubrir_identificador.py::test_sin_ficha_no_se_pinta_un_recuento_sin_fuente` |
| 3 | La que ya existe: `test_descubrir_estados_web.py` |
| 4 | `test_resolver_identificador.py::test_encontrada_no_lleva_motivo` |
