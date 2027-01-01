# U44–U54 — Correcciones de la ronda de aceptación del 2027-01-01

Estado: escrita antes de programar; pendiente de la revisión del PO en la PR.

Origen: [auditoría](auditoria-uat-2027-01-01.md). Perfiles simulados y datos inventados: no es una prueba con personas.

Reglas comunes: sin dependencias, migraciones ni JavaScript nuevo; las rutas siguen funcionando sin JavaScript; no se toca
`services/seguridad.py`, `web/ajustes.py` ni `services/reautenticacion.py`.

## U44 — Novedades abre al momento y carga la semana después

Issue [1674](https://github.com/juanajok/zascarr/issues/1674) · P1 · S

**Problema.** La primera visita tarda unos 12,8 s con la pantalla anterior congelada: la ruta espera a cuatro páginas de editoriales, pedidas con 2,5 s de cortesía entre ellas. Ocurre también en una instalación recién hecha.

**Contrato**

- **U44-C01.** Si la semana no está en memoria, la página responde sin consultar fuentes y dice «Consultando las novedades de la semana…».
- **U44-C02.** El contenido llega solo, con una petición HTMX a la misma ruta con `cargar=1`; la cortesía entre peticiones no cambia.
- **U44-C03.** Si la semana está en memoria, se muestra completa a la primera.
- **U44-C04.** Sin JavaScript hay un enlace «Ver las novedades» que carga la página completa.

**Pruebas.** `tests/test_uat_novedades.py`, una por criterio, con el criterio en el nombre o en la descripción.

## U45 — Deseados sin recuadros vacíos

Issue [1675](https://github.com/juanajok/zascarr/issues/1675) · P2 · XS

**Problema.** Cada deseo que se puede buscar enseña debajo una caja con borde y sin contenido: el hueco de los resultados lleva espacios y la regla `:not(:empty)` lo da por lleno.

**Contrato**

- **U45-C01.** Sin candidatos guardados, el hueco de resultados no contiene ni un espacio.
- **U45-C02.** Con candidatos guardados se pinta como hasta ahora y conserva su `id`.

**Pruebas.** `tests/test_uat_deseados.py`, una por criterio, con el criterio en el nombre o en la descripción.

## U46 — Un número que falta en el disco no es un «especial»

Issue [1676](https://github.com/juanajok/zascarr/issues/1676) · P1 · XS

**Problema.** Si el único archivo de la grapa nº 2 ya no está en el disco, la ficha de la serie la enseña en «Tomos y especiales» como «#2 Grapa» y además la cuenta como hueco.

**Contrato**

- **U46-C01.** Una grapa sin ningún archivo disponible no aparece en «Tomos y especiales».
- **U46-C02.** Un tomo, un anual o un número como «2a» sigue apareciendo, aunque su archivo falte.

**Pruebas.** `tests/test_uat_series.py`, una por criterio, con el criterio en el nombre o en la descripción.

## U47 — Un número leído ofrece «Volver a leer»

Issue [1677](https://github.com/juanajok/zascarr/issues/1677) · P2 · S

**Problema.** La ficha de un número marcado como leído dice «Continuar (pág. 8)» y abre el lector por la última página.

**Contrato**

- **U47-C01.** Con el número en «Leído», el botón dice «Volver a leer» y abre el lector en la primera página.
- **U47-C02.** Abrirlo así no cambia el estado «Leído» ni la página guardada por sí solo.
- **U47-C03.** Con el número en «Leyendo» sigue diciendo «Continuar (pág. N)».
- **U47-C04.** El texto que explica qué archivo se abrirá nombra el mismo botón.

**Pruebas.** `tests/test_uat_lectura.py`, una por criterio, con el criterio en el nombre o en la descripción.

## U48 — «Por revisar» guía a quien acaba de instalar

Issue [1678](https://github.com/juanajok/zascarr/issues/1678) · P1 · S

**Problema.** Sin ningún archivo registrado, la pantalla dice «Nada pendiente. Todo lo importado se ha podido clasificar» aunque haya tebeos en el disco.

**Contrato**

- **U48-C01.** Sin ningún archivo registrado, explica que aún no se ha registrado la biblioteca y enlaza a donde se hace.
- **U48-C02.** Con archivos registrados y ninguno pendiente, el mensaje de siempre no cambia.
- **U48-C03.** La comprobación solo se hace con la cola vacía: la lista normal no paga otra consulta.

**Pruebas.** `tests/test_uat_pendientes.py`, una por criterio, con el criterio en el nombre o en la descripción.

## U49 — Buscar series por palabras sueltas y por año

Issue [1679](https://github.com/juanajok/zascarr/issues/1679) · P1 · M

**Problema.** La búsqueda exige el texto seguido: «nebula capitana», «farero cuchara» o «capitana 2021» no encuentran nada, y «%» devuelve toda la biblioteca como si coincidiera. En Deseados y Por revisar, además, hacen falta las tildes.

**Contrato**

- **U49-C01.** Se encuentran las series cuyo título contiene todas las palabras, en cualquier orden y sin distinguir tildes ni mayúsculas.
- **U49-C02.** Una palabra de cuatro cifras también vale si es el año de inicio de la serie.
- **U49-C03.** Un texto formado solo por signos no devuelve la biblioteca entera; un texto en blanco sigue sin filtrar.
- **U49-C04.** Deseados, Por revisar y Colecciones buscan con la misma regla.
- **U49-C05.** «Sin resultados» ofrece buscar ese texto en Descubrir.

**Pruebas.** `tests/test_uat_busqueda_pg.py`, una por criterio, con el criterio en el nombre o en la descripción.

## U50 — Borrar una lista pide confirmación

Issue [1680](https://github.com/juanajok/zascarr/issues/1680) · P1 · S

**Problema.** «Borrar lista» la elimina al primer clic y no se puede deshacer. Las sagas y las búsquedas guardadas sí preguntan.

**Contrato**

- **U50-C01.** «Borrar lista» abre una página que nombra la lista, dice cuántos números tiene y que no se borra ningún tebeo.
- **U50-C02.** Solo «Sí, borrar la lista» la borra; «Volver sin borrar» regresa a ella.
- **U50-C03.** Una lista que ya no existe da 404 con un mensaje claro.

**Pruebas.** `tests/test_uat_listas.py`, una por criterio, con el criterio en el nombre o en la descripción.

## U51 — La lista de lectura empieza por leer

Issue [1681](https://github.com/juanajok/zascarr/issues/1681) · P1 · S

**Problema.** La página enseña antes el formulario del nombre que los números, no tiene acción principal y no distingue dos series con el mismo título.

**Contrato**

- **U51-C01.** Una acción principal abre el primer número sin leer que se pueda leer: «Empezar la lista» si no hay ninguno leído, «Continuar la lista» si los hay.
- **U51-C02.** Si no queda ninguno por leer, no hay acción principal.
- **U51-C03.** Los números van antes que «Nombre y descripción», que queda plegado y se abre si hay un error al guardar.
- **U51-C04.** Cada número lleva el año de su serie cuando se conoce.
- **U51-C05.** En el móvil, las acciones de cada número van en una fila que salta de línea, no apiladas
  (revisa lo fijado en #1080; botones de 44 px como hasta ahora).

**Pruebas.** `tests/test_uat_listas.py`, una por criterio, con el criterio en el nombre o en la descripción.

## U52 — Añadir a una saga un número de una serie con título repetido

Issue [1682](https://github.com/juanajok/zascarr/issues/1682) · P1 · M

**Problema.** Con dos series «Capitana Nébula» (2016 y 2021) no hay forma de añadir un número: el aviso pide el título exacto, que es justo lo que se ha escrito. Recargar la página tras el error da «Method Not Allowed».

**Contrato**

- **U52-C01.** Se acepta el título con el año: «Capitana Nébula (2021)».
- **U52-C02.** Si hay varias series con ese título, el aviso las nombra con su año; si no hay ninguna, lo dice.
- **U52-C03.** Un título sin las tildes o con otras mayúsculas también vale.
- **U52-C04.** Recargar la dirección que queda tras un error lleva a la saga.
- **U52-C05.** Las fechas de la saga se leen en español («1 de marzo de 2016»).

**Pruebas.** `tests/test_uat_sagas_pg.py`, una por criterio, con el criterio en el nombre o en la descripción.

## U53 — Textos que no se contradicen y vueltas iguales

Issue [1683](https://github.com/juanajok/zascarr/issues/1683) · P2 · S

**Problema.** «Completar datos» dice «Hay identificadores» cuando no hay ninguno, y sus paneles pegan el texto al borde. Estado dice «Ver los 1 archivo no disponible». Las colecciones muestran «Guardada: … · Efectiva: …». Cinco enlaces de vuelta no llevan la flecha de los demás.

**Contrato**

- **U53-C01.** «Completar datos» solo dice que hay identificadores si los hay, y no ofrece buscar fichas sin ninguno.
- **U53-C02.** Los paneles de datos tienen margen interior.
- **U53-C03.** Estado usa el singular con un solo archivo.
- **U53-C04.** Una colección dice una sola política cuando coinciden, y «Ahora: …» cuando la colección la cambia.
- **U53-C05.** Todos los enlaces de vuelta empiezan por «←».

**Pruebas.** `tests/test_uat_textos.py`, una por criterio, con el criterio en el nombre o en la descripción.

## U54 — Pedir un número desde su ficha

Issue [1684](https://github.com/juanajok/zascarr/issues/1684) · P1 · M

**Problema.** La ficha de un número sin archivo no ofrece conseguirlo ni dice si ya está pedido.

**Contrato**

- **U54-C01.** Sin archivo ni tomo que lo contenga, la ficha ofrece «Añadir a Deseados»; exige el aviso legal como el resto de peticiones.
- **U54-C02.** Si ya está en Deseados, lo dice y enlaza allí; repetir la petición no crea otro deseo.
- **U54-C03.** Con el número en la biblioteca no aparece ninguna de las dos cosas.

**Pruebas.** `tests/test_uat_pedir_numero_pg.py`, una por criterio, con el criterio en el nombre o en la descripción.
