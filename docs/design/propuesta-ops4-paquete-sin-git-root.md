# Propuesta — paquete firmado sin Git privilegiado para OPS4 (#443)

> **Borrador para revisión de SecOps y aprobación del PO. No autoriza código,
> instalación ni activación.** Las cuatro entradas del migrador permanecen
> bloqueadas por `git_no_acreditado`. Esta propuesta desarrolla la alternativa
> del paquete ya descrita en `propuesta-ops4-migracion-entre-generaciones.md`.

## Objetivo y límites de confianza

El proceso privilegiado nunca invoca Git ni acepta bytes ejecutables de un
checkout mutable. Consume un paquete con la lista cerrada de artefactos y un
manifiesto firmado por el PO; copia y verifica sus bytes antes de planificar.
El SHA del manifiesto es una **afirmación firmada de procedencia**, no una
prueba matemática de que los archivos pertenecen a ese commit. La verificación
de correspondencia con el commit y la revisión del código se realizan fuera
del host privilegiado, antes de firmar. Una firma válida no sustituye al
dictamen de SecOps ni a la auditoría de las generaciones de origen.

## Preparación y aprobación

1. En un entorno separado sin privilegios del host de producción, construir el
   paquete a partir del commit candidato, con el catálogo exacto, y generar un
   manifiesto que fije su SHA, origen, perfil de render, modos y SHA-256 de los
   bytes finales de cada destino. El procedimiento debe especificar y permitir
   reproducir la comprobación commit → archivos, incluidas referencias de
   reemplazo, objetos ausentes, filtros y estado de las herramientas.
2. El PO coteja el paquete y el manifiesto con la evidencia de esa comprobación
   y con el SHA revisado; solo entonces firma los bytes exactos del manifiesto
   con la clave autorizada y el namespace de OPS4. La identidad y el ámbito
   concretos de quien realiza el cotejo y el procedimiento independiente de
   reproducción requieren revisión antes de aprobar el contrato.
3. El paquete, la firma y el manifiesto llegan al host por un procedimiento
   operativo separado. La entrega puede ser adversaria: una ruta de entrega o
   un archivo no se convierten en confiables por estar junto a la firma.

## Recepción privilegiada propuesta

- Formato propuesto: un directorio con nombres fijos por identificador del
  catálogo, no un archivo comprimido extraíble ni nombres suministrados por el
  manifiesto. El catálogo de destinos y modos queda fijado en el migrador.
- Abrir el directorio desde un ancla acreditada de root, sin seguir enlaces,
  con `dir_fd`; comprobar propietario, grupo, permisos y los componentes de
  ruta. Rechazar entradas extra, duplicadas, enlaces, directorios, especiales,
  enlaces duros, ausencia, tamaños excesivos o cambios durante la lectura.
  Acreditar también las propiedades de los directorios padre, el directorio y
  cada descriptor abierto; especificar semántica y errores exactos en la spec
  aprobada. No asumir que una comprobación de ruta impide una carrera.
- Verificar firma y esquema cerrado del manifiesto antes de cualquier efecto
  duradero; comprobar SHA y perfil, catálogo exacto, modos y límites. No confiar
  en nombres o rutas como destino aportados por el paquete.
- Leer cada archivo mediante descriptor acreditado a memoria acotada o a un
  snapshot temporal exclusivo de root; comparar su SHA-256 con el manifiesto
  firmado y conservar exactamente esos bytes hasta su instalación. Nunca releer
  el checkout o paquete tras la verificación. Ante discrepancia o excepción,
  rechazar sin cerrar admisión ni modificar registro o unidades.
- Si los artefactos se entregan ya renderizados, comprobar el perfil firmado y
  evitar renderizarlos una segunda vez. El plan debe construirse de los mismos
  bytes verificados y mantener los modos fijados por el catálogo. El esquema
  actual del manifiesto identifica hashes de bytes finales: no confundirlos con
  hashes de plantillas sin renderizar.

## Origen instalado y reentrada

