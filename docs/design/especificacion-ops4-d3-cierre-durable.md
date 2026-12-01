# Especificación propuesta — cierre durable de la admisión OPS4 (D3)

> **Estado: borrador, pendiente de revisión de SecOps y aprobación humana. No
> implementa, no habilita y no despliega.** Es el primer incremento de la
> [migración segura](ops4-migracion-segura.md), decisión D3 de
> [la ficha de decisiones](ops4-migracion-decisiones.md). No sustituye al
> cerrojo de operaciones ni al contrato B1.

## 1. Problema

`deploy/ops/admision_ops4.py` toma un `flock` que se libera al cerrar el
descriptor. No sobrevive a un reinicio ni a la muerte del proceso. El auxiliar
consulta ese `flock` y el de operaciones, pero no un cierre persistido. Por
tanto, tras una caída durante una migración, una petición nueva podría ser
admitida aunque la instalación esté a medio migrar. El invariante I2/I8 del
contrato no se sostiene sin un marcador durable.

## 2. Alcance

Incluye: el marcador durable, su lectura estricta, su integración en
`tomar_admision` y la prueba de que el auxiliar y el reconciliador lo respetan.
Excluye: el ejecutor de la migración, la neutralización de unidades, el socket,
la UI, el registro de migración y cualquier cambio en B1. No añade dependencias
ni toca la base de datos.

## 3. Contrato del marcador

- **Ruta.** `admision-cerrada.json` en el mismo directorio que `admision.lock`
  (`ops4/`). La ruta se deriva del directorio del cerrojo; no se acepta una ruta
  libre desde la petición.
- **Propietario y modo.** `root:root`, `0600`, fichero regular. Se abre con
  `O_NOFOLLOW`; un enlace, FIFO, directorio o dispositivo es error.
- **Tamaño.** Máximo 4096 bytes; un fichero mayor es error, no se trunca.
- **Esquema.** JSON UTF-8 con exactamente estas claves:
  `{"version":1,"id":"<32 hex minúsculas>","fase":"cerrada","epoch":<entero no negativo>,"motivo":"migracion"}`.
  Claves extra, tipos distintos, `version` distinta de 1, `fase` distinta de
  `cerrada` o `motivo` distinto de `migracion` son error.
- **Escritura.** Solo la migración, bajo el cerrojo de operaciones y el de
  admisión: temporal en el mismo directorio, `0600`, `fsync` del fichero,
  `rename`, `fsync` del directorio. Cualquier fallo se eleva; no se publica un
  marcador parcial.
- **Lectura.** `leer_cierre_durable(ruta)` devuelve los datos validados o
  `None`. Cualquier anomalía (permiso, dueño, tamaño, JSON, esquema, enlace)
  **se eleva**; no se interpreta como «sin cierre».
- **Reapertura.** Solo la migración, con el `id` del marcador y bajo el cerrojo
  de operaciones, puede retirarlo; si el `id` no coincide, no se retira y se
  falla cerrado. El auxiliar, el reconciliador y la app nunca lo retiran.
- **No es un cerrojo.** El marcador no excluye por sí solo; la exclusión sigue
  siendo el `flock` de operaciones. El marcador solo impide admitir mientras la
  migración está en curso.

## 4. Integración

`tomar_admision(ruta)` deriva `ruta_cierre = Path(ruta).parent /
"admision-cerrada.json"` y, **antes** de abrir el `flock`, llama a
`leer_cierre_durable`. Si hay cierre válido, lanza `AdmisionCerrada` (excepción
propia); no abre el `flock`, no escribe y no consume autorización. Un marcador inválido se propaga como error, también sin
abrir el `flock`.

El auxiliar y el reconciliador capturan `AdmisionCerrada` y la traducen a su salida cerrada. Se
propone un motivo nuevo `admision_cerrada` y el código `75` (ocupado), sin
cambiar los códigos existentes; la alternativa es reutilizar `admision` y
perder precisión. La decisión de motivo corresponde a SecOps. La app no cambia:
no lee el marcador.

