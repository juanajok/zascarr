# Especificación — BL-EXP1: exportar a Kavita funciona recién instalado y, si no puede, lo explica

> **Estado: EN REVISIÓN.** El PO autorizó el 2026-12-26 preparar especificación, pruebas y arreglo en una sola PR, sin
> fusionarla. D-1 a D-4 son propuestas de quien la escribe; se aprueban o se corrigen al revisar la PR.
> **Base contrastada:** `origin/main` = `11cd6e45` (2026-12-26). **Historia de partida:** B20 (exportar a Kavita).

**Historia.** Como coleccionista que lee en Kavita, quiero exportar una colección sin tocar permisos del sistema, y si
ZascArr no puede escribir en la carpeta de exportación, quiero saber cuál es y qué hacer.

## 1. Qué pasa hoy

Visto en una Raspberry Pi real, solo leyendo: la carpeta de exportación es de root con permisos `0755`, está vacía, y la
app corre con otro usuario (`PUID:PGID`). No puede escribir en ella. En esa instalación nunca se había exportado nada.

- **Causa.** `docker-compose.yml` monta `HOST_EXPORT_DIR` (por defecto `/media/data/export`). Si la carpeta no existe,
  Docker la crea **como root**. Ni `bootstrap.sh`, ni `scripts/update.sh`, ni `docker-entrypoint.sh` la preparan.
- **Efecto.** `exportar_coleccion` crea la carpeta de la colección sin capturar el error. Sale un `PermissionError`, y la
  persona ve la página de error general, sin causa ni solución (contra A2 de `CLAUDE.md` §6).

## 2. Contrato

### 2.1 Al arrancar el contenedor (`docker-entrypoint.sh`)

1. Si la carpeta de exportación (`EXPORT_PATH`, por defecto `/media/export`) **es de root y está vacía**, pasa a ser del
   usuario y el grupo de ZascArr, con permisos `2775`: los mismos que las demás carpetas compartidas que crea ZascArr.
2. En cualquier otro caso **no se toca**: con contenido, de otro usuario, un enlace o inexistente. Nunca se actúa sobre lo
   que hay dentro.
3. Si no se puede cambiar (discos que no admiten permisos, por ejemplo), ZascArr **arranca igual** y lo deja dicho en el
   registro, sin la ruta.

Se aplica en instalaciones nuevas, en actualizaciones y en cada arranque, sin ningún paso para la persona.

### 2.2 Al exportar (`services/exportacion_kavita.py`)

4. Antes de leer o copiar tebeos, se crea la carpeta de la colección y se comprueba que admite archivos, creando y
   borrando un temporal. Es la comprobación que ya se hace con las raíces de la biblioteca; pasa a `utils/fs.py` para
   que la usen las dos.
5. Si falla, no se exporta nada, no se registra ninguna exportación y la pantalla de la colección dice:

   > ZascArr no puede escribir en la carpeta de exportación (`<ruta>`), así que no se ha exportado nada. Tu biblioteca no
   > ha cambiado. Comprueba que el disco está conectado y que ZascArr tiene permiso para escribir en esa carpeta.
   > Después, vuelve a intentarlo.

6. `<ruta>` es la del disco (`HOST_EXPORT_DIR`), no la de dentro del contenedor. `docker-compose.yml` pasa a la app el
   mismo valor por defecto que usa para montar la carpeta.
7. La API devuelve `409` con ese texto, como los demás errores de la exportación.
8. Se registra `exportacion_kavita.destino_no_escribible` con el tipo de error, sin rutas ni nombres.
9. Una carpeta de colección que sea un enlace se rechaza **antes** de la comprobación, para no escribir a través de él.

**No cambia:** la base de datos, los ajustes, el resultado de una exportación correcta ni la biblioteca.

## 3. Decisiones

| | Decisión | Por qué |
|---|---|---|
| D-1 | Prepararla en el arranque del contenedor, no en `bootstrap.sh` y `update.sh` | Es un solo sitio, cubre también a quien usa `docker compose up` a mano y ya ajusta el dueño de la caché de portadas |
| D-2 | Solo si es de root **y** está vacía | Es como la deja Docker. Si tiene algo o es de otra persona, alguien la preparó: no es de ZascArr |
| D-3 | Permisos `2775` | Es la decisión del PO del 2026-11-20 para las carpetas compartidas (`permisos-biblioteca.md`) |
| D-4 | No se cambia dónde se exporta por defecto | `/media/data/export` puede estar en el disco del sistema, como en esa Pi, y allí las copias ocupan ese espacio. Cambiarlo afecta a instalaciones en uso: es otra decisión |

