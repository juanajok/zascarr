# OPS4 N3 — reconciliador manual de reservas activas (prototipo)

> **Estado:** prototipo local, **no desplegado**, **no es cierre N3** y no
> habilita la actualización. No se ha ejecutado una actualización real ni en la Pi; el reconciliador sí
> se probó en una VM con systemd real (sin socket). No sustituye al reconciliador completo de B1.5
> ([especificación](especificacion-ops4-cierre.md#L567-L620)): no clasifica
> efectos de código, imagen, servicio ni base de datos, y nunca escribe
> `hecha`.

## 1. Qué problema resuelve

Una reserva OPS4 puede quedar activa (`aceptada` o `en_curso`) sin que haya un
trabajo vivo: por ejemplo, tras una caída entre la reserva y el arranque, o
tras un arranque ambiguo. El auxiliar no la reemplaza por antigüedad y la app
no escribe el estado; sin una salida manual, la siguiente petición queda
bloqueada. Este comando da esa salida **a una persona**, no a un automatismo.

La clasificación es deliberadamente pobre y cerrada:

| Estado observado | Condición | Terminal |
|---|---|---|
| `aceptada` | más de 300 s desde `inicio_epoch` y marcas coherentes | `fallida` |
| `en_curso` | marcas de intento e invocación coherentes | `incierta` |

En ambos casos `fase=fin`, `resultado` igual al estado y
`codigo=reconciliada`. **Nunca `hecha`.** No decide si la actualización tuvo
efectos; solo deja el estado en una categoría honesta que ya no bloquea.

## 2. Comando fijo

```bash
sudo zascarr-reconciliar-reserva-ops4 --id <32-hex> --seco
sudo zascarr-reconciliar-reserva-ops4 --id <32-hex> --si
```

- Instalado por `scripts/instalar_actualizacion_ops4.sh` como
  `/usr/local/lib/zascarr/zascarr-reconciliar-reserva-ops4` (`0755`) y un
  enlace fijo `/usr/local/sbin/zascarr-reconciliar-reserva-ops4`. El
  instalador **no** crea unidad, socket ni temporizador: el comando no se
  ejecuta solo.
- `--id` es obligatorio y debe aparecer **una sola vez**; el estado debe
  contener exactamente ese `id`.
- `--seco` comprueba todo y muestra qué haría, sin consumir ni escribir estado. Puede crear los ficheros de cerrojo `0600` si faltan, porque necesita tomarlos para que la foto sea fiable.
- `--si` confirma la escritura. Son mutuamente excluyentes: exactamente uno es
  obligatorio. Sin ninguno o con los dos, sale `64`.
- No admite rutas ni texto libre. Los directorios salen de
  `ZASCARR_OPS_DIR`/`ZASCARR_OPS4_DIR` (deben ser absolutos) y el cerrojo de
  producción es `/run/zascarr-ops.lock`. `OPS_LOCK_FILE` solo se admite con
  `ZASCARR_PRUEBAS=1`, igual que en `_cerrojo.sh`.
- El `id` no lo pinta la UI. El operador lo lee del estado local
  (`.../ops/actualizar-status.json`) antes de invocar el comando.

## 3. Flujo y garantías

1. **Root, un id y un modo.** `geteuid()==0`, un único `--id` de 32
   hexadecimales minúsculas y exactamente uno de `--seco`/`--si`.
2. **Cerrojo de admisión.** Toma `ops4/admision.lock` (`flock` no bloqueante).
   Si otro auxiliar está admitiendo una petición, sale `75` sin escribir. Se
   libera en todas las salidas. **D3:** usa `permitir_cierre=True`; un marcador
   durable de migración no debe impedir la recuperación.
3. **Cerrojo de operaciones tomado, no solo sondeado.** Toma
   `/run/zascarr-ops.lock` con `flock` exclusivo no bloqueante y lo **mantiene
   hasta publicar el terminal**. Si está ocupado sale `75`; esto cierra la
   ventana frente a `update.sh`, `backup.sh`, `rollback.sh` y restauraciones.
4. **Primera foto de systemd, sin shell.** `systemctl` con argv fijo, `PATH`
   de confianza, `stdin` cerrado, plazo de 5 s y sin `shell=True`:
   - `list-units --all --plain --state=active,activating,deactivating,reloading
     --no-legend --no-pager 'zascarr-actualizar*'`. Se ignoran las filas del
     **socket** (`zascarr-actualizar.socket`): puede seguir activo porque la
     admisión ya impide que entre una reserva nueva. Cualquier otra unidad
     OPS4 viva bloquea; una instancia de `zascarr-actualizar-trabajo@` se
     informa como plantilla.
   - `list-jobs --no-legend --no-pager`. Solo bloquean los trabajos de
     unidades OPS4 (el del socket se ignora). Una línea que no encaje en
     `JOB UNIT TYPE STATE` es evidencia inválida (`69`), no se adivina.
5. **Estado estricto.** Usa `leer_estado_estricto` de B1 (sin enlaces, sin
   FIFO, tamaño y permisos comprobados, esquema v1/v2 validado). Exige lectura
   `OK`, estado `aceptada` o `en_curso`, el mismo `id` y un reloj coherente
   (`ahora >= inicio_epoch` y `ahora >= actualizado_epoch`).
6. **Marcas durables.** Abre `ops4/intentos` como directorio `0700` de root y
   exige:
   - `intentos/<id>` regular, `0600`, de root y **vacío**;
   - en `en_curso`, además una marca `intentos/inv-<32hex>` regular, `0600`,
     de root, con el contenido exacto `"<id>\n"`. Las marcas históricas de
     otras reservas se ignoran; una marca `inv-` malformada o un enlace es
     duda y bloquea.
7. **Edad.** Solo una `aceptada` con más de 300 s desde `inicio_epoch` es
   elegible. Una reserva más joven puede ser una admisión en curso.
8. **Consumo antes del terminal.** Abre `ops4/consumidos` (`0700`, root) y crea
   `autorizacion-<id>` (`O_EXCL`, `0600`, dos `fsync`) **antes** de escribir el
   terminal. Si ya existe, la valida como marca vacía `0600` de root
   (idempotente). Si no puede crearla o validarla, sale `69` sin terminal y
   deja el intento como está.
9. **Segunda foto de systemd.** Repite las dos consultas después del consumo y
   exige que sigan libres y que la foto normalizada sea **idéntica** a la
   primera. Si aparece una unidad/trabajo OPS4, sale `75`; si la evidencia no
   se puede interpretar, `69`. El consumo puede haber quedado creado: es
   idempotente y el intento sigue bloqueando el replay.
10. **CAS exacto bajo el cerrojo de publicación.** Llama a
    `publicar_terminal_condicional`, que vuelve a leer bajo el `flock` del
    directorio del estado, exige **igualdad exacta** con la instantánea
    observada y solo entonces calcula y publica el terminal:
    `fallida`/`reconciliada` o `incierta`/`reconciliada`, con
    `actualizado_epoch=ahora`, conservando `id`, `inicio_epoch` y los hashes.
    Si el estado cambió, no escribe y devuelve CAS fallido. La publicación
    atómica y las garantías de durabilidad son las del escritor B1.

El cerrojo de operaciones se libera al final; a partir de ahí puede empezar
otra operación, como es normal. La foto no promete quiescencia futura.

## 4. Salida JSON cerrada

Cada invocación operativa imprime **una línea JSON** en stdout, sin texto
libre, rutas ni salida de comandos. `--help` es la única salida de texto.

```json
{"codigo":0,"estado":"fallida","id":"<32-hex>","motivo":"ok","resultado":"hecho","version":1}
```

| Clave | Valores |
|---|---|
| `version` | `1` |
| `codigo` | `0`, `64`, `65`, `69`, `70`, `75`, `77` |
| `resultado` | `hecho`, `seco`, `rechazado`, `incierto` |
| `motivo` | `ok`, `root`, `confirmacion`, `uso`, `admision`, `cerrojo`, `unidad`, `plantilla`, `trabajos`, `foto`, `systemctl`, `estado_ausente`, `estado_invalido`, `estado_terminal`, `id_ajeno`, `reloj`, `edad`, `intento`, `invocacion`, `consumo`, `cas`, `publicacion`, `interno` |
| `id` | el `id` pedido o `null` |
| `estado` | terminal escrito, o el que se escribiría con `--seco`: `fallida`, `incierta` o `null` |

## 5. Códigos de salida

| Código | Significado | ¿Escribe? |
|---|---|---|
| `0` | Terminal publicado (`hecho`) o simulación correcta (`seco`). | Solo `--si` |
| `64` | Uso inválido: falta/sobra `--id`, formato incorrecto, falta o sobra `--seco`/`--si`, argumento desconocido o rutas no absolutas. | No |
| `65` | Datos no elegibles: estado ausente/inválido/terminal/ajeno, reloj incoherente, edad insuficiente, marca de intento o invocación inválida, CAS fallido. | No |
| `69` | Evidencia no disponible: systemctl falla o devuelve líneas malformadas, directorio de intentos/consumo no acreditable o consumo no confirmado. | No |
| `70` | Error interno o publicación durable incierta. `resultado=incierto` si pudo escribirse. | Incierto |
| `75` | Ocupado: admisión u operaciones tomadas, unidad/plantilla/trabajo OPS4 vivos, o la segunda foto ya no coincide. | No |
| `77` | No se ejecutó como root. | No |

`70` con `resultado=incierto` nunca se presenta como éxito: el operador debe
revisar el estado antes de repetir.

## 6. Lo que este prototipo no hace

- No arranca, para, recarga ni habilita unidades; no ejecuta
  `systemctl start/stop/daemon-reload`.
- No actualiza código, no ejecuta Git, Docker, migraciones, backups ni
  rollback.
- No borra ni crea las marcas de intento; solo lee las existentes. Crea o
  valida la marca de consumo, que es la que exige B1.5.
- No reconcilia un terminal existente, no lo cambia y no convierte `incierta`
  en `hecha`/`fallida`.
- No se invoca desde la app, el socket, un temporizador ni el arranque.

## 7. Límites

- **Una foto no demuestra quiescencia futura.** Entre la segunda foto y el
  CAS, o justo después de soltar el cerrojo, puede empezar otra operación. La
  comprobación no lee la bandera de UI de la app. El operador debe poner
  `OPS4_ACTUALIZACION_HABILITADA=false` antes; el socket puede estar activo
  porque la admisión bloquea reservas nuevas, pero una petición que ya esté
  dentro del auxiliar antes de tomar la admisión hace que el comando salga
  `75` (no se reconcilia a ciegas).
- **El cerrojo de operaciones solo protege mientras el proceso lo tiene.** Al
  soltarlo, un `update.sh` manual puede empezar. La ventana entre la segunda
  foto y el CAS queda cubierta por el cerrojo y el CAS del estado, no por una
  promesa de quiescencia.
- **El CAS solo coordina a escritores B1.** Un escritor que no respete el
  cerrojo del directorio podría competir; el protocolo no cubre hosts
  múltiples.
- **No distingue una actualización lenta de una huérfana.** Si systemd ya no
  ve la unidad pero el trabajo sigue haciendo efectos, el comando podría
  marcarla `fallida`/`incierta` mientras termina. El terminal es honesto
  (resultado desconocido o pre-efecto), pero no es un rollback.
- **Cualquier trabajo OPS4 bloquea**, aunque no sea de la unidad principal. Un
  trabajo de otra unidad no bloquea.
- **Systemctl se interpreta con formato estricto.** Una versión o un locale que
  imprima algo inesperado provoca `69`; no se intenta adivinar. Los pies
  conocidos (`0 loaded units listed.`, `No jobs running.`) se ignoran.
- **No prueba la quiescencia real de la Pi.** Las pruebas usan dobles; no se
  ejecutó systemd real en la VM del reconciliador; no se probó una actualización
  real. No es cierre N3 ni autoriza desplegar.

## 8. Pruebas

`tests/test_ops4_reconciliador_reserva.py` cubre, con dobles de systemd:

- foto de systemd: socket permitido, unidad/plantilla/trabajo OPS4, trabajos
  ajenos, pies conocidos, líneas malformadas, error de systemctl y ausencia de
  `shell`;
- cerrojos de admisión y operaciones: ocupados, liberados y **mantenidos**
  durante la publicación;
- estados: `aceptada` con edad >300 y con 300, `en_curso`, v1, terminal,
  ausente, corrupto, `id` ajeno y reloj invertido;
- marcas: `<id>` vacía, no vacía, modo incorrecto, ausente; `inv-...` con el
  id, con otro id y ausente;
- consumo: creado antes del terminal, idempotente, inválido, directorio ausente
  y fallo inyectado;
- doble foto: segunda unidad activa, segunda foto malformada y cuatro
  consultas en el camino correcto;
- CAS: cambio de estado entre lectura y publicación, publicación incierta y
  excepción;
- `--seco`: no escribe ni consume; `--si` y validación de argumentos;
- JSON cerrado y códigos `0/64/65/69/70/75/77`;
- que el comando no aparece en ninguna unidad de `deploy/systemd`.

`tests/test_ops4_escritor_estado.py` cubre el CAS
`publicar_terminal_condicional`: instantánea exacta, cambio de estado,
`fallida`/`incierta` con `reconciliada`, y rechazo de `hecha`, otros códigos,
id o inicio distintos. `tests/test_ops4_estado_actualizacion.py` comprueba que
la app acepta `reconciliada`. `tests/test_instalar_ops4.py` comprueba que el
instalador copia el comando, crea el enlace fijo, lo retira con `--quitar` y
que el comando instalado arranca sin unidad de systemd.

Verificación local: `pytest` de los ficheros afectados y `ruff` limpios.
**NOT RUN:** actualización real, Docker/PostgreSQL, Pi, instalación real y despliegue.
**VM:** systemd real (sin socket) para el reconciliador; ver §Evidencia VM.

## Evidencia VM (2026-11-26)

VM Debian 13 aislada, sin NIC, instalación real con `--sin-systemd`, systemd
real (sin socket) y estado `aceptada` sintético con su marca de intento:

- `--seco` devolvió `resultado=seco`, `estado=fallida`, código 0 y no escribió.
- `--si` devolvió `resultado=hecho` y el estado quedó `fallida/fin/reconciliada`.
- Con una unidad OPS4 viva, `--seco` devolvió 75 y no escribió.

La instalación usó `OPS4_DATA_DIR=/var/lib/ops4test`; el comando necesitó
`ZASCARR_OPS_DIR`/`ZASCARR_OPS4_DIR` explícitos porque el prototipo no fija la
ruta en un wrapper. **No se probó** una actualización real, Docker, PostgreSQL,
rollback ni la Pi. Sigue siendo un prototipo manual, no B1.5.
