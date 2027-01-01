# OPS4 — runbook de activación y rollback (borrador de preparación)

> **Estado: borrador, no aprobado. No ejecutar este runbook en producción.** OPS4
> sigue apagado (`OPS4_ACTUALIZACION_HABILITADA=false`) y su socket no debe
> activarse hasta que SecOps revise el SHA exacto, B4/B5/B6/B10 estén probados y
> el PO autorice expresamente la habilitación. Este documento describe el
> procedimiento previsto; no es una autorización.

> **Revisado el 2026-12-04** con el [ADR 0030](../adr/0030-ops4-se-refresca-con-update.md)
> (OPS4 se refresca con `update.sh`, sin migrador) y con la
> [evidencia en VM de las puertas](ops4-evidencia-vm-dod-2026-12-04.md). Lo que
> se dice de cada puerta es el estado a esa fecha; la decisión de habilitar
> sigue siendo del PO.

## 1. Antes de empezar: puertas que deben estar cerradas

Estado a 2026-12-04, en VM con instalación real: B4, B5, B7 y N3 **PASS**;
el rollback (B10) **PASS** con el paso manual de §6; B6 mide las fases, pero un
fallo antes de efectos se publica como `incierta` (hallazgo H-1, decisión del
PO). Falta la Pi, la revisión SecOps de este runbook y del SHA final, y la
autorización.

- [ ] B4: actualización real en una VM desechable con Git, Docker, PostgreSQL,
      migraciones y healthcheck; una sola ejecución; sin intervención manual.
- [ ] B5: `update.sh` bajo la unidad con un repo del propietario correcto,
      `HOME`/`DOCKER_CONFIG` aislados y sin configuración de Git inyectable.
- [ ] B6: fases visibles y medidas; un fallo antes y después de efectos se
      distingue en el estado; `trap`/finalizador no deja un éxito falso.
- [ ] B7: `/estado` con la bandera encendida, textos cerrados y sin `id`/rutas.
- [ ] N3: identidad inmutable del trabajo, quiescencia, reconciliación y
      recuperación probadas con systemd real; no vale una foto de `systemctl`.
- [ ] B10: este runbook revisado por SecOps y por el operador; rollback probado
      en la misma VM.
- [ ] SecOps del **SHA final** que se va a desplegar, no de un SHA anterior.
- [ ] Autorización expresa del PO para habilitar la UI y arrancar el socket.

Si alguna casilla no está marcada, **detente**. No se habilita “para probar”.

## 2. Preflight (solo lectura)

Ejecutar como root en la Pi, sin cambiar la bandera ni arrancar el socket:

```bash
# Versión y estado del repo; debe ser el SHA autorizado y estar limpio.
git -C /opt/zascarr/zascarr rev-parse HEAD
git -C /opt/zascarr/zascarr status --porcelain

# La función debe seguir apagada.
grep -E '^OPS4_ACTUALIZACION_HABILITADA=' /opt/zascarr/.env || echo 'OPS4_ACTUALIZACION_HABILITADA no está en el .env (apagada por defecto)'
systemctl is-active zascarr-actualizar.socket 2>/dev/null || true
systemctl list-units --all 'zascarr-actualizar*' --no-legend

# Recursos y copias.
df -h / /var/backups/zascarr /var/lib/zascarr
docker info >/dev/null
docker compose -f /opt/zascarr/zascarr/docker-compose.yml ps

# Estado durable: no debe haber un intento activo huérfano.
sudo cat /var/lib/zascarr/ops/actualizar-status.json 2>/dev/null || echo 'sin estado'
```

Criterios de parada:

- SHA distinto del autorizado, árbol sucio, o unidad/socket activos sin una
  ventana aprobada.
- Estado `aceptada`/`en_curso`: no continuar; usar el procedimiento de
  recuperación de §5. **No borrar el fichero a mano ni sustituirlo por otro.**
- Poco espacio para copia + imagen + migración; Docker o PostgreSQL caídos.
- Reloj desincronizado o certificados caducados: la frescura del testigo y la
  firma dependen del reloj.

## 3. Instalación sin activar (ventana de mantenimiento)

