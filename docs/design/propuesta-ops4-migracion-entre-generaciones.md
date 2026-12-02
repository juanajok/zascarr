# Propuesta de revisión — migración OPS4 entre generaciones (#443)

**Pendiente de aprobación del PO y revisión de SecOps.** No modifica el contrato vigente ni autoriza ejecutar, instalar o activar OPS4. Base revisada: `d15cc6c2`. La evidencia de VM anterior acredita una reinstalación de la misma generación, no una transición entre generaciones.

## Identidad y origen de confianza

- El destino se obtiene de un paquete de artefactos preparado fuera del migrador y aprobado para un SHA candidato. El operador libera un manifiesto con su digest esperado por un canal de confianza independiente del checkout. El manifiesto fija SHA, lista cerrada de artefactos, modos y hashes; el plan liga también los valores de renderizado y los hashes resultantes.
- Root no ejecuta Git en un checkout mutable ni toma de allí los bytes a instalar. El paquete se deposita en una ubicación controlada por root, sin componentes de ruta ni archivos redirigibles por terceros. Se comprueban procedencia, tipos, tamaños y hashes antes de formar el plan; se instalan los mismos bytes verificados, no una segunda lectura de la fuente.
- El origen instalado se clasifica separadamente del destino. Solo se aceptan generaciones reconocidas y auditadas, con huellas del contenido renderizado y precondiciones de transición explícitas. No se genera la lista de orígenes permitidos a partir de lo que se encuentre instalado. La lista es de commits auditados en el código (`origenes_ops4.ORIGENES_AUDITADOS`, [especificación](especificacion-ops4-origenes-auditados.md)), no una variable de entorno.

### Contrato propuesto del paquete

- El manifiesto versionado fija el SHA revisado, la transición A→B y, para cada
  artefacto, un identificador de catálogo, longitud, modo y SHA-256 de los bytes
  finales. El catálogo del migrador fija los destinos; el paquete no aporta
  rutas de escritura ni comandos. Quedan fuera las claves, los datos y `.env`.
- Para esta primera entrega se propone preparar los bytes ya renderizados para
  la instalación de destino. La aprobación cubre esos bytes y su perfil de
  instalación. El migrador no sustituye variables ni acepta overrides de
  renderizado después de verificar el paquete.
- Verificar primero el digest de los bytes exactos del manifiesto contra el
  valor aprobado por un canal independiente. Después validar el esquema y el
  catálogo: rechazar claves o entradas duplicadas, artefactos ausentes o extra,
  tipos no regulares y excesos de tamaño. El digest identifica el manifiesto;
  por sí solo no autentica a quien lo aprueba.
- La identidad de generación B se calcula sobre el catálogo ordenado y los
  modos y hashes de los bytes finales. Se mantiene separada del digest del
  manifiesto y del SHA Git. Así se compara la instalación efectiva sin
  confundirla con el paquete que autorizó una transición concreta.
- Pruebas de contrato: modificar por separado el manifiesto, un artefacto o su
  modo; incluir un artefacto no permitido; y comprobar que el rechazo ocurre en
  M0, sin escribir el registro ni cerrar la admisión. La prueba positiva debe
  comparar los bytes aprobados con los publicados por M5.

## Fases y reentrada propuestas

