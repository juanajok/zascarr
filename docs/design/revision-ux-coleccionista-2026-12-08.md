# Revisión UX/UI desde el coleccionista (2026-12-08)

Pregunta: ¿puede alguien que solo quiere que le guíen gestionar su tebeoteca sin pensar en cómo está
hecha la aplicación?

Respuesta corta: **todavía no**. Los datos y las garantías están bien; el problema es que casi cada
pantalla enseña todo lo que se puede hacer en vez de lo que toca hacer.

## Cómo se ha mirado y qué no cubre

Recorrido en una instalación real (cientos de pendientes) a 1280 px y 375 px, sin crear ni vincular
nada, contrastado en parte con el código de `main`. Es una revisión experta: **no se ha probado con
coleccionistas** (U10 sigue siendo la forma de validarlo). No se han recorrido el lector, las listas,
las colecciones, las novedades ni la primera instalación.

## Lo que funciona y no hay que tocar

- «Toca ahora» en Inicio: dice cuál es el siguiente paso.
- «Revisar por carpeta» como acción principal de «Por revisar».
- Nada se mueve ni se borra, y se dice junto a la acción.
- Deseados explica por qué no encuentra algo y cuándo no hay que hacer nada.
- La rejilla de la Biblioteca y la navegación inferior del móvil.

## Hallazgos

### A. Callejones y errores

| # | Hallazgo | Evidencia |
|---|---|---|
| A1 | **Un tomo único sin número no se puede terminar desde «Buscar edición en las fuentes»** (BL-ALTA1). La serie se crea y el archivo se queda en «Por revisar» con «falta confirmar su número». Corregido el mismo día: la versión anterior decía que se llegaba a la revisión de vinculación, pero esa pantalla se había abierto escribiendo su dirección; el recorrido normal no la ofrece. | Aceptación de BL-ALTA1 y código; ver [BL-UX2](especificacion-BL-UX2.md) |
| A2 | **La búsqueda en las fuentes devuelve contenido para adultos** junto a un título corriente. La consulta de AniList no filtra `isAdult`. | `services/anilist.py:45` y descripciones explícitas en los resultados |
| A3 | **El formulario «Es un tomo único» no ofrece «Tebeo español»** y nombra las tradiciones distinto que el resto de la app. | `_tarjeta_pendiente.html:110-114` |

### B. Demasiadas decisiones a la vez

| # | Hallazgo | Cifras |
|---|---|---|
| B1 | **Añadir y vincular un solo tomo pide unas 10 pulsaciones en 4 pantallas**: buscar, volver a pulsar buscar, añadir, elegir tradición, vista previa, crear serie vacía, revisar, marcar, preparar y confirmar. | Dos confirmaciones separadas |
| B2 | **Las candidatas no ayudan a elegir.** Salen en orden aparentemente alfabético: la que coincidía en título y editorial con el archivo era la octava. Todas dicen «hay un conflicto», así que el aviso no distingue nada, y la nota sobre la tradición se repite en cada una. | 20 o más tarjetas |
| B3 | **«Por revisar» es una pared.** Cada tarjeta ofrece de 4 a 8 controles; «Guardar como especial» y «Es un tomo único» salen incluso cuando el nombre trae número y hay serie sugerida. | 50 por página; 33 de 50 sin sugerencia; ~12.000 px en escritorio y ~24.000 px en móvil |
| B4 | **En móvil no se ve ningún pendiente al entrar**: introducción, cuatro enlaces, filtro y paginación ocupan la primera pantalla. | Primera tarjeta a 755 px de 812 |
| B5 | **Inicio esconde el siguiente paso en móvil** tras dos párrafos de cifras y un paso ya hecho. | «Toca ahora» queda bajo el pliegue |
| B6 | **Ajustes es un formulario único.** | 66 campos, 24 botones, ~1.500 palabras (U5 ya lo describe) |

### C. Textos que confunden

| # | Hallazgo |
|---|---|
| C1 | «Pendientes por carpeta» resume con una línea de cuatro cifras, entre ellas «0 con serie sugerida, aparte» y «pendientes visibles»; repite «Volver a «Por revisar»» y abre con el enlace «Contexto declarado». |
| C2 | Duplicados empieza con «Antes de meter tu colección en el catálogo» con la biblioteca ya registrada («catálogo» está vetado por el glosario). |
| C3 | Duplicados lista cientos de «mismo número, dos ediciones» con **rutas completas**, sin resumen ni nada que hacer (U8 ya pide resumir y priorizar). |
| C4 | El asistente de un solo archivo habla de «carpeta», «esta página», «archivos 1–1» y «Marcar todos». |
| C5 | Deseados dice «release» y muestra a la vez «Por buscar» y «Sin resultados». |

## Propuesta, por lotes

Regla para todos: **una pantalla, una decisión; ZascArr propone y lo demás se pliega.**

| Lote | Contenido | Resuelve | Talla | Condiciones |
|---|---|---|---|---|
| 1. Arreglos | Filtrar adultos en AniList; tradiciones completas en «tomo único»; limpiar los textos de carpetas y Duplicados | A2, A3, C1, C2, C5 | S | Ninguna decisión previa |
| 2. Un tomo, tres pasos | Con un solo archivo: elegir edición → una pantalla con lo que se va a hacer → confirmar. Sin número, ofrecer «guardar como tomo único». Candidatas ordenadas por parecido, tres visibles | A1, B1, B2, C4 | M–L | D1, D2 y D3; coordinar con BL-RD1 |
| 3. Por revisar guiado | Tarjeta con una acción propuesta y «Otras opciones»; primero lo que tiene sugerencia; cabecera de una línea; en Inicio, el paso actual arriba | B3, B4, B5 | M | Reabre F1 y F3 de la [revisión de «Por revisar»](revision-ux-por-revisar-2026-11-13.md) |
| 4. Mantenimiento | Duplicados con resumen y nombres cortos; Ajustes básico y avanzado | B6, C3 | M cada uno | U8 y U5 ya están en el backlog |

**Lotes 3 y 4 aprobados por el PO el 2026-12-10.** Cada historia lleva su especificación antes de programar.

### Decisiones del PO antes del lote 2

Cambian decisiones ya aprobadas; no se tocan sin visto bueno.

- **D1. Buscar al entrar.** Hoy abrir el asistente no consulta fuentes. Propuesta: que el botón «Buscar
  edición en las fuentes» busque directamente (la pulsación ya es explícita).
- **D2. Tradición preseleccionada.** El 2026-11-14 se decidió sin preselección. Propuesta:
  preseleccionarla cuando la fuente o la carpeta la indiquen claramente, visible y cambiable.
- **D3. Una sola confirmación.** Hoy crear la serie y vincular se confirman por separado. Propuesta: una
  confirmación que diga las dos cosas, solo con alcance «un archivo».

### Relación con trabajo abierto

BL-RD1 (#1359, abierta, de otra sesión) rediseña la pantalla de vinculación como resumen y editor. El
lote 2 debe apoyarse en ese resumen, no hacer otro.

## Cómo saber que ha mejorado

- Un tomo sin serie queda vinculado en 4 pulsaciones o menos.
- A 375 px se ve el primer pendiente y el siguiente paso sin desplazar.
- Ninguna búsqueda corriente enseña contenido para adultos.
