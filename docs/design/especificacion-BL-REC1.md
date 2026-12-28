# BL-REC1 — Una importación que se corta no pierde nada

> **Estado:** **contrato aprobado por el PO el 2026-12-28** sobre `1d5eac57`, con D-1 a D-4 según la recomendación. Programada en local, en la PR 1650.
> La medición en la Pi (D-4), la fusión y el despliegue piden autorización aparte. Decisión de arquitectura: [ADR 0034](../adr/0034-importar-la-ficha-antes-que-el-archivo.md).
> **Antes:** [benchmark](benchmark-BL-REC1-importaciones-interrumpidas.md), con los ensayos y las alternativas. Los nombres son inventados.
> **Viene de:** D-8 de [BL-INT9](especificacion-BL-INT9.md).

## 1. Historia

*Como coleccionista, quiero que un corte o un fallo a mitad de una importación no deje tebeos colocados en su carpeta pero sin registrar, para no perderlos de
vista ni volver a descargarlos.*

**Hoy** el importador mueve los archivos uno a uno y guarda todas las fichas juntas, al final del ciclo. Si algo falla antes de ese guardado:

- los tebeos ya movidos quedan en su carpeta sin ficha, y el siguiente ciclo no los ve;
- al actualizar la biblioteca se registran sin número y sin salir en «Por revisar»;
- el deseo sigue en «Descargando…» y, si se descarga otra vez, el tebeo se descarta como repetido.

Los ensayos han encontrado además que, si ZascArr no puede borrar el original de descargas, **cada ciclo deja otra copia** en la biblioteca.

## 2. La idea

**La ficha se guarda antes de que el archivo aparezca en la biblioteca, y el original se borra lo último.**

Así, un corte nunca deja un archivo sin ficha. Puede dejar una ficha sin archivo, con el original todavía en descargas, y eso ZascArr **ya sabe arreglarlo**: en el
siguiente ciclo reconoce el contenido y completa la misma ficha, con su número y su deseo.

Sin tablas, migraciones, ajustes ni dependencias nuevas.

## 3. El orden nuevo

Para cada archivo, y con su propio guardado:

1. Leerlo, ver si está repetido y decidir su serie y su número, como hoy.
2. Elegir el destino y comprobar el espacio.
3. Prepararlo **oculto** en la carpeta de destino. Si se puede, es un enlace al original, que no ocupa ni tarda. Si no, una copia comprobada: entre discos distintos,
   entre dos carpetas de Docker aunque sean del mismo disco, o si el archivo es de otro usuario.
4. Crear el número pedido, si toca, y **guardar la ficha** con la ruta que va a tener.
5. **Colocar** el archivo con ese nombre, sin pisar a nadie.
6. Asegurar en disco la carpeta de destino y **borrar el original**.

**Qué queda si se corta:**

| El corte llega… | Queda | Lo arregla |
|---|---|---|
| Antes de guardar la ficha (1 a 4) | El original en descargas y, como mucho, una copia oculta | El siguiente ciclo lo importa como si fuera la primera vez |
| Entre guardar y colocar (4 a 5) | La ficha y el original en descargas | El siguiente ciclo completa **la misma ficha** |
| Entre colocar y borrar (5 a 6) | Todo bien, y el original en descargas | Nada que arreglar: sale como repetido, y se retira el nombre oculto si quedó |

## 4. Reglas

| Regla | Qué exige |
|---|---|
| **R1** | Cada archivo se guarda por separado. Si uno falla, los demás del ciclo se importan |
| **R2** | El importador no hace visible un archivo en la biblioteca sin que su ficha esté ya guardada |
| **R3** | El original solo se borra con la ficha guardada, el archivo colocado y la carpeta asegurada en disco |
| **R4** | Si falla algo antes de guardar, no quedan ficha, número ni copia oculta. El original sigue en descargas y el deseo, abierto |
| **R5** | Si no se sabe si el guardado llegó a hacerse, se trata como fallo: ni se coloca ni se borra nada. El siguiente ciclo sale de dudas al leer la ficha |
| **R6** | Tras un corte con la ficha guardada, el siguiente ciclo completa esa ficha: ni otra ficha, ni otro número, ni otra descarga. Repetirlo no cambia nada |
| **R7** | La biblioteca se comprueba al **empezar** el ciclo, no al acabar, con los mismos frenos de hoy. Así basta un ciclo aunque haya dos discos. Si la carpeta está vacía, el freno actúa aunque llegue una descarga, y las ausencias se marcan en el ciclo siguiente |
| **R8** | Si el nombre elegido se ocupa en el último momento, primero se cambia en la ficha y luego se coloca el archivo |
| **R9** | Si no se puede colocar, la ficha se marca como no disponible, para que el deseo no se cierre. El siguiente ciclo la completa |
| **R10** | Si no se puede borrar el original, queda **una** copia en la biblioteca y un aviso. Los ciclos siguientes no crean más |
| **R11** | La copia oculta se llama siempre igual para el mismo contenido y destino. Al reintentar, sustituye a la que hubiera |
| **R12** | Recuperar un archivo que faltaba (`_reenlazar`) sigue este mismo orden |
| **R13** | Se decide si se puede crear el número antes de colocar el archivo. Desaparece el segundo movimiento, el que hoy lo saca de la serie y lo lleva a `_Unsorted` |
| **R14** | Mientras se copia no se bloquean ni la serie ni el deseo. El cerrojo de contenido se tiene por archivo, no durante todo el ciclo |
| **R15** | Si falla el guardado del informe del ciclo, los archivos ya importados se quedan importados |
| **R16** | Un paquete se publica en Descargas y se importa con el mismo cerrojo que el ciclo, para que no se importe dos veces a la vez. Espera hasta 10 minutos; si no lo consigue, termina con el error que ya existe y se puede reintentar |
| **R17** | «Convertir CBR a CBZ al importar» se ejecuta después de colocar el archivo y usa el cerrojo que ya tiene quien importa (D-2) |

