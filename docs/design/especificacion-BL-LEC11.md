# Especificación — BL-LEC11: descargar un tebeo al dispositivo

> **Estado: APROBADA por el PO el 2026-12-23** (D1–D5, con la recomendación). Implementada en `feat/bl-lec11`, sin fusionar.
> **Base contrastada:** `origin/main` = `b3d3dec2` (2026-12-23).
> **Origen:** el PO quiere leer un número fuera de la red donde está la Pi (2026-12-23).
> **Enmienda del 2026-12-23 (M2):** Chrome de escritorio retiene la descarga por `http://` («Se ha bloqueado una descarga
> no segura») y ofrece «Descargar» para continuar. El PO pide explicarlo en la ficha: fila nueva en §3, §3.1 y P13–P14.
> **Segunda fase:** la descarga por OPDS es otra historia, BL-LEC12, esbozada en §8.

**Historia.** Como coleccionista, quiero descargar un tebeo a mi móvil o tablet desde ZascArr, para leerlo sin
conexión con la app de cómics que ya uso.

## 1. Qué cambia respecto a lo decidido

La ficha `benchmark-BL-LEC-mercado-lectores-2026.md` descartó las «descargas para leer sin conexión» porque no
aplicaban a un lector pensado para la red local, y pidió un motivo nuevo para reabrirlo (§7.5). El motivo es este caso:
leer donde no se llega a la Pi. `especificacion-BL-C5-opds.md` §10 ya dejaba la descarga como «una decisión posterior».

Se reabre **solo** la descarga de un archivo completo desde la web. Siguen descartados el lector propio sin conexión
(exige HTTPS y otra ADR de JavaScript) y la sincronización del progreso con apps externas.

