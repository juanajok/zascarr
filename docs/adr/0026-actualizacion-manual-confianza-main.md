# ADR 0026 — Actualización manual desde la UI confiando en `main` (#443, historia B)

## Decisión

El propietario del producto sustituye la aprobación individual por SHA de C-12
por una actualización manual desde la interfaz que instala `origin/main` y
aplica migraciones. No hay actualización programada, aprobación root por SHA
ni rollback automático.

La acción es **fija**: un servicio de host separado ejecuta solo
`scripts/update.sh --rama main`; la petición web no elige rama, remoto, ruta,
entorno, opciones ni comandos. La UI exige sesión, origen/CSRF y reautenticación
con la contraseña actual. La app emite un testigo HMAC corto y de un solo uso,
ligado a la operación y a un ID; el host comprueba firma, frescura, ID y
consumo durable antes de arrancar la unidad. La contraseña no viaja al host.

## Autoridad y riesgo residual

La autoridad de autenticación es **la app**: el host no relee el hash ni la
base de datos para esta ruta. El testigo y la firma usan la misma clave
dedicada, y la app la lee para poder emitir el testigo. Por tanto, cualquier
código del contenedor o proceso del grupo con acceso a la clave puede fabricar
una petición válida sin contraseña. Lo que acota el daño es la acción fija, el
socket/clave restringidos, el consumo único y el cerrojo de operaciones; no es
una garantía de identidad humana verificada por el host. Esta desviación de la
propuesta inicial queda aceptada solo mientras la función esté deshabilitada y
hasta que una revisión de seguridad decida separar claves o endurecer el
binding del socket.

## Consecuencias

- Confiar en `main` incluye confiar en scripts, Compose, Dockerfile,
  dependencias y migraciones; el SHA identifica contenido, no autoría.
- La actualización puede requerir copia, migraciones y reinicio; no hay vuelta
  atrás automática.
- La unidad de actualización necesita escribir en el repo, datos, copias y
  rutas de refresco de auxiliares. El sandbox y el estado durable son
  condiciones de habilitación, no detalles opcionales.
- La UI no debe prometer éxito mientras no exista un estado durable que el
  host escriba y la app lea; una respuesta perdida o un `start` ambiguo no
  autorizan reintento ciego.
- No se habilita ni despliega por este ADR. La función sigue apagada por
  defecto y requiere autorización explícita y cerrar las condiciones CE de
  SecOps.

## Referencias

- [Especificación main](../design/ops4-especificacion-main.md)
- [Autorización app-host](../design/ops4-autorizacion-app-host.md)
- [Auxiliar y unidad](../design/ops4-auxiliar-unidad.md)
- [Informe SecOps final](../design/secops-ops4-b-final-f34c30ba-2026-11-22.md)


## Desviación de Compose

`docker-compose.yml` pasa `OPS4_ACTUALIZACION_HABILITADA` (default `false`),
`OPS4_AUTORIZACION_KEY_FILE` y `OPS4_SOCKET_FILE`/`OPS4_ESTADO_FILE`. No activa
nada por sí mismo: sin clave, socket y unidades la ruta responde 404 o
`no_disponible`; el socket solo lo arranca root con el instalador.

## Adenda (2026-12-05): clave legible por el grupo compartido `media`

**Hecho.** En la Pi, el instalador asigna `actualizar.key` (`0440`) y el socket
de OPS4 al grupo del `PGID` del `.env`, que es `media` (gid 1001). El mismo
grupo tiene `ops.key` de OPS1. Se comprobó en solo lectura el 2026-12-05:

- miembros de `media`: `pi`, `debian-transmission`, `calibre`, `plex`, `amule`, `kavita`;
- procesos que corren con el grupo `media`: Sonarr, Radarr, Lidarr, Readarr,
  Whisparr, Prowlarr, minidlna y tres procesos `python`.

Con el socket activo, cualquiera de esos servicios, incluidos los expuestos a
P2P, puede firmar una petición válida y lanzar `update.sh --rama main` como
root sin la contraseña de ZascArr. Esto amplía el riesgo residual descrito
arriba («cualquier proceso del grupo con acceso a la clave») a servicios ajenos
a ZascArr, y deja de limitarse a la función deshabilitada. En OPS1 el auxiliar
comprueba la contraseña en el host, así que con `ops.key` sola el alcance es
lanzar copias.

**Decisión del PO.** «Acepto el riesgo» (2026-12-05), tras el dictamen de SecOps
que lo calificó de bloqueante (media-alta) y recomendó un grupo dedicado. Se
habilita OPS4 en la Pi con la clave en `media`.

**Lo que acota el daño:** la acción es fija (`main`), así que la clave no
permite elegir código. `update.sh` hace una copia verificada antes de migrar.
Hay consumo único, cerrojo de operaciones y estado durable. `--activar` no es
persistente: tras un reinicio el socket no vuelve.

**Vigilancia (condición de SecOps C-4).** Con el socket activo, revisar `/estado`
y `journalctl -u 'zascarr-actualizar*'` de vez en cuando. Un intento que el PO
no lanzó es un incidente: apagar la bandera (`env_escribir … false`), parar el
socket y rotar `actualizar.key` y `ops.key`.

**Mitigación recomendada, pendiente.** Un grupo dedicado sin miembros, por
ejemplo `zascarr-ops`, para las dos claves y los dos sockets
(`SocketGroup=`), que el contenedor reciba como grupo suplementario
(`group_add`) conservando `PGID=media` para la biblioteca. Al desplegarlo se
rotan ambas claves. Es una historia aparte, con especificación, pruebas y
pasada de SecOps.

## Adenda (2027-01-01): la mitigación ya existe

`scripts/separar_grupo_ops.sh` pasa las dos claves y los dos sockets al grupo `zascarr-ops`, sin miembros, y rota las claves
(`docs/design/especificacion-ops-grupo-propio.md`). No se usa `group_add`, como se proponía arriba: el entrypoint arranca la app con
`setpriv --init-groups`, que descarta los grupos de Docker; por eso adopta él el grupo de la carpeta montada. El riesgo aceptado el
2026-12-05 sigue vigente en cada equipo hasta que se ejecute el guion.