- **M0 (`--seco` incluido):** acreditar el paquete, identificar la unidad efectiva de origen y comprobar las precondiciones de la transición. Un origen desconocido se rechaza con `65/origen_no_admitido`, sin marcador, registro ni cambios en systemd. La huella del fichero por sí sola no acredita la configuración efectiva: comprobar también fragmento cargado, overrides y necesidad de recarga.
- **M3:** repetir la comprobación de origen y del estado bajo los cerrojos de operaciones y admisión. Un cambio detectado después del cierre durable da `70/incierta` y conserva el marcador; no sustituye nada.
- **M4–M5:** acreditar una barrera efectiva contra el arranque de la generación anterior antes de cualquier sustitución. Un `stop`, un estado `static` o el marcador D3 no demuestran esa barrera para una unidad antigua que no respeta D3. La estrategia concreta de neutralización de esa unidad se implementó como guarda persistente y requiere el dictamen del SHA final; una transición con origen no admitido se rechaza antes de cerrar la admisión. Tras acreditar la barrera, M5 puede incluir la unidad fija en la sustitución; el cambio nunca debe quitar la barrera antes de verificar la generación nueva.
- **M6–M7:** comprobar la identidad instalada completa y la configuración efectiva de systemd antes de publicar `migrada` o reabrir. No activar el socket ni la UI.
- **Reentrada con `migrada`:** solo devolver `0` como no-op si coinciden identidad solicitada, registrada y efectiva, no hay marcador y las comprobaciones de estado pasan. Si se pide otro destino, `65/generacion_distinta`; si hay deriva o evidencia insuficiente, `70/reentrada`. No sobrescribir ni archivar automáticamente el registro ni abrir la admisión. Segunda migración desde un registro terminal: fuera de esta propuesta.

## Barrera M4 — prototipo local no aprobado

El prototipo instala `zz-ops4-guarda.conf` antes de publicar D3 y vuelve a
recargar systemd tras M5. Comprobar sus bytes y su ruta mediante `show` o `cat`
**no acredita la condición efectiva**: una asignación de condición vacía en
un drop-in posterior puede reiniciar la lista completa y las plantillas no
acreditan cada instancia. La evidencia histórica de GEN-07 no demuestra el
comportamiento del diff actual ni cubre toda la composición adversarial. La
CLI rechaza la migración nueva con `70/barrera_no_acreditada` antes de invocar
el ejecutor; algunas validaciones pueden rechazar antes y la reentrada terminal
sin cambios sigue su ruta de solo lectura. El ejecutor importable no es una
barrera de seguridad independiente. No se autoriza operar el migrador hasta
cerrar esta brecha y obtener dictamen.

## Candidata original (histórica)

Para una unidad antigua instalada como fichero regular local, evaluar una guarda
persistente de systemd ligada al marcador D3, en un *drop-in* dedicado y fuera
del conjunto de sustitución. `systemctl mask` sobre ese fichero local y un mero
`stop` quedan descartados como barrera. Este apartado no da por aprobada la guarda.

1. Acreditar el fragmento, los *drop-ins* y las vías de arranque de la generación
   A. Si alguna vía no queda cubierta (incluidos socket e instancias), rechazar
   esa generación. No suponer que la unidad fija es la única entrada.
2. Bajo ambos cerrojos, dejar durables las guardas antes de publicar D3.
   Recargar systemd y comprobar que las aplica; drenar trabajos e instancias y acreditar
   inactividad. **No sustituir ningún artefacto hasta acreditar esta frontera.**
   Una caída previa no demuestra que la guarda estuviera cargada: recuperar con
   el marcador puesto y volver a inspeccionar, no continuar automáticamente.
3. Sustituir A por B manteniendo las guardas y el marcador. Tras recargar,
   verificar los bytes y metadatos de B, el fragmento efectivo, las guardas y
   la ausencia de trabajos. El protocolo propuesto debe conservar barrera y
   evidencia ante fallos; el prototipo no lo garantiza en todas las fronteras:
   puede retirar D3 y fallar antes de publicar `migrada`. La reapertura manual
   no equivale a recuperación de una instalación mixta.
4. Solo liberar D3 con B verificada. La guarda no debe desaparecer durante M5 ni
   depender de `/run`. Definir y probar su ciclo de vida antes de aprobarla.

**Prueba de aceptación de la barrera (GEN-07):** en VM, con una unidad A que
solo escribe una marca de prueba, intentar un arranque mientras D3 está puesto
tras acreditar M4, durante M5 y tras un reinicio en esa frontera. Verificar que
no aparece la marca y que no existe otro activador capaz de ejecutar A. Una
respuesta correcta de `systemctl` sin esa evidencia no basta. Incluir un
control positivo sin barrera para demostrar que el fixture sí arranca.

