# Especificación propuesta — cierre durable de la admisión OPS4 (D3)

> **Estado: borrador corregido tras revisión de seguridad, pendiente de
> aprobación humana y del dictamen formal de SecOps. No implementa, no habilita
> y no despliega.** Primer incremento de la [migración
> segura](ops4-migracion-segura.md), decisión D3 de
> [la ficha de decisiones](ops4-migracion-decisiones.md). No sustituye al
> cerrojo de operaciones ni al contrato B1.

## 1. Problema

`deploy/ops/admision_ops4.py` toma un `flock` que se libera al cerrar el
descriptor; no sobrevive a un reinicio. El auxiliar no lee ningún cierre
persistido. Tras una caída durante una migración, una petición nueva podría
admitirse con la instalación a medio migrar.

## 2. Alcance

Incluye el marcador durable, su lectura estricta, su integración en
`tomar_admision` y la herramienta de reapertura. Excluye el ejecutor de la
migración, la neutralización de unidades, el socket, la UI, el registro D5 y
cualquier cambio en B1. Sin dependencias nuevas ni base de datos.

## 3. Contrato del marcador

- **Ubicación y anclaje.** `admision-cerrada.json` en el directorio `ops4`,
  abierto y acreditado como directorio (`O_DIRECTORY`, sin enlaces). Las
  funciones reciben el descriptor del directorio (`dir_fd`), no una ruta
  reconstruida desde `Path(bytes)`; así la comprobación y la apertura quedan
  ancladas al mismo objeto.
- **Propietario y modo.** `root:root`, `0600`, fichero regular, abierto con
  `O_NOFOLLOW | O_NONBLOCK`. Enlace, FIFO, directorio o dispositivo es error.
  Los valores esperados son parámetros con defecto de producción
  (`uid_esperado=0`, `modo_esperado=0o600`) para que las pruebas puedan usar el
  uid del runner sin privilegios.
- **Tamaño.** Máximo 4096 bytes. Se lee como mucho `MAX+1`; `fstat` antes y
  después y comparación de tamaño, `mtime_ns` y `ctime_ns`. No se trunca.
- **Esquema.** JSON UTF-8, raíz objeto, **sin claves duplicadas**, `allow_nan`
  desactivado. Exactamente: `version` (entero 1), `id` (32 hex minúsculas,
  `\Z`), `fase` (`"cerrada"`), `epoch` (`type is int`, `0 <= x < 2**63`),
  `motivo` (`"migracion"`). Claves extra, tipos distintos o valores fuera del
  conjunto son error. `epoch` es informativo; no se usa para decidir.
- **Escritura.** `escribir_cierre_durable(dir_fd, id_, epoch, *, uid=0,
  gid=0, fsync=os.fsync, replace=os.replace) -> ResultadoCierre`. Solo la
  migración, con el `flock` de admisión y el de operaciones tomados: si ya
  existe un marcador, falla `INVALIDO` y no lo sobrescribe; temporal `O_EXCL`
  de nombre aleatorio en el mismo directorio, `fchmod 0600`, `fchown(uid,gid)`,
  `fsync` del fichero, `replace`, `fsync` del directorio, y limpieza del
  temporal en todas las salidas. Un fallo antes del `replace` es `INVALIDO`; un
  fallo del `fsync` del directorio después es `INCIERTO` (el marcador existe, su
  durabilidad no está probada). `INCIERTO` mantiene el cierre y no autoriza
  continuar.
- **Lectura.** `leer_cierre_durable(dir_fd, uid_esperado=0, gid_esperado=0,
  modo_esperado=0o600)` devuelve los datos o `None`. Cualquier anomalía se
  eleva; nunca se interpreta como «sin cierre».
