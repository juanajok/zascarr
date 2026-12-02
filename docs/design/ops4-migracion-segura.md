# Contrato propuesto — migración segura del instalador OPS4 (#443)

> **Estado: borrador de trabajo, pendiente de revisión humana y de SecOps. No
> habilita, no instala y no despliega nada.** No sustituye a
> [la especificación de cierre](especificacion-ops4-cierre.md) ni a
> [la propuesta de actualización a main](ops4-especificacion-main.md). Su
> objetivo es fijar el contrato que falta para la puerta 1 de §6 de esta
> última. Las decisiones que no están tomadas se marcan como tales; no se
> presentan como garantías existentes.

## 1. Problema observado

El instalador normal copia a la vez la unidad fija heredada
`zascarr-actualizar.service` y la plantilla de trabajo
`zascarr-actualizar-trabajo@<id>.service`. La primera invoca la entrada sin
argumento (`deploy/systemd/zascarr-actualizar.service`, `ExecStart`); la entrada
nueva exige, entre otras condiciones, un ID de 32 hexadecimales, `schema == 2`,
estado y fase `aceptada` y un inicio dentro de 300 s
(`deploy/ops/zascarr_actualizar_entrada.py`). Por eso la unidad heredada falla,
pero el instalador no la retira ni demuestra que no quede una vía de invocación
antigua. `--quitar` sí la retira; lo que falta es la migración de una
instalación existente.

El reconciliador toma una foto con dos consultas separadas (`list-units` y
después `list-jobs`) y hace una segunda foto antes del CAS
(`deploy/ops/reconciliador_reserva_ops4.py`). Un trabajo puede pasar de la cola
a unidad activa entre ambas; la foto no prueba quiescencia. El documento del
reconciliador ya declara que no promete quiescencia futura.

El cerrojo de admisión es un `flock` que se libera al cerrar el descriptor
(`deploy/ops/admision_ops4.py`); no es un cierre durable. Tras un reinicio, la
admisión vuelve a estar abierta. Cualquier invariante que dependa de un cierre
persistente necesita un mecanismo que **hoy no existe**.

## 2. Límites del modelo

Se asume un host con root, systemd, Git y Docker administrados por el
operador y un almacenamiento que, cuando se comprueba, devuelve el resultado de
`fsync`; aun así, el éxito de `fsync` no demuestra que el hardware o el
filesystem conserven el dato. Quedan fuera: root o kernel comprometidos,
systemd o Docker manipulados por terceros, escritores que ignoran los cerrojos,
corrupción arbitraria y múltiples hosts. La migración no concede a la app root,
Docker ni escritura del repositorio; un cerrojo no obliga a quien no lo respeta.

## 3. Invariantes

- **I1 Identidad.** Instalación y generación se identifican con una tupla
  explícita (HEAD del repositorio, hashes de unidad, entrada, auxiliar y
  módulos, rutas de instalación y estado); una identidad desconocida detiene la
  migración. La tupla exacta es una decisión abierta (D2).
- **I2 Admisión cerrada.** Con el cerrojo de operaciones tomado, un `start` que
  respeta el protocolo es inerte: la entrada lo detecta y sale sin efectos
  (`deploy/ops/zascarr_actualizar_entrada.py`). El cierre **durable** de
  admisión, que sobreviva a un reinicio, es un mecanismo propuesto (D3), no una
  garantía actual.
- **I3 Drenaje.** Antes de sustituir no queda ejecución ni `start` encolado que
  pueda actuar sobre la instalación; si no se demuestra, se aborta. El cerrojo
  de operaciones es la barrera principal; el hueco a cubrir es la ventana entre
  la admisión y su toma, que este contrato elimina tomando operaciones primero.
- **I4 Unidad heredada neutralizada.** La unidad fija se detiene y se verifica
  por hash que el fichero instalado es el shim fail-closed **antes** de
  sustituir; un hash distinto aborta. No se enmascara: el instalador deja un
  fichero local y `systemctl mask` falla en ese layout. `disable` tampoco basta:
  la unidad no tiene `[Install]`.
- **I5 Cerrojos válidos.** La migración conserva el cerrojo de operaciones y el
  de admisión hasta publicar; revalida la identidad del fichero de cerrojo
  (`fstat` del descriptor frente a `stat` de la ruta, como `scripts/_cerrojo.sh`)
  antes de sustituir. Un `unlink`/`replace` de la ruta, no solo el cierre del
  descriptor, es la carrera a detectar.
- **I6 Generación coherente.** No se mezclan versiones de unidades, auxiliar,
  entrada y módulos. Con el socket y los activadores detenidos y el cerrojo de
  operaciones tomado, la sustitución por fichero es aceptable; una generación
  conmutada por ruta es una alternativa (D4).
- **I7 Publicación honesta.** El registro de la migración se publica con un CAS
  propio y `fsync`; cualquier error o resultado ambiguo queda como `incierta`.
  El éxito no se deriva del retorno de `fsync`.
