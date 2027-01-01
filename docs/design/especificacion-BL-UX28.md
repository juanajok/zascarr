# Especificación BL-UX28: buscar por identificador en Descubrir, que funcione

**Estado:** 2026-12-24. Hecha dentro del encargo del PO de seguir de forma autónoma; el PO no la ha leído antes de
programar. Origen: comprobación de BL-UX26 en la Pi.

**Benchmark (§13 de CLAUDE.md):** no aplica. Corrige un fallo de una función ya decidida (BL-R5, #234), sin modelo de
datos, ficheros, seguridad ni ciclo de búsqueda y descarga.

## Problema

`DiscoveryService.resolver_identificador` usa los clientes sin abrirlos (`ComicVineClient().get_volume(…)`, sin
`async with`). Ninguna petición llega a salir. Visto en la Pi el 2026-12-24, con las fuentes encendidas:

| Se pega | Dice | Tarda |
|---|---|---|
| Enlace de una serie de GCD | «No ha respondido ahora mismo» | 33 ms |
| Enlace de una colección de Tebeosfera | «Ese identificador no existe en la fuente» | 28 ms |

Con Comic Vine no se vio en la Pi (la serie probada ya estaba en la biblioteca), pero el código es el mismo y su cliente
lanza «sin abrir». Las pruebas no lo detectaban porque sus dobles no exigían abrir el cliente.

Además:

- La consulta del volumen de Comic Vine no pide descripción, imagen ni enlace, así que el resultado saldría sin ellos
  aunque el código los lee.
- `TebeosferaClient.get_collection` devuelve `None` tanto si la ficha no existe como si la red falla. Decir «no existe»
  es afirmar algo que no se sabe.

## Contrato

1. Los tres clientes se abren con `async with` y se cierran siempre, también si la consulta falla.
2. GCD se consulta con `get_series_por_id`: un 404 es «no existe»; un fallo de red, «no ha respondido».
3. `ComicVineClient.get_volume` pide también `description`, `deck`, `image` y `site_detail_url`. Sigue siendo una petición.
4. Tebeosfera sin ficha dice: «Tebeosfera no ha dado esa ficha: puede que no exista o que no haya respondido.» Comic Vine
   y GCD conservan «Ese identificador no existe en la fuente.»
5. No cambian rutas, estados, ajustes, datos guardados ni el resto de textos. La serie se sigue confirmando a mano.

## Pruebas (`tests/test_identificador_ux28.py`)

| Criterio | Prueba |
|---|---|
| 1 | `test_cada_fuente_se_consulta_con_el_cliente_abierto_y_se_cierra` |
| 1 | `test_si_la_consulta_falla_el_cliente_se_cierra` |
| 2 | `test_gcd_distingue_no_existe_de_no_responde` |
| 3 | `test_el_volumen_de_comic_vine_pide_lo_que_se_pinta` |
| 4 | `test_tebeosfera_sin_ficha_no_afirma_que_no_exista` |

Los dobles de `test_resolver_identificador.py` pasan a exigir el cliente abierto.
