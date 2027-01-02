# Especificación #1588: entregar el mismo archivo que se comprobó

**Estado:** aprobada por el PO el 2027-01-01, con D1 (a) y D2 (a).
**Origen:** hallazgos S1, S4 y S5 de SecOps en [BL-LEC11](especificacion-BL-LEC11.md).
**Base contrastada:** `0ecb7c44`.

## 1. Problema

Al descargar un tebeo, ZascArr abre el archivo, lo comprueba y lo cierra. Después, `FileResponse` lo
abre otra vez por su nombre. Si entre medias cambia lo que hay en esa ruta, se entrega algo que nadie
comprobó, con el tamaño y el `ETag` del anterior. Aprovecharlo exige poder escribir en la biblioteca.

La descarga de una serie en ZIP ya lee del archivo abierto (`services/descarga_serie.py`): no cambia.

## 2. Qué cambia

1. `preparar_descarga` abre el archivo una vez, lo comprueba y lo devuelve **abierto**, con su `stat`.
2. La ruta entrega ese archivo abierto. El nombre en disco no se vuelve a usar.
3. El archivo se cierra siempre al terminar: descarga completa, tramo, `416`, cliente que se va o error.
   También si la base de datos falla al devolver la conexión, antes de empezar a enviar, y sin esperar al recolector de
   Python (#1733, hallazgo H1 de SecOps).

**Mecanismo.** Una subclase de `FileResponse` recibe el archivo abierto, sirve
`/proc/self/fd/<n>` y lo cierra en un `finally`. Así se conservan `Range`, `If-Range` y `ETag` sin
reescribirlos y sin usar partes privadas de Starlette. Probado en un prototipo con Starlette 1.10.0 (la
de `uv.lock`) y 1.11.2: con el archivo sustituido, salen los bytes comprobados y se cierra siempre.
`/proc/self/fd` es propio de Linux, y el proyecto ya lo usa en `utils/fs.py`.

## 3. Qué no cambia

El contrato HTTP de BL-LEC11 §2, los textos, el nombre del archivo, la devolución de la conexión a la BD
antes del primer byte, la lectura por partes y el rechazo de un enlace simbólico como archivo final.
Sin migración, ajustes ni dependencias.

## 4. Decisiones para el PO

**D1 — Enlaces simbólicos en carpetas intermedias.**

- **(a) Seguirlos, como hoy. Recomendada.** El lector también los sigue: rechazarlos solo aquí haría que un
  tebeo se pudiera leer pero no descargar. ZascArr no entra en carpetas enlazadas al registrar, así que solo
  afecta a una carpeta cambiada por un enlace después. Para abusar hay que poder escribir en la biblioteca
  y que el destino tenga un archivo con el mismo nombre que uno ya registrado.
- (b) Rechazarlos. Más estricto, pero puede romper bibliotecas repartidas en varios discos, y dejaría el
  lector con otra regla.

**D2 — Archivo modificado por dentro durante la descarga** (mismo archivo, no sustituido).

- **(a) No detectarlo, salvo que se acorte. Recomendada.** Si se acorta, la descarga se corta y el navegador
  la da por fallida. Si cambia sin acortarse, puede salir una mezcla.
- (b) Comparar tamaño y fecha antes del último tramo y cortar si cambian, como hace el ZIP de la serie. Más
  seguro, pero obliga a sustituir el envío de Starlette por uno propio, también para `Range`.

## 5. Documentos

- **BL-LEC11 §5:** «Hoy ya puede ver todas sus páginas» pasa a decir que eso vale para lo que abre el lector,
  y no para PDF, EPUB ni los CBR que no puede abrir.
- **`SECURITY.md`:** apartado nuevo sobre la descarga: quién puede descargar, qué se comprueba, que sin
  contraseña cualquiera que llegue a ZascArr puede llevarse archivos completos, y los límites D1 y D2.

## 6. Pruebas

En `tests/test_descarga_dispositivo.py`.

| # | Criterio | Antes del cambio |
|---|---|---|
| P1 | Sustituido tras la comprobación: salen los bytes comprobados, con `200` y con `Range` | Rojo |
| P2 | Borrado tras la comprobación: se entrega entero | Rojo |
| P3 | El archivo queda cerrado tras `200`, `206`, `416`, `400`, error y cliente que se va; y si no se llega a entregar | Rojo |
| P4 | Enlace en carpeta intermedia, según D1; enlace final, `404` | Fija lo actual |
| P5 | `Range` múltiple: cada tramo es el pedido | Fija lo actual |
| P6 | 0 bytes: `200` vacío con `Content-Length: 0`; con `Range`, `416` | Fija lo actual |
| P7 | Acortado durante la descarga: no termina como si estuviera completa | Fija lo actual |
| P8 | Autenticación Basic, con clave buena y mala | Fija lo actual |
| P9 | `Host` no permitido: se rechaza sin bytes. Sin contraseña, que es cuando `services/auth.py` lo comprueba | Fija lo actual |
| P10 | BD degradada: error claro, sin bytes ni ruta. Tanto si falla la consulta como si ZascArr arrancó sin ella (#1733) | Fija lo actual |
| P11 | Falla el `commit` tras abrir el archivo: queda cerrado (#1733) | Rojo |
| P12 | Al rechazar lo que no es un archivo normal no queda nada abierto (#1733) | Fija lo actual |
| P13 | Se cancela la petición durante el `commit`: queda cerrado (#1733, nota N1 de SecOps) | Fija lo actual |

La ruta solo admite `GET`: con `HEAD` responde `405` sin abrir el archivo, y así se queda.

Las de «fija lo actual» son casos sin prueba. Si alguna sale en rojo, es un hallazgo: se anota aquí y se
decide antes de cambiar nada.

**NOT RUN previsto:** archivos reales de la Pi y memoria con dos descargas a la vez (M4 de BL-LEC11).

## 7. Antes de fusionar

Dictamen de SecOps sobre el SHA final, como pide #1588.
