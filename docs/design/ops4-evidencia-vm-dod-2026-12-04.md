# Evidencia en VM — puertas B5, B6, B7, N3 y rollback de OPS4 (2026-12-04)

> VM desechable (QEMU/KVM, Debian 13 *genericcloud* amd64, systemd 257.13,
> 4 GB, 4 CPU), creada de cero y borrada al terminar. ZascArr se instaló con
> `bootstrap.sh` de `main` (`da54f218`): Docker, PostgreSQL, imagen y valores por
> defecto. `jq` lo instaló el propio `bootstrap.sh` (#1404). OPS4 se instaló con
> `--activar`, con `OPS4_ACTUALIZACION_HABILITADA=true` y contraseña de acceso. Cada
> trabajo se lanzó **desde la interfaz** (`POST /ui/actualizar` con sesión,
> contraseña y confirmación), y el `origin` del checkout apuntaba a un repositorio
> local de la VM con commits de prueba sobre `main`. Las fases se leyeron del
> estado durable cada segundo. Puertas del
> [runbook](ops4-runbook-activacion.md) y de la
> [especificación de cierre](especificacion-ops4-cierre.md) §7.

## Resultados

| Puerta | Prueba | Resultado |
|---|---|---|
| B4 | T1: trabajo real desde la interfaz con un commit nuevo en `main` | **PASS**: `update.sh --rama main` completo (copia, Git, imagen, migraciones, arranque). `hecha / fin / success:exited:0`, `head0` → `sha_actual` correctos, healthcheck 200; el paso 10 refrescó el módulo cambiado |
| B5 | T1 con configuración de Git hostil: `core.hooksPath` en `/etc/gitconfig` y en `/root/.gitconfig`, con un gancho `post-merge` que deja una marca | **PASS**: el control (un `git merge` normal como root) **sí** ejecuta el gancho; dentro del trabajo **no** se ejecuta ninguno (`GIT_CONFIG_NOSYSTEM=1`, `GIT_CONFIG_GLOBAL` aislado). `update-home` 0700 y `.gitconfig` 0600, ambos de root y vacíos |
| B6 | Fases medidas en un trabajo con éxito (T1, tras la reconciliación y en T5) | **PASS (medición)**: preparación y copia < 2 s (base vacía), Git ~1 s, imagen 46–66 s, migración 2–3 s, arranque 11–13 s; total 61–84 s. Sin `RuntimeMaxSec` alcanzado |
| B6 | T2: la copia previa falla porque la base de datos está parada (**antes** de tocar código) | **FALLA EL CRITERIO** «se distingue antes/después de efectos»: `update.sh` dice «NO se ha actualizado nada», el commit no cambia y `sha_actual` queda vacío, pero el estado es `incierta / otro`, igual que con efectos (H-1 abajo) |
| B6 | T3: la imagen no se construye **después** de traer el código (`RUN exit 1` en el `Dockerfile`) | **PASS**: `incierta / otro`, `sha_actual` = commit nuevo, la app sigue sirviendo con la imagen anterior (healthcheck 200) |
| B7 | `/estado` en navegador con la bandera encendida | **PASS**: «Última actualización terminada el 04/12/2026 15:29: de da54f21 a dce9dd0.» y, tras T2/T3, «No se puede confirmar qué quedó instalado. No vuelvas a intentarlo: revisa el equipo donde corre ZascArr antes de actuar.». Sin `id`, rutas ni salida de comandos. Hallazgo H-2 abajo |
| N3 | T4: **corte de luz** (reinicio inmediato por `sysrq`) con el trabajo en la fase `build` | **PASS**: al volver, la app arranca sola (200); el estado queda `en_curso / build` sin ningún trabajo vivo; el socket no vuelve porque no es persistente (D-3). Una petición nueva se **rechaza** y no se lanza otra encima. El reconciliador `--seco` devuelve 0 y anuncia «incierta»; `--si` deja `incierta / reconciliada`. La siguiente actualización desde la interfaz termina en `hecha` (61 s). Hallazgo H-3 abajo |
| B10 | T5: actualización desde la interfaz (`hecha`) y después `rollback.sh --yes` | **PASS** (código y base): empareja la referencia y el dump, comprueba la revisión de Alembic (`0052` = `0052`), guarda una copia de seguridad de la base actual, restaura, verifica el esquema, vuelve el código a `5bef6a4` y el healthcheck da 200. Hallazgo H-4 abajo |
| B10 | Tras el rollback, `update.sh --rama main` por consola | **PASS**: vuelve al último commit y OPS4 queda coherente con el repositorio |

## Hallazgos

- **H-1 (B6): un fallo antes de tocar nada se publica como `incierta`.** El
  finalizador solo convierte en `fallida` los códigos 75 (cerrojo) y 76 (reserva
  no válida); `update.sh` sale con 1 en cualquier fallo. La interfaz dice
  entonces «No se puede confirmar qué quedó instalado», aunque `update.sh` sepa
  que no se cambió nada. Es seguro (falla cerrado), pero alarma de más y no
  cumple el «se distingue» de B6. Los datos para distinguirlo ya están
  (`sha_actual` vacío y `HEAD == head0`). **Decisión del PO:** corregirlo (por
  ejemplo, un código propio de `update.sh` para los fallos anteriores a Git que el
  finalizador traduzca a `fallida`) o aceptarlo como deuda.
- **H-2 (B7): el botón «Actualizar ZascArr» sigue disponible** justo debajo del
  aviso «No vuelvas a intentarlo» (`incierta`) y con una reserva colgada. El
  texto no invita a reintentar, pero la página tampoco lo impide.
- **H-3 (N3): mensaje engañoso con la reserva colgada.** La petición se rechaza
  con «Hay otra comprobación en curso; espera un momento.», pero esperar no lo
  resuelve: hace falta el reconciliador. Debería decir que hay una actualización
  anterior sin cerrar y remitir a revisar el equipo.
- **H-4 (rollback): `rollback.sh` no realinea los auxiliares.** Tras el rollback,
  los ficheros de OPS4 instalados siguen en la versión nueva (el módulo difiere
  del repositorio) y Estado sigue diciendo «de 5bef6a4 a 9d1b32f». El siguiente
  `update.sh` lo deja coherente. El runbook lo recoge como paso manual
  (`--refrescar` tras el rollback).
- **D-3 confirmado:** tras un reinicio, el socket de OPS4 no vuelve (no se hace
  `enable`). Es la decisión vigente; el runbook avisa de que hay que reactivarlo o
  decidir la persistencia.

## NOT RUN

- La Pi (arm64): en la Pi solo se ha probado el refresco con systemd real; falta
  una actualización desde la interfaz.
- Una base de datos con datos reales y migraciones nuevas: la de la VM está vacía
  y ninguna actualización de prueba traía migraciones.
- `RuntimeMaxSec` y la señal `TERM` durante una migración (CA-B6).
