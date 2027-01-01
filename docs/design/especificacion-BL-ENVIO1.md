# Especificación — BL-ENVIO1: lo que ZascArr encuentra llega al programa de descargas

> **Issue:** [#1705](https://github.com/juanajok/zascarr/issues/1705) · P0 · M · 2027-01-01

## 0. Problema y decisión

Prowlarr construye sus enlaces con el nombre por el que se le llama. ZascArr lo llama como
`host.docker.internal`, que solo existe dentro de su contenedor. Transmission corre fuera y no puede
abrir ese enlace. Comprobado con Prowlarr y Transmission reales: 3 de 3 envíos perdidos.

**Decisión:** el `.torrent` de Prowlarr lo abre ZascArr, que ya sabe llegar a Prowlarr, y a Transmission
le manda el contenido (`metainfo`). No se reescribe el nombre del enlace: no hay forma de saber cuál
sirve desde donde corre Transmission. No hay ajustes nuevos.

## 1. Contrato

### R1 — Abrir el enlace (`services/enlace_torrent.py`)

- Solo se abre un enlace `http(s)` cuyo origen (esquema, host y puerto) es el de `PROWLARR_URL`.
  Los demás se envían tal cual: la red de la instalación no se recorre por un enlace ajeno.
- No se siguen redirecciones. A un magnet: se envía el magnet. A otra dirección `http(s)`: se envía esa
  dirección sin visitarla. Otro esquema: el enlace no sirve.
- Tope de 10 MB leído por partes. Lo recibido debe ser un torrent (diccionario bencode con `info`).
- Respuesta de error o contenido que no es un torrent: `EnlaceNoSirveError`. Sin conexión o sin
  respuesta: `FuenteSinRespuestaError`.

### R2 — Motivos

- Enlace que no sirve: «El enlace de esa descarga ya no funciona — se volverá a buscar más tarde».
  También cuando es Transmission quien no puede abrir una dirección o dice que el torrent está dañado.
- Prowlarr no responde al abrirlo: «La fuente de búsqueda no respondió a tiempo».
- Transmission no responde: el motivo de siempre.

### R3 — Candidatos guardados

- Se prueban en orden los que son seguros. Un enlace que no sirve pasa al siguiente en la misma pasada.
  Si falla el cliente o la fuente, se para: el siguiente fallaría igual.
- La pasada cuenta como un solo fallo para la espera creciente.
- Si ningún enlace sirve, la lista se vacía y el próximo intento vuelve a buscar. Si falla el cliente o
  la fuente, se conserva.
- Uno ya enviado para ese deseo se salta; si todos lo están, se vacía la lista y se busca.

### R4 — Privacidad

Ni la clave ni la dirección salen en los registros: solo el estado HTTP o el tipo de error.

## 2. Pruebas

| Criterio | Prueba |
|---|---|
| C01 | `test_un_torrent_de_prowlarr_llega_como_contenido` |
| C02 | `test_prowlarr_redirige_a_un_magnet`, `test_prowlarr_redirige_a_otra_web_y_no_se_visita` |
| C03 | `test_solo_se_abre_el_origen_de_prowlarr`, `test_lo_que_no_es_un_torrent_no_se_envia`, `test_un_torrent_enorme_se_corta` |
| C04 | `test_un_enlace_muerto_tiene_su_propio_motivo`, `test_transmission_no_puede_abrir_el_enlace` |
| C05 | `test_si_el_enlace_guardado_no_sirve_se_prueba_el_siguiente` |
| C06 | `test_sin_ningun_enlace_que_sirva_se_vuelve_a_buscar`, `test_si_falla_el_cliente_se_conservan_los_candidatos` |
| C07 | `test_ni_la_clave_ni_el_enlace_salen_en_el_registro` |

## 3. Fuera de alcance

Enlaces de otras webs que Transmission no alcance, y comprobar en aMule que el enlace ed2k se añadió.
