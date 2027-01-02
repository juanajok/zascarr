# Especificación — BL-LEC11-D2: apagado ordenado con una descarga en curso

> **Estado: APROBADA por el PO el 2026-12-24** (D1–D4, con la recomendación). Fusionada en juanajok/zascarr#1599.
> **Enmienda del 2026-12-24 (H1 del dictamen de SecOps):** límite de archivos abiertos en §2.1, y P7–P8.
> **Base contrastada:** `origin/main` = `71ab00c6` (2026-12-24). **Tarjeta:** juanajok/zascarr#1589.
> **Origen:** hallazgo S2 del dictamen de BL-LEC11 y B2 del de BL-LEC13.

**Historia.** Como coleccionista, quiero que ZascArr se cierre bien al pararlo o actualizarlo aunque haya una descarga en
marcha, para no dejar trabajo a medias.

## 1. Qué pasa hoy (medido)

**La tarjeta decía que el plazo real son los 10 s de Docker. No es así: son 2 s.** `docker-entrypoint.sh` termina en
`exec runuser -u zascarr -- "$@"`. `runuser` se queda como padre de la app; al recibir la orden de parar se la pasa y,
2 s después, la mata. Ampliar los plazos de uvicorn y de Docker sin cambiar esto no sirve.

Imagen construida desde `71ab00c6` en un portátil amd64, con PostgreSQL real, 512 MB y `docker stop`. Descarga de una
serie con 400 MB, a 1 MB/s o con el cliente congelado:

| Entrada | Plazo de uvicorn | Plazo de Docker | Situación | Parada | ¿Cierre ordenado? |
|---|---|---|---|---|---|
| `runuser` (hoy) | ninguno | 10 s | en reposo | 2,3 s | sí, pero `runuser` espera 2 s de más |
| `runuser` (hoy) | ninguno | 10 s | descarga lenta | 2,3 s | **no: la mata `runuser`** |
| `setpriv` | ninguno | 10 s | en reposo | 0,4 s | sí |
| `setpriv` | ninguno | 10 s | descarga lenta | 10,4 s | **no: la mata Docker (137)** |
| `setpriv` | 5 s | 20 s | descarga lenta | 5,4 s | sí |
| `setpriv` | 5 s | 20 s | descarga en pausa | 5,4 s | sí |
| `setpriv` | 5 s | 20 s | en pausa y con el límite de BL-LEC13 vencido (B2; reducido a 3 s) | 5,4 s | sí |

«Cierre ordenado» = aparecen `zascarr.shutting_down` y `Application shutdown complete` en el registro. Es una medida por
caso, no una media. El cierre de la app, una vez cortadas las descargas, tardó unos 0,05 s.

**Trabajo de disco en un hilo** (copias, conversiones): con una tarea de fondo de 12 s en un hilo, el proceso terminó a los
0,4 s sin esperarla, igual hoy que con el cambio. uvicorn sale al acabar el cierre y no espera a los hilos. Este cambio
**no lo arregla ni lo empeora**. Recuperarse sigue dependiendo de cada operación; las asignaciones ya se reconcilian al
arrancar (ADR 0006). No se ha revisado aquí el resto.

**Sin medir:** la Pi, ARM64, el cierre con una importación o una actualización de la biblioteca reales en curso, y
`update.sh` completo.

## 2. Qué cambia

1. **`docker-entrypoint.sh`:** `setpriv` en lugar de `runuser`. Cambia de usuario y **se sustituye** por la app, sin padre
   que la mate. Ya está en la imagen (util-linux 2.41.5); no hay dependencia nueva.

   ```sh
   export HOME=/home/zascarr USER=zascarr LOGNAME=zascarr
   ulimit -Sn 1024 2>/dev/null || true
   exec setpriv --reuid zascarr --regid zascarr --init-groups -- "$@"
   ```

   Comparado dentro de la imagen con `no-new-privileges`: mismo usuario, grupos y `umask`, sin capacidades efectivas. Hay
   dos diferencias, y las dos se compensan. Sin el `export`, `HOME` queda en `/root` y faltan `USER` y `LOGNAME`. Y
   `runuser` dejaba en 1.024 el límite de archivos y conexiones abiertos (`nofile`, el blando), mientras que `setpriv`
   conserva el de Docker, que puede ser mucho mayor (H1 de SecOps): el arranque lo fija antes con `ulimit -Sn 1024`. Si
   Docker da un máximo menor, se queda el suyo y la app arranca igual.
   `--reset-env` **no** sirve: borraría la configuración que pasa Compose.
2. **`Dockerfile`:** el `CMD` añade `--timeout-graceful-shutdown 5`.
3. **`docker-compose.yml`:** el servicio `zascarr` añade `stop_grace_period: 20s`.

Los scripts que paran la app usan `docker compose stop` sin plazo propio, así que toman el de Compose. No se tocan.

## 3. Comportamiento

- **Sin descargas:** se apaga en cuanto cierra, sin esperar los 5 s.
- **Con una descarga o cualquier otra petición en curso:** tiene 5 s para acabar. Después se corta y la app se cierra. La
  descarga queda incompleta y hay que repetirla: es el mismo resultado que hoy, con más margen.