El catálogo de orígenes debe contener evidencia estática revisada de las
generaciones admitidas, suficiente para reconstruir su identidad con el perfil
local sin ejecutar Git ni leer un checkout mutable. La tabla actual de commits
por sí sola no aporta esos bytes. La forma exacta del catálogo y su relación
con perfiles, unidades y dictámenes queda pendiente; no se admite una entrada
generada a partir de lo instalado ni una identidad facilitada por el operador.
La lista vacía continúa rechazando toda migración nueva.

La reentrada y `--seco` deben usar la misma fuente autenticada y comparar la
identidad instalada, el registro y la generación solicitada sin dar un éxito
falso. `--manifiesto` no debe generar en root un documento basado en Git del
checkout; se necesita un procedimiento separado de preparación y verificación
para el PO. Deben revisarse el contrato de reentrada y la forma de diagnosticar
sin producir efectos antes de reabrir cualquiera de estas vías.

## Requisitos para aprobar e implementar

1. Completar el formato, límites, ancla, procedimientos de preparación y
   entrega, códigos de rechazo, limpieza ante caída y política de rotación.
2. Definir el anclaje verificable de los orígenes auditados sin Git como root,
   su compatibilidad con los perfiles y el historial de cambios del catálogo.
3. Cubrir con pruebas: paquete válido; firma, SHA, origen, perfil, modo o byte
   alterados; catálogo incompleto/sobrante/duplicado; tipos y rutas hostiles;
   sustitución durante lectura y después de verificar; límites; fallo antes de
   D3/D5; igualdad de bytes instalados y firmados; reentrada y recuperación.
4. Probar cadena de producción y firma en entorno aislado, actualizar runbook y
   especificaciones afectadas y obtener revisión de SecOps y aprobación del PO
   **antes** de implementar. Tras las correcciones, repetir el dictamen sobre el
   SHA final. Siguen pendientes recuperación, retirada y acreditación en la Pi.

## Revisión preliminar de SecOps — decisiones aún abiertas

SecOps considera la dirección apropiada para estudiarla, pero **no aprobable
todavía**. La siguiente versión debe resolver, como mínimo:

- **Arranque de confianza:** procedencia y primera instalación del lector,
  verificador y claves, con propiedad de root; actualización del propio lector,
  reemplazo de claves y catálogos y transición autorizada. Un verificador
  ejecutado desde el checkout mutable anularía la protección del paquete.
- **Formato/versiones:** definir un protocolo inequívoco que distinga
  plantillas y bytes finales. El manifiesto v2 ya fija origen, perfil, modos y
  hashes finales: evaluar y probar su equivalencia con el nuevo transporte;
  versionar si cambia esa semántica. Rechazar versiones desconocidas y definir
  compatibilidad y reproducción canónica, sin asumir la equivalencia.
- **Procedencia y anti-replay:** concretar una comprobación independiente y
  reproducible de los hashes SHA-256 de los bytes y del SHA declarado antes de
  firmar; modelar filtros, reemplazos y colisiones SHA-1. Decidir condiciones
  para repetir una firma, cambiar de generación, hacer downgrade, revocar o
  rotar claves y manejar autorizaciones antiguas.
- **Generaciones de origen:** fijar bytes canónicos o hashes con reglas de
  render inmutables de cada generación, su catálogo, perfil y dictamen ligados
  de forma verificable. No regenerar el origen con reglas del destino. Revalidar
  la identidad instalada bajo ambos cerrojos antes de efectos.
- **Lectura y fallos:** concretar anclas, propiedad y permisos de todos los
  componentes, enlaces y montajes, límites y descriptores, carreras y copia
  verificada, y recuperación/limpieza tras caída. No tratar `stat` como prueba
  suficiente de que un contenido no ha cambiado.
- **Recuperación y retirada:** definir explícitamente estados mixtos, fases,
  reinicios y catálogos históricos; no suponer que la fuente firmada resuelve
  por sí sola el contrato de recuperación.

Añadir pruebas de sustitución del propio verificador, replay y downgrade,
origen/render de otra generación, manipulación tras el hash, catálogo histórico
distinto y fallo en cada frontera. La revisión no es un dictamen del SHA final.
