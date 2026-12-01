# Decisiones abiertas de la migración OPS4 (#443)

> **Estado: propuesta para decisión del PO y de SecOps. No implementa, no
> habilita y no despliega.** Acompaña al [contrato de migración
> segura](ops4-migracion-segura.md). Cada decisión cita la evidencia
> disponible; ninguna se presenta como acordada.

## Cómo leer esta ficha

- **Decide PO**: alcance y experiencia de producto.
- **Decide SecOps**: frontera de privilegios, integridad y recuperación.
- **Decide ingeniería**: detalles internos sin impacto de producto ni de
  seguridad, una vez fijadas las anteriores.
- En todas, la opción recomendada es una propuesta, no una decisión tomada.

## D1 — Unidad fija heredada: retirar, sustituir o conservar como shim

**Evidencia.** `deploy/systemd/zascarr-actualizar.service` no tiene `[Install]`
y su `ExecStart` invoca la entrada sin argumento; la entrada exige ID, esquema,
estado y fase `aceptada` e inicio <300 s
(`deploy/ops/zascarr_actualizar_entrada.py`). El estado B1 usa el literal
`unidad = zascarr-actualizar.service`
(`deploy/ops/escritor_estado_actualizar_ops4.py`). El instalador normal copia la
unidad fija y la plantilla de trabajo; `--quitar` retira ambas.

**Opciones.**

1. Retirar la unidad fija y cambiar el contrato B1 (`unidad` y sus lectores).
2. Sustituirla por un *shim* con el mismo nombre que falle cerrado.
3. Conservarla como está —ya falla cerrada con la entrada nueva— y hacer que la
   migración detecte una generación antigua que ejecute `update.sh`.

**Recomendación:** opción 3, con verificación de identidad en M4/M6. Conserva
el contrato B1 y el nombre lógico; la migración reemplaza solo una generación
antigua que no sea el shim. Decide PO el nombre visible; SecOps valida que
«falla cerrada» es cierto para la generación instalada.

## D2 — Tupla de identidad y generación

**Evidencia.** Hoy no hay identificador de instalación ni de generación en el
protocolo v4, en el estado B1 ni en el instalador. `unidad` es lógico; los SHA
de B1 (`head0`, `sha_destino`, `sha_actual`) son del intento de actualización,
no de los artefactos instalados.

**Opciones.** (a) HEAD del repositorio + hashes de unidad, entrada, auxiliar y
módulos + rutas + esquema/ID del estado; (b) solo hashes de artefactos; (c) solo
HEAD. La opción (a) es la única que detecta una unidad editada a mano.

**Recomendación:** (a), publicada en el registro de migración y comparada en M0,
M3 y M6. Decide SecOps qué se considera frontera de confianza.

## D3 — Cierre durable de la admisión

**Evidencia.** `deploy/ops/admision_ops4.py` usa un `flock` que se libera al
cerrar el descriptor; no sobrevive a un reinicio. El auxiliar consulta el
`flock`, no un marcador persistido. Sin este mecanismo, I2/I8 no se sostienen
tras una caída.

**Opciones.** (a) Marcador `ops4/admision-cerrada.json` con ID, época y fase,
escrito de forma atómica con `fsync`, leído por el auxiliar **con el `flock` de
admisión ya tomado** (no antes), y borrado solo al reabrir; (b) confiar en el
`flock` y aceptar que un reinicio reabre la admisión; (c) un estado en la base
de datos (descartado: la migración ocurre antes de la app y no debe depender de
Postgres).

**Recomendación:** (a), con prueba de reinicio y de lectura por el auxiliar.
Decide SecOps; cambia el auxiliar y, por tanto, exige su revisión del SHA final.

## D4 — Sustitución: generación conmutada o ficheros con activadores parados

**Evidencia.** La sustitución por fichero no es atómica como conjunto. Con el
socket detenido y el cerrojo de operaciones tomado, un `start` que respeta el
protocolo sale antes de escribir; un escritor externo queda fuera del modelo.
No existe hoy un directorio de generaciones.

