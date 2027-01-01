# U62 — El filtro de género busca también en tus etiquetas

Estado: escrita antes de programar; pendiente de la revisión del PO en la PR.

Issue [1700](https://github.com/juanajok/zascarr/issues/1700) · P1 · XS. Amplía [U36](especificacion-U36-filtro-genero.md) y
[U43](especificacion-U43-genero-en-espanol.md).

**Problema.** El filtro «Género» solo mira los géneros que dan las fuentes. En la Pi (2027-01-01) los tienen 2 series de 294,
mientras que 221 llevan etiquetas que son géneros, casi todas puestas a mano. «Misterio» da 0 y hay 33 series etiquetadas así.
Solo AniList da géneros, y una sola serie está vinculada allí.

**Contrato**

- **U62-C01.** Una serie con una etiqueta que es el género buscado aparece en el filtro, aunque no tenga géneros.
- **U62-C02.** Valen los equivalentes de U43 y también una etiqueta propia escrita entera («western»). No cuentan
  mayúsculas ni tildes.
- **U62-C03.** La etiqueta cuenta entera: «arte» no encuentra «artes marciales».
- **U62-C04.** Una etiqueta oculta en la serie no cuenta.
- **U62-C05.** Una serie con el género y la etiqueta sale una sola vez, y el filtro se combina con los demás.
- **U62-C06.** No cambian los datos ni lo que enseña la ficha, y no hay peticiones a las fuentes.

**Decisiones**

- Se compara la etiqueta entera y no una parte, al revés que con los géneros (U36-C02): las etiquetas son libres y muchas no
  son géneros, así que una coincidencia parcial traería series sin relación.
- Como el campo es texto libre, escribir entera una etiqueta que no es un género («DC») también la encuentra. Se acepta: es lo
  que la persona ha pedido.
- No se convierten etiquetas en géneros. Sería cambiar datos puestos a mano y taparía los que dieran las fuentes.

**Pruebas.** `tests/test_filtro_genero_etiquetas_pg.py`, con el criterio en el nombre.