## 4. Referencias (§13)

Lectura de código, sin copiar nada y sin ejecutarlo:

| Referencia | Qué hace | Decisión |
|---|---|---|
| LinuxServer `docker-baseimage-debian` `e14880ba`, `init-adduser/run` | Al arrancar cede al usuario **solo** las carpetas de la aplicación, nunca las de medios | **Adaptar:** la de exportación, y solo recién creada |
| Sonarr `f8e9c8e6`, `DiskProviderBase.cs::FolderWritable` y `RootFolderService.cs` | Escribe y borra un archivo de prueba; el error nombra la carpeta y el usuario | **Adaptar:** la sonda ya existe en ZascArr; el texto dice además qué hacer |
| Kavita `40032ff0`, `entrypoint.sh` | Retiró el cambio de dueño al arrancar por problemas en Synology | **Tenerlo en cuenta:** si falla, se arranca igual |
| Kapowarr `c191dda6`, `root_folders.py` | Solo comprueba que la carpeta existe | Descartar: no detecta este caso |
| Mylar3 `cdc94a44`, `filechecker.py::validateAndCreateDirectory` | Da por buena la carpeta si existe | Descartar, por lo mismo |
| ZascArr, `services/raices.py::_comprobar_escritura` | Crea y borra un temporal con el usuario del servicio | **Construir sobre lo propio** |

## 5. Pruebas

| | Criterio | Prueba | Hoy |
|---|---|---|---|
| P1 | §2.1.1 | `test_cede_la_carpeta_de_exportacion_recien_creada_por_docker` | Falla |
| P2 | §2.1.2 | `test_no_toca_una_carpeta_de_exportacion_que_no_es_suya` (con contenido, de otro usuario, enlace, inexistente) | Pasa: guarda |
| P3 | §2.1.3 | `test_arranca_aunque_no_se_pueda_ceder_la_carpeta` | Falla: no hay aviso |
| P4 | §2.1.1 | `scripts/ci_arranque_imagen.sh`: en la imagen real, con otro `PUID:PGID`, la app puede escribir en la carpeta | Falla |
| P5 | §2.2.5 y 6 | `test_ui_explica_que_no_puede_escribir_en_la_carpeta_de_exportacion` | Falla: excepción |
| P6 | §2.2.7 | `test_api_devuelve_409_si_no_puede_escribir_en_la_carpeta_de_exportacion` | Falla: excepción |
| P7 | §2.2.4 | `test_preparar_destino_avisa_si_no_admite_archivos` (raíz cerrada, carpeta cerrada, raíz que no es carpeta) | Falla |
| P8 | §2.2.8 | `test_el_registro_no_lleva_la_ruta_de_exportacion` | Falla |
| P9 | §2.2.9 | `test_no_se_prueba_a_escribir_a_traves_de_un_enlace` | Falla |
| P10 | §2.2.4 | `test_preparar_destino_no_deja_rastro` | Falla |
| P11 | §2.2.6 | `test_la_app_recibe_la_misma_carpeta_de_exportacion_que_se_monta` | Falla |
| P12 | §2.2.5 | `test_sin_permiso_no_exporta_ni_registra_nada`, con PostgreSQL real | Falla |

## 6. Límites

- Una carpeta de root con contenido sigue sin permisos: se explica en pantalla, no se arregla sola (D-2).
- Si `HOST_EXPORT_DIR` está en un disco externo que no está montado al arrancar, Docker crea una carpeta vacía en el
  disco del sistema y ZascArr se la queda: una exportación iría ahí hasta reiniciar con el disco puesto. Antes fallaba por
  permisos, de forma accidental. No se detecta porque es indistinguible de una instalación nueva; la exportación sigue
  comprobando el espacio libre y nunca toca la biblioteca.
- Al terminar bien, la pantalla enseña la ruta de dentro del contenedor (`/media/export/…`), como hasta ahora.
- Un fallo a mitad de la exportación (disco lleno o desconectado) se comporta como hoy.