- **Retirada.** `retirar_cierre_durable(dir_fd, id_esperado, *, uid_esperado=0,
  gid_esperado=0, modo_esperado=0o600, fsync=os.fsync) -> ResultadoCierre`.
  **Precondición:** el llamador (la CLI de D3b) toma el `flock` de admisión con
  `permitir_cierre=True` y el de operaciones y los mantiene. La función verifica
  tipo, dueño, modo, `id`, `dev:ino` y contenido **bajo esos cerrojos**, y solo
  entonces hace `unlink` y `fsync` del directorio. No los toma por sí sola
  porque solo recibe el `dir_fd`; sin el llamador, la ventana entre verificar y
  borrar no está cubierta y esa parte no está implementada en D3. `INVALIDO` si el `id`
  no coincide, el marcador no existe o la evidencia no cuadra; `INCIERTO` si el
  `unlink` ocurrió pero falló el `fsync` del directorio.

## 4. Integración y orden

`tomar_admision(ruta, *, permitir_cierre=False, uid_esperado=0,
gid_esperado=0, modo_esperado=0o600)`:

1. Abre el directorio y acredita que es un directorio absoluto; el fichero del
   `flock` debe llamarse `admision.lock`.
2. Abre y toma el `flock` como hoy.
3. **Con el `flock` tomado**, lee el marcador. Si hay cierre válido y
   `permitir_cierre` es falso, libera el `flock` y lanza `AdmisionCerradaError`.
   Si el marcador es inválido, libera y eleva. Así la lectura queda
   linealizada con la escritura de la migración, que también ocurre bajo el
   `flock`; no hay ventana entre comprobar y admitir.
4. Sin cierre, devuelve el descriptor como hoy.

`permitir_cierre=True` es solo para las dos herramientas de operador, ambas
root: el reconciliador manual y la reapertura de D3b. Es la vía de recuperación
y debe poder operar con el cierre presente. En ese
modo **no se valida el marcador** (se ignora); es una decisión deliberada para
que un marcador corrupto no bloquee la recuperación, y está limitada a root. El
auxiliar usa el defecto y no puede admitir con el marcador. La app no cambia y
no lee el marcador.

Mapeo de salida, con cambios explícitos en ambos módulos:

- El auxiliar envuelve `tomar_admision` en un `except AdmisionCerradaError` **antes**
  del `except Exception` que hoy devuelve `no_disponible`; devuelve
  `operacion_en_curso` (ya existe en el protocolo v4 y la app lo pinta como
  ocupado). No se añade un código nuevo.
- El reconciliador pasa `permitir_cierre=True` en su llamada de admisión (es la
  herramienta de recuperación) y, si aun así recibe `AdmisionCerradaError`, devuelve
  `75`/`OCUPADO` con el motivo existente `ADMISION`. No se inventa
  `admision_cerrada` en el vocabulario del protocolo.
- La app no cambia y no lee el marcador; por tanto, un cierre durable se
  presenta como «operación en curso», no como un aviso específico de migración.

## 5. Reapertura

Tras una caída, el marcador puede quedar con la migración a medias. La
reapertura es una operación humana, root, separada de la migración:

```
zascarr-reabrir-admision-ops4 --id <32-hex> --seco
zascarr-reabrir-admision-ops4 --id <32-hex> --si
```

En este incremento no existe el registro D5. El operador lee el `id` del propio
marcador (o de la salida de la migración, si la conserva) y lo teclea: el `id`
es una **salvaguarda contra errores del operador**, no una autorización. La
autoridad es root; D5 aportará la fuente independiente cuando exista. `--seco`
valida y muestra; `--si` retira con el `fsync` del directorio. Si el `id` no
coincide, no retira y falla cerrado. La herramienta no inicia sesión, no
actualiza y no reabre sin el `--si` explícito.

## 6. Requisitos y pruebas

Sin systemd, Docker ni red; directorios temporales, descriptores reales y
puntos de inyección para `fsync`/`rename`. Se escriben antes de implementar y
deben fallar por la razón esperada.

