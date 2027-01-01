# Especificación — BL-FORO2: automatizar los hallazgos inequívocos del foro

> **Estado:** aprobada por el encargo directo del PO de avanzar con el lote 4 (2026-12-29);
> implementada en la rama `feat/bl-foro2`, pendiente de revisión, fusión y despliegue.
> **Alcance:** lote 4 del [plan de búsquedas](auditoria-busquedas-2026-12-28.md), H-01. No incluye
> RSS/ventana (lote 6), «ahora y salga» (lote 5), el envío automático de los candidatos que solo
> adjuntó el seguimiento, ni cambios de identidad.
> **Base:** `feat/bl-cand1`, apilada mientras no se fusione.

## 0. Decisión

Hasta ahora todo lo que devuelve el foro en una búsqueda por serie queda en `_hallados_por_serie`
y `_process_item` lo excluye del envío automático. La identidad se unificó en BL-IDENT1; la
medición de [2026-12-29](medicion-foro-auto-2026-12-29.md) encontró **37 candidatos seguros en
4 series seguidas y ninguno de otra edición**.

Se retira **solo esa exclusión del foro**. Un resultado del foro que llega a `candidates` ya pasó
la misma identidad y el mismo filtro de backend que uno de Prowlarr; ahora se envía solo. Lo que
no pasa la identidad no está en `candidates`: sigue en «Otros resultados» y el deseo en
«Necesita que elijas». No se añade una segunda regla de identidad para el foro.

## 1. Contrato

### R1 — El resultado seguro del foro se envía

- `_process_item` deja de descartar los candidatos por estar en `_hallados_por_serie`.
- Los candidatos que no superan `dictaminar`, los que no tienen backend activo y los que no tienen
  número no cambian: no se envían. El motivo visible sigue siendo «Necesita que elijas» cuando
  corresponde.
- El caso de aceptación es `Absolute Batman #17`: la búsqueda de la serie encuentra
  `Absolute Batman 17 [HenryKabuto CRG].cbz`; el ciclo lo envía sin una búsqueda adicional y sin
  intervención de la persona.
- Un `Absolute Batman Especial 17.cbz`, un `T01`, un tomo, un pack o un archivo con otro número no
  se envían: ya están apartados antes de llegar a `_process_item`.

### R2 — Lo que no cambia

- El envío usa `_send` como cualquier candidato seguro; se respeta el backend activo, el aviso
  legal, el cerrojo y el estado del deseo.
- El envío automático **no** se aplica a los candidatos que el seguimiento dejó adjuntos en
  `wishlist.candidates`: siguen esperando el clic de «Enviar este». El seguimiento no se toca en
  este lote.
- Los candidatos siguen guardándose en `wishlist.candidates` (BL-CAND1); un envío correcto deja el
  deseo en `DOWNLOADING`. Si el envío falla, el candidato sigue disponible y «Reintentar»/
  «Volver a buscar» lo vacía.
- No se cambia la UI, los tokens, la migración ni los alias.

## 2. Pruebas

- `test_lo_encontrado_por_serie_se_envia_si_es_seguro`: el #17 del foro se envía y el deseo pasa a
  `DOWNLOADING`.
- `test_lo_dudoso_sigue_sin_enviarse`: un especial del foro no se envía y queda en
  «Necesita que elijas».
- Regresión de `BL-CAND1` (candidato guardado antes de enviar), `BL-ALIAS1`, `BL-IDENT1`,
  `BL-QUIERO2` y no envío de apartados.
- `test_lo_de_prowlarr_se_sigue_enviando` se mantiene.

## 3. Implementación y verificación

- Rama `feat/bl-foro2`, apilada sobre `feat/bl-cand1`: `13f6359a` especificación, `c99a28e8`
  pruebas en rojo, `beebfcd9` implementación.
- `_hallados_por_serie` desaparece; `_process_item` aplica a los candidatos del foro la misma
  `es_seguro` que a los de Prowlarr. Los apartados y dudosos siguen fuera de `candidates`.
- Verificación: **678** pruebas unitarias dirigidas, **36** de ciclo con Postgres y **8** de
  alias con Postgres, en verde. El caso `Absolute Batman #17` se envía solo; un
  `Absolute Batman Especial 17.cbz` sigue en «Necesita que elijas».
- **Desplegado** en la Pi el 2026-12-29 (`main@b3910f3`); no se ha comprobado el envío automático real
  ni la UI en navegador. Los candidatos que adjunta el seguimiento siguen esperando el clic: su
  automatización y el RSS quedan fuera de este lote.

## 4. Cierre

Sin migración ni dependencias nuevas. La Pi no se despliega; tras desplegar se comprobará en
Deseados que el #17 del foro se envía solo, que un resultado dudoso no y que no hay una segunda
búsqueda. La medición queda como evidencia, no como una garantía sobre todas las series.
