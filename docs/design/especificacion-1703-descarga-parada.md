# Especificación #1703: cerrar la conexión de una descarga parada

**Estado:** aprobada por el PO el 2027-01-02, con D1 a D3 según lo recomendado.
**Origen:** hallazgo B2 de SecOps en [BL-LEC13](especificacion-BL-LEC13.md) y H2 en [#1588](especificacion-1588-mismo-archivo.md).
**Revisa:** la decisión D4 de [BL-LEC11-D2](especificacion-BL-LEC11-D2-apagado.md), que lo dejó como deuda. La opción C se
descartó entonces porque «no está probado aquí». Ya está probada (§3).
**Base contrastada:** `ec6c2055`.

## 1. Problema

Si el navegador deja de recibir una descarga (en pausa, o un móvil que pierde la red), la conexión sigue abierta hasta que el
navegador la cancele, la red la dé por perdida o ZascArr se reinicie.

- **Una serie en ZIP:** a los 5 minutos se libera el hueco para otra descarga, pero la conexión sigue abierta.
- **Un tebeo suelto:** no hay ningún límite. Cada descarga parada ocupa tres de los 1.024 archivos que ZascArr puede tener abiertos.

Gravedad baja: hacen falta cientos a la vez para que se note.

## 2. Qué cambia

1. El sistema cierra toda conexión que lleve **6 minutos** con datos por entregar y sin que el otro lado reciba nada
   (`TCP_USER_TIMEOUT` de Linux).
2. Al cerrarse, uvicorn avisa a la app, que termina la petición y cierra el archivo, como cuando el navegador cancela.
3. No cambia nada más: una descarga lenta que avanza sigue, y una conexión sin nada pendiente no cuenta.

**Mecanismo.** Un módulo nuevo, `zascarr/bucle.py`, con una subclase de `uvloop.Loop` que pone la opción en los sockets de
escucha al crear el servidor; las conexiones la heredan. Se activa cambiando un argumento del `CMD` del `Dockerfile`:
`--loop uvloop` pasa a `--loop zascarr.bucle:crear`. Uvicorn admite un bucle propio en esa opción, así que no se toca nada
interno suyo, y el resto del arranque queda igual.

Al arrancar, el registro anota el límite que el sistema ha aceptado. Si lo rechaza, ZascArr arranca igualmente y lo anota como
aviso.

**Por qué 6 minutos.** Uno más que el límite de la serie (`SIN_AVANCE`, 5 minutos), para que sea la app quien libere el hueco y
anote el motivo antes de que se cierre la conexión.

No hay textos nuevos, ajustes, migraciones ni dependencias.

## 3. Medido antes de proponerlo

2027-01-02, con la app real, conexiones que dejan de recibir y el límite reducido a 3 o 4 s:

| Caso | Sin límite | Con límite |
|---|---|---|
| 20 descargas paradas, uvloop y uvicorn 0.54.0 (los de `uv.lock`), a los 15 s | 20 conexiones y 41 archivos abiertos | 0 conexiones de descarga, 0 archivos de más |
| Lo mismo con el bucle de asyncio y uvicorn 0.58.0 | 20 conexiones | 0 |
| 5 paradas, por la red de Docker | siguen abiertas | cerradas antes de 6 s |
| 5 paradas, por el puerto publicado | siguen abiertas | cerradas antes de 6 s |
| Descarga lenta (unos 180 KB/s, 14 s) | sigue | sigue |
| Descarga rápida a la vez | completa | completa |
| Conexión abierta 10 s sin pedir nada | responde | responde |

En la primera fila, con límite, seguía abierta una conexión que no era de las paradas: la lenta, recién terminada la medición.

Con la línea de arranque real y el bucle propio: mismo registro, mismas direcciones de cliente y parada ordenada en 0,7 s.

**Sin medir:** la Pi, un móvil que pierde la wifi de verdad y el límite real de 6 minutos.

## 4. Pruebas

En `tests/test_conexion_parada.py`, salvo P5 y P6.

| # | Criterio | Antes del cambio |
|---|---|---|
| P1 | Con un servidor real y el límite reducido, una descarga parada se corta y su archivo queda cerrado | Rojo |
| P2 | Una descarga lenta que avanza durante más tiempo que el límite termina completa | Rojo (no existe el módulo) |
| P3 | Si el sistema rechaza la opción, el servidor arranca y queda un aviso | Rojo |
| P4 | El límite es mayor que `SIN_AVANCE` | Rojo |
| P5 | El `CMD` del `Dockerfile` usa `zascarr.bucle:crear` (`tests/test_apagado.py`) | Rojo |
| P6 | Imagen real: el registro de arranque dice que el sistema ha aceptado los 360 s (`scripts/ci_arranque_imagen.sh`) | Rojo |

Las pruebas que ya usan el `CMD` (registro de acceso y apagado) deben seguir pasando sin cambiarlas.

## 5. Riesgos y vuelta atrás

- **Afecta a todas las conexiones, no solo a las descargas.** Solo actúa si hay datos pendientes y nadie los recibe en 6
  minutos; en una página normal eso significa que el navegador ya no está.
- **Un tebeo en pausa más de 6 minutos se corta.** La ruta admite reanudar (`Range`), pero que lo haga depende del navegador.
  No está comprobado en un móvil. La serie en ZIP no se puede reanudar, igual que ahora.
- **Con un proxy inverso delante,** el límite actúa entre ZascArr y el proxy.
- **Vuelta atrás:** volver a `--loop uvloop`. No hay datos que deshacer.

Además se actualizan `especificacion-BL-LEC13.md` §5.6, `especificacion-BL-LEC11-D2-apagado.md` §4 y D4, y el backlog.

**Fuera de alcance:** un tope de descargas simultáneas. Con esto las paradas dejan de acumularse, que era el motivo para pedirlo.

**Antes de fusionar:** dictamen de SecOps sobre el SHA final, porque cambia el arranque y cierra un hallazgo suyo.

## 6. Decisiones del PO (aprobadas el 2027-01-02)

| # | Decisión | Aprobado |
|---|---|---|
| D1 | ¿Se hace ahora, en vez de seguir como deuda? | **Sí.** El motivo para aplazarlo era que no estaba probado |
| D2 | ¿Cuánto se espera? | **6 minutos**, uno más que el límite de la serie |
| D3 | ¿Se acepta que un tebeo en pausa más de 6 minutos se corte? | **Sí.** Sin eso, las descargas sueltas seguirían sin límite |