**Matriz adversarial pendiente:** en aislamiento autorizado y con versión de
systemd registrada, probar condiciones adicionales y asignaciones vacías en
unidades y drop-ins de distinta precedencia; fragmentos y overrides específicos
para instancias; socket, unidad fija y ambas plantillas; alias y activadores
conocidos. Sincronizar intentos encolados y conexiones ya aceptadas antes y
después de D3, durante M5 y tras reinicio; observar una marca de ejecución y un
control positivo, no solo el código de `systemctl`. Examinar cambios concurrentes
de configuración y recargas, y definir qué escritores quedan excluidos. Ante
configuración, vías o evidencia no acreditadas, rechazar la transición. No se
considera pasada esta matriz hasta probarla para el candidato y las versiones de
systemd soportadas.

## Reentrada terminal: orden de comprobación

La fase terminal abre una rama de **verificación**, no una transición nueva.
No se vuelve a exigir que esté instalada A: después de una migración correcta
la instalación efectiva debe ser B. Acreditar el destino solicitado y leer el
registro estricto; antes de admitir un no-op, contrastar el registro, la
ausencia de D3 y el estado efectivo en una observación coherente. En `--si`,
revalidar bajo ambos cerrojos sin publicar D3 ni reescribir D5. En `--seco`,
no crear ni modificar cerrojos: la observación es diagnóstica y no autoriza
ninguna operación posterior. Si no se puede acreditar, no declarar éxito.

| Caso | Resultado propuesto |
|---|---|
| D3 presente o ilegible, o D5 contradictorio | `70/reentrada`, incluso si la identidad solicitada coincide |
| D5 válido y sin D3, pero destino solicitado distinto | `65/generacion_distinta`; no archivar ni sustituir |
| Mismo destino, pero distinto contenido, modo, dueño, fragmento efectivo o trabajo vivo | `70/reentrada`; no intentar reparar |
| Mismo destino, instalación verificada y sin D3 | `0`, resultado explícito de no-op; conservar el id y la identidad registrados |

GEN-04 debe comprobar que D5 conserva bytes y metadatos de modificación y que
no se invocan M4, M5 ni M7. GEN-05 debe probar también la reentrada con D3
presente y simular cambios entre la lectura inicial y la revalidación.

## Frontera de publicación y recuperación

D5 y D3 son archivos distintos: no se presupone una transacción entre ellos.
Se propone publicar primero una fase durable `verificada_pendiente_reapertura`
con el id, la identidad de B y el digest del manifiesto, bajo ambos cerrojos.
Solo entonces se retira D3 de forma durable y se publica `migrada`. Esa fase
no se interpreta nunca como éxito de una invocación anterior.

| Evidencia tras una interrupción | Interpretación y acción |
|---|---|
| Fase anterior a la verificación y D3 presente | Instalación posiblemente mixta. Conservar D3; no reabrir ni continuar automáticamente. |
| `verificada_pendiente_reapertura` y D3 presente, con id coincidente | Aún cerrada. Exigir intervención y repetir M6 bajo ambos cerrojos antes de autorizar la retirada. |
| `verificada_pendiente_reapertura` y D3 ausente | La admisión puede estar abierta. No devolver éxito ni reinstalar; exigir intervención y revalidar B y el estado de las unidades antes de finalizar. |
| `migrada` y D3 presente, o ids incoherentes | Evidencia contradictoria. Rechazar con `70/reentrada`; no retirar D3. |

**GEN-08:** interrumpir por separado después de persistir la fase de
verificación, después de retirar D3 y antes de confirmar `migrada`. Acreditar
que la reentrada no afirma éxito ni repite la sustitución en ninguna de esas
fronteras. Inyectar también el fallo de publicación final; no inferir si D3
está presente solo por el código de retorno.

## Evidencia exigida

Usar identificadores nuevos para no confundir los P1–P12 del contrato histórico con los P1–P12 del plan de VM. No atribuir resultados anteriores a estos escenarios.