No cambian la decisión de serie y número, las reglas de BL-INT9, los nombres de carpetas y archivos ni los permisos.

## 5. Qué ve la persona

En «Comprobar el disco», donde ya se listan los errores del ciclo:

| Caso | Texto |
|---|---|
| No se pudo guardar (R4, R5) | «{archivo}: no se ha podido guardar. Sigue en descargas y se volverá a intentar.» |
| No se pudo colocar (R9) | «{archivo}: no se ha podido colocar en la biblioteca. Sigue en descargas y se volverá a intentar.» |
| No se pudo borrar el original (R10) | «{archivo}: ya está en la biblioteca, pero no se ha podido borrar de descargas. Puedes borrarlo tú.» |
| Completado tras un corte (R6) | El de hoy: «… (recuperado)» |

El aviso de tareas dice hoy «Descargas revisadas» aunque algo falle. Pasa a decir: «Descargas revisadas. {N} archivos no se han podido importar.» (o «1 archivo
no se ha podido importar»). Ningún texto lleva mensajes de la base de datos ni rutas completas.

## 6. Datos y código que toca

| Qué | Cambio |
|---|---|
| Base de datos | Las mismas tablas. Un guardado por archivo en vez de uno por ciclo |
| `services/importer.py` | El orden de §3. `scan_and_import` guarda por su cuenta |
| `utils/fs.py` | Publicar con un nombre exacto y asegurar la carpeta. `safe_move_en_raiz` no cambia: lo usan otros |
| `services/ciclo_importador.py`, `services/paquetes_publicacion.py` | Ya no guardan ellos lo importado. El paquete toma el cerrojo |
| `services/conversion.py` | Aceptar que quien llama ya tiene el cerrojo |
| `services/raices.py` | La lista de carpetas tiene que seguir sirviendo tras deshacer un archivo. Hoy falla (E13) |

**Documentación:** el [ADR 0034](../adr/0034-importar-la-ficha-antes-que-el-archivo.md) y `CLAUDE.md` §3.1.2, que mandaba «mueve primero, haz commit corto después».

## 7. Pruebas

Con Postgres y archivos reales. Los cortes son procesos que mueren de verdad. Las marcadas con ● se ven fallar antes de programar.