- **I8 Recuperación cerrada.** Tras una caída o resultado ambiguo no se declara
  éxito ni se reabre la admisión; se exige reconciliación. El cierre durable de
  D3 es la condición para que esto sobreviva a un reinicio.

## 4. Secuencia propuesta

1. **M0 Preparación.** Validar root, rutas, identidad y estado. La migración se
   invoca desde una unidad propia fuera del prefijo `zascarr-actualizar*`; si
   corriera bajo la unidad fija, se detendría a sí misma y M6 la vería como
   trabajo propio. Un fallo
   rechaza sin efectos.
2. **M1 Cerrojo de operaciones.** Tomarlo como primera acción, no bloqueante;
   si está ocupado, informar «ocupado» sin escribir. Serializa copias,
   actualizaciones manuales y restauraciones. **No basta por sí solo** frente a
   un auxiliar ya admitido: el auxiliar sondea este cerrojo y lo libera antes de
   escribir la reserva.
3. **M2 Admisión y cierre.** Tomar el cerrojo de admisión, no bloqueante; si
   otro auxiliar lo tiene, rechazar sin efectos. Una vez tomado, no queda ningún
   auxiliar dentro ni puede entrar otro. Con D3, persistir el cierre durable bajo
   este cerrojo y con el de operaciones tomado. Sin D3, el cierre dura lo que
   dura el proceso y debe declararse así.
4. **M3 Revalidación.** Bajo ambos cerrojos, releer identidad, estado, unidades,
   trabajos y marcas. Si algo cambió desde M0, abortar.
5. **M4 Neutralización.** Detener el socket y la unidad fija, verificar por
   hash que la unidad es el shim esperado y que ambos están inactivos. Un hash
   distinto aborta antes de sustituir; no se enmascara. Las conexiones ya aceptadas pueden instanciar el auxiliar,
   pero este debe salir por el cerrojo de operaciones antes de escribir.
6. **M5 Sustitución.** Escribir cada artefacto en un temporal del mismo
   directorio, `fsync`, renombrar y verificar por hash; recargar systemd y
   volver a inventariar. La atomicidad es por fichero; el conjunto se protege
   con los activadores parados y el cerrojo.
7. **M6 Verificación.** Comprobar que la unidad fija no está cargada ni es
   arrancable, que la nueva coincide con la identidad esperada y que no hay
   trabajos incompatibles.
8. **M7 Publicación.** Publicar el registro de migración por CAS; cerrar o
   reconciliar cualquier intento B1 previo y dejarlo terminal; solo entonces
   reabrir la admisión y liberar los cerrojos en orden inverso.
9. **M8 Reconciliación.** Ante ambigüedad, no publicar éxito: conservar el
   cierre y exigir intervención humana con evidencia.

## 5. Carreras y tratamiento

- **R1 Admisión frente a cierre.** La migración toma operaciones y después
  admisión. Si un auxiliar ya está admitido, conserva el `flock` de admisión y
  M2 falla con «ocupado»: la migración no empieza. Una petición posterior no
  puede entrar mientras M2 lo conserva. El cerrojo de operaciones, por sí solo,
  no detiene a un auxiliar ya admitido porque este lo sondea y lo libera antes
  de escribir.
- **R2 `start` encolado.** Con la admisión tomada por la migración, ningún
  auxiliar puede emitir un `start` nuevo; uno anterior impide M2. El riesgo
  residual es una generación antigua que no respeta los cerrojos, fuera del
  modelo, o un `start` ya emitido por un auxiliar que terminó: la entrada vuelve
  a comprobar el estado y la reserva antes de ejecutar.
- **R3 Activación por socket.** `zascarr-actualizar.socket` tiene `Accept=yes` e
  instancia el auxiliar por conexión (`zascarr-actualizar@<conexión>.service`),
  no una unidad por ID. M4 detiene el socket; una conexión ya aceptada puede
  instanciar el auxiliar, que debe rechazar por cerrojo antes de tocar estado.
  La unidad de trabajo es `zascarr-actualizar-trabajo@<id>.service`.
- **R4 Pérdida de cerrojo.** Se revalida `dev:ino` del descriptor frente a la
  ruta antes de M5. Si la ruta fue sustituida, se aborta; no se reintenta a
  ciegas.
- **R5 Unidad heredada.** Su `ExecStart` sin argumento falla por la entrada
  actual, pero no se presume inocuo: M4 la impide y M6 verifica que no es
  arrancable.
- **R6 Caída o `fsync` incierto.** El rename atómico no garantiza durabilidad.
  Un resultado ambiguo mantiene el cierre y exige reconciliación; no se relanza
  automáticamente.

## 6. Modelo de unidad, estado y registro