Compatibilidad: las llamadas actuales a `tomar_admision(ruta)` siguen
funcionando; el comportamiento nuevo solo aparece si existe el marcador. Las
pruebas que usan un directorio temporal no necesitan cambios, salvo las que
simulan un cierre.

## 5. Requisitos verificables

- **FR-1.** Sin marcador, `tomar_admision` se comporta igual que hoy.
- **FR-2.** Con marcador válido, no se abre el `flock` ni se escribe nada.
- **FR-3.** Un marcador malformado, con claves extra, dueño/modo incorrectos,
  enlace, FIFO o tamaño excesivo **bloquea** con error; nunca se ignora.
- **FR-4.** La escritura es atómica: un fallo antes del `rename` deja el estado
  anterior (o ninguno), nunca un JSON parcial; un fallo después del `rename`
  deja el marcador completo.
- **FR-5.** La reapertura solo elimina el marcador si el `id` coincide; un `id`
  distinto deja el marcador y falla cerrado.
- **FR-6.** El auxiliar y el reconciliador rechazan la admisión con el marcador
  válido sin lanzar subprocesos ni escribir estado.
- **FR-7.** El marcador no contiene secretos ni rutas del host; la salida solo
  incluye el motivo cerrado.
- **FR-8.** Tras retirar el marcador, la admisión vuelve a funcionar.

## 6. Pruebas propuestas (TDD)

Sin systemd, Docker ni red; directorios temporales y dobles. Se escriben antes
de la implementación y deben fallar por la razón esperada.

| ID | Prueba | Resultado |
|---|---|---|
| T1 | `test_sin_marcador_admite_como_hoy` | Toma el `flock`; comportamiento actual |
| T2 | `test_marcador_valido_impide_admision_sin_flock` | Error/cierre; el `flock` no se abre |
| T3 | `test_marcador_malformado_o_claves_extra_bloquea` | Error; no se ignora |
| T4 | `test_marcador_enlace_fifo_modo_o_dueno_incorrecto_bloquea` | Error en cada caso |
| T5 | `test_marcador_demasiado_grande_bloquea` | Error sin leer el resto |
| T6 | `test_escritura_atomica_fallo_antes_y_despues_del_rename` | Sin JSON parcial; completo tras rename |
| T7 | `test_reapertura_exige_id_coincidente` | No retira con otro id; falla cerrado |
| T8 | `test_auxiliar_rechaza_con_marcador_sin_subproceso` | No lanza unidad ni escribe estado |
| T9 | `test_reconciliador_rechaza_con_marcador` | Mismo motivo/código |
| T10 | `test_sin_secretos_en_marcador_ni_salida` | Solo campos cerrados |

## 7. Criterios de aceptación

- **AC-1.** Las diez pruebas pasan y las existentes de admisión, auxiliar y
  reconciliador siguen verdes.
- **AC-2.** Un marcador presente tras un reinicio simulado (proceso nuevo)
  impide admitir; retirarlo con el `id` correcto lo permite.
- **AC-3.** Un marcador inválido no se trata como ausencia y no se repara solo.
- **AC-4.** El cambio se limita a `deploy/ops/admision_ops4.py`,
  `deploy/ops/zascarr_actualizar_aux.py`,
  `deploy/ops/reconciliador_reserva_ops4.py`, sus pruebas y la documentación;
  no toca la app, B1, el instalador, las unidades ni Compose.
- **AC-5.** No se ejecuta en la Pi ni se habilita OPS4; las pruebas son locales.

## 8. Seguridad y límites

El marcador es una barrera de disponibilidad, no de integridad: un escritor con
root que lo borre queda fuera del modelo. No sustituye al cerrojo de
operaciones ni demuestra que la migración terminase. La lectura estricta y el
fallo cerrado evitan que un fichero corrupto reabra la admisión. La revisión de
SecOps debe dictaminar el SHA final antes de fusionar; este documento no
autoriza la fusión ni la habilitación.