**Referencias:** [Komga](https://komga.org/docs/guides/user-accounts) y
[Kavita](https://wiki.kavitareader.com/guides/admin-settings/users/) permiten descargar archivos con un rol específico.
Se **adopta** la descarga del archivo. Se **descarta** el rol: ZascArr es de un solo operador. No se copia código.

## 2. Contrato HTTP

`GET /ui/archivos/{file_id}/descargar`. Sin parámetros: nunca recibe una ruta ni un nombre.

**Se entrega** si la fila `File` existe, está vinculada a un número (`issue_id`), no está marcada como desaparecida
(`is_missing`) y su ruta es un archivo normal, legible y no un enlace simbólico. Vale para los cinco formatos (D2). No
depende de que el lector propio sepa abrirlo: un CBR que el lector no puede extraer también se descarga.

| Respuesta | Contenido |
|---|---|
| `200` | El archivo completo, byte a byte igual al del disco |
| `206` | El tramo pedido con `Range`, para que el navegador pueda reanudar |
| `416` | Tramo fuera del archivo |
| `404` | Página de error de ZascArr con el texto de §3, `Cache-Control: no-store` |
| `422` | `file_id` no es un UUID (comportamiento normal de FastAPI) |

**Cabeceras de `200` y `206`:**

- `Content-Type: application/octet-stream`, sea cual sea el formato (§4, compresión).
- `Content-Disposition: attachment` con el nombre de §2.1.
- `Content-Length`, `Accept-Ranges: bytes`, `ETag` y `Last-Modified`. Con `If-Range`, si el archivo ha cambiado se
  envía entero (`200`) en vez de mezclar dos versiones.
- `Cache-Control: private, no-cache` y `X-Content-Type-Options: nosniff`.

### 2.1 Nombre del archivo descargado

El de `File.file_name`, sin carpetas ni caracteres de control. Si queda vacío, `tebeo.<formato>`. Los acentos y las
comillas se codifican en la cabecera (`filename*=utf-8''…`).

## 3. Interfaz y textos

En la **ficha del número**, sección de archivos, cada archivo que no esté «Por confirmar» lleva un enlace normal
`btn ghost sm`, primero entre las acciones de su fila. «Leer» sigue siendo la única acción principal.

| Dónde | Texto exacto |
|---|---|
| Enlace | «Descargar al dispositivo», más el nombre del archivo solo para lector de pantalla |
| Bajo el título de la sección, una vez, si hay algún archivo descargable | «Descarga una copia para leerla sin conexión con una app de cómics. Lo que leas fuera no se marca en ZascArr.» |
| Añadido a lo anterior si hay un CBR descargable | «Si tu app no abre CBR, usa antes «Convertir a CBZ».» |
| Párrafo aparte, justo debajo de la ayuda, si se cumple §3.1 | «Si el navegador avisa de que la descarga no es segura, es porque ZascArr se abre sin cifrar en tu red. Elige «Descargar» o «Conservar» para continuar.» |
| Error `404` | «No se puede descargar este archivo. Puede que ya no esté en el disco o que no esté vinculado a un número.» |

- Se dice «al dispositivo» porque «Descargar» a secas ya significa en ZascArr traer algo de fuera (Deseados, Mejoras).
- El enlace **no** lleva el atributo `download`: con él, un error podría acabar guardado como si fuera el tebeo.
- La ayuda es texto secundario (`muted`), no caja amarilla: esa queda para las garantías (decisión del 2026-11-20).
- No usa HTMX ni JavaScript. No hay confirmación: no cambia nada en la biblioteca.

### 3.1 Cuándo se explica el aviso del navegador

Se muestra si hay algún archivo descargable, **salvo** que:

- `BASE_URL` empiece por `https://`. Es la misma regla que la cookie de sesión (`services/auth.py`): no se deduce del
  esquema de la petición porque el repositorio no configura proxies de confianza; o
- se entre por `localhost`, `127.0.0.1` o `::1`, que el navegador trata como seguros.

Salvedad: con `BASE_URL` en `https://`, quien entre por `http://IP` no verá la frase. La frase explica el aviso, no lo
evita; evitarlo exige servir ZascArr por HTTPS, que es otra historia. Los nombres de los botones se revisan con lo que
den Android y el iPhone o iPad en M2.

## 4. Condiciones técnicas

La lógica va en `services/descarga_dispositivo.py` (resolver la fila y comprobar el archivo) y el router queda fino.

1. **La conexión a la BD se devuelve antes de enviar el primer byte.** El grupo tiene 5 conexiones más 2 de reserva
   (`config.py`). Con el `Depends(get_db)` habitual, FastAPI la retiene hasta el último byte, así que unas pocas
   descargas lentas dejarían a ZascArr sin conexiones. **Medido** en FastAPI 0.141.1: con `Depends` normal el cierre
   llega después del último byte; con `Depends(get_db, scope="function")`, antes. El `uv.lock` fija 0.165.0: P6 lo
   comprueba con esa versión.
2. **Sin compresión.** `GZipMiddleware` comprime lo que no esté excluido. **Medido** en Starlette 1.7.0: con
   `application/vnd.comicbook+zip` la respuesta sale con gzip y pierde `Content-Length` (sin barra de progreso y con
   gasto de CPU en la Pi). `application/octet-stream` ya está excluido en `main.py`.
3. **Por partes.** `FileResponse` lee tramos de 64 KiB y ya resuelve `Range`. Prohibido leer el archivo entero en
   memoria o crear una copia temporal.
4. **Disco fuera del bucle.** Las comprobaciones de la ruta van en `asyncio.to_thread`; su `stat` se pasa a la respuesta.
5. **Solo lectura.** No escribe en la BD, no marca el número como leído, no cambia `is_missing` y no toca el archivo.
6. Sin migración, sin ajustes nuevos y sin dependencias.

## 5. Seguridad y marco legal

- **Acceso:** la misma sesión que el resto de `/ui`; sin ella, al login. No hay enlaces públicos, firmados ni
  temporales: una URL copiada no sirve a quien no ha entrado.
- **Rutas:** salen solo de la BD. Ni la respuesta ni los registros muestran la ruta del disco. Los motivos del `404` no
  se distinguen.
- **Sin contraseña** (`auth_mode="none"`), quien ya llega a ZascArr podrá llevarse archivos completos. Hoy ya puede ver
  todas las páginas de lo que abre el lector, pero no las de un PDF, un EPUB ni un CBR que el lector no pueda abrir
  (corregido en #1588). La exposición de red sigue gobernada por el ADR 0004.
- **Se entrega el archivo comprobado:** se abre una sola vez; ver [#1588](especificacion-1588-mismo-archivo.md).
- **Puerta legal:** no se aplica. `services/legal.py` la reserva para lo que busca o descarga de fuentes externas.
- **`LEGAL.md` no se modifica** (D5): cambiarlo invalida la aceptación vigente, porque su versión es el hash del fichero.
- Antes de fusionar, SecOps dictamina el SHA final: es la primera ruta que entrega archivos completos de la biblioteca.

## 6. Decisiones del PO (aprobadas con la recomendación)

- **D1 — Dónde aparece.** Solo en la ficha del número, por archivo. *Recomendado.* La alternativa es añadirlo también a
  la lista de números de la serie, que ya tiene muchas acciones por fila.
- **D2 — Formatos.** Todos: CBZ, CBR, CB7, PDF y EPUB, sin convertir. *Recomendado:* la app del dispositivo decide qué
  abre. La alternativa es ofrecer solo CBZ.
- **D3 — Nombre.** El que ya tiene el archivo. *Recomendado:* es reconocible y no inventa datos. La alternativa,
  «Serie 012.cbz», queda mejor en el móvil, pero depende de que la ficha esté bien.
- **D4 — Serie entera.** Fuera de esta historia. *Recomendado:* primero ver si bajar los números uno a uno se queda corto.
  **Reabierta el 2026-12-23:** se queda corto; ver [BL-LEC13](especificacion-BL-LEC13.md).
- **D5 — Aviso legal.** No tocar `LEGAL.md`. *Recomendado:* se entrega al operador una copia de su propio archivo y no
  se añade ninguna fuente. No es asesoramiento jurídico.

## 7. Pruebas y comprobación

En rojo antes de implementar, en `tests/test_descarga_dispositivo.py` salvo que se indique.

| # | Criterio | Prueba |
|---|---|---|
| P1 | `200` con los mismos bytes, `Content-Length` y cabeceras de §2 | `test_descarga_devuelve_los_bytes_del_disco` |
| P2 | Los cinco formatos se descargan, aunque el lector no pueda abrirlos | `test_descarga_admite_todos_los_formatos` |
| P3 | `Range` da `206` con el tramo exacto; fuera del archivo, `416` | `test_descarga_por_tramos` |
| P4 | `If-Range` de una versión anterior devuelve el archivo entero | `test_descarga_no_mezcla_versiones` |
| P5 | Con `Accept-Encoding: gzip` no se comprime y conserva `Content-Length` (app completa) | `test_descarga_no_se_comprime` |
| P6 | La sesión de BD se cierra antes del primer byte | `test_descarga_libera_la_bd_antes_de_enviar` |
| P7 | Inexistente, sin número, desaparecido, ausente del disco, carpeta, sin permiso o enlace simbólico: mismo `404`, sin ruta | `test_descarga_no_disponible_da_404_sin_ruta` |
| P8 | Acentos, comillas, saltos de línea, barras y nombre vacío | `test_nombre_de_descarga_seguro` |
| P9 | Sin sesión redirige al login y no envía bytes | `test_descarga_exige_sesion` |
| P10 | No hay escrituras en la BD ni cambia el archivo (tamaño y fecha) | `test_descarga_no_modifica_nada` |
| P11 | La ficha muestra enlace y textos; un archivo «Por confirmar» no lleva enlace; sin atributo `download` | `tests/test_ficha_numero.py::test_ficha_ofrece_descargar_al_dispositivo` |
| P12 | El aviso de CBR solo sale si hay un CBR descargable | `tests/test_ficha_numero.py::test_ficha_avisa_de_cbr_al_descargar` |
| P13 | La ficha explica el aviso una sola vez al entrar por `http://` desde la red; no si no hay nada descargable | `tests/test_ficha_numero.py::test_ficha_explica_el_aviso_de_descarga_no_segura` |
| P14 | La regla de §3.1: `https` en `BASE_URL` y acceso local no la muestran | `test_cuando_se_explica_el_aviso_de_http` |

**A mano, tras desplegar** (no lo cubre la suite):

- **M1:** un CBZ y un CBR reales, desde un Android y un iPhone o iPad: se guardan con su nombre y se abren en una app
  de cómics con el modo avión puesto. Anotar app y versión.
- **M2:** con acceso por `http://`, anotar si el navegador avisa de descarga no segura y si deja continuar.
- **M3:** cortar la wifi a mitad y reanudar. Si el navegador no reanuda, se anota; no bloquea.
- **M4:** dos descargas a la vez en la Pi: la interfaz responde y la memoria del contenedor no crece con el tamaño del
  archivo.

## 8. Segunda fase: BL-LEC12, descarga por OPDS

Esbozo para que la primera fase no la estorbe. **No se aprueba aquí**: tendrá su especificación.

- Cada número del feed llevaría un enlace `rel="http://opds-spec.org/acquisition"` a `/opds/archivos/{file_id}`, con la
  autenticación Basic que ya cubre `/opds/*` y el servicio de §4.
- El tipo debe decir el formato (`application/vnd.comicbook+zip`, `application/vnd.comicbook-rar`…), así que habrá que
  añadirlos a las exclusiones de gzip de `main.py`.
- Un enlace por número, con el archivo por defecto. Ojo: `streaming_de_numeros` hoy no tiene en cuenta el archivo
  preferido (#1078) que sí respeta la ficha; hay que unificarlo para que leer y descargar no den archivos distintos.
- Cambian `especificacion-BL-C5-opds.md` y `test_el_feed_lleva_enlace_pse_sin_rutas_ni_descargas`, que hoy fija lo
  contrario.
- Por verificar con una app real (KOReader, Panels o Chunky).

## 9. No entra

- Serie, lista o selección en un ZIP.
- Convertir al vuelo, reducir la calidad o adaptar a la pantalla.
- Lector de ZascArr sin conexión, app instalable o sincronización del progreso.
- Enlaces para compartir, usuarios o permisos de descarga.
- Límite de descargas simultáneas: se decide con lo que dé M4.

## 10. Documentos que se actualizan con la implementación

- `CLAUDE.md` §14: entrada «descargar al dispositivo», distinta de las descargas de Deseados y Mejoras.
- `docs/BACKLOG.md`: la historia y cómo se cerró.
- `benchmark-BL-LEC-mercado-lectores-2026.md`: nota en la fila descartada y en §7.5, con enlace a este documento.
