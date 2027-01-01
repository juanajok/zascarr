# Especificación — BL-PERM1: guardar la ficha en un CBZ no cambia quién puede abrirlo

> **Estado: EN REVISIÓN.** El PO autorizó el 2026-12-25 preparar especificación, pruebas y arreglo en una sola PR, sin
> fusionarla. D-1 a D-3 son propuestas de quien la escribe; se aprueban o se corrigen al revisar la PR.
> **Base contrastada:** `origin/main` = `70c50042` (2026-12-25). **Tarjeta:** juanajok/zascarr#1162.
> **Origen:** límite anotado en [permisos-biblioteca.md](permisos-biblioteca.md) (N-5 de SecOps, PR #1156).

**Historia.** Como coleccionista que lee con Kavita o abre su carpeta desde el PC, quiero que guardar la ficha dentro de
un tebeo no me impida abrirlo después con esos programas.

## 1. Qué pasa hoy (reproducido)

`utils/cbz.py::reescribir_con_xml` construye el CBZ nuevo en un temporal de `tempfile.mkstemp`, que nace `0600`, y lo
pone en el sitio del original con `os.replace`. Nadie le devuelve los permisos. Con un CBZ sintético, en un portátil:

| | Antes | Después de guardar la ficha |
|---|---|---|
| Permisos | `0664` | `0600` |

Con `0600` solo lo abre el usuario de ZascArr. Kavita, Samba u otra persona del grupo dejan de poder leerlo si usan otro
usuario. La `umask 002` del contenedor no lo evita: `mkstemp` fija el modo.

| Quién llega ahí | Efecto |
|---|---|
| `services/tagger.py` (dos llamadas): la ficha desde la pantalla, las propuestas y `cli/etiquetar.py` | El tebeo de la biblioteca queda `0600` |
| `services/exportacion_kavita.py::_parchear_copia` | La copia exportada **con ficha** queda `0600`, justo en la carpeta que lee Kavita |

La tarjeta señalaba cuatro `mkstemp` en la exportación. Tres copian después con `shutil.copy2`, que ya copia el modo del
origen: solo fallan si se guarda la ficha. El cuarto es el manifiesto (`_zascarr_manifest.json`), que sí queda `0600`.

**Sin medir:** cuántos archivos hay así en la Pi. Exige una lectura autorizada aparte.

## 2. Contrato

1. **Guardar la ficha conserva los permisos.** El CBZ resultante tiene los mismos permisos de lectura, escritura y
   ejecución (`0o777`) que tenía el original, y su mismo grupo si el sistema lo permite. El dueño pasa a ser el usuario
   de ZascArr, como hoy: cambiarlo exige ser root.
2. **El temporal sigue cerrado hasta el final.** Es `0600` mientras se escribe y se verifica. Los permisos se ponen
   después de verificar y antes de `fsync` y de `os.replace`.
3. **Por descriptor, no por nombre**, y abriendo sin seguir enlaces (`O_NOFOLLOW`). La carpeta es escribible por el grupo:
   si alguien cambia el temporal por un enlace, se falla sin tocar ni el original ni el archivo enlazado (misma regla que
   F-2 de SecOps en `utils/fs.py`).
4. **Un disco que no admite permisos no impide guardar.** Si el modo no queda igual que el original, se guarda la ficha y
   se registra `cbz.permisos_no_conservados`, sin ruta ni nombre.
5. **La exportación hereda la regla.** Una copia exportada con ficha tiene los permisos de su origen, sea nueva o
   sustituya a un enlace anterior.
6. **El manifiesto de la exportación** queda `0664` (`MODO_ARCHIVO`), como el resto de lo que ZascArr crea en carpetas
   compartidas. Si el disco no lo admite, la exportación sigue.

**No cambia:** textos, pantallas, base de datos, configuración, contenido del CBZ, tamaño ni sha256 registrados.

## 3. Decisiones

| | Decisión | Por qué |
|---|---|---|
| D-1 | Conservar el modo del original, no imponer `0664` | Es la regla ya escrita en `permisos-biblioteca.md`. No abre un archivo que alguien haya cerrado a propósito |
| D-2 | Los archivos que ya están en `0600` no se reparan solos | No se distingue el fallo de una decisión de la persona. Se cuentan primero y se corrigen una vez, con lista y permiso |
| D-3 | `services/conversion.py::_copiar_permisos` no se toca | Ya conserva el modo. Actúa por nombre; pasarla a la función nueva es una mejora aparte |

## 4. Referencias (§13)

Lectura de código, sin copiar nada y sin ejecutarlo:

| Referencia | Qué hace | Decisión |
|---|---|---|
| ComicTagger `fa11a345`, `comicapi/archivers/zip.py::rebuild` | Temporal con `NamedTemporaryFile` y `shutil.move`, sin copiar permisos: por lectura, tiene este mismo problema | Descartar |
| Mylar3 `cdc94a44`, `mylar/filechecker.py::setperms` | Aplica dueño y modo **configurados** tras procesar | Descartar: pide un ajuste más y el PO decidió no tener variable (2026-11-20) |
| Kapowarr `c191dda6`, `backend/base/files.py::set_volume_folder_permissions` | Aplica a la carpeta de la serie un modo configurado | Descartar, por lo mismo |
| ZascArr, `services/conversion.py` y `utils/fs.py` | Copia el modo del original; `fchmod` por descriptor tras verificar | **Construir sobre lo propio** |

## 5. Pruebas

| | Criterio | Prueba | Hoy |
|---|---|---|---|
| P1 | §2.1 | `test_guardar_la_ficha_conserva_los_permisos` (`0664`, `0644`, `0640`, `0444`, `0600`) | Falla, salvo `0600` |
| P2 | §2.1 | `test_guardar_la_ficha_conserva_el_grupo` | Falla |
| P3 | §2.2 | `test_el_temporal_sigue_cerrado_mientras_se_verifica` | Pasa: guarda |
| P4 | §2.3 | `test_un_temporal_cambiado_por_un_enlace_no_se_publica` | Falla |
| P5 | §2.4 | `test_un_disco_sin_permisos_no_impide_guardar_la_ficha` | Falla: no hay registro |
| P6 | §2.5 | `test_la_copia_exportada_con_ficha_conserva_los_permisos` (nueva y en lugar de un enlace) | Falla |
| P7 | §2.6 | `test_el_manifiesto_exportado_lo_puede_leer_el_grupo` | Falla |
| P8 | §2.6 | `test_el_manifiesto_se_escribe_aunque_el_disco_no_admita_permisos` | Pasa: guarda |
| P9 | §2.1 | `test_etiquetar_conserva_los_permisos_del_tebeo`, por el servicio y con PostgreSQL real | Falla |

## 6. Límites

- Si el proceso no pertenece al grupo del original, el archivo nuevo queda con el grupo que le dé la carpeta. Con el
  `PGID` del grupo compartido que configura el instalador no ocurre.
- No se copian listas de control de acceso (ACL) ni atributos extendidos: hoy tampoco.
- Un archivo que ya estaba en `0600` sigue en `0600` (D-2).
