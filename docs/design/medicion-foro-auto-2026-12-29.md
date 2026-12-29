# Medición — ¿son inequívocos los candidatos del foro? (2026-12-29)

Lectura **sin escrituras** en la Pi (`main@246d83b5`). Se buscó en el foro real cada serie
seguida, se extrajeron los nombres de fichero de sus enlaces y se pasó cada nombre por
`dictaminar` de `BL-IDENT1` con la serie, tradición, tipo y volumen reales. No se envió ni se
importó nada; no se escribió en la base de datos.

| Serie seguida | Temas | Enlaces | Candidatos seguros únicos |
|---|---:|---:|---:|
| Vision (2016) | 10 | 116 | 0 |
| Absolute Batman | 4 | 23 | 18 (#1–#18) |
| Absolute Wonder Woman | 1 | 20 | 19 (#1–#19) |
| Absolute Wonder Woman 2026 Annual | 3 | 0 | 0 |

- **37 candidatos seguros** en total. Ninguno declara un volumen distinto, una marca de
  edición/tomo, un subtítulo, un pack ni un especial; todos pasan la identidad de `BL-IDENT1`.
- **0 falsos positivos de otra edición** en esta muestra. El único archivo numérico de «Vision»
  es `Gasaraki - Tomo 01…` y no es de la serie; se descartó. El #17 de Absolute Batman está
  entre los seguros.
- **Límite de la medición:** es la muestra de las cuatro series seguidas de la Pi, no de las 141
  series de Comic Vine ni de todas las series con deseos. No sustituye a una medición de esos
  conjuntos. No se ha probado en navegador real.

Con este resultado, el lote 4 puede aplicar a los resultados del foro la misma identidad que ya se
aplica a Prowlarr y retirar la exclusión específica del foro. Lo dudoso no está en esta lista: sigue
en «Otros resultados» y «Necesita que elijas».
