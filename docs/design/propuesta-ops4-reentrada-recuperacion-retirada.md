# Propuesta para resolver las reentradas de OPS4 (#443)

> **Borrador no aprobado.** Complementa la especificación de recuperación y
> retirada; no modifica las órdenes bloqueadas ni autoriza ejecutarlas.

## Publicación interrumpida en E4

E4 tiene D5 `verificada_pendiente_reapertura` y no tiene D3: la admisión pudo
haber estado abierta. Su recuperación no puede exigir D3 presente ni asumir
que el host permaneció inactivo. Una posible salida es adquirir los dos
cerrojos en orden, verificar nuevamente la identidad y la barrera, examinar B1
y acreditar que no existen trabajos activos o pendientes antes de publicar
`migrada`. Si falta cualquier prueba, rechazar sin publicar éxito y requerir
intervención; no intentar reescribir los artefactos mientras la admisión está
abierta. La revisión debe decidir si esa evidencia es suficiente para volver a
publicar o si E4 requiere intervención manual en todos los casos.

El contrato debe fijar el resultado cuando hubo una actualización legítima
entre la retirada de D3 y la recuperación, y qué protege las comprobaciones
frente a actividad aceptada antes de adquirir los cerrojos. Las condiciones y
salidas de E4 deben concordar en §§2–4 y en PUB-2; E2/E3 conservan D3 y no
pueden tratarse como E4.

### Candidata conservadora: E4 sin recuperación automática

Para no inferir lo ocurrido durante la apertura, se propone que E4 siempre
devuelva `70 intervencion_necesaria`, sin publicar `migrada`, recrear o retirar
D3 ni modificar D5. Una caída después de retirar D3 puede por tanto exigir
intervención humana. El procedimiento concreto de esa intervención no queda
autorizado aquí: debe conservar evidencias y diseñarse y aprobarse aparte.

La clasificación debe validar D5 v2 y comprobar la ausencia real de D3 con
descriptores y directorios acreditados, bajo ambos cerrojos existentes y
revalidados. D3 ilegible, enlace, D5 corrupto, IDs contradictorios o cerrojos
no acreditados no son E4 confirmado: fallan cerrados sin declarar éxito. Hay
que fijar cómo tomar los cerrojos sin crearlos y sin efectos en esta ruta; si
no puede hacerse, no se presume la clasificación. Las pruebas deben comprobar
bytes e inodos de D3/D5, trabajos anteriores y posteriores, D3 reaparecido,
errores de lectura y sustitución de cerrojos. Este apartado sigue siendo una
propuesta; no autoriza ejecutar la recuperación.

### Candidata para E2: mismo manifiesto

Sin introducir una transición de destino nueva, se propone exigir el mismo ID
en D3 y D5, fase y versión admitidas, SHA de destino registrado, digest sobre
los bytes exactos originales del manifiesto, firma válida y perfil y origen
auditado correspondientes. La identidad B reconstruida de los bytes finales
del paquete firmado debe coincidir con D5 antes de M5. Una instalación mixta
no tiene que coincidir con la identidad del origen para poder recuperarse.

En D5 v2 el campo llamado `sha_origen` guarda el SHA Git candidato; no es la
identidad A. La identidad A procede del manifiesto autenticado, no de un campo
de D5 que no existe. Se requiere conservar o volver a proporcionar el
manifiesto original y decidir la política de revocación y rotación de claves
entre intento y recuperación. Si faltan esas evidencias, no se aceptará un
manifiesto diferente y no se producirán efectos. Es necesario revalidar
cerrojos, barrera systemd efectiva, B1 y quiescencia antes de cada efecto.
E3 y las transiciones E2→E3→E4 necesitan todavía su propio contrato.

SecOps señala que B1 terminal e inactividad actual no reconstruyen lo que
ocurrió con D3 ausente: otra actualización pudo terminar y alterar datos
externos sin cambiar el catálogo. Se necesita evidencia durable de la historia
y monotonía suficiente, o exigir intervención; dos fotos no prueban el pasado.
También debe decidirse cómo cerrar nuevamente la admisión y la barrera, con
qué ID y en qué punto, y cómo excluir activaciones directas de systemd durante
la comprobación. En E2, la recuperación debe exigir el mismo manifiesto y
destino registrados, o definir una transición explícita, durable y autorizada
hacia otro destino; no basta con presentar una firma válida distinta.

## Retirada interrumpida

La mera presencia de D3 no distingue retirada de una migración contradictoria.
Antes de borrar nada debe existir evidencia durable de retirada, bajo ambos
cerrojos, con identidad única, operación, versión de esquema y fase. Su
publicación, `fsync`, transición, revalidación y archivo deben definirse
detalladamente junto con el orden respecto a D3. La recuperación de ese
registro debe distinguir falta genuina, registro roto o no confiable y
operación de otro ID; los dos últimos casos fallan cerrados sin borrar nada.

Cada fase de retirada debe describir exactamente qué artefactos pueden faltar,
qué evidencias aún deben existir y qué comprobaciones permiten reanudarla. El
orden de borrado no puede retirar una barrera mientras una unidad que protege
pueda activarse. Es necesario acreditar drenaje y ausencia de nuevas
activaciones durante el desmontaje, incluidas las vías fuera del socket. No se
acepta que dos fotos idénticas basten por sí solas para probarlo.

Quedan por decidir la ubicación y el esquema del registro de retirada, cómo
conservar los cerrojos y la evidencia al borrar artefactos, el orden de
desinstalación de la propia CLI, la convivencia con OPS1 y la limpieza tras
caídas en cada frontera. Hasta entonces RET-3 es un requisito, no evidencia de
que `--quitar` sea reanudable.

La matriz de estados debe incluir las ventanas entre la publicación del
registro y D3, entre borrados y después de archivar o retirar D3. No se puede
eliminar la última herramienta de recuperación sin disponer de otro medio
acreditado; los cerrojos y directorios compartidos no se borran ni reemplazan
mientras puedan ser abiertos por otros procesos. El contrato de tmpfiles debe
coordinar ambas herramientas, instalación y retirada concurrentes de OPS1.

## Evidencia necesaria para aprobar

Ensayos con intercalados deterministas y systemd real: una caída antes y después
de cada escritura, `fsync`, retirada de D3 y borrado; activaciones antes,
durante y después del drenaje; registro corrupto, IDs distintos y enlaces o
reemplazos; E4 con trabajo aceptado o identidad alterada; OPS1 preexistente en
ambos órdenes de instalación. Para cada caso, acreditar tanto el resultado como
la ausencia de apertura o borrado no autorizados. SecOps y el PO deben revisar
el contrato completo antes de programar y el SHA final antes de fusionar.
Las pruebas de persistencia también deben incluir interrupciones reales en VM
o dispositivo, no solo excepciones simuladas, con versión y entorno anotados.