| ID | Escenario | Resultado exigido |
|---|---|---|
| GEN-01 | VM limpia, origen admitido A y destino B con bytes de shim distintos | Evidencia de ambas identidades, barrera efectiva durante la sustitución y verificación de B antes de publicar éxito |
| GEN-02 | Origen desconocido, con `--seco` y `--si` | `65/origen_no_admitido`, sin efectos |
| GEN-03 | Origen cambia entre M0 y M3 | Antes de D3: `65/origen_no_admitido` sin efectos. Después de D3: `70/incierta`, marcador conservado, sin sustitución |
| GEN-04 | Reentrada con misma identidad e instalación intacta | `0`, sin escritura ni reinicio |
| GEN-05 | Reentrada con destino distinto o deriva instalada | `65/generacion_distinta` o `70/reentrada`, respectivamente; sin cambios |
| GEN-06 | Paquete o manifiesto distinto del aprobado | Rechazo antes de tomar efectos; ningún fichero instalado |

## Evidencia local del prototipo

El PO autorizó las pruebas y el prototipo local del paquete y la reentrada;
no aprobó la guarda de M4 ni el uso operativo del migrador.

- **GEN-04 y GEN-05 (parcial):** [pruebas locales de reentrada](../../tests/test_ops4_reentrada_prototipo.py)
  con registro, artefactos y cerrojos reales en un directorio temporal;
  systemd simulado. No acreditan la CLI ni el estado de un host.
- **GEN-06 (parcial):** [pruebas locales del paquete](../../tests/test_ops4_paquete_prototipo.py)
  con manifiestos y artefactos sintéticos. No acreditan el rechazo en M0 de
  la CLI ni la procedencia de un paquete operativo.
- Suite local OPS4 e instalador: **803 pruebas y 61 subpruebas aprobadas**.
  Esa ejecución precede al commit del prototipo y no acredita un SHA final.
  Las 62 pruebas específicas del paquete y la reentrada pasaron antes de
  fijar el prototipo en `b8692537`; no incluyen la integración en la CLI.

- VM Debian de pruebas, consulta de solo lectura por SSH con clave cotejada
  con la consola: el prototipo acepta la salida real de `systemctl show` para
  la unidad fija inactiva y rechaza esa misma salida si el fragmento esperado
  difiere. Una segunda consulta confirmó que systemd devuelve también el `Id`
  canónico esperado y que el verificador actualizado acepta las seis propiedades.
  No se cambiaron unidades ni se ejecutó el migrador. Esto valida el
  formato de la consulta, no GEN-04/05 completos ni la barrera M4.

## Reentrada terminal integrada en el prototipo

- La [CLI local](../../deploy/ops/zascarr_migrar_ops4.py) distingue el registro
  terminal y puede devolver `sin_cambios` después de la comprobación de
  reentrada; una verificación insuficiente no debe devolver éxito. La migración
  nueva permanece bloqueada y la comprobación efectiva de systemd sigue pendiente.
- D5 v2 declara el esquema de identidad de generación, distinto de D2. Un
  registro histórico sin identidad B acreditable no debe reinterpretarse ni
  convertirse automáticamente. El catálogo usa identificadores fijados en código.
- En reentrada, `--seco` no toma ni crea cerrojos; `--si` usa los dos cerrojos
  existentes. Ninguno llama al ejecutor de escritura para el registro terminal.
  `--si` puede crear antes un snapshot temporal. El control de manifiesto para
  una migración nueva está después de la rama de reentrada terminal.

### Formato D5 propuesto para revisión

- `version: 2` conserva `id`, `fase`, `epoch`, `sha_origen`, `identidad` y
  `motivo`. Añade `esquema_identidad: "ops4-generation-v1"` y
  `sha256_manifiesto`, ambos obligatorios. `identidad` identifica B;
  `sha256_manifiesto` vincula la transición autorizada, no sustituye a la
  identidad de B. El SHA Git identifica la revisión candidata.
