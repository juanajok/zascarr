# Contrato propuesto — migración segura del instalador OPS4 (#443)

> **Estado: borrador de trabajo, pendiente de revisión humana y de SecOps. No
> habilita, no instala y no despliega nada.** No sustituye a
> [la especificación de cierre](especificacion-ops4-cierre.md) ni a
> [la propuesta de actualización a main](ops4-especificacion-main.md); su
> objetivo es fijar el contrato que falta para la puerta 1 de §6 de esta
> última (protocolo, límites, persistencia, despliegue y reconciliación).

## 1. Problema observado

El prototipo actual instala a la vez la unidad fija heredada
`zascarr-actualizar.service` y la plantilla de trabajo
`zascarr-actualizar-trabajo@<id>.service`. La primera invoca la entrada sin
argumento (`deploy/systemd/zascarr-actualizar.service`, `ExecStart`); la entrada
nueva exige un ID de 32 hexadecimales y lo compara con la reserva
(`deploy/ops/zascarr_actualizar_entrada.py`). El instalador no retira la unidad
heredada ni demuestra que no quede una vía de invocación antigua.

Además, el reconciliador toma una «foto» con dos consultas separadas:
`list-units` y después `list-jobs` (`deploy/ops/reconciliador_reserva_ops4.py`).
Un trabajo puede pasar de la cola a unidad activa entre ambas, de modo que la
foto parezca libre con la unidad ya activa. No es una prueba de quiescencia y
el propio documento del reconciliador así lo declara.

Estos hechos describen el código y la documentación actuales, no una ejecución
con systemd real.

## 2. Límites del modelo

Se asume un host con root, systemd, Git y Docker administrados por el
operador; un almacenamiento que honra `fsync`; y que los escritores que
participan en la migración respetan los cerrojos compartidos. Quedan fuera:
root o kernel comprometidos, systemd o Docker manipulados por terceros,
escritores que ignoran los cerrojos, corrupción arbitraria del almacén y
múltiples hosts. La migración no concede a la app root, Docker ni escritura del
repositorio. Un cerrojo no obliga a quien no lo respeta.

## 3. Invariantes

- **I1 Identidad.** Instalación, generación, unidades y reserva se identifican
  con hashes y nombres exactos; una identidad desconocida detiene la migración.
- **I2 Admisión cerrada.** Desde el cierre durable hasta la reapertura
  verificada no se aceptan operaciones nuevas; las ya aceptadas se cuentan.
- **I3 Drenaje.** Antes de sustituir no queda ejecución ni `start` encolado
  capaz de actuar sobre la instalación; si no se demuestra, se aborta.
- **I4 Unidad heredada neutralizada.** La unidad fija heredada se detiene,
  deshabilita y aísla de forma verificable **antes** de sustituir componentes.
- **I5 Cerrojos válidos.** La migración conserva el cerrojo de admisión y el
  de operaciones hasta publicar; detecta su pérdida y aborta antes de sustituir
  si no puede revalidarlos.
- **I6 Conjunto coherente.** No se mezclan versiones de unidades, auxiliar y
  ejecutables; la unidad heredada no convive con la entrada nueva.
- **I7 Publicación durable.** El estado se publica con CAS y sincronización
  verificable; un fallo deja constancia y no se declara éxito.
- **I8 Recuperación cerrada.** Tras una caída o resultado ambiguo se mantiene
  la admisión cerrada y se exige reconciliación; la ambigüedad no es éxito.

## 4. Secuencia propuesta

1. **M0 Preparación.** Validar root, rutas, identidad de la instalación,
   inventario de unidades y estado. Un fallo rechaza sin efectos.
2. **M1 Cierre.** Tomar el cerrojo de admisión y persistir el cierre durable de
   forma atómica. Si no se puede persistir, no se continúa.
3. **M2 Observación.** Tomar el cerrojo de operaciones y obtener una foto
   estable de unidades y trabajos, con su identidad. Una foto inestable o una
   consulta fallida detiene el proceso.
4. **M3 Drenaje.** Drenar solicitudes admitidas, trabajos encolados y procesos
   activos. Una conexión de socket pendiente o aceptada se trata como trabajo
   posible; si no puede rechazarse o drenarse, se aborta.
5. **M4 Neutralización.** Detener, deshabilitar y aislar la unidad fija
   heredada; verificar por inventario que no queda ninguna vía de invocación
   sin argumento. Esto ocurre **antes** de cualquier sustitución.
6. **M5 Sustitución.** Con I1–I6 demostrados, escribir cada artefacto en un
   temporal del mismo directorio, sincronizar, renombrar y verificar por hash;
   recargar systemd y volver a inventariar.
7. **M6 Verificación.** Comprobar que la unidad heredada no está, que la nueva
   corresponde a la identidad esperada y que no hay trabajos incompatibles.
8. **M7 Publicación.** Publicar el estado final por CAS; solo entonces reabrir
   la admisión y liberar los cerrojos en orden inverso.
