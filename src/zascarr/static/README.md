# JavaScript propio de `static/`

Registro de la **lista cerrada** de la [ADR 0033](../../../docs/adr/0033-javascript-propio-mejora-progresiva.md),
que amplía la [ADR 0021](../../../docs/adr/0021-javascript-propio-del-lector.md) (`lector.js`, solo en el lector).

Reglas de cada script: un fichero escrito a mano, sin dependencias, build ni CDN; sin `eval` ni `new Function`;
sin red (`fetch`, `XMLHttpRequest`, `WebSocket`); ninguna tarea depende de él (las acciones van por HTMX);
`defer` y solo en las pantallas que lo usan (`tema.js` es la excepción, en `base.html`); `localStorage` solo en
`tema.js` (clave `zascarr-tema`); **tope de 150 líneas**.

Un script nuevo exige añadir su fila aquí **y** una ADR o enmienda a la 0033.

| Fichero | Líneas | Dónde se carga | Qué hace | Sin JavaScript |
|---|---|---|---|---|
| `biblioteca-atajo.js` | 15 | Biblioteca | `/` y Ctrl+K enfocan la búsqueda | Solo se pierde el atajo |
| `biblioteca-escaparate.js` | 42 | Biblioteca | Flechas de los carruseles | El carrusel se desplaza igual |
| `biblioteca-filtros.js` | 150 | Biblioteca | Coloca el panel de filtros, lo cierra por fuera o con Esc y enfoca los resultados al buscar con Intro | El panel sigue siendo un `<details>` |
| `visor-portada.js` | 65 | Biblioteca y ficha de serie | Visor de portada con `<dialog>` | El disparador es un enlace a la imagen HD: se abre en otra página |
| `wishlist-tanda.js` | 49 | Deseados | Marcar y desmarcar en la tanda | **Nada de la pantalla funciona sin JavaScript, y no por este script:** «Buscar seleccionados», «Buscar ahora» y «Quitar» son `hx-post` de HTMX (el formulario de la tanda no tiene `action`; las casillas están fuera de él). Las casillas se marcan, pero el botón no envía nada útil. El script solo añade «Marcar todos», el contador y el bloqueo al llegar al límite |
| `tema.js` | 34 | **Todas** (`base.html`) | Tema claro, oscuro o del sistema; guarda la elección en `localStorage` | Manda el dispositivo; el selector queda oculto |

Deuda reconocida: los dos `<script>` en línea de `estado.html` (sondeo de Estado y panel de progreso de la
actualización) no se amplían y pasarán a esta lista o se retirarán en una historia aparte.