> **Grupo propio para las claves.** Tras instalar, `sudo bash scripts/separar_grupo_ops.sh` pasa claves y sockets a `zascarr-ops`, rota
> las claves y reinicia ZascArr. Es una sola vez: los instaladores conservan ese grupo.

Una vez instalado, **`update.sh` refresca solo los ficheros de OPS4** en su
paso 10 (ADR 0030): copia lo que cambió y solo entonces recarga systemd y
reinicia el socket si estaba activo. No hay que reinstalar en cada versión.

1. Copia de seguridad verificada de PostgreSQL y del `.env` (fuera del repo).
2. Parar el socket si estuviera activo: `systemctl stop zascarr-actualizar.socket`.
3. Comprobar que no hay unidades ni trabajos OPS4 vivos. El instalador del
   prototipo aborta si los detecta; no forzarlo.
4. Instalar sin activar:

```bash
sudo bash /opt/zascarr/zascarr/scripts/instalar_actualizacion_ops4.sh --yes
```

5. Verificar que la bandera sigue en `false` y que el socket **no** está activo.
6. Verificar los ficheros y permisos: auxiliar, entrada, finalizador,
   reconciliador, unidades y clave `0440 root:grupo`. La app no debe poder
   escribir el estado ni la clave.
7. Arrancar el socket solo dentro de la ventana aprobada, con la UI aún
   apagada, y comprobar que una petición inválida no ejecuta nada:

```bash
sudo bash /opt/zascarr/zascarr/scripts/instalar_actualizacion_ops4.sh --yes --activar
# Petición SIN firma y mal formada: debe rechazarse sin efectos.
sudo python3 -I -c 'import socket; s = socket.socket(socket.AF_UNIX); s.settimeout(10); s.connect("/var/lib/zascarr/ops/actualizar.sock"); s.sendall(b"{\"prueba\": true}\n"); s.shutdown(socket.SHUT_WR); print(s.recv(4096))'
# Después: ninguna unidad zascarr-actualizar-trabajo@ arrancada y el estado sin cambios.
systemctl list-units --all --no-legend 'zascarr-actualizar-trabajo@*'
```

   **No leer ni copiar `actualizar.key`** para firmar una petición de prueba:
   quedaría en el historial o en `argv`. Para comprobar que se rechaza sin
   efectos basta una petición sin firma (revisión SecOps R2, 2026-12-04).

   `--activar` arranca el socket **sin** habilitarlo (D-3): tras un reinicio
   del equipo el socket no vuelve y hay que repetir este paso. Hacerlo
   persistente (`enable`) es una decisión aparte del PO.

8. Si la comprobación falla, parar el socket y volver al estado anterior. No
   encender la bandera para “ver si funciona”.

## 4. Habilitación de la UI (solo con autorización)

1. Anotar el SHA que se va a ejecutar y el SHA actual de la app.
2. Poner **solo** `OPS4_ACTUALIZACION_HABILITADA=true`, sin cambiar otras
   variables en el mismo paso y **sin abrir el `.env` con un editor**, que puede
   dejar copias de respaldo o temporales con `DB_PASSWORD`. El `.env` se escribe
   solo con `env_escribir` (ADR 0012; revisión SecOps R1, 2026-12-04):

```bash
sudo bash -c 'source /opt/zascarr/zascarr/scripts/_credenciales.sh && env_escribir /opt/zascarr/.env OPS4_ACTUALIZACION_HABILITADA true'
```

   Para apagarla, el mismo comando con `false`.
3. Recrear el servicio de la app y comprobar `/api/health` y `/estado`.
4. Comprobar que el botón aparece, que exige contraseña y confirmación, y que
   sin contraseña no se envía ninguna petición.
5. Hacer **una** actualización controlada y observar. La acción es fija:
   siempre `update.sh --rama main`; el operador no elige rama, autoriza el SHA
   de `main` que va a llegar (anotado en el paso 1) y comprueba que es el que
   queda (revisión SecOps R3). Observar: solicitud aceptada, fase `reservada`, fases de `update.sh`,
   terminal `hecha`, healthcheck y `/estado`.
6. Verificar que un segundo intento durante la operación recibe “ocupada” y que
   no se ejecuta dos veces. No reintentar tras un resultado incierto.