- Seleccionar el esquema antes de interpretar el digest. Una versión, un
  esquema o una clave desconocidos se rechazan sin efectos. La versión 1
  solo se interpreta con sus reglas históricas, nunca como evidencia de B.
- **GEN-09:** construir dos registros con el mismo `id` y `identidad`, uno
  histórico y uno de versión 2. Solo el segundo puede proceder a verificar
  B. Probar también un registro v2 incompleto y otro con esquema desconocido;
  ninguno debe declarar éxito, reescribir D5 ni retirar D3.

## Revisión adversarial del prototipo (2026-12-02)

Revisión independiente de solo lectura sobre `21ccb872`, con sondas en `/tmp`
y sin tocar el migrador. Confirmó que el prototipo no escribe: no retira D3 ni
reescribe D5, y la separación v1/v2 es fail-closed. **No autoriza integrar la
reentrada positiva**: quedan bloqueantes.

**Bloqueantes:**

- **A1. Catálogo de destinos y completitud.** `verify_installed_generation`
  recibe los destinos del llamador y la identidad no cubre rutas ni el número
  de artefactos. Ya existe `CATALOGO` y `verify_installed_catalogue`, derivados
  de `identidad_ops4.ARTEFACTOS`, con ids, modos y nombres exactos y prueba del
  catálogo real, y `verify_catalogue_installation` ya compone catálogo exacto +
  estado completo exigiendo que el fragmento sea uno de sus destinos. Falta
  conectarlo a la CLI y a un D5 v2 escribible (A3).
- **A2. Estado efectivo incompleto.** La comprobación de systemd no incluye
  trabajos, `is-enabled` ni socket. Una integración ingenua podría devolver
  `0/sin_cambios` con un trabajo OPS4 vivo o el socket activo. El prototipo
  ya ofrece `verify_full_state` (unidad cargada + `verificar_estado`), pero la
  integración debe usarla de forma obligatoria y probar trabajo vivo y unidad
  habilitada.
- **A3. D5 v2 unificado y CLI conectada (local).** `migracion_ops4` selecciona
  v1/v2, el plan expone `identidad_generacion` y la CLI verifica el no-op con
  catálogo y estado reales; probado en VM: no-op `0` y deriva/v1 `70/reentrada`.
  Una transición real ya escribe v2 y P12 devuelve `0/sin_cambios` en VM
  (ver `verificacion-vm-d5v2-0e580e93.md`). Queda que `sha256_manifiesto` sea
  un manifiesto aprobado por canal independiente y repetir P1–P12 completo.
  Texto histórico del bloqueante: `migracion_ops4` solo
  escribe y lee v1; `preparar` y `archivar` rechazan un v2. El lector v2 del
  prototipo sería un cuarto lector. Hay que unificar v1/v2 en `migracion_ops4`,
  actualizar `preparar`, `archivar` y el despacho de la CLI en el mismo cambio,
  y cubrir GEN-09.

**Corregido en `efca0f3a`:** directorio de estado anclado y acreditado (root,
`0700`) con D3 observado por `dir_fd`; excepciones inesperadas cerradas como
`70/reentrada`; lector v2 con `motivo`, constantes no estándar, estabilidad
tras lectura y `nlink`; deriva de longitud de un artefacto devuelve «no
verificado» en vez de elevar.

**Pendiente no bloqueante:** API de composición sin `id`/`identidad` ni camino
`--seco` sin cerrojos; artefactos o unidades extra no detectados; la revisión
D5 no cubre `sha256_manifiesto`; el cerrojo no valida nombre ni ruta canónica;
faltan pruebas de gid/setuid y del lector instalable como script suelto.

## Manifiesto aprobado por canal externo (prototipo)

Forma v2: incluye `origen` auditado y perfil de render; el digest es
reproducible sin valores implícitos del host. Para una migración nueva, la
validación del manifiesto se ejecuta antes del bloqueo actual; la reentrada
terminal `--si` se resuelve antes y no exige ese manifiesto. `--seco` tampoco
lo exige. La migración nueva permanece bloqueada. En una VM y
SHA anteriores se probó la escritura del digest en D5 v2; esa evidencia no
acredita el diff actual.

