# OPS4 — runbook de activación y rollback (borrador de preparación)

> **Estado: borrador, no aprobado. No ejecutar este runbook en producción.** OPS4
> sigue apagado (`OPS4_ACTUALIZACION_HABILITADA=false`) y su socket no debe
> activarse hasta que SecOps revise el SHA exacto, B4/B5/B6/B10 estén probados y
> el PO autorice expresamente la habilitación. Este documento describe el
> procedimiento previsto; no es una autorización.

## 1. Antes de empezar: puertas que deben estar cerradas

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
grep -E '^OPS4_ACTUALIZACION_HABILITADA=' /opt/zascarr/zascarr/.env || true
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
sudo systemctl start zascarr-actualizar.socket
# Petición de prueba firmada por el operador; debe rechazarse sin efectos.
```

8. Si la comprobación falla, parar el socket y volver al estado anterior. No
   encender la bandera para “ver si funciona”.

## 4. Habilitación de la UI (solo con autorización)

1. Anotar el SHA que se va a ejecutar y el SHA actual de la app.
2. Poner en el `.env` **solo** `OPS4_ACTUALIZACION_HABILITADA=true`; no cambiar
   otras variables en el mismo paso.
3. Recrear el servicio de la app y comprobar `/api/health` y `/estado`.
4. Comprobar que el botón aparece, que exige contraseña y confirmación, y que
   sin contraseña no se envía ninguna petición.
5. Hacer **una** actualización controlada con una rama/SHA autorizado y
   observar: solicitud aceptada, fase `reservada`, fases de `update.sh`,
   terminal `hecha`, healthcheck y `/estado`.
6. Verificar que un segundo intento durante la operación recibe “ocupada” y que
   no se ejecuta dos veces. No reintentar tras un resultado incierto.

## 4.1 Migración de unidades OPS4 (manual, solo VM/lab)

**Ejemplo histórico, no ejecutable como procedimiento:** no acredita la guarda
systemd efectiva y omite el manifiesto y origen admitidos que exige el prototipo
actual. No ejecutar `--si`; hace falta una nueva guía revisada para el SHA final.

El instalador deja `zascarr-migrar-ops4` en `sbin`, **sin unidad ni
activación**. No se ejecuta en la Pi hasta completar P1–P12 en VM y el
dictamen de SecOps.

Precondiciones: no hay intento B1 `aceptada`/`en_curso`, no hay unidades
`zascarr-actualizar*` activas ni trabajos, y el checkout está en el SHA
candidato.

```bash
export ZASCARR_REPO=/srv/zascarr
export ZASCARR_SHA_ORIGEN=$(git -C "$ZASCARR_REPO" rev-parse HEAD)
export ZASCARR_OPS_DIR=/var/lib/zascarr/ops
export ZASCARR_OPS4_DIR=/var/lib/zascarr/ops4
export ZASCARR_DATA_DIR=/var/lib/zascarr
export ZASCARR_BACKUP_DIR=/var/backups/zascarr/postgres
export ZASCARR_GRUPO=zascarr   # el grupo real de la instalación