## 5. Recuperación de un intento huérfano

Solo si no hay unidad ni trabajo vivo y el operador ha confirmado la ventana:

```bash
# Si instalaste con OPS4_DATA_DIR no estándar, exporta las mismas rutas:
#   ZASCARR_OPS_DIR=<DATA_DIR>/ops ZASCARR_OPS4_DIR=<DATA_DIR>/ops4
sudo zascarr-reconciliar-reserva-ops4 --id <32-hex> --seco
# Revisar el JSON: resultado seco, motivo ok, estado propuesto.
sudo zascarr-reconciliar-reserva-ops4 --id <32-hex> --si
```

- `aceptada` se cierra como `fallida`; `en_curso` como `incierta`. **Nunca
  `hecha`.**
- Si devuelve `75` (unidad/job/cerrojo vivo), no insistir: investigar.
- Si devuelve `69` (evidencia insuficiente), no borrar marcas ni editar el JSON.
  Recoger evidencia y escalar.
- El reconciliador es una salida manual, no una prueba de que no hubo efectos.
- Cómo se reconoce: tras un corte con un trabajo a medias, el estado se queda
  en `en_curso` sin ninguna unidad viva, y la interfaz rechaza las peticiones
  nuevas con «Hay otra comprobación en curso; espera un momento.». Esperar no
  lo resuelve (hallazgo H-3): hace falta este procedimiento. Probado en VM el
  2026-12-04 con un corte de luz durante la construcción de la imagen.

## 6. Rollback

1. Apagar la bandera (`OPS4_ACTUALIZACION_HABILITADA=false`) y recrear la app.
2. Parar el socket y esperar a que no haya unidades/jobs OPS4.
3. Si hay una reserva activa, intentar §5; no sustituirla a mano.
4. Restaurar la versión anterior del código/imagen y, si la actualización llegó
   a migrar, la copia de PostgreSQL correspondiente. Seguir el runbook de
   `rollback.sh` y sus comprobaciones.
5. Realinear los auxiliares con el código restaurado: `rollback.sh` no lo
   hace (hallazgo H-4) y, si no, quedan instalados los de la versión nueva:

```bash
sudo bash /opt/zascarr/zascarr/scripts/instalar_actualizacion_ops4.sh --refrescar
sudo bash /opt/zascarr/zascarr/scripts/instalar_ops.sh --refrescar
```

   Comprobar el código de salida de los dos: `instalar_ops.sh --refrescar`
   tiene pendiente el mismo fallo que se corrigió en OPS4 (un fichero vacío si
   queda un marcador o se llena el disco; señalado por SecOps en la #1412).
   Después, abrir `/estado`: si un rollback cruza un cambio del contrato de
   estado (por ejemplo, el código `reconciliada`, que llegó en la #1394), la
   versión vieja puede no leerlo. En ese caso, **no habilitar** hasta
   reconciliar el estado con §5.

   Para retirar OPS4 del todo: `sudo bash
   /opt/zascarr/zascarr/scripts/instalar_actualizacion_ops4.sh --quitar
   --borrar-clave`. Funciona con el socket activo: lo para antes de comprobar y
   se niega si queda un trabajo vivo. Tras el rollback, Estado puede seguir
   mostrando la última actualización «hecha» hacia la versión deshecha; no es
   el código en marcha.
6. Verificar healthcheck, `/estado` y que la bandera y el socket están apagados.
7. No relanzar una entrada diferida que pudiera haber sobrevivido: comprobar
   unidades, jobs y estado antes de dar el rollback por terminado.

## 7. Evidencia que debe quedar registrada

- SHA instalado antes y después; salida de `/api/health` y `/estado`.
- Estado durable antes/después (sin `id` ni secretos en el registro público).
- Fases observadas y duración; copia y su verificación.
- Resultado del reconciliador, si se usó, y motivo.
- Cualquier desviación del runbook; no ocultar un resultado incierto.

## 8. Lo que este runbook no autoriza

No sustituye la revisión de seguridad, la autorización del PO, la validación en
la Pi ni las pruebas de B4/B5/B6. No se debe usar para habilitar OPS4 hoy.
