# Especificación BL-UX23: el paso que falta para tener sinopsis (H7)

**Estado:** aprobada por el PO el 2026-12-23, con las decisiones A1, B1 y C1. Origen: hallazgo H7 de la
[revisión UX](revision-ux-coleccionista-2026-12-17.md), lote 18, decisión D11 (aceptada el 2026-12-17): «un aviso en
Inicio solo si hay menos de la mitad de series con sinopsis».

**Benchmark (§13 de CLAUDE.md):** no aplica. Es un aviso de solo lectura sobre datos y ajustes que ya existen; sin
modelo de datos, ficheros del usuario, seguridad ni ciclo de descargas.

## Problema

En la Pi, el 2026-12-17, 52 de 287 series tenían sinopsis. Estado lo cuenta («Qué información tengo»), pero no dice
cuál es el paso que lo cambiaría, e Inicio no lo menciona. Las fuentes nacen apagadas (ADR 0013) y eso **no cambia**.

## Lo que dice el código (`main@16c60933`)

La revisión proponía dos pasos: «Enciende una fuente» y «Lee la información de tus archivos». Al comprobarlos:

| Paso | ¿Da sinopsis a la **serie**? |
|---|---|
| Leer la información de los archivos (`services/comicinfo.py`) | **No.** Rellena sinopsis, páginas y autores de los **números**, y la editorial de la serie. La cifra del aviso no se movería. |
| Comic Vine (grapa americana y británica) | Sí. Necesita encenderla **y** una clave gratuita. |
| DC Database y Marvel Database (misma tradición, de respaldo) | Sí. Sin clave. |
| AniList (manga, manhwa, manhua) | Sí. Sin clave. |
| Tebeosfera (tebeo español y franco-belga) | **No.** El cliente tiene el campo, pero ninguna línea lo rellena: trae portada y recuento. |
| GCD, Metron, Open Library | Solo en series que ya están identificadas en esa fuente. Fuera del aviso. |

Además, el enriquecedor no vuelve a buscar por título una serie ya identificada, marcada como manual o consultada hace
menos de 30 días. Prometer sinopsis para ellas sería falso.

## Alcance

`services/cobertura.py` (una función y una consulta), `services/inicio.py`, `web/templates/dashboard.html` y una línea
de `_rejilla_biblioteca.html` (R6). **Sin** ruta, parámetro, ajuste, migración, JavaScript ni petición a Internet
nuevos. No se tocan `web/ajustes.py`, `services/seguridad.py` ni `LEGAL.md`.

## Decisiones para el PO (la recomendación va primero)

- **A. Qué paso se ofrece.**
  - **A1 (recomendada): solo encender la fuente que corresponde a tus series**, con su nombre. Es el único paso que
    mueve la cifra que justifica el aviso.
  - A2: añadir también «Leer la información de mis archivos». Es útil para los números, pero el aviso seguiría igual
    después de hacerlo. Ya tiene su enlace en Biblioteca, «Otras pantallas».
- **B. Si no quieres encender ninguna fuente.**
  - **B1 (recomendada): el aviso se queda** mientras se cumplan las condiciones, como dice D11. Es una línea neutra
    bajo las cifras, sin color de alerta. Coste: quien prefiera no conectarse la verá siempre.
  - B2: añadir «No volver a avisar». Respeta mejor esa elección, pero exige guardar un ajuste nuevo y una ruta que lo
    escriba: deja de ser una historia pequeña.
- **C. «0% leído» junto a «En curso»** en las tarjetas de Biblioteca (en la Pi, 30 de las 37 series con progreso).
  - **C1 (recomendada): quitarlo en esta PR** (R6): una condición en la plantilla.
  - C2: dejarlo como está.

## R1. Cuándo sale

Se cumplen las tres:

1. **Menos de la mitad** de las series tienen sinopsis: `con_sinopsis * 2 < total`. Con la mitad justa, no sale.
   «Tener sinopsis» es lo mismo que en Estado: `btrim(coalesce(description, '')) <> ''`.
2. Hay alguna serie sin sinopsis que **una fuente consultaría si la enciendes**: cumple las condiciones de
   `enricher._condiciones_pendientes` (se reutilizan, no se copian) y es de una tradición de R2.
3. Ninguna de las fuentes de R2 para esa tradición está ya en marcha. Si lo está, no hay nada que pedir.

Sin series, con las fuentes adecuadas encendidas o con una biblioteca solo de tebeo español o franco-belga, no sale.

## R2. Qué fuente se nombra

| Tradición de las series | Fuente que se nombra | Está en marcha si… |
|---|---|---|
| Grapa americana, británica | Comic Vine | Comic Vine está encendida y con clave, **o** DC Database o Marvel Database están encendidas |
| Manga, manhwa, manhua | AniList | AniList está encendida |

Un solo paso: si faltan las dos, se nombra la que afecta a más series; en empate, Comic Vine.

## R3. Textos

- Título (`h2.titulo-frase`): «Faltan sinopsis en tu tebeoteca»
- Cifra: «52 de tus 287 series tienen sinopsis.» Con una: «1 de tus 287 series tiene sinopsis.» Con ninguna:
  «Ninguna de tus 287 series tiene sinopsis.» Con una sola serie en total: «Tu serie no tiene sinopsis.»
- Paso y botón, según el caso:

| Caso | Paso | Botón y destino |
|---|---|---|
| Comic Vine apagada | «Comic Vine puede tener la de 190 de grapa americana o británica. Necesita una clave gratuita.» | «Elegir fuentes» → `/ui/ajustes#ajustes-metadatos` |
| Comic Vine encendida, sin clave | «Comic Vine está encendida, pero le falta la clave gratuita.» | «Añadir la clave» → `/ui/ajustes#ajustes-comic-vine` |
| AniList apagada | «AniList puede tener la de 12 de manga, manhwa o manhua.» | «Elegir fuentes» → `/ui/ajustes#ajustes-metadatos` |

- Garantía, junto al botón: «Si la enciendes, se le envían los títulos de tus series. ZascArr no la enciende por su
  cuenta.» En el caso de la clave: «Al guardarla, se le envían los títulos de tus series.»

Si solo hay una por consultar: «puede tener la de una de grapa americana o británica» (o «de manga…»).

«Puede tener», no «completará»: solo se acepta un título idéntico, así que algunas quedarán sin sinopsis. Las cifras
del ejemplo que no son 52 y 287 son inventadas.

## R4. Dónde y cómo

En una franja propia a todo el ancho (`section.aviso-metadatos.inicio-ancha`), justo después de las cifras.
**Corregido el 2026-12-23 al verlo en el navegador:** la primera versión iba dentro de `section.inicio-cifras` y a
1 280 px estiraba esa columna y, con ella, la losa de la tarea, hasta 1 034 px casi vacíos. El HTML sigue el orden de lectura: primero la tarea que
toca, luego las cifras y después el aviso. Es `ui.aviso("info", viva=false)`: neutro, sin `role="status"` ni
`role="alert"`, porque no es un cambio que anunciar. El botón es `.btn.sm`, **nunca** `.primary` (el principal es el de
los pasos), y mide al menos 44 px de alto en pantalla estrecha o táctil. No cuenta como paso ni cambia «N de M hechos».

## R5. Si algo falla, y coste

Una consulta agregada, la última de `cargar_inicio`. Si falla, se registra `inicio.metadatos_no_leido` con el tipo de
error, sin títulos, y la página se pinta sin el aviso. Los ajustes se leen de `get_settings()`. Nada sale a la red.

## R6. «En curso» sin «0% leído» (decisión C1)

En la tarjeta de Biblioteca, con lectura en curso y **0 terminados**: «En curso · 0 de 100 terminados». Con alguno
terminado no cambia: «En curso · 12% leído · 3 de 25 terminados». El nombre accesible y la barra no cambian.

## Pruebas (una por criterio, escritas antes que el código)

En `tests/test_aviso_metadatos_ux23.py`; las marcadas «Postgres», en `tests/test_aviso_metadatos_ux23_pg.py`.

| Criterio | Prueba |
|---|---|
| R1.1: 49 de 100 sale; 50 de 100 no; sin series no | `test_ux23_solo_con_menos_de_la_mitad` |
| R1.1: misma cifra que Estado, con textos en blanco (Postgres) | `test_ux23_cuenta_como_estado` |
| R1.2: no cuentan las identificadas, manuales o consultadas hace poco (Postgres) | `test_ux23_solo_cuenta_lo_que_se_consultaria` |
| R1.3: con la fuente en marcha no sale | `test_ux23_con_la_fuente_en_marcha_no_hay_aviso` |
| R2: solo tebeo español o franco-belga, no sale | `test_ux23_no_promete_sinopsis_de_tebeosfera` |
| R2: se nombra la fuente de más series; empate, Comic Vine | `test_ux23_un_solo_paso_el_que_mas_ayuda` |
| R3: los tres casos, con su enlace y la garantía | `test_ux23_textos_y_destinos` |
| R3: singular, ninguna y una sola serie | `test_ux23_singular_y_ninguna` |
| R4: franja propia tras las cifras, sin región viva ni botón principal | `test_ux23_aviso_neutro_y_sin_boton_principal` |
| R5: la consulta falla y el Inicio se pinta | `test_ux23_un_fallo_no_rompe_el_inicio` |
| R6: sin «0% leído» con 0 terminados; con alguno, sí el porcentaje | `test_ux23_en_curso_sin_cero_por_ciento` |

En navegador, en la PR: 375, 320 y 1 280 px, sin desborde, con el botón de 44 px y en los dos temas.

## Límites

- El aviso habla de sinopsis de **series**. Autores (4 de 287) y números quedan en Estado.
- Al encender la fuente, el aviso desaparece en la siguiente carga, **antes** de que lleguen las sinopsis: el
  enriquecedor pasa cada 120 minutos por lotes.
- Para tebeo español y franco-belga no hay hoy ninguna fuente que traiga sinopsis por título. El aviso calla; darles
  una sería otra historia.
- No se ha comprobado qué fuentes están encendidas hoy en la Pi. Si las adecuadas ya lo están, allí **no saldrá**
  aunque falten sinopsis. Se mira tras el despliegue, solo lectura.

**Medido con el código final (2026-12-23, en local con cifras de ejemplo):** el aviso ocupa 153 px a 1 280 px, 281 a
375 y 325 a 320; la losa mide lo mismo que la columna de cifras (652 px). Sin desborde, botón de 44 px en móvil y un solo
botón principal, en tema claro (1 280 y 375) y oscuro (320).
