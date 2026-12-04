# ADR 0030 — OPS4 se refresca con `update.sh`, sin migrador entre generaciones (#443)

**Estado:** aceptado por el PO el 2026-12-03. Pendiente de la conformidad de
SecOps sobre el SHA que lo implemente.

## Contexto

Entre el 2026-12-01 y el 2026-12-03 se diseñó y prototipó en la rama
`ops4-migracion-spec` (y en la PR #1376) un **migrador** para sustituir los
ficheros de OPS4 (auxiliar, entrada, finalizador, módulos y unidades) de una
generación a otra: identidad de generación (D2), cierre durable de la admisión
(D3), registro de migración (D5), guarda de systemd (M4), manifiesto firmado por
el PO, lista de orígenes auditados, lectura de Git sin filtros y un contrato de
recuperación y retirada.

Todo eso protegía frente a quien pudiera escribir en el checkout o en `main`.
Pero el [ADR 0026](0026-actualizacion-manual-confianza-main.md) ya decidió
**confiar en `main`**, y `sudo bash scripts/update.sh` ya ejecuta como root, en
ese checkout, `git fetch`/`merge`, `docker compose build` con el Dockerfile del
repositorio y scripts del repositorio. Endurecer solo el migrador no sube el
listón: quien controle el checkout ya obtiene root en la siguiente
actualización por consola.

Además existe precedente: en OPS1, `update.sh` refresca el auxiliar de copias
desde el repositorio (`instalar_ops.sh --refrescar`, FR-27), con el riesgo R-10
aceptado («misma confianza que `update.sh`»).

## Decisión

1. Los ficheros de OPS4 se refrescan como los de OPS1: `update.sh`, con el
   cerrojo de operaciones que ya toma, llama a
   `instalar_actualizacion_ops4.sh --refrescar` al terminar. Si OPS4 no está
   instalado, solo informa; si lo está, copia lo que cambió, recarga systemd y
   reinicia el socket **solo si ya estaba activo**. Nunca lo instala ni lo activa.
2. Se retira el migrador y todo lo que solo existía para él (D2, D3, D5, M4/M6,
   manifiesto firmado, orígenes auditados, `zascarr-migrar-ops4`,
   `zascarr-reabrir-admision-ops4`, contrato de recuperación y retirada). El
   trabajo queda en la historia de `ops4-migracion-spec` y la PR #1376 como
   referencia; no se fusiona.
3. El rigor de seguridad se concentra donde OPS4 añade un riesgo nuevo: **que una
   petición web llegue a root**. Ahí se mantiene todo: auxiliar de acción fija,
   autorización de un solo uso, cerrojo de operaciones, unidad de trabajo por
   identificador (N3), estado durable (B1) y sandbox de la unidad.

## Consecuencias

- Una actualización puede sustituir el auxiliar, la entrada o el finalizador
  **mientras corre el propio trabajo de actualización** (si se lanzó desde la
  interfaz). Cada fichero se sustituye de forma atómica (temporal en el mismo
  directorio y `rename`), así que ni el proceso en marcha ni un `exec` nuevo ven
  un fichero ausente o a medias; el finalizador (`ExecStopPost`) de ese trabajo
  será el de la versión nueva. Por eso el contrato del estado durable (B1) debe
  seguir siendo compatible entre versiones consecutivas: un cambio incompatible
  exige su propia historia.
- Antes de sustituir nada se comprueban y renderizan **todos** los orígenes: si
  falta uno o queda un marcador sin sustituir, no se instala nada y el refresco
  falla (dictamen de SecOps sobre `d31a4c39`, H1). Un fallo al escribir un
  destino (disco lleno) detiene el refresco con error y sin recargar systemd
  (pasada sobre `de9f72d1`, H5). Si aun así un refresco se interrumpe a medias, la siguiente ejecución de `update.sh` (o del instalador)
  vuelve a copiar lo que difiera. Es el mismo modelo que OPS1.
- `--refrescar` no toma el cerrojo de operaciones: lo hereda de `update.sh`, y
  volver a tomarlo desde el hijo lo bloquearía contra sí mismo. Si se ejecuta a
  mano, hay que hacerlo sin ninguna operación en curso.
- La activación sigue siendo una decisión explícita del operador
  (`--activar`) y de la bandera `OPS4_ACTUALIZACION_HABILITADA`.

## Referencias

- [Especificación del refresco](../design/especificacion-ops4-refresco.md)
- [ADR 0026](0026-actualizacion-manual-confianza-main.md), BL-OPS1 FR-27 y R-10
  ([especificación](../design/especificacion-BL-OPS1.md)).
