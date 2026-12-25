# Especificación — BL-LEC10: la basura de macOS no es una página

> **Estado: APROBADA por el PO el 2026-12-05** (D1–D4). Siguiente paso: pruebas de §6 en rojo.
> **Base contrastada:** `origin/main` = `cd5661e0` (2026-12-05).
> **Origen:** Batman Vol 1 #705 no muestra imágenes. Medido en la Pi (solo lectura, 2026-12-05): ZIP con extensión
> `.cbr`, 42 entradas `.jpg`; las de `__MACOSX/…/._*.jpg` miden 223 bytes y son metadatos AppleDouble, no imágenes.
> Con el orden natural quedan delante de `Batman #705/`: las primeras 21 «páginas» del lector son basura (deducido
> con la misma regla de orden sobre nombres equivalentes) y la portada intenta salir de una de ellas.

## 1. Regla única

En `core/formato_contenedor.py`, `es_basura_de_sistema(nombre) -> bool`. Con `\` normalizada a `/`, es basura si:

- algún componente de la ruta es `__MACOSX` (sin distinguir mayúsculas), o
- el nombre final empieza por `._`, o
- el nombre final está en `RUIDO` (`thumbs.db`, `.ds_store`, `desktop.ini`, `comicinfo.xml`), sin distinguir mayúsculas.

No es basura ningún otro nombre oculto (`.01.jpg` sigue siendo página). Se decide por el nombre, sin abrir la entrada.

## 2. Dónde se aplica

| Sitio | Hoy | Con BL-LEC10 |
|---|---|---|
| `services/lector.py::_listado` (lector web, OPDS-PSE, total de páginas) | cuenta la basura | la excluye; si no queda nada, «El archivo no tiene páginas de imagen.» |
| `utils/cover.py::extract_cover_thumbnail` (portada de serie, número y miniaturas) | primera imagen, aunque sea basura | primera imagen que no sea basura |
| `core/importer_triage.py` (`width_px` y `ComicInfo.xml`) | puede medir o leer la basura | la salta |
| `core/formato_contenedor.py::clasificar_infos` | la basura cuenta como imagen, contenido o contenedor anidado | no cuenta en `imagenes`, `anidados`, `primera_pagina` ni en la fracción; `entradas` y el tope de entradas siguen contando todo |
| `utils/lector_rar.py` (páginas publicadas en la caché) | publica la basura | no la publica; si no queda nada, `SIN_IMAGENES` |
| `utils/portada_rar.py` | regla propia | usa la regla única (mismo resultado salvo `__MACOSX` en niveles interiores) |
| `services/paquetes_extraccion.py` (comprobación de la primera imagen) | puede comprobar la basura y rechazar el tebeo | comprueba la primera que no sea basura |

En el lector de RAR **no se relaja ninguna comprobación**: las entradas basura siguen contando para nombres seguros,
enlaces, topes de ficheros y bytes, y para la verificación del segundo lector; solo se filtran al publicar las páginas.

## 3. Datos y cachés ya guardados

- **ETag de página.** Hoy es `"<sha>-<n>"` y el navegador guarda la página un día: tras el arreglo seguiría sirviendo
  la basura. Pasa a `"<sha>-v2-<n>"`.
- **Caché de CBR extraídos.** La clave incorpora la misma versión (`<id>-<sha12>-v2`). Los CBR ya preparados se vuelven
  a extraer una vez, al abrirlos; las carpetas antiguas salen por la cuota.
- **Portadas de número sin portada.** La marca negativa (`.sin-portada.json`) incorpora la versión; las antiguas dejan
  de valer y se reintenta. Las portadas buenas no cambian.
- **Portada de serie.** Los fallos de ZIP no se recuerdan: se arregla sola al volver a pedirla.
- **`Issue.page_count`.** Si su origen es `lector` y el número tiene un solo archivo, el lector lo corrige al guardar
  progreso. Las cifras de ComicInfo o de una fuente no se tocan.

## 4. Decisiones del PO (aprobadas con la recomendación)

- **D1 — Alcance.** Los siete sitios del §2. *Recomendado: todos*, para que lector, portada e importación cuenten igual.
- **D2 — Progreso de lectura guardado con la numeración antigua.** No se reescribe: si supera el total nuevo, se
  reanuda en la última página (regla UATP-03 D-4 ya existente). En un caso como Batman #705, quien lo hubiera dejado
  en la «página 30» volvería a la 21 y tendría que ir a la 9. *Recomendado: no migrar*: no hay forma fiable de saber
  con qué numeración se guardó cada progreso.
- **D3 — Invalidación.** La del §3, a cambio de volver a extraer una vez cada CBR que se abra. *Recomendado: sí.*
- **D4 — Datos de triaje antiguos** (`width_px` vacío, clase guardada). No se recalculan; se corrigen si el archivo
  cambia o se registra de nuevo. *Recomendado: sin relleno retroactivo.*

## 5. No entra

- Tocar, limpiar o reescribir archivos de la biblioteca.
- La conversión CBR→CBZ y el etiquetado: siguen copiando todas las entradas.
- El listado de paquetes (`services/paquetes.py`): si un paquete hecho en un Mac con tebeos dentro falla por sus
  `._*`, es otra historia (no comprobado).
- Contar cuántos tebeos de la biblioteca están afectados.

## 6. Pruebas (en rojo antes de implementar)

| # | Criterio | Prueba |
|---|---|---|
| P1 | La regla: `__MACOSX` en cualquier nivel, `._`, `RUIDO`; `.01.jpg` y `macosx/` no son basura | `test_regla_de_basura` |
| P2 | ZIP como el de Batman #705: total 21, la página 1 es la primera real | `test_lector_ignora_macosx` |
| P3 | ZIP con solo basura: mensaje «no tiene páginas de imagen» | `test_lector_solo_basura` |
| P4 | La portada de ese ZIP (`.cbr` y `.cbz`) sale de la primera página real | `test_portada_ignora_macosx` |
| P5 | Triaje: `width_px` de la página real y `ComicInfo.xml` real aunque haya `._ComicInfo.xml` delante | `test_triaje_ignora_macosx` |
| P6 | Clasificación: `__MACOSX/._x.zip` no lo vuelve `ANIDADOS`; `entradas` sigue contando todo | `test_clasificacion_ignora_macosx` |
| P7 | RAR: no se publica la basura; un enlace o nombre inseguro entre la basura sigue bloqueando | `test_rar_no_publica_basura`, `test_rar_basura_no_relaja_comprobaciones` |
| P8 | Segundo lector: la basura extraída no hace fallar la verificación | `test_segundo_lector_con_basura` |
| P9 | ETag y clave de caché cambian de versión | `test_etag_y_clave_v2` |
| P10 | Marca negativa antigua ignorada; la nueva sí vale | `test_marca_negativa_antigua_no_vale` |
| P11 | `page_count` de origen `lector` se corrige; de otro origen no | `test_page_count_del_lector_se_corrige` |
| P12 | Paquete con basura delante del primer tebeo ZIP: no se rechaza | `test_paquete_ignora_macosx` |

## 7. Comprobación tras desplegar

- **M1:** Batman Vol 1 #705 muestra portada y abre en una página real, con 21 páginas (o las que resulten de quitar
  la basura). El archivo no cambia (mismo tamaño y fecha).
