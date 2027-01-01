# U29 — El aviso legal no conserva marcadores de ejemplo ni nombres internos

Estado: texto reescrito y probado en la corrección de la ronda (2026-12-20); pendiente de revisión del PO y del marco legal antes de fusionar.
legal; no se programa sin esa aprobación.

## Problema

El texto completo que se sirve en `/legal` parece una plantilla sin terminar y mezcla el aviso con
detalles de implementación:

- «Correo: `[tu-email@ejemplo.com]`» y «juzgados y tribunales de `[tu ciudad, España]`».
- En el cuerpo principal, nombres de tablas, columnas y marcas internas: `legal_acknowledgments`,
  `accepted_at`, `legal_version`, «append-only», `OCTA-E3`, `OCTA-E4`, `ComicInfo.xml`,
  `metadata_source` y `comicinfo_propio`.
- No hay al principio un resumen llano de qué se acepta; el documento excede las 150 líneas y la
  respuesta «¿qué acepto?» está en el apartado 5.

Esto no es un fallo de la aceptación (el hash versiona el texto y el gate funciona): es un
problema de confianza y claridad en la pieza que más confianza pide. La pantalla de aceptación
breve es O4; esta tarjeta trata el texto completo.

## Contrato

- **U29-C01.** `LEGAL.md` no contiene marcadores de plantilla visibles (`[tu-…]`,
  `ejemplo.com`, `[tu ciudad…]`). Si no existe un dato real, se retira la frase o se describe la
  responsabilidad de forma general; no se deja un hueco.
- **U29-C02.** El cuerpo principal del aviso no nombra tablas, columnas, marcas internas ni
  identificadores del esquema. La trazabilidad técnica que el proyecto quiera conservar pasa a un
  anexo o a la documentación de desarrollo, no al texto que lee el coleccionista.
- **U29-C03.** Se mantiene el marco legal material: licencia GPL-3.0, política de fuentes,
  responsabilidad del usuario y versión de aceptación. No se cambian la aceptación ni su
  mecanismo. Editar `LEGAL.md` cambia su hash y, por tanto, `current_legal_version`; la prueba
  comprueba el nuevo hash y que la aceptación anterior deja de valer, sin migración.
- **U29-C04.** El texto será revisado por el PO y, si procede, por asesoría legal antes de
  fusionar. La fecha de actualización del documento se actualiza en la misma PR.
- **U29-C05.** El aviso abre con un resumen llano de lo que se acepta: responsabilidad sobre el
  contenido, respeto a las fuentes activas, cumplimiento de la ley y licencia sin garantías.

## Pruebas de aceptación

| Criterio | Prueba |
|---|---|
| U29-C01 | `tests/test_legal.py::TestTextoDelAviso::test_el_aviso_no_tiene_marcadores_de_plantilla`: lee `src/zascarr/LEGAL.md` y falla si aparece `[tu-`, `ejemplo.com` o un hueco equivalente. |
| U29-C02 | `tests/test_legal.py::TestTextoDelAviso::test_el_cuerpo_no_nombra_internos_de_implementacion`: falla si el cuerpo visible contiene `legal_acknowledgments`, `accepted_at`, `legal_version`, `append-only`, `OCTA-E3`, `OCTA-E4`, `metadata_source`, `comicinfo_propio` o `File.metadata_`; el anexo, si existe, queda fuera de la comprobación. |
| U29-C03 | `tests/test_legal.py::TestTextoDelAviso::test_la_version_es_el_hash_del_fichero`, `::TestVersion::test_version_estable_entre_llamadas` y las pruebas de `services/legal.py`: el hash cambia con el texto y la aceptación anterior deja de ser válida; el gate sigue funcionando. |
| U29-C04 | Constancia documental en la PR: revisión del PO/asesoría legal y fecha de actualización. No es una prueba automática. |
| U29-C05 | `tests/test_legal.py::TestTextoDelAviso::test_el_aviso_empieza_por_un_resumen_llano`: el texto empieza por «En resumen» antes de las secciones largas. |

## Fuera de alcance

- Cambiar la pantalla breve de aceptación (O4) o el mecanismo de aceptación.
- Añadir una nueva obligación legal o alterar la licencia del código.
- Traducir el aviso a otros idiomas.

## Notas de implementación

- Se retiraron los marcadores de plantilla y los nombres internos; el aviso abre con un resumen
  llano de lo que se acepta.
- El contacto usa el tracker de incidencias del repositorio oficial y la jurisdicción se describe
  de forma general. Si el PO aporta un correo y una ciudad, se sustituyen.
- Al integrar con `main` se conserva la fila «Investigar con IA» de la tabla de componentes
  (ADR 0031), adaptada con «datos de tu biblioteca»; la fecha de actualización queda en 22 de
  diciembre de 2026. La revisión del PO y del marco legal sigue pendiente. El contenido cambió,
  así que `current_legal_version` cambia y las aceptaciones anteriores dejan de ser válidas.
- Pruebas: `tests/test_legal.py::TestTextoDelAviso::test_el_aviso_no_tiene_marcadores_de_plantilla`,
  `::test_el_cuerpo_no_nombra_internos_de_implementacion` y
  `::test_el_aviso_empieza_por_un_resumen_llano`.