- **Si el cierre se atasca:** Docker mata el contenedor a los 20 s, como último recurso.
- **Registro:** uvicorn escribe `Cancel N running task(s), timeout graceful shutdown exceeded` como `ERROR`. Es lo esperado.
- **Primera actualización:** la versión que se para todavía es la antigua, con sus 2 s. El arreglo vale desde la siguiente.
- No hay textos nuevos, ajustes en `.env`, migraciones ni cambios en la biblioteca.

## 4. Parte opcional: cerrar la conexión de una descarga en pausa (B2)

Con §2, una conexión parada ya no impide apagar. Mientras ZascArr sigue en marcha, continúa abierta hasta que el navegador
cancele o la red la dé por perdida: unos 400 KB cada una y, como mucho, unas 12 por hora (cálculo de SecOps).

| Opción | A favor | En contra |
|---|---|---|
| **A. No hacer nada ahora** | Sin código; el coste es bajo y desaparece al cancelar o reiniciar | Sigue la deuda |
| B. Abortar el transporte desde fuera de `AuthMiddleware` | La cierra de verdad | ASGI no da acceso al transporte: obliga a usar partes internas de uvicorn, que pueden cambiar |
| C. Límite de la red en el sistema (`TCP_USER_TIMEOUT`) | Sin tocar uvicorn por dentro | Afecta a todas las conexiones y no está probado aquí |

**Recomendación: A.** Si se elige B o C, irá en una especificación propia con su prueba.

> **Actualizado el 2027-01-02:** el PO aprueba la opción C, ya probada. Ver
> [#1703](especificacion-1703-descarga-parada.md).

## 5. Pruebas

| # | Prueba | Qué demuestra |
|---|---|---|
| P1 | `test_apagado_la_app_no_queda_bajo_un_padre_que_la_mate` | El entrypoint acaba en `exec setpriv` con usuario, grupo y grupos, y no usa `runuser` |
| P2 | `test_apagado_conserva_el_entorno_del_usuario` | Fija `HOME`, `USER` y `LOGNAME`, y no usa `--reset-env` |
| P3 | `test_apagado_uvicorn_corta_antes_que_docker` | Los dos plazos existen y entre ambos quedan al menos 10 s |
| P4 | Imagen real, en `scripts/ci_arranque_imagen.sh` | Con una descarga lenta: cierre ordenado en el registro y código distinto de 137 |
| P5 | Imagen real, en el mismo script | En reposo se para en menos de 5 s; la app corre como `zascarr`, con `HOME` correcto y sin capacidades |
| P6 | Imagen real, en el mismo script | Con `PUID`/`PGID` distintos de 1000, la app corre con esos identificadores |
| P7 | `test_apagado_limita_los_archivos_abiertos_como_antes` | El entrypoint fija 1.024 antes de ceder el proceso y no impide arrancar si no puede |
| P8 | Imagen real, en el mismo script, con Docker a 65.536 | La app corre con 1.024 y el máximo de Docker no cambia |

P1–P3 y P7 van en `tests/test_apagado.py`. P4–P6 y P8 corren en la CI para amd64 y ARM64. `tests/test_entrypoint_umask.py` busca
`exec runuser`: se adapta sin perder lo que comprueba (la `umask` va antes).

**A mano en la Pi, tras desplegar y con permiso del PO:** M1, parar con una descarga en marcha y ver el cierre en el
registro; M2, comprobar que importar y mover archivos conserva dueño y permisos.

## 6. Riesgos y vuelta atrás

- **El cambio de usuario es sensible:** un error haría correr la app como root o sin acceso a los discos. Por eso P5 y P6
  lo comprueban en la imagen real y la PR **pide dictamen de SecOps sobre el SHA final**.
- **Una petición legítima de más de 5 s** se corta al parar. Hoy se corta a los 2 s.
- **Vuelta atrás:** revertir la PR. No hay datos que deshacer.

En la misma PR se actualizan los comentarios que nombran `runuser` (`Dockerfile`, `docker-compose.yml`), el backlog y
`especificacion-BL-LEC13.md` §5.6. Esta última debe decir que a los 5 minutos se libera el hueco pero la conexión puede
seguir abierta, y que una descarga de muy pocos KB/s sí puede cortarse (N5).

**Fuera de alcance:** esperar o proteger el trabajo en hilos al apagar, y limitar las descargas de números sueltos.

## 7. Decisiones del PO (aprobadas el 2026-12-24)

| # | Decisión | Aprobado |
|---|---|---|
| D1 | Cambiar `runuser` por `setpriv` en el arranque | **Sí.** Sin esto, lo demás no tiene efecto |
| D2 | Cuánto se espera a las descargas al parar | **5 s.** Una descarga grande no acabaría tampoco en 15 s, y alargaría cada actualización |
| D3 | Plazo de Docker | **20 s.** Con 10 s bastó en el portátil (5,4 s); el margen es para la Pi, sin medir |
| D4 | Conexiones de descargas en pausa (B2) | **Dejarlas como deuda** (opción A). Sustituida el 2027-01-02 por la C, en juanajok/zascarr#1703 |
