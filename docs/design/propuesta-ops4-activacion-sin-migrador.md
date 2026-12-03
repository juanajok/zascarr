# Propuesta para activar OPS4 con el modelo de `update.sh` (#443)

> **Alternativa para revisión, no aprobada.** Mantiene la actualización manual
> desde la UI confiando en `main`, como decidió el PO en ADR 0026. No autoriza
> instalar, habilitar ni desplegar. La función y la CLI de migración continúan
> bloqueadas durante la revisión.

## Qué problema se quiere resolver

`scripts/update.sh --rama main` ya actualiza la aplicación desde consola,
con copia de PostgreSQL, `fetch`, avance rápido, reconstrucción, migraciones y
comprobación de salud. La UI pretende ofrecer esa misma acción fija tras
reauthenticación. ADR 0026 ya rechaza pedir autorización root por cada SHA y
acepta que se confía en el contenido de `main`. Crear una cadena paralela de
firmas por actualización puede contradecir esa decisión y multiplicar la carga
para el operador.

La migración de un auxiliar **ya instalado** entre generaciones es un problema
distinto de actualizar la aplicación. Esta alternativa estudia si puede quedar
fuera de la primera activación en vez de convertirla en requisito universal.
Esto recorta el alcance inicial para hosts que ya tengan OPS4, no para una
instalación normal de ZascArr que todavía no lo tenga. Requiere decisión
expresa del PO y una historia o criterio que mantenga visible la migración
futura; no se cierra esa parte de #443 como resuelta.

## Primera entrega propuesta

1. Permitir solo una instalación inicial supervisada por el operador en un
   host donde se compruebe que **no existe** una instalación OPS4 anterior, ni
   sus unidades, estado durable o artefactos privilegiados. Una instalación
   detectada o imposible de clasificar se rechaza; no se borra ni se actualiza
   por esta vía. La comprobación y el bootstrap deben compartir cerrojos y
   resistir interrupciones y carreras; los detalles necesitan contrato.
2. Dejar el auxiliar instalado en una versión de protocolo fija y compatible
   con la UI. Una actualización de aplicación no sustituye silenciosamente
   dicho auxiliar ni las unidades privilegiadas. Si una versión nueva requiere
   cambiar ese protocolo o auxiliar, se rechaza la incompatibilidad y se
   describe una intervención de operador aparte, aún por diseñar. Esto evita
   presentar como resuelta la migración de auxiliares existentes.
3. La acción UI continúa siendo exactamente `update.sh --rama main`, mediante
   auxiliar de acción fija y autenticación/estado durable ya previstos. No
   requiere que el coleccionista firme un manifiesto por cada actualización.
4. El proceso de migración entre generaciones, con su paquete y firma actuales,
   queda fuera de esta primera entrega y sigue desactivado. Eliminarlo o
   sustituirlo requiere una decisión de diseño y una especificación revisada;
   este borrador no cambia aún ninguna regla ni revoca la aprobación de firma.

## Límites de confianza que deben declararse

El script actual usa Git y ejecuta código del checkout como root. Confiar en
`main` no identifica por sí solo quién puede modificar localmente el checkout,
`.git/config`, los scripts o sus directorios padre: quien pueda modificarlos
puede influir en una ejecución privilegiada. La revisión debe decidir y
documentar si esos escritores se consideran administradores de confianza o si
el repositorio y su configuración deben protegerse frente a la app y a otros
usuarios. El contenedor no recibe escritura sobre el checkout ni acceso directo a
Docker o al ejecutor privilegiado. No se afirma que el estado actual cumpla
estas condiciones sin verificarlo.
La identidad del remoto debe comprobarse frente a la configuración efectiva,
incluidos mecanismos de redirección y ejecución de Git/SSH, no solo el nombre
`origin`. Si se decide confiar en quien escribe el checkout, esa persona queda
en la práctica con capacidad de provocar ejecución como root; es una aceptación
de riesgo adicional y no se deduce automáticamente del ADR.

La clave HMAC accesible a la app conlleva el riesgo residual descrito en ADR
0026: un compromiso de esa clave puede disparar la acción fija. La aceptación
de `main` no elimina la necesidad de revisar autenticación, permisos, quiescencia,
estado fiable, copia y recuperación de una actualización fallida.

## Evidencia necesaria antes de activar

- Especificar y probar el bootstrap de instalación limpia, propiedad de rutas,
  compatibilidad de protocolo, rechazo de restos y convivencia con OPS1.
- Definir versión/capacidades del auxiliar, protocolo, HMAC, estado durable y
  compatibilidad de UI/BD, y comprobar incompatibilidades antes de efectos
  irreversibles. Prever actualización del auxiliar por seguridad y rollback sin
  asumir que una versión inmóvil será mantenible indefinidamente.
- Acreditar ausencia de unidades efectivas, trabajos, plantillas, timers,
  drop-ins y activaciones concurrentes en el bootstrap; diseñar recuperación
  tras una interrupción. Los cerrojos no frenan por sí solos a `systemctl`.
- Coordinar tmpfiles con OPS1 en ambos órdenes y durante `instalar_ops.sh
  --refrescar`, que `update.sh` ya ejecuta. El instalador OPS4 actual rechaza
  el fichero compartido preexistente: hay que corregirlo y probarlo.
- En VM aislada: actualización real desde la UI con Git, Docker, PostgreSQL,
  migraciones y salud; error y recuperación; concurrencia, peticiones repetidas,
  reinicios y estado incierto; no habilitar automáticamente tras un fallo.
- Acreditar límites del host y barreras de activación aplicables a esa primera
  instalación. Determinar por revisión si la matriz M4 de migración entre
  generaciones es necesaria para este alcance o corresponde solo al migrador;
  no omitirla por suposición. Probar en la Pi lo que corresponda a su systemd.
- Actualizar contratos y runbook, cubrir con pruebas, obtener dictamen de
  SecOps sobre el SHA exacto y aprobación de activación. Mantener el bloqueo de
  la migración y el instalador hasta que se apruebe y verifique su reemplazo.
