# ADR 0033: JavaScript propio de mejora progresiva, con lista cerrada

- Estado: **Propuesto** · 2026-12-12. Pendiente de decisión del PO (V4 de la
  [revisión UX del 2026-12-09](../design/revision-ux-coleccionista-2026-12-09.md)).
- Amplía y **no deroga** el [ADR 0021](0021-javascript-propio-del-lector.md). Relacionado: ADR 0001 (UI con HTMX).
- Si se acepta, cambia CLAUDE.md §10 y el libro de marca; una PR que los toque espera esta decisión.

## Contexto

El ADR 0021 (2026-11-17) dice que `lector.js` es «el **único** JavaScript propio del producto además de HTMX
vendorizado» y que «cualquier crecimiento fuera del lector exige una ADR nueva». La revisión UX del 2026-12-09
(V4) señaló cuatro scripts fuera de esa excepción. **Hoy son seis**, más dos bloques en línea:

| Fichero | Líneas | Dónde se carga | Qué hace | Sin JavaScript |
|---|---|---|---|---|
| `biblioteca-atajo.js` | 15 | Biblioteca | `/` y Ctrl+K enfocan la búsqueda | Solo se pierde el atajo |
| `biblioteca-escaparate.js` | 42 | Biblioteca | Flechas de los carruseles | El carrusel se desplaza igual |
| `biblioteca-filtros.js` | 136 | Biblioteca | Coloca el panel de filtros y lo cierra por fuera o con Esc | El panel sigue siendo un `<details>` |
| `visor-portada.js` | 65 | Biblioteca y ficha de serie | Visor de portada con `<dialog>` | El disparador es un enlace a la imagen HD: se abre en otra página |
| `wishlist-tanda.js` | 49 | Deseados | Marcar y desmarcar en la tanda | **Nada de la pantalla funciona sin JavaScript, y no por este script:** «Buscar seleccionados», «Buscar ahora» y «Quitar» son `hx-post` de HTMX (el formulario de la tanda no tiene `action`; las casillas están fuera de él). Las casillas se marcan, pero el botón no envía nada útil. El script solo añade «Marcar todos», el contador y el bloqueo al llegar al límite |
| `tema.js` | 34 | **Todas** (`base.html`) | Tema claro, oscuro o del sistema; guarda la elección en `localStorage` | Manda el dispositivo; el selector queda oculto |

Además, `estado.html` lleva dos `<script>` en línea (sondeo de Estado y panel de progreso de la actualización).

Ninguno tiene ADR, y `tema.js` es el primero que se carga en todas las pantallas. El resultado es que **el texto
de la norma y lo que hay en el repositorio ya no coinciden**: o la norma está mal, o el código la incumple. Tampoco
hay un criterio escrito para decidir si el siguiente script es aceptable.

Dos cosas más condicionan la decisión:

- **La CSP no lleva `script-src`** a propósito (`middleware_cabeceras.py`: `hx-on` evalúa con `Function` y hay
  plantillas con scripts en línea). Es una historia aparte; esta ADR no la toca.
- **F2 (buscador global)** dejó fuera el atajo `/` global porque dependía de esta decisión.

## Opciones

**A. Retirar los scripts** y volver a la letra del 0021. Se pierden el panel de filtros colocado, el visor de
portada, la selección en tanda, el carrusel con flechas y el tema manual (decisión reciente del PO). Trabajo
grande y la interfaz queda peor para el coleccionista.

**B. Ampliar el 0021 con una regla de mejora progresiva y una lista cerrada** (propuesta). Se conserva lo que hay,
con el mismo rigor que se pidió al lector, y se cierra la puerta a un crecimiento sin control.

**C. No hacer nada.** Descartada: es la situación actual y deja la norma sin valor.

## Decisión propuesta (B)

1. **Lista cerrada.** Además de `lector.js`, se admiten **solo** los ficheros de la tabla de arriba, que queda
   como registro en `static/README.md` (propósito, pantallas, tope de líneas). Un script nuevo exige añadir su
   fila **y** una ADR o enmienda a esta.
