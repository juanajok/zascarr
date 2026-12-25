# Revisión UX/UI desde el coleccionista, segunda pasada (2026-12-09)

Continúa la [revisión del 2026-12-08](revision-ux-coleccionista-2026-12-08.md), que dejó fuera la
lectura, las listas, las colecciones, la Biblioteca y la ficha de serie. Aquí se cubren esas zonas y la
vigencia del propio sistema de diseño. **No repite** lo que ya está en sus lotes 1 a 4 (Por revisar,
asistente de un tomo, Duplicados, Ajustes).

## Cómo se ha mirado y qué no cubre

Lectura de plantillas, CSS, servicios y documentos en `origin/main@51dba003`, contrastada con
[`sistema-de-diseno-zascarr.md`](sistema-de-diseno-zascarr.md), CLAUDE.md §6 y §14 y referencias de la
industria. **Sin navegador ni datos reales**: lo que dependa del aspecto se comprueba a 1280 px y 375 px
antes de cerrar cada historia. **Sin pruebas con coleccionistas**: U10 sigue siendo la forma de
validarlo. Las referencias de sistemas de diseño se han leído en sus guías oficiales; las de producto
(Kavita, Komga, Sonarr…) van marcadas «sin verificar» y, si acaban en una historia, necesitan su ficha
§13 con versión.

Regla que se mantiene: **una pantalla, una decisión; ZascArr propone y lo demás se pliega.**

## Lo que funciona y no hay que tocar

- El Inicio ya es la página de viñetas de la portada (plantilla P1 «Losa y satélites»,
  [`plantillas-de-pagina.md`](plantillas-de-pagina.md)): una losa con el único principal y cifras
  satélite que cuadran.
- La escala de texto, los bordes y los huecos ya tienen tokens (`--text-*`, `--border-*`, `--space-*`):
  las 145 declaraciones de `font-size` de `web.css` usan variables.
- La portada que falta es un marcador de imprenta en todas partes, también en Por revisar.
- El control de vista Tarjetas/Lista de la Biblioteca (`_control_vista.html`): grupo con
  `aria-current`, icono y texto.

## Hallazgos

Severidad como en la auditoría del 2026-11-15: **A** engaña o bloquea de forma medible; **M**
jerarquía, coherencia o accesibilidad; **B** pulido.

### F. Flujos

| # | Sev. | Hallazgo | Evidencia |
|---|---|---|---|
| F1 | A | **«Continuar leyendo» lleva a tres sitios distintos.** Desde Inicio abre la ficha del número, desde el Escaparate la ficha de la serie y desde la ficha de serie el lector en su página. El mismo rótulo promete lo mismo y hace tres cosas; desde Inicio y Escaparate hay un paso de más para lo más frecuente. | `dashboard.html:166` («Seguir con este número» → `/ui/series/…/numero/…`); `_escaparate.html` (→ `/ui/series/…`); `series_detail.html:69` (→ `/ui/leer/{archivo}`). `ContinuarLeyendo` no lleva el archivo (`services/inicio.py:95`) |
| F2 | M | **No se puede buscar en tu propia biblioteca desde fuera de Biblioteca.** «¿Lo tengo?» es la pregunta más frecuente del coleccionista y exige ir a Biblioteca primero. El único buscador del Inicio va a las fuentes y tiene que aclarar que «no busca entre lo que ya tienes». El atajo `/` y Ctrl+K existe, pero solo en Biblioteca. | `base.html` sin buscador; `dashboard.html:197-206`; `static/biblioteca-atajo.js` |
| F3 | M | **Colecciones y Listas ponen «crear» antes que «ver».** El formulario de alta, con el botón principal, va antes de la lista; con diez colecciones, lo primero que se ve sigue siendo un formulario vacío. El estado vacío de Colecciones no tiene acción. | `colecciones.html:10-22` (`.primary`) y `:39`; `listas.html:11-34` (nueva e importar antes de «Tus listas») |
| F4 | M | **Cuatro maneras de agrupar, en cuatro sitios.** Colecciones y Listas están en el menú; Sagas y Búsquedas guardadas viven dentro de Biblioteca. «Mi colección» tiene 7 entradas y en el móvil casi todas caen en «Más». El glosario las distingue bien; la navegación no lo explica. | `web/menu.py:28-44`; `_biblioteca_auxiliar.html:12` |
| F5 | B | **El índice de la ficha de serie no acompaña en la página larga.** La ficha ya tiene un índice de diez anclas bajo la cabecera (`ficha-nav`, desde `29db476a`), pero no se queda a la vista al desplazarse y, en el móvil, sus diez botones ocupan varias filas antes del primer bloque. *(Corregido el 2026-12-10: la primera redacción decía «sin índice», y no era cierto.)* | `series_detail.html:141-152`, `web.css:873-874` |

