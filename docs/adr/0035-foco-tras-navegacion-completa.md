# ADR 0035: foco al entrar en una página después de una navegación completa

- Estado: **Propuesto** · 2026-12-29. Pendiente de decisión del PO.
- Relacionado: [ADR 0033](0033-javascript-propio-mejora-progresiva.md) (lista cerrada de
  scripts), U40, U41 y el [informe de la ronda UX](../design/auditoria-ux-masiva-2026-12-28.md).
- No cambia código por sí solo: si se acepta, abre una historia con especificación, prueba y
  una enmienda a la lista de scripts.

## Contexto

ZascArr es una aplicación de páginas completas con HTMX (ADR 0001). Cada enlace que no sea un
intercambio parcial provoca una navegación normal del navegador y, al llegar la página nueva,
el foco queda en `body`. La persona que usa teclado tiene que recorrer la cabecera y el menú
(o pulsar «Saltar al contenido») en cada paso.

La ronda masiva del 2026-12-28 lo midió con un perfil que solo usa teclado: el foco volvió a
`body` al entrar en Biblioteca, en la ficha de serie y en Por revisar. U40 ya hace visible el
destino del enlace «Saltar al contenido» y U41 lleva el foco a los resultados cuando la
búsqueda se envía con Intro. El tramo que queda es la navegación completa; el informe lo deja
como observación M, no como una trampa de foco: todos los controles siguen siendo alcanzables.

Hoy hay varias piezas que no se deben pisar:

- el enlace de salto al contenido y el salto a los resultados de Biblioteca;
- `<main id="main" tabindex="-1">` como destino del salto;
- los `autofocus` de formularios, avisos y resultados de HTMX;
- el foco propio del lector (`lector.js`) y del visor de portada;
- las páginas del lector y del login, que no tienen el mismo esqueleto de navegación.

Un script que mueva el foco en todas las páginas es una decisión de arquitectura y no cabe
como parche de una plantilla. Además, la lista de scripts propios es cerrada (ADR 0033): un
fichero nuevo necesita fila en `static/README.md` y una ADR o enmienda.

## Opciones

**A. Mantener el estado actual.** El navegador deja el foco en `body`; el enlace «Saltar al
contenido» es la primera parada y el destino ya se ve con U40. Es la opción sin código nuevo.
El coste es una pulsación más en cada navegación; el perfil de teclado lo vivió como fricción.

**B. Script global de foco al entrar en la página.** Un fichero nuevo, pequeño, cargado en
`base.html`, que al terminar la carga de una página completa mueva el foco a `<main id="main">`
solo cuando el foco sigue en `body`. Es la opción que resuelve el caso medido sin cambiar las
páginas que ya deciden su foco. Tiene un coste: una petición de script en todas las páginas y
una enmienda a ADR 0033.

**C. Enfocar el título de la página (`#main h1`) en lugar de `main`.** El foco queda en un
elemento más pequeño y el lector de pantalla oye el título. Necesita una regla de foco propia
para el encabezado y un criterio para las páginas sin `h1`; algunas páginas tienen títulos
ocultos o generados por HTMX.

**D. Hacer permanente o fija la indicación de salto.** No mueve el foco automáticamente: deja
el enlace de salto siempre visible para que se vea y se use. Es menos código, pero no resuelve
el problema del foco tras una navegación que no empieza por el teclado ni las páginas sin
enlace de resultados.

## Recomendación (no decidida)

Se propone la **opción B**, con estas condiciones:

1. **Solo páginas completas.** El script se carga una vez desde `base.html` y no escucha
   intercambios de HTMX. No se ejecuta en fragmentos ni en el lector.
2. **No roba un foco legítimo.** Solo actúa si `document.activeElement` es `body` (o
   `documentElement`) y no hay `location.hash`, `autofocus` ni un foco puesto por otro script.
   No enfoca el login ni páginas que no tengan `#main`.
3. **Destino `#main`, sin scroll.** Usa `focus({preventScroll:true})` cuando el navegador lo
   admite. El enlace «Saltar al contenido» y U40 se conservan; `main` ya tiene `tabindex="-1"`.
4. **Sin red, sin almacenamiento y dentro del tope.** Sin `fetch`, `localStorage`, `eval` ni
   dependencias. La fila de `static/README.md` se añade al aceptar y se enmienda ADR 0033.
5. **Prueba antes de extenderlo.** Un arnés de Node cubre: foco en `body` → enfoca `main`;
   foco ya puesto (aviso, resultado, `autofocus`) → no lo toca; `location.hash` → no lo toca;
   fragmento HTMX → no lo toca; login/lector → no lo toca. Después, prueba manual con teclado
   en la Pi.

El coste visual de B es que `#main:focus` (U40) puede mostrarse al entrar. Si el PO prefiere no
ver ese contorno grande, la especificación de implementación puede enfocar el `h1` con una
regla propia (opción C) o mantener A; no se decide aquí el detalle de estilo.

## Consecuencias

- Si se acepta B, la primera pulsación de Tab en una página nueva empieza dentro del contenido
  y el foco queda a la vista; el enlace de salto sigue existiendo y el borde de `main` se
  conserva como señal de foco.
- El foco ya no vuelve a la cabecera en cada carga. Quien quiera el menú puede volver con
  Mayús+Tab o con el enlace de marca; no se pierde ninguna ruta.
- Hay una petición de script más por página (con ETag y sin build), y una entrada nueva en la
  lista cerrada que auditar. No se añade dependencia ni red.
- Si se elige A, el informe mantiene la observación con su motivo y la ronda se cierra sin
  código de foco global.
- Cualquier opción futura que cambie de target (main, h1, un elemento oculto) exige prueba de
  teclado y de lector de pantalla; no basta con un test que compruebe que se llamó a `focus()`.

## Lo que no se decide aquí

- El texto visible de los enlaces de salto, el estilo concreto del anillo o si se mantiene
  siempre visible.
- El foco de los resultados de búsqueda: U41 ya tomó esa decisión y solo se mueve con Intro.
- Un modo sin JavaScript o una SPA: fuera de ADR 0001.