**Opciones.** (a) Directorio de generación y conmutación de ruta/unidad;
(b) ficheros con activadores detenidos y verificación por hash; (c) ambas.

**Recomendación:** (b) para el primer incremento, por simplicidad en la Pi, con
la puerta de (a) si la prueba de no-mezcla falla. Decide PO el coste; SecOps la
garantía.

## D5 — Registro de la migración

**Evidencia.** El esquema B1 solo admite `aceptada`, `en_curso`, `hecha`,
`fallida` e `incierta`; `publicar_terminal_condicional` solo escribe
`fallida`/`incierta` con `reconciliada`. No existe `migrada`.

**Opciones.** (a) Registro separado `ops4/migracion.json` con esquema, escritor
y CAS propios; (b) extender B1 con un estado de migración; (c) reutilizar
`actualizar-status.json` con un estado nuevo (rompe lectores y auxiliar).

**Recomendación:** (a). El intento B1 existente debe quedar terminal o
reconciliado antes de M7; la migración no escribe `migrada` en B1. Decide
SecOps el formato y la ruta.

## D6 — Reconciliación tras `incierta`

**Evidencia.** B1.5 y el reconciliador n3 ya cierran una reserva de
actualización con intervención manual, sin escribir `hecha`. La migración es
otra operación y no está cubierta por ese comando.

**Opciones.** (a) Comando manual específico de migración, root, `--seco`/`--si`,
con evidencia y sin éxito automático; (b) extender el reconciliador n3;
(c) reanudación automática (descartada: ambigüedad no es éxito).

**Recomendación:** (a), separado de B1.5, y dejar constancia de qué intento B1
queda. Decide SecOps.

## D7 — Orden del refresco del auxiliar y comprobación de restauración

**Evidencia.** B3.2 ya decide que el refresco del auxiliar va en unidad fija
separada, tras la app sana, y que un fallo es aviso, no fallo de la
actualización. La migración no lo cita.

**Opciones.** (a) Reutilizar el orden de B3.2; (b) refrescar antes de la app;
(c) no refrescar en la migración.

**Recomendación:** (a). Decide PO si un fallo de refresco debe impedir la
reapertura; hoy B3.2 dice aviso.

## D8 — Invocación y códigos

**Evidencia.** La entrada usa 76 para reserva no vigente; las unidades mapean
76 a `fallida` y el resto a `incierta`. El reconciliador usa 65 como `DATOS`.
Hay tres vocabularios: salida del comando, `codigo` del registro y protocolo v4.

**Opciones.** (a) Unidad fija `zascarr-migrar-ops4.service`, sin `[Install]`,
invocada por el operador, con `ExecStopPost` propio y tabla de códigos;
(b) script directo por terminal; (c) reutilizar la unidad de actualización.

**Recomendación:** (a), con tabla explícita y prueba del mapeo. Decide SecOps;
la unidad no se activa al boot ni desde la app.

## Resumen para decidir

| ID | Decide | Recomendación |
|---|---|---|
| D1 | PO + SecOps | Conservar la unidad fija como shim y detectar generaciones antiguas |
| D2 | SecOps | HEAD + hashes de artefactos + rutas + estado |
| D3 | SecOps | Marcador durable leído por el auxiliar con el `flock` tomado |
| D4 | PO + SecOps | Ficheros con activadores detenidos; generación si falla la prueba |
| D5 | SecOps | Registro `ops4/migracion.json` separado de B1 |
| D6 | SecOps | Comando manual de reconciliación, sin éxito automático |
| D7 | PO | Orden de B3.2; fallo de refresco como aviso |
| D8 | SecOps | Unidad fija de migración, sin activación automática |

Mientras no se decidan D1–D8, el contrato sigue siendo un borrador y no se
programa el ejecutor. Las pruebas P1–P12 del contrato siguen **NOT RUN**.