La validación de rutas y grupo se ha endurecido sin cambiar el número de versión
v2: un manifiesto antes aceptado puede rechazarse ahora aun conservando sus bytes
y digest. Es una **incompatibilidad pendiente de decisión** de versión y
procedimiento de republicación/reaprobación por canal independiente; no
regenerar ni aprobar automáticamente un manifiesto para sortearla.

1. El operador genera el manifiesto desde un checkout limpio del SHA candidato:
   los 14 identificadores del catálogo con modo y SHA-256 de los bytes ya
   renderizados. Publica el SHA-256 del manifiesto por un canal independiente
   del propio checkout (notas de versión, registro de despliegue).
2. El migrador recibe la ruta del manifiesto y el digest aprobado por el
   entorno de la unidad de root, nunca por una petición web. Verifica el
   digest de los bytes exactos, parsea con claves duplicadas prohibidas y exige
   el catálogo exacto.
3. El plan debe coincidir con las entradas del manifiesto; el `sha256_manifiesto`
   de D5 v2 pasa a ser el digest aprobado, no el digest del mapa calculado.
4. Manifiesto ausente, digest distinto, artefacto extra o modo alterado →
   rechazo antes de cerrar la admisión. Sin canal externo no se habilita el
   camino operativo.

Pendiente: definir quién publica el digest y cómo se protege ese canal
independiente; el código ya exige que exista y que coincida con el plan.

## Plan de unificación D5 (A3, pendiente de aprobación)

Cambio de producción; no forma parte del prototipo autorizado. Ya existe un
prototipo puro (`d5_prototipo_ops4.py`) con validador, constructor y
serializador canónicos, reutilizado por el lector, y prueba de ida y vuelta.
Propuesta:

1. `migracion_ops4` expone un único lector que selecciona por `version` y un
   único escritor v2 para transiciones nuevas. El literal del esquema vive en
   un solo sitio.
2. `preparar` acepta ambos esquemas para leer el estado, pero solo un v2
   `migrada` con esquema conocido puede alimentar la reentrada positiva. Un v1
   terminal sigue siendo archivadle y devuelve `70/reentrada` si se pide
   acreditación.
3. `archivar` y el despacho de la CLI se actualizan en el mismo cambio para no
   dejar un `65/registro` engañoso.
4. Los registros v1 existentes no se reescriben ni se convierten en caliente.
   La primera transición nueva escribe v2 con `sha256_manifiesto`.
5. Pruebas exigidas: GEN-09 (v1 y v2 con el mismo digest; solo v2 acredita),
   v2 incompleto, esquema desconocido, archivo de v2, `preparar` con v2 y
   reentrada positiva bajo cerrojos en VM. El dictamen de SecOps se ata al SHA
   que incluya este cambio.

## Ancla inmutable de los bytes (H3, implementado en local)

La CLI ejecuta solo fontanería de Git (`rev-parse`, `ls-tree`, `cat-file blob`)
con `fsmonitor`, hooks y configuración del sistema desactivados y, para `--seco`,
`--si` y `--manifiesto`, copia los 14 artefactos del commit a un directorio
temporal root `0700` antes de preparar el plan. `git archive` y `git status` se
retiraron porque aplicaban los filtros `smudge`/`clean` del checkout como root
([H3-bis](especificacion-ops4-h3-lectura-sin-filtros.md)). La migración nueva está bloqueada y no
sustituye ni registra desde la CLI actual. Una prueba histórica comprobó bytes
del commit; no acredita el diff actual en VM. La limpieza normal del snapshot
no está garantizada ante `SIGKILL` o caída de la máquina.

1. Tras verificar SHA y que los artefactos del árbol son los de HEAD (en Python,
   sin `git status`), copiar sus blobs con `cat-file blob` a un directorio
   temporal root `0700`; rechazar enlaces, ausencias y blobs que no cuadren con
   su `oid`.