2. **Regla de cada script:**
   - Un fichero, escrito a mano, **sin dependencias, sin build, sin CDN, sin `eval` ni `new Function`**, servido
     por la app.
   - **Mejora progresiva:** ninguna tarea depende de él. Lo que añade (atajo, colocación, visor) es comodidad,
     no una función exclusiva. No promete que el producto funcione sin JavaScript: las acciones van por HTMX
     (comprobado el 2026-12-13, ver «Verificación»).
   - **Sin red** (`fetch`, `XMLHttpRequest`, `WebSocket`); HTMX sigue siendo la única vía de hablar con el
     servidor.
   - **Alcance mínimo:** se carga con `defer` solo en las pantallas que lo usan. La excepción es `tema.js`, que
     va en `base.html` y sin `defer` para evitar el destello al elegir tema.
   - **Almacenamiento:** solo `tema.js` usa `localStorage`, para una sola clave (`zascarr-tema`), nunca con datos
     personales.
   - **Tope:** 150 líneas por script (lector aparte). Pasarlo es señal de que pide otra solución.
3. **Sin framework de cliente**, como en el 0021: nada de Alpine, Vue, React ni SPA.
4. **Los dos `<script>` en línea de `estado.html`** se reconocen como deuda: no se amplían, y se pasan a ficheros
   de la lista (o se retiran) en una historia aparte.
5. **El atajo `/` global queda permitido, no ordenado.** Cargar `biblioteca-atajo.js` desde la barra lateral
   sería una historia nueva, con su especificación; debe apuntar al campo visible (la barra lateral y el panel
   «Más» llevan dos campos con ids distintos).

## Verificación

- **Una prueba estática** que lista `static/*.js` y falla si aparece un fichero que no está en el registro
  (ya hay comprobaciones parecidas: `test_buscador_global_ux11` lista `static/*.js` y `test_cabeceras_seguridad` los recorre).
- Otra que falla si algún script de la lista contiene `eval`, `new Function`, `fetch(`, `XMLHttpRequest` o
  `WebSocket`, y otra que comprueba el tope de líneas.
- **Comprobado el 2026-12-13 sin JavaScript** (página de la Pi cargada en un marco sin `allow-scripts`, con la sesión
  abierta; solo lectura, sin pulsar nada):
  - `visor-portada.js` **degrada**: cada disparador es un `<a href>` a la imagen HD (responde 200, `image/jpeg`) y el
    `<dialog>` no se muestra.
  - `tema.js` **degrada**: el selector de tema nace con `hidden` y se queda oculto; manda el dispositivo.
  - `wishlist-tanda.js` **no degrada, y el fallo no es del script**: los controles que añade nacen ocultos y el
    servidor valida el máximo (`MAX_LOTE = 8`), pero «Buscar seleccionados» es un botón visible que, sin HTMX, no
    envía nada (formulario sin `action`, casillas fuera de él) y «Buscar ahora» y «Quitar» son `hx-post`. Deseados
    es de solo lectura sin JavaScript. Esto contradice la comprobación del 2026-12-12 (hecha leyendo el código), que
    daba por bueno el envío.
  - Consecuencia para la regla «la pantalla funciona sin él»: hoy se cumple para los scripts propios, pero no para
    las pantallas construidas sobre HTMX, que es el stack (ADR 0001). La regla debe decir «**el script propio** no
    es necesario para la tarea que HTMX ya cubre», no prometer el producto sin JavaScript. Ya recogido en la regla de arriba;
    el PO decide al aceptar la ADR si quiere además un modo sin JavaScript (no se propone aquí).
- Las pruebas de navegador existentes (`test_*_js.py`, `test_tema_manual.cjs`) siguen siendo las de cada script.

## Consecuencias

- La norma vuelve a coincidir con el código y hay un criterio para el siguiente script.
- Cambios de texto, en la misma PR que acepte esta ADR: CLAUDE.md §10 (nombrar la lista y enlazar esta ADR),
  el libro de marca («nada de JavaScript propio salvo el lector y los scripts de mejora progresiva,
  ADR 0021 y 0033») y la nota de V4 en la revisión UX.
- **Superficie:** unas 340 líneas más que auditar; aceptable por ser mismo origen y sin red, pero es mayor que
  «un solo fichero». Cada script nuevo cuesta lo mismo en la Pi (una petición con ETag, sin build).
- La CSP sin `script-src` sigue pendiente; esta ADR no la mejora ni la empeora.
- Si se rechaza (opción A), se abre una historia por script con su sustituto en HTML y CSS.

## Lo que no se decide aquí

- La CSP, las dos secciones en línea de Estado y el atajo global: historias aparte.
- Ningún cambio de comportamiento: esta ADR no toca código.
