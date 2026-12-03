# Propuesta — paquete firmado sin Git privilegiado para OPS4 (#443)

> **Borrador para revisión de SecOps y aprobación del PO. No autoriza código,
> instalación ni activación.** Las cuatro entradas del migrador permanecen
> bloqueadas por `git_no_acreditado`. Esta propuesta desarrolla la alternativa
> del paquete ya descrita en `propuesta-ops4-migracion-entre-generaciones.md`.
> Tras la observación del PO sobre `update.sh`, se estudia también la
> [alternativa de activación sin migrador](propuesta-ops4-activacion-sin-migrador.md).
> No se presupone que este paquete vaya a exigirse en la actualización diaria.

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

## Candidata concreta para revisión, aún no aprobada

La candidata separa expresamente la primera raíz de confianza del paquete de
una actualización ordinaria:

1. **Bootstrap manual:** un operador autorizado obtiene el verificador y su
   inventario de hashes SHA-256 por canales independientes previamente
   identificados en el runbook y aprobados por SecOps; verifica fuera del
   checkout los bytes exactos y los instala como root en rutas no escribibles
   por el usuario del repositorio. La clave pública del PO y el catálogo de
   orígenes forman parte del verificador acreditado. Si falta un canal, una
   correspondencia o una propiedad de ruta, no hay bootstrap. Esta propuesta
   no presupone que tales canales o un instalador confiable ya existan.
2. **Formato:** examinar compatibilidad con manifiesto v2 sin reinterpretarlo:
   sus hashes son de bytes finales y su perfil y modos son obligatorios; el
   transporte nuevo es un directorio con los identificadores del catálogo y
   esos mismos bytes finales. Si la comprobación detecta diferencias
   semánticas, definir un formato nuevo en vez de aceptar v2 por aproximación.
3. **Origen:** el verificador acredita cada origen mediante un registro
   inmutable incluido en la versión revisada del verificador, con catálogo y
   reglas o plantillas de render **de ese origen**, límites y referencia a su
   auditoría. La identidad instalada se calcula con las reglas de ese origen y
   el perfil local, y se revalida bajo ambos cerrojos antes de efectos. Una
   identidad obtenida del host no añade una entrada al catálogo. La estructura
   binaria o serializada exacta y sus límites requieren especificación propia.
4. **Aceptación:** la firma autentica el manifiesto completo, que liga origen,
   destino, SHA declarado, perfil y hashes finales. El PO firma después de una
   reproducción independiente que coteja esos hashes con los objetos del
   commit revisado; esa evidencia se guarda identificada por SHA-256 y se
   enlaza en el dictamen. Si no puede reproducirse o no identifica las
   herramientas y sus restricciones, no se firma ni instala.
5. **Repetición y retroceso:** no se autoriza el downgrade ni una nueva
   generación por el solo hecho de tener una firma antigua. Una reentrada
   idéntica puede ser observacional si identidad, registro e instalación
   coinciden; una transición distinta, incluido un rollback, requiere origen
   auditado, autorización explícita y protocolo durable. Su política exacta de
   vigencia, revocación y sustitución de claves sigue pendiente.

Estas decisiones son una candidata para acotar la revisión, no una aprobación
ni un contrato completo: siguen pendientes el procedimiento reproducible del
PO, la verificación real del bootstrap, la semántica de crash y las pruebas
exigidas abajo. En particular, no se atribuye al SHA-1 de Git una garantía
criptográfica equivalente a los hashes SHA-256 firmados.

### Candidata de canales de bootstrap

Para concretar la separación, se propone que el **canal de distribución** sea
un archivo de bootstrap y su manifiesto firmado publicados en una release
concreta de `juanajok/zascarr`, tratada como fuente de bytes no confiables. El
**canal de anclaje** sería la clave pública del PO verificada presencialmente o
por otro medio autenticado acordado con el operador, independiente de esa
release. El operador registra la huella y coteja personalmente la clave antes
de usarla; la clave que acompañe a la descarga no establece confianza por sí
misma. La conversación donde se recibió una clave no demuestra por sí sola
que el operador del host haya completado ese cotejo.

La instalación usaría únicamente herramientas del sistema operativo que el
operador ya haya acreditado como parte de su base de confianza, ejecutadas
desde rutas y configuración propiedad de root, para verificar la firma y los
SHA-256 del inventario completo antes de ejecutar el verificador descargado.
El inventario debe enumerar los bytes del lector, módulos propios, claves y
catálogo, y fijar las dependencias externas y configuración permitidas. Hay
que definir cómo se acreditan también el intérprete, sus imports transitivos y
las librerías del sistema, sin asumir que todos se cubren por enumerar solo los
archivos propios. Cualquier falta de identidad, firma, hash o dependencia exige
rechazar. La ruta de entrega y GitHub no son raíces de confianza.

Esta es una propuesta de canales, no una afirmación de que exista ya una
release firmada, ni de que el medio alternativo del PO o el entorno del host
estén acreditados. El runbook debe concretar procedimientos, responsables y
recuperación del bootstrap interrumpido; SecOps debe revisar las dependencias y
la separación antes de solicitar aprobación.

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

## Segunda revisión preliminar de SecOps

La candidata necesita concretar antes de su aprobación:

1. Los dos canales de bootstrap, sus autoridades, autenticación e
   independencia; el inventario transitivo del lector, intérprete, librerías y
   configuración; y cómo se verifican antes de ejecutar nada y se reanuda un
   bootstrap interrumpido sin utilizar ejecutables del checkout.
2. Autorizaciones separadas para destino, verificador, reglas, catálogos y
   claves; versión y política antirretroceso y de revocación del verificador.
   Firmar un destino no autoriza implícitamente cambiar el verificador o la
   clave que aceptará destinos futuros.
3. Orígenes históricos con catálogo, reglas y semántica propias, perfil,
   archivos, UID/GID, permisos, unidades y rutas. Si un origen histórico no
   puede representarse, se rechaza; la versión destino no define
   unilateralmente qué significa reconocer ese origen.
4. Procedencia y control del perfil local; validación de rutas y grupo,
   render seguro frente a inyección en systemd, configuración efectiva y
   revalidación bajo cerrojos.
5. Política ejecutable de repetición y rollback con evidencia durable que
   vincule ID y digest, y manejo de las caídas. Una firma válida y una
   «autorización explícita» sin ese vínculo no acreditan antirreplay.
6. Lectura acotada del manifiesto y firma antes de autenticar; conservación de
   los mismos bytes finales en memoria o snapshot root sin alias mutables;
   tipos, enlaces, permisos, directorios padre, montajes, límites y errores.
   Una segunda consulta de `stat` no prueba que nadie alterara el contenido.
7. Evidencia accesible y autenticada que relacione commit, árboles, herramienta
   de construcción y SHA-256 finales renderizados con los bytes firmados,
   incluyendo reemplazos, filtros, colisiones y confianza en el checkout.

La evidencia debe incluir bootstrap real, sustitución del verificador,
permisos e identidad, formatos incompatibles, mutaciones concurrentes,
revocación, replay/downgrade e interrupciones reales de persistencia. Ninguna
de estas cuestiones se considera cerrada por listar las tres variables Git.
