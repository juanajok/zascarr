# U61 — El código de Comic Vine no es un género

Estado: escrita antes de programar; pendiente de la revisión del PO en la PR.

Issue [1697](https://github.com/juanajok/zascarr/issues/1697) · P2 · XS. Sale de comprobar [U43](especificacion-U43-genero-en-espanol.md) en la Pi.

**Problema.** La ficha de «JSA» muestra el género `CVDB45955`: la marca que algunos programas dejan en el ComicInfo para
apuntar el número de Comic Vine. Como las fuentes solo ponen géneros a las series que no tienen ninguno, esa serie se queda
sin los suyos.

**Contrato**

- **U61-C01.** Un código `CVDB` seguido de números en `<Genre>` no se guarda como género, y el informe de importación lo
  dice. Los géneros que lo acompañan se conservan.
- **U61-C02.** Lo mismo con `<Tags>` y las etiquetas.
- **U61-C03.** «CVDB» a secas o «CVDB45955 Terror» no se descartan: solo cuenta el valor entero.
- **U61-C04.** Al actualizar se quitan los códigos ya guardados como género. Los demás géneros, las series y los archivos no
  cambian.
- **U61-C05.** Una serie que solo tenía el código vuelve a aceptar géneros.

**Decisiones**

- Se filtra al leer el ComicInfo (`core/importer_triage.py`), por donde pasan la importación y el relleno de la biblioteca.
  Sin distinguir mayúsculas y admitiendo corchetes: `[CVDB45955]`.
- No se usa el código para identificar el número: sería otra historia, con su propia comprobación.
- El ComicInfo del archivo no se toca.

**Datos.** La migración 0059 borra de `genres` las filas cuyo nombre entero es un código; sus vínculos caen con ellas. Volver
atrás no los recupera: no son géneros, y el código sigue en el ComicInfo del archivo. Las etiquetas ya guardadas no se borran.

**Pruebas.** `tests/test_comicinfo_codigo_cvdb_pg.py`, con el criterio en el nombre.