9. **M8 Reconciliación.** Si cualquier fase queda ambigua, no se publica éxito.
   Se conserva el cierre y se exige intervención humana con evidencia.

## 5. Carreras y tratamiento

- **R1 Admisión frente a cierre.** El cierre debe ser un CAS durable; una
  petición que llegue después se rechaza y una que ganó antes se drena. No
  basta con «dejar de aceptar» en memoria.
- **R2 `start` encolado.** Un `systemctl start` aceptado puede no aparecer como
  unidad activa. La foto de dos consultas no lo demuestra; se exige inventario
  de trabajos, marca durable o drenaje explícito. Si no puede demostrarse, se
  aborta antes de M5.
- **R3 Activación por socket.** Una conexión pendiente o aceptada puede
  instanciar `zascarr-actualizar@<id>.service` después de la observación. La
  neutralización de M4 debe cubrir también esa vía, o la instancia debe
  rechazar por cerrojo antes de tocar estado. Se necesita prueba propia.
- **R4 Pérdida de cerrojo.** Si el cerrojo de admisión o el de operaciones se
  pierde o no puede revalidarse antes de M5, se aborta y se mantiene el cierre;
  no se reintenta a ciegas.
- **R5 Unidad heredada.** Su `ExecStart` sin argumento no puede considerarse
  inocuo por sí solo. La neutralización y su verificación son obligatorias antes
  de sustituir; retirarla después no satisface I4.
- **R6 Caída o `fsync` incierto.** El rename atómico no garantiza durabilidad.
  Un resultado ambiguo mantiene el cierre y exige reconciliación; no se
  relanza automáticamente.

## 6. Salidas y fallos

El comando debe ser fijo, ejecutarse como root, sin rutas ni comandos elegidos
por la petición, y emitir un JSON cerrado con instalación, intento, fase,
resultado (`migrada`, `fallida`, `incierta`, `abortada`) y motivo no sensible.
Códigos propuestos: `0` éxito, `64` uso, `65` precondición, `69` evidencia no
disponible, `70` error incierto, `75` ocupado, `77` permisos. `migrada` solo se
publica tras M6 y M7; `incierta` nunca se presenta como éxito.

## 7. Pruebas propuestas (ninguna ejecutada)

Todas en VM desechable con systemd real, salvo las marcadas «dobles». Se
registran identidad, comandos, salida y estado; una fila no ejecutada es
**NOT RUN**, nunca PASS.

| ID | Escenario | Resultado exigido |
|---|---|---|
| P1 | Arranque heredado durante M4–M5 | No hay actualización; la unidad heredada queda neutralizada antes de M5 |
| P2 | `start` encolado antes del cierre | Drenado o rechazo; ningún efecto sobre los componentes nuevos |
| P3 | Conexión de socket pendiente entre M2 y M5 | Se rechaza o se drena; no instancia el auxiliar durante la sustitución |
| P4 | Pérdida del cerrojo de admisión tras M1 | Aborto antes de M5; el cierre se mantiene |
| P5 | Pérdida del cerrojo de operaciones | Aborto; sin mezcla de versiones |
| P6 | Foto inestable entre `list-units` y `list-jobs` | No se usa como prueba de quiescencia; sin sustitución |
| P7 | Identidad o hash inesperado de una unidad | Rechazo antes de publicar |
| P8 | Fallo de escritura o `fsync` en M5 | `fallida` o `incierta`; nunca `migrada` |
| P9 | Caída tras M5 y antes de M6 | Reentrada conservadora; verificación o `incierta` |
| P10 | Reapertura tras M7 | La admisión no se abre si la verificación no es concluyente |
| P11 | `--sin-systemd` sin evidencia de exclusión | Rechazo; no se presume quiescencia |
| P12 | Concurrencia con copia o restauración | Una sola operación; el resto «ocupado» sin pisar estado |

## 8. Decisiones abiertas

1. Mecanismo concreto para neutralizar la unidad heredada y verificar que no
   queda vía de invocación (por ejemplo, máscara más retirada, o unidad de
   reemplazo que falle cerrada). No se presume que `mask` cancele trabajos ya
   encolados.
2. Cómo se acredita que una conexión de socket pendiente no puede instanciar el
   auxiliar, o cómo se la rechaza sin efectos.
3. Mecanismo durable de cierre de admisión que sobreviva a un reinicio y
   preceda a todos los activadores.
4. Política de reconciliación tras `incierta` y quién la autoriza.
5. Orden exacto de refresco del auxiliar y comprobación de restauración.
6. Formato y ubicación del registro durable de la migración.

## 9. Lo que este documento no afirma

No afirma que la migración esté implementada, probada ni aprobada; no
demuestra quiescencia, durabilidad ni recuperación; no autoriza instalar,
habilitar ni desplegar OPS4. Las pruebas de P1–P12 están pendientes y las
decisiones de §8 deben resolverse antes de programar el ejecutor.