| ID | Prueba | Resultado |
|---|---|---|
| T1 | `test_sin_marcador_admite_como_hoy` (regresión) | Toma el `flock`; comportamiento actual |
| T2 | `test_marcador_valido_con_flock_tomado_impide_admitir` | Libera el `flock`, lanza; no crea intento ni unidad |
| T3 | `test_marcador_malformado_claves_extra_duplicadas_o_tipos_bloquea` | Eleva; no se ignora |
| T4 | `test_marcador_enlace_fifo_modo_dueno_o_directorio_bloquea` | Eleva en cada caso; el FIFO no cuelga (`O_NONBLOCK`) |
| T5 | `test_marcador_demasiado_grande_o_cambiado_durante_la_lectura_bloquea` | Eleva; sin truncar |
| T6 | `test_escritura_devuelve_invalido_antes_del_rename_e_incierto_despues` | Con `fsync`/`replace` inyectados; sin marcador antes, completo e incierto después; no sobrescribe uno existente |
| T7 | `test_retirada_exige_id_del_operador_y_fsync_del_directorio` | No retira con otro id; deja rastro durable |
| T8 | `test_auxiliar_con_marcador_real_rechaza_sin_subproceso` | Marcador real en directorio temporal; la costura de admisión del auxiliar devuelve `operacion_en_curso`; no crea intento ni lanza unidad (la costura se prueba con `_procesar_b2`; `main` no se ejecuta) |
| T9 | `test_reconciliador_mapea_cierre_a_75` | `tomar_admision` con `permitir_cierre=True` opera; sin él lanza; el cableado del reconciliador pasa `True` y mapea a 75 si aun así recibe el cierre |
| T10 | `test_sin_secretos_en_marcador_salida_ni_errores` | Solo campos cerrados |
| T11 | `test_reapertura_tras_caida_simulada` y `test_seco_no_retira_y_si_retira` | Proceso nuevo ve el marcador; `--si` con id correcto reabre |
| T12 | `test_restauracion_de_imagen_con_marcador_queda_cerrada` | Simulación de copia del directorio (no una restauración real): el marcador revive, sigue cerrando y solo se reabre con el `id` |

## 7. Criterios de aceptación

- **AC-1.** Las 24 pruebas de D3/D3b (T1–T12, regresiones y CLI) pasan; las 624 pruebas
  OPS4 e instalador siguen verdes. T12 simula una copia del directorio, no una
  restauración real de imagen.
- **AC-2.** El marcador se comprueba con el `flock` tomado; no hay ventana
  entre lectura y admisión.
- **AC-3.** Un marcador inválido no se trata como ausencia y no se repara solo.
- **AC-4.** El cambio se limita a `deploy/ops/admision_ops4.py`,
  `deploy/ops/zascarr_actualizar_aux.py`,
  `deploy/ops/reconciliador_reserva_ops4.py`, las funciones de escritura, lectura y retirada, la CLI de reapertura y su
  entrada en el instalador (`scripts/instalar_actualizacion_ops4.sh` para
  copiarla y retirarla), sus pruebas y la documentación
  (`ops4-b2a-reserva.md`, `ops4-n3-reconciliador-reserva.md`,
  `ops4-migracion-segura.md` y `ops4-migracion-decisiones.md`). No toca la app,
  B1, las unidades ni Compose.
- **AC-5.** No se ejecuta en la Pi ni se habilita OPS4; las pruebas son locales.

## 8. Límites

El marcador es una barrera de disponibilidad, no de integridad: un root que lo
borre queda fuera del modelo. No sustituye al cerrojo de operaciones ni
demuestra que la migración terminó. El auxiliar sondea el cerrojo de
operaciones y lo libera antes de escribir la reserva; por eso la barrera real
frente a una petición nueva es el `flock` de admisión, no el sondeo. Una
restauración de imagen completa puede revivir el marcador; el procedimiento de
recuperación debe exigir la reapertura con `id` y documentar que la app no
distingue un cierre durable de un auxiliar en curso. Un marcador corrupto que
impide leer y retirar solo se resuelve con la eliminación manual por root,
registrada como recuperación excepcional; D5 deberá aportar una vía con
evidencia. La revisión formal de
SecOps sobre el SHA final es obligatoria antes de fusionar.