El campo `unidad` del esquema B1 sigue siendo el identificador lógico
`zascarr-actualizar.service`; el flujo real usa la unidad de trabajo por ID. La
migración no debe escribir `migrada` ni `abortada` en
`actualizar-status.json`: ese esquema solo admite `aceptada`, `en_curso`,
`hecha`, `fallida` e `incierta` (`deploy/ops/escritor_estado_actualizar_ops4.py`).
Propuesta: un registro separado `ops4/migracion.json` con esquema, escritor y
CAS propios (D5); antes de M7, el intento B1 existente debe quedar terminal o
reconciliado, no `aceptada`/`en_curso`. La decisión entre retirar la unidad fija
o sustituirla por un shim con el mismo nombre que falle cerrado es D1.

## 7. Salidas y códigos

Se separan tres vocabularios que hoy se mezclan: código de salida del comando,
`codigo` del registro durable y código del protocolo v4. El comando de
migración debe ser fijo, root, sin rutas ni comandos de la petición, y emitir un
JSON cerrado con instalación, intento, fase, resultado (`migrada`, `fallida`,
`incierta`, `abortada`) y motivo no sensible. Si se invoca por unidad, su
`ExecStopPost` debe contemplar el mapeo real, incluido el 76 de reserva no
vigente; `65/69/70/77` no se convierten en éxito. `migrada` solo tras M6 y M7;
`incierta` nunca se presenta como éxito.

## 8. Pruebas propuestas (ninguna ejecutada)

Todas en VM desechable con systemd real; las que usan dobles se marcan
«dobles». Se registran identidad, comandos, salida y estado; una fila no
ejecutada es **NOT RUN**, nunca PASS.

Los IDs `MS1`–`MS12` son de este contrato. La matriz ejecutable de la VM
([ops4-pruebas-vm.md](ops4-pruebas-vm.md)) usa `P1`–`P12` para otros escenarios;
no son equivalentes.

| ID | Escenario | Resultado exigido |
|---|---|---|
| MS1 | Fixture de generación antigua que sí ejecuta `update.sh`, arrancado durante M4–M5 | No hay actualización; la unidad fija queda impedida antes de M5 |
| MS2 | `start` inyectado entre M1 y M2 (tras tomar operaciones) | Sale por cerrojo de operaciones sin escribir; no hay migración |
| MS3 | Socket activo con conexión pendiente entre M2 y M5 | M4 detiene el socket; una conexión ya aceptada hace salir al auxiliar sin efectos |
| MS4 | `unlink`/`replace` de `admision.lock` durante la migración | Se detecta `dev:ino` distinto; aborto antes de M5 |
| MS5 | `unlink`/`replace` de `/run/zascarr-ops.lock` | Aborto; sin mezcla de versiones |
| MS6 | Foto inestable entre `list-units` y `list-jobs` (dobles) | No se usa como prueba de quiescencia; sin sustitución |
| MS7 | Identidad o hash inesperado de una unidad antes de M5 | Rechazo antes de M5 |
| MS8 | Fallo de escritura o `fsync` antes de cualquier efecto / después de uno | `fallida` antes; `incierta` después; nunca `migrada` |
| MS9 | Caída tras M5 y antes de M6; reentrada manual | Verificación o `incierta`; sin relanzamiento automático |
| MS10 | Intento B1 `aceptada`/`en_curso` al llegar a M7 | No se publica migración; se reconcilia primero |
| MS11 | `--sin-systemd` sin evidencia de exclusión | Rechazo; el instalador actual salta la guarda y no se reutiliza así |
| MS12 | Concurrencia con copia o restauración | Una sola operación; el resto «ocupado» sin pisar estado |

## 9. Decisiones abiertas

El detalle, las opciones y la recomendación de cada una están en [la ficha de decisiones](ops4-migracion-decisiones.md).

- **D1**: retirar `zascarr-actualizar.service` o sustituirla por un shim con el
  mismo nombre que falle cerrado; actualizar B1.2/B2/B3.1 y sus pruebas.
- **D2**: tupla de identidad/generación (hashes, rutas, estado) y dónde se
  publica.
- **D3**: cierre durable de admisión que sobreviva a un reinicio y que el
  auxiliar consulte **con el `flock` de admisión ya tomado**, antes de aceptar
  la petición.
- **D4**: sustitución por generación conmutada o por ficheros con activadores
  detenidos; cómo se prueba la no-mezcla.
- **D5**: registro de migración separado (`ops4/migracion.json`) con esquema,
  escritor, CAS y lector; o extensión explícita de B1, nunca `migrada` en el
  esquema actual.
- **D6**: política de reconciliación de la migración y su relación con B1.5 y
  el reconciliador n3; quién autoriza.
- **D7**: orden exacto del refresco del auxiliar y la comprobación de
  restauración, ya decidido para B3.2 pero no para la migración.
- **D8**: invocación del comando (unidad o terminal) y mapeo de códigos.

## 10. Lo que este documento no afirma

No afirma que la migración esté implementada, probada ni aprobada; no
demuestra quiescencia, durabilidad ni recuperación; no autoriza instalar,
habilitar ni desplegar OPS4. Las pruebas MS1–MS12 están pendientes y las
decisiones de §9 deben resolverse antes de programar el ejecutor.