sudo zascarr-migrar-ops4 --seco
# Revisar JSON: resultado seco, identidad, sin marcador ni registro.
sudo zascarr-migrar-ops4 --si
```

La salida incluye `id` e `identidad`; guardarlos. Si termina en `70/incierta`,
no reintentar: §5.2. Si `--seco` devuelve 65/75, corregir la causa antes de
seguir. El migrador no activa OPS4 ni toca `OPS4_ACTUALIZACION_HABILITADA`.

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

### 5.1 Reabrir la admisión tras una migración interrumpida

Si una migración dejó el marcador durable `ops4/admision-cerrada.json`, la
admisión sigue cerrada aunque no haya procesos vivos. **No retirar ni borrar el
marcador, tampoco con la herramienta, como recuperación automática de una
migración interrumpida.** La instalación puede estar mezclada y no existe aún
un procedimiento aprobado para ese caso. Conservar el estado y escalar; los
comandos siguientes solo describen la interfaz histórica, no autorizan su uso.

```bash
# Ruta por defecto: /var/lib/zascarr/ops4. Si instalaste con OPS4_DATA_DIR
# no estándar, exporta esa ruta (no hace falta ZASCARR_OPS_DIR):
#   ZASCARR_OPS4_DIR=<DATA_DIR>/ops4
sudo zascarr-reabrir-admision-ops4 --id <32-hex> --seco
sudo zascarr-reabrir-admision-ops4 --id <32-hex> --si
```

- El `id` se lee del marcador o del registro de la migración; es una
  salvaguarda contra errores, no una autorización. La autoridad es root.
- `--seco` valida y no retira el marcador; puede abrir/crear los cerrojos y
  ajustar su modo. `--si` está bloqueado y devuelve
  `70/rechazado/reapertura_no_disponible` tras validar usuario e ID.
- Códigos: `0` correcto, `64` uso, `65` marcador ausente/ajeno/corrupto,
  `69` cerrojo o admisión no acreditables, `70` resultado incierto, `75`
  ocupado, `77` falta root. Si `70`, no repetir a ciegas: revisar el estado.
- No actualiza, no restaura y no toca la app. No sustituye al reconciliador.

### 5.2 Registro de migración intermedio

Si `zascarr-migrar-ops4` falló o se interrumpió, el registro
`$OPS4/migracion.json` puede quedar en `cerrando`, `neutralizando`,
`sustituyendo`, `verificando`, `incierta` o `fallida`. **No se reintenta
automáticamente** y no se borra el registro.

**No hay un procedimiento de reparación aprobado.** Una interrupción durante
la sustitución puede dejar artefactos de distintas generaciones: reabrir D3,
archivar el registro y relanzar desde M0 no acredita ese estado. `--recuperar`
está desactivado; tampoco es una salida operativa.

No borrar, mover, archivar ni editar el registro o marcador como forma de
recuperación, ni ejecutar un reintento. Conservar evidencia y escalar para un
análisis con el operador y SecOps. Cualquier procedimiento futuro debe
acreditar la configuración efectiva, preservar la barrera y probarse en una
instalación mixta real antes de aprobarse.

## 6. Rollback

**Borrador histórico, no operativo:** no hay un procedimiento aprobado de
retirada o reinstalación tras una migración OPS4. La lista siguiente no resuelve
una instalación mixta y no debe ejecutarse como recuperación del prototipo.

1. Apagar la bandera (`OPS4_ACTUALIZACION_HABILITADA=false`) y recrear la app.
2. Parar el socket y esperar a que no haya unidades/jobs OPS4.
3. Si hay una reserva activa, intentar §5; no sustituirla a mano.
4. Restaurar la versión anterior del código/imagen y, si la actualización llegó
   a migrar, la copia de PostgreSQL correspondiente. Seguir el runbook de
   `rollback.sh` y sus comprobaciones.
5. Reinstalar/retirar OPS4 con el instalador, sin dejar unidades huérfanas.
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


## Requisitos de entorno para `--si` (actualización segura)

Antes de ejecutar `--si`, la unidad de root debe definir:

- **Nada sobre el origen.** Las versiones de origen admitidas son commits
  auditados listados en el código (`deploy/ops/origenes_ops4.py`,
  [especificación](especificacion-ops4-origenes-auditados.md)); el migrador
  reconstruye su generación con el perfil de este host y la compara con la
  instalada. Si no coincide ninguna, `65/origen_no_admitido`. La lista está
  vacía hasta que SecOps audite una generación. `ZASCARR_ORIGEN_ADMITIDO` se
  retiró: si está definida, el comando responde `64/entorno` sin hacer nada.
  `--origen` es solo un diagnóstico.
- `ZASCARR_MANIFIESTO` y `ZASCARR_MANIFIESTO_FIRMA`: rutas del manifiesto y de
  su firma SSH del PO, ambos de root `0600`. Sin ellos, `64/manifiesto`; firma
  no válida, `65/manifiesto` ([especificación](especificacion-ops4-firma-manifiesto.md)).
  `ZASCARR_MANIFIESTO_SHA256` se retiró: si está definida, `64/entorno`.
- El manifiesto fija el SHA candidato; si no coincide con el ejecutado, se
  rechaza.

OPS4 sigue deshabilitado: este runbook documenta el procedimiento, no autoriza
activarlo.


### Generar y publicar el manifiesto

1. En el host, con el checkout del SHA candidato limpio:
   `zascarr-migrar-ops4 --manifiesto > manifiesto.json` (el digest sale por
   stderr).
2. El PO comprueba que el `sha` del manifiesto es el SHA revisado y lo firma
   **en su equipo**, con su clave (la pública está en `deploy/ops/firma_ops4.py`):
   `ssh-keygen -Y sign -f ~/.ssh/zascarr_po -n zascarr-ops4-manifiesto manifiesto.json`.
   La clave privada nunca va a la Pi.
3. Copiar `manifiesto.json` y `manifiesto.json.sig` como root `0600` y exportar
   `ZASCARR_MANIFIESTO` y `ZASCARR_MANIFIESTO_FIRMA`.
4. `--si` comprueba la firma y después el SHA del manifiesto, el catálogo y el
   origen admitido antes de cerrar la admisión. Solo vale una firma de la clave
   del PO de `CLAVES_PO` (huella `SHA256:LMPROxaJ6a+YjxBm4RwjnRuzhqEG1U7vwBVeAKiqjL0`).