2. Planificar y sustituir desde ese snapshot; renderizar con los valores del
   host, no con la ruta del snapshot.
3. Borrar el snapshot al terminar, también en error.
4. Prueba: modificar un artefacto tracked entre `git status` y la extracción;
   el plan debe usar los bytes del commit, no los del árbol.

Esta técnica acota H3; `--seco` también planifica ya desde el snapshot. Tampoco convierte el checkout en atestación externa:
el canal independiente de aprobación del manifiesto sigue pendiente.

**Siguiente paso:** revisar la fuente de confianza y la barrera de M4 antes
de integrar el camino de escritura; contrastar primero la comprobación de
systemd con unidades sintéticas en VM. Después, validar con dos generaciones
y vincular el dictamen de seguridad al SHA final. Las correcciones de UI se
tramitan aparte.


## Modelo aceptado (2026-12-02)

- **Instalador = solo bootstrap.** Rechaza escribir si existe D5 o D3; no es
  una segunda vía de actualización sobre una generación viva.
- **Migrador = única vía de actualización.** Manifiesto v2 con SHA, origen
  auditado y perfil de render; digest publicado por el responsable de release.
- **Prueba A→B** en VM con una generación A distinta (GEN-01/02/03/07) antes de
  fusionar; no se usará la Pi de producción para P1–P12.

Implementado el 2026-12-02: la unidad fija entra en el plan, M4 ya no exige el
shim de B (acredita A por identidad auditada), la guarda se instala antes de D3
y GEN-01 A→B pasó en VM: A `1923664d…de12` → B `970ba3b1…5fb6`, unidad fija
sustituida, marcador ausente.


## Recuperación de instalación mixta (B-2) y rollback (B-3)

**No operativo; B-1…B-6 siguen abiertos.** La revisión posterior detectó que
el prototipo `--solo-migrador` sobrescribía módulos compartidos y que
`--recuperar` omitía la comprobación B1. Ambos modos están desactivados mientras
se diseña una vía segura. La prueba de recuperación en VM no demostró una
instalación mixta: la identidad observada era la misma B inicial.

`--recuperar <id>` está desactivado y no ejecuta la recuperación. Si supera
las validaciones previas de usuario, rutas, SHA y árbol, rechaza con
`65/recuperacion_no_disponible`; dichas validaciones pueden rechazar antes.
El prototipo anterior necesita un contrato, pruebas de instalación mixta y una
revisión de seguridad antes de volver a usarse. `--archivar` también está
bloqueado en la CLI (`70/archivo_no_disponible` con ID válido): no toma el
cerrojo ni modifica el registro. La función importable no es una barrera
independiente y su protocolo también requiere revisión.

`--quitar` con efectos está desactivado; la simulación `--dry-run` no retira
archivos. No hay todavía un procedimiento de retirada o recuperación aprobado:
una comprobación puntual de D5/D3 no resuelve la concurrencia. Quedan pendientes
las pruebas de recuperación de una mezcla real, P11/Pi y un nuevo dictamen.

### Contrato pendiente de retirada segura

Una eventual retirada debe adquirir los cerrojos de operaciones y admisión, en
ese orden, comprobar y revalidar sus mismos inodos y conservarlos hasta terminar.
Bajo ellos debe volver a verificar el estado durable. Solo la exclusión con el
migrador no basta: antes de quitar artefactos hay que impedir nuevas activaciones,
detener y drenar unidades, instancias, conexiones y trabajos ya aceptados, y
acreditar esa frontera con systemd real. El alcance frente a cambios de unidades
por otros administradores y la recuperación tras fallo parcial deben especificarse;
una condición por marcador o una única consulta de `list-jobs` no lo garantizan.

Antes de aprobar la retirada hacen falta pruebas de intercalación determinista
con el migrador, sustitución de inodos de cerrojo, activaciones y trabajos en
cola, fallos de neutralización y recarga, y caídas y reinicios en cada frontera.
Sin ese protocolo y su dictamen, **no usar `--quitar` para operar OPS4**.