| Prueba | Regla | Comprueba |
|---|---|---|
| ● `test_un_fallo_no_para_a_los_demas` | R1 | La base rechaza 1 de 4: entran los otros 3 y el rechazado sigue en descargas |
| ● `test_corte_en_cada_paso` | R2, R3, R6 | Muerte tras los pasos 3, 4, 5 y 6, con un disco y con dos: tras un ciclo hay una ficha, un archivo y un número, y el deseo está cerrado |
| ● `test_parada_normal_del_servicio` | R2, R6 | Lo mismo si se cancela el ciclo |
| ● `test_nunca_hay_archivo_sin_ficha` | R2 | Al colocar, otra conexión ya ve la ficha |
| ● `test_falla_el_guardado` | R4 | Ni ficha, ni número, ni copia oculta; el deseo sigue abierto |
| `test_guardado_de_resultado_desconocido` | R5, R6 | Haya llegado o no, el siguiente ciclo deja una sola ficha |
| `test_actualizar_la_biblioteca_tras_un_corte` | R6 | Si la biblioteca se actualiza antes del ciclo, el resultado es el mismo |
| ● `test_dos_discos_en_un_ciclo` | R7 | Con dos discos, se completa en el primer ciclo |
| `test_discos_ausentes_siguen_frenando` | R7 | Con la biblioteca vacía o desmontada no se marca ni se recupera nada |
| `test_nombre_ocupado_al_colocar` | R8 | No pisa al otro y la ficha apunta al nombre real |
| `test_no_se_puede_colocar` | R9 | No disponible, deseo abierto y completada en el ciclo siguiente |
| ● `test_original_que_no_se_puede_borrar` | R10 | Tres ciclos, una copia y un aviso |
| ● `test_copia_oculta_se_sustituye` | R11 | Tras un corte a media copia no queda ninguna oculta |
| ● `test_recuperar_tambien_se_corta` | R12 | Un corte durante la recuperación también se completa |
| `test_numero_que_no_se_puede_crear` | R13 | Va a `_Unsorted` con un solo movimiento |
| ● `test_sin_bloqueos_al_copiar` | R14 | Durante la copia, la serie y el deseo se pueden editar |
| ● `test_falla_el_informe` | R15 | Los archivos siguen importados |
| ● `test_paquete_espera_a_que_acabe_el_ciclo` | R16 | Mientras hay otra importación, el paquete espera sin publicar nada |
| `test_paquete_y_ciclo_a_la_vez` | R16 | Cada tebeo del paquete entra una vez, y el paquete termina como importado |
| ● `test_paquete_que_no_consigue_el_cerrojo`, ● `test_paquete_con_un_archivo_que_falla` | R1, R16 | Termina con el error que ya existe, y sin dejar nada publicado o con los demás dentro |
| ● `test_convertir_en_el_ciclo` | R17 | El CBR acaba en CBZ en el ciclo normal y en un paquete |
| `test_si_la_conversion_falla_se_queda_el_cbr` | R17 | El CBR se queda importado y los demás siguen |
| `tests/test_fs_colocar.py` | R3, R8, R11 | Los pasos en disco por separado: enlace, archivo de otro usuario y dos montajes del mismo disco; sin salir de la carpeta ni pisar a nadie |
| ● `test_textos_de_fallo` | §5 | Los cuatro textos, el aviso de tareas y nada de la base de datos |

`test_paquete_y_ciclo_a_la_vez` no se vio fallar: hoy lo evita, sin quererlo, que el cerrojo de contenido dure todo el ciclo. Con un guardado por archivo ya no
bastaría, y la prueba vigila eso.

Además, pasan sin cambios las pruebas actuales del importador, las raíces, los paquetes, la conversión y BL-INT9, salvo las que fijan el orden antiguo, que se listarán en la PR.

## 8. Fuera

- **Arreglar lo que ya pasó** antes de esta historia. Ver D-4.
- Colgar al número pedido un archivo que la biblioteca ya tiene registrado sin número (E6).
- Saber exactamente qué descarga es cada archivo y repetir deseos atascados: son la siguiente historia, identidad de descarga.
- La asignación a mano, que ya tiene su recuperación (ADR 0006).

## 9. Límites

- **El original puede quedarse en descargas** si el corte llega justo entre colocar y borrar. Sale como repetido en cada ciclo.
- **Si borras el original de descargas entre el corte y el siguiente ciclo**, la ficha queda en «Archivos no disponibles». Al reiniciar, el primer ciclo empieza enseguida.
- **Puede quedar una copia oculta** si, entre el corte y el reintento, cambia el destino del archivo.
- **Un archivo dañado, sin huella de contenido, no se reconoce** al volver a leerlo. Si el corte llega entre guardar y colocar, entra como nuevo y su primera ficha
  queda en «Archivos no disponibles».
- **Tras un corte puede faltar la notificación** de lo que ya se había importado, y su deseo puede tardar hasta una hora en cerrarse.
- Durante unos milisegundos la ficha existe y el archivo aún no. Si se abre justo entonces, sale como no disponible.
- **El cerrojo de contenido se tiene durante la copia de un archivo**, así que «Registrar la biblioteca» puede esperar ese tiempo. Hoy espera el ciclo entero.

## 10. Decisiones del PO

Aprobadas las cuatro el 2026-12-28, según la recomendación.

| | Pregunta | Decidido |
|---|---|---|
| **D-1** | ¿Qué camino? A: la ficha antes que el archivo. B: un diario de importaciones, con tabla y migración. C: solo guardar archivo a archivo | **A.** Cubre lo que pide la historia con piezas que ya existen. B solo añade el caso del original sin borrar; C no cubre el reinicio |
| **D-2** | «Convertir CBR a CBZ al importar» no funciona en el ciclo normal (E7). ¿Se arregla aquí? | **Sí.** Al compartir cerrojo, dejaría de funcionar también en los paquetes |
| **D-3** | Si no se puede borrar el original, ¿qué se hace? | **Dejarlo y avisar.** Hoy se crea otra copia en cada ciclo |
| **D-4** | ¿Se cuenta en la Pi, en solo lectura, cuántos archivos hay sin ficha, copias «(1)» y errores de borrado? | **Sí, con autorización aparte.** No condiciona esta historia, pero dice si hay algo que reparar |

## 11. Lo que sigue

Pruebas en rojo, programación mínima y repaso, en esta misma PR. La fusión, la medición en la Pi y el despliegue se piden aparte.