### V. Visual y sistema

| # | Sev. | Hallazgo | Evidencia |
|---|---|---|---|
| V1 | A | **El sistema de diseño ya no describe la app.** CLAUDE.md lo declara la referencia, pero su «Revisión» (13-nov) da por abiertas deudas cerradas (tokens de texto, bordes y huecos; `.audit-ok`; `btn-secondary`; portada de Por revisar; «22 tebeos»), dice que la propuesta del Inicio no está adoptada (está prototipada en `main`, #1238) y no enlaza `plantillas-de-pagina.md`. Quien lo siga hoy rehará trabajo hecho o creerá prohibido lo adoptado. | Último cambio del `.md`: `0d2c6f60` (23-nov); `grep` de `plantillas-de-pagina` en el documento: 0 |
| V2 | M | **El amarillo marca un estado, no una acción.** El selector Gestión/Escaparate pinta el modo actual con `.primary`, en la misma barra que el control Tarjetas/Lista, que resuelve lo mismo con otro aspecto. Rompe «un botón principal por pantalla» y enseña dos selectores distintos juntos. | `biblioteca.html:13-14` frente a `_control_vista.html` |
| V3 | M | **«Gestión» no es palabra de coleccionista** y no está en el glosario §14. | `biblioteca.html:13` |
| V4 | M | **Cuatro scripts fuera de la excepción de JavaScript.** CLAUDE.md §10 y ADR 0021 solo permiten `lector.js`; en `static/` hay además `biblioteca-atajo.js`, `biblioteca-filtros.js`, `biblioteca-escaparate.js` y `visor-portada.js`, sin ADR que amplíe la excepción. No es un fallo de UX, pero condiciona F2. | `ls src/zascarr/static/*.js` |
| V5 | B | **Las colecciones se pintan con la clase de las sagas** (`arcos-lista`): si una cambia, cambia la otra sin querer. | `colecciones.html:24` |

## Propuesta, por lotes

| Lote | Contenido | Resuelve | Talla | Condiciones |
|---|---|---|---|---|
| 5. El sistema al día | Rehacer la «Revisión» del sistema de diseño contra `main`, marcar prototipada la propuesta del Inicio y enlazar `plantillas-de-pagina.md`. Sin código. **Hecho en la misma PR que esta revisión**; el PDF queda en la revisión del 13-nov hasta que se publique otro | V1 | S | Ninguna. **Va primero**: los demás lotes se miden contra él |
| 6. Seguir leyendo en un toque | «Continuar leyendo» abre siempre el lector en su página (`/ui/leer/{archivo}`), en Inicio, Escaparate y ficha; «Ver el número» queda como enlace secundario. `ContinuarLeyendo` gana el id del archivo | F1 | S | Ninguna decisión previa: unifica con lo que ya hace la ficha |
| 7. Biblioteca coherente | El selector de modo pasa al patrón de `_control_vista` (grupo con `aria-current`, sin amarillo); «Gestión» se renombra y entra en el glosario; Colecciones con su propia clase | V2, V3, V5 | S | D4 |
| 8. Ver antes que crear | Colecciones y Listas: primero lo que tienes, con su recuento («12 colecciones»); «Nueva colección» e «Importar una lista» en la cabecera de la lista, que abren su formulario (`<details>` o página propia). El estado vacío lleva una acción con **la misma etiqueta** que el botón de la cabecera | F3 | S | D7 |
| 9. Buscar lo que tengo desde cualquier sitio | Un campo «Buscar en tu biblioteca» en la barra lateral (en el móvil, dentro de «Más» o en la cabecera), que es un `<form method="get" action="/ui/biblioteca">` sin JS. En Inicio, el buscador de la biblioteca va antes que el de las fuentes | F2 | M | D5; V4 decide si el atajo `/` puede ser global |
| 10. Índice de la ficha a mano | El índice que ya existe (`ficha-nav`) se queda a la vista al desplazarse, sin JS (`position: sticky`), y en el móvil es una sola fila desplazable | F5 | S | Comprobar a 375 px que no tapa el foco (WCAG 2.4.11) |
| 11. Agrupar en un sitio | Decidir con una prueba de clasificación de tarjetas (U10) si Colecciones, Listas, Sagas y Búsquedas guardadas se reúnen bajo una entrada. Solo se mueven enlaces; las URL no cambian (decisión 2 de la Épica V) | F4 | M | D6 y U10 |

### Decisiones del PO

- **D4. Nombre del modo de Biblioteca.** Propuesta: «Explorar» (buscar, filtrar y ordenar) frente a
  «Escaparate». Se añade al glosario §14 antes de usarlo.
- **D5. Buscador global.** Propuesta: sí, en la barra lateral, solo sobre la biblioteca; las fuentes
  siguen en Descubrir. Cambia el Inicio (su buscador pasa a segundo plano).
- **D6. Agrupaciones.** Si se reúnen, ¿bajo qué palabra? «Colección» está tomada (§14), así que no
  puede ser «Colecciones». Se decide tras la prueba de U10, no antes. **Cerrada el 2026-12-14:** la prueba (simulada, aceptada por el PO) descarta la entrada; no hay palabra que elegir ([decisión](ui-u10/decision-agrupaciones-F4-2026-12-14.md)).
- **D7. ¿Es principal la acción del estado vacío?** Cloudscape dice que sea siempre secundaria; nuestra
  regla dice que el principal es la acción que hace avanzar la tarea, y en una pantalla vacía no hay
  otra. `ui.estado_vacio` admite las dos (`principal`). Propuesta: principal en el vacío, porque no
  compite con nada; neutra en la cabecera cuando ya hay lista.
- **V4 (gobierno, no UX).** Resuelta el 2026-12-13: la [ADR 0033](../adr/0033-javascript-propio-mejora-progresiva.md)
  amplía la excepción a una lista cerrada de scripts de mejora progresiva (son seis, no cuatro). El atajo `/` global
  queda permitido, no ordenado: es una historia aparte.

## Referencias

Contrastadas el 2026-12-09 con las guías oficiales de los sistemas de
[designsystems.surf](https://designsystems.surf/), además de lo que ya recoge la ficha
[`benchmark-designsystems-surf.md`](benchmark-designsystems-surf.md) (2026-11-22). Se toman reglas,
redactadas de nuevo; ni código ni textos (CLAUDE.md §13). **Leído** = guía consultada ese día;
**sin verificar** = conocimiento de producto, pendiente de ficha §13.

| Hallazgo | Referencia | Qué dice | Estado |
|---|---|---|---|
| V2, V3 | Primer, *SegmentedControl* (guía de uso) | Elegir una opción de 2 a 5 relacionadas, que se aplica al momento y sin «Guardar»; etiquetas cortas y sustantivas; si cambia la URL, los segmentos se pintan como **enlaces**; en pantallas estrechas, solo iconos o un menú | Leído. Respalda usar el patrón de `_control_vista` (enlaces con `aria-current`). Primer **no** fija en el texto cómo se distingue lo elegido de un botón principal: eso lo decide nuestro principio «un botón principal por pantalla» |
| F3 | Cloudscape, *Table view* | Las acciones globales de la lista, también «Crear», van en la **cabecera** de la lista | Leído |
| F3, D7 | Cloudscape, *Empty states* | Distingue «todavía no hay» de «sin resultados» (este último con «Quitar filtros»); el vacío lleva siempre una acción, con la **misma etiqueta** que el botón de crear de la cabecera y **secundaria**; título corto sin punto; descripción que no repite el título; **recuento** siempre visible; nunca un vacío para un error | Leído. Lo de «secundaria» choca con nuestra regla: D7 |
| F5 | GOV.UK Design System | No tiene componente de índice de página: la URL de *contents list* da 404 y ni sus patrones ni sus componentes lo recogen | Leído. **Se retira** como referencia; queda el índice de Wikipedia como ejemplo, sin verificar |
| F2 | GitLab Pajamas, *Search* | La guía pide iniciar sesión en otro dominio: no se ha leído | Sin verificar |
| — | Atlassian, *Page header* | La página se pinta con JavaScript y llega vacía: no se ha leído | Sin verificar |
| F1 | Kavita, Komga y Plex | «Seguir leyendo» abre el lector donde lo dejaste. Ver [`benchmark-BL-LEC-lector.md`](benchmark-BL-LEC-lector.md) | Sin verificar fuera de esa ficha |
| F2 | Sonarr y Radarr | Buscan tus series desde la cabecera, en cualquier pantalla | Sin verificar |

## Cómo saber que ha mejorado

- Desde Inicio, seguir leyendo es **una** pulsación hasta la página donde lo dejaste.
- «¿Tengo *Mortadelo*?» se responde desde cualquier pantalla en una búsqueda, sin navegar antes.
- Cada pantalla tiene como mucho un `.primary` (prueba que cuente `.primary` por plantilla renderizada).
- El sistema de diseño no da por abierta ninguna deuda cerrada en `main` (se revisa en cada PR que toque
  `web.css`).
