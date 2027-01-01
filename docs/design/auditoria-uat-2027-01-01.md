# Ronda de aceptación simulada — 2027-01-01

Perfiles de coleccionista recorridos con un navegador automático sobre una biblioteca inventada.
**No es una prueba con personas** y no sustituye U10: encuentra errores, callejones y textos que se
contradicen, pero no mide si alguien se siente cómodo.

Base: `origin/main` en `9f474e93`. Correcciones: [U44–U54](especificacion-U44-U54-ronda-uat.md).

## 1. Método

- PostgreSQL 15 desechable y dos instalaciones: una **recién hecha** con 33 tebeos sin registrar y otra
  **con vida** (series, sagas, listas, deseos, lecturas y archivos desaparecidos). Más tarde, una tercera vacía.
- Barrido de unas 40 pantallas a 1280, 390 y 320 px: desplazamiento horizontal, campos sin etiqueta,
  identificadores repetidos, errores de consola y respuestas 4xx/5xx.
- Recorridos por perfil, con clics y teclado reales, y capturas revisadas a ojo.

| Perfil | Qué intentó | Resultado |
|---|---|---|
| Recién llegado | Registrar 33 archivos, entender «Por revisar», vincular una carpeta | Llega al final; U48 |
| Ordenado | Buscar series por lo que recuerda, revisar una ficha con huecos | U46, U49 |
| Lector en el sofá (móvil) | Seguir leyendo, releer, usar una lista | U47, U51 |
| Lector de manga | Sentido de lectura y paso de página | Correcto |
| Completista | Pedir lo que falta, seguir Deseados | U45, U54 |
| Seguidor de sagas | Montar un orden de lectura con series homónimas | U52 |
| Curioso de novedades | Mirar qué sale esta semana | U44 |
| Cuidadoso con los datos | Completar fichas, exportar CSV y CBL, importar un CBL roto | U53; exportar e importar, correcto |
| Despistado | Pulsar «Borrar», recargar, volver atrás | U50, U52 |
| Teclado y tema oscuro | Recorrer listas, ficha y Deseados | Sin bloqueos en lo recorrido |

## 2. Hallazgos corregidos

| ID | Tipo | Hallazgo | Issue |
|---|---|---|---|
| U44 | Bloquea | La primera visita tarda unos 12,8 s con la pantalla anterior congelada: la ruta espera a cuatro páginas de editoriales, pedidas con 2,5 s de cortesía entre ellas. Ocurre también en una instalación recién hecha. | [1674](https://github.com/juanajok/zascarr/issues/1674) |
| U45 | Ruido | Cada deseo que se puede buscar enseña debajo una caja con borde y sin contenido: el hueco de los resultados lleva espacios y la regla `:not(:empty)` lo da por lleno. | [1675](https://github.com/juanajok/zascarr/issues/1675) |
| U46 | Error | Si el único archivo de la grapa nº 2 ya no está en el disco, la ficha de la serie la enseña en «Tomos y especiales» como «#2 Grapa» y además la cuenta como hueco. | [1676](https://github.com/juanajok/zascarr/issues/1676) |
| U47 | Fricción | La ficha de un número marcado como leído dice «Continuar (pág. 8)» y abre el lector por la última página. | [1677](https://github.com/juanajok/zascarr/issues/1677) |
| U48 | Engaña | Sin ningún archivo registrado, la pantalla dice «Nada pendiente. Todo lo importado se ha podido clasificar» aunque haya tebeos en el disco. | [1678](https://github.com/juanajok/zascarr/issues/1678) |
| U49 | Bloquea | La búsqueda exige el texto seguido: «nebula capitana», «farero cuchara» o «capitana 2021» no encuentran nada, y «%» devuelve toda la biblioteca como si coincidiera. En Deseados y Por revisar, además, hacen falta las tildes. | [1679](https://github.com/juanajok/zascarr/issues/1679) |
| U50 | Pierde datos | «Borrar lista» la elimina al primer clic y no se puede deshacer. Las sagas y las búsquedas guardadas sí preguntan. | [1680](https://github.com/juanajok/zascarr/issues/1680) |
| U51 | Fricción | La página enseña antes el formulario del nombre que los números, no tiene acción principal y no distingue dos series con el mismo título. | [1681](https://github.com/juanajok/zascarr/issues/1681) |
| U52 | Bloquea | Con dos series «Capitana Nébula» (2016 y 2021) no hay forma de añadir un número: el aviso pide el título exacto, que es justo lo que se ha escrito. Recargar la página tras el error da «Method Not Allowed». | [1682](https://github.com/juanajok/zascarr/issues/1682) |
| U53 | Ruido | «Completar datos» dice «Hay identificadores» cuando no hay ninguno, y sus paneles pegan el texto al borde. Estado dice «Ver los 1 archivo no disponible». Las colecciones muestran «Guardada: … · Efectiva: …». Cinco enlaces de vuelta no llevan la flecha de los demás. | [1683](https://github.com/juanajok/zascarr/issues/1683) |
| U54 | Falta | La ficha de un número sin archivo no ofrece conseguirlo ni dice si ya está pedido. | [1684](https://github.com/juanajok/zascarr/issues/1684) |

## 3. Lo que funcionó

Ninguna de las pantallas barridas se desborda a 320 px, deja campos sin etiqueta ni lanza errores de JavaScript;
los 404 vistos son portadas que no existen. El alta desde una carpeta, el lector, las etiquetas, el aviso legal con vuelta
a donde se estaba y los mensajes sin fuentes configuradas hacen lo que dicen.

## 4. Observado y no corregido en U44–U54

Cinco de estos puntos se corrigieron después en [U55–U59](especificacion-U55-U59-remates-uat.md).

| Observación | Por qué se deja |
|---|---|
| En móvil, la pastilla «1 tarea» tapa botones y el menú «Más» mientras dura una descarga | Corregido en U55 sin mover la pastilla: se oculta con «Más» abierto y la página le deja sitio al final |
| En la ficha de serie, «✓» marca los números sin leer y los leídos van sin marca | Las marcas siguen como se decidió en V1 y BL-INF10; U59 añade una línea que las explica |
| Deseados dice «Próximo intento: ahora» con las búsquedas paradas por el aviso legal, y «Cupo de política» | Corregido en U56 |
| «Reintentar» y «Buscar ahora» se parecen demasiado; «Buscar seleccionados» parece un enlace | U56 convierte «Buscar seleccionados» en botón; lo demás cruza con UXA-13 ([#1254](https://github.com/juanajok/zascarr/issues/1254)) |
| «Añadir un número» a una saga va antes que el propio orden de lectura | Corregido en U57; falta verlo con sagas largas reales |
| `?etiquetas=ciencia ficcion` separa por espacios | Limitación conocida del filtro |
| Registrar desde Inicio lleva a «Duplicados», con el bloque al final | Corregido en U58 |
| El formulario «Datos y búsqueda» de una colección va apretado en una línea | Corregido en U58 |
| Novedades: fuentes apagadas, ruido por tarjeta | Ya recogido en [#980](https://github.com/juanajok/zascarr/issues/980) |
| Género en español | Ya en curso como U43 |

## 5. Límites

- No se probó con lector de pantalla, en la Raspberry Pi ni con datos reales.
- No se probaron el acceso con contraseña, guardar Ajustes, apartar duplicados ni descargas con fuentes reales.
- El tema oscuro y el teclado se revisaron en las pantallas principales, no en todas.
- El tiempo de Novedades (12,8 s) se midió en un PC, sin nada en caché; en la Pi puede ser otro.
