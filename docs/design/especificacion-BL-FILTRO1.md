# BL-FILTRO1 — Los nombres con puntos vuelven a pasar el filtro de serie

**Estado:** aprobada por el PO el 2026-12-27.

## 1. Problema

`Orchestrator._relevantes` compara palabras completas de `normalize_series_name(nombre)`, que borra la
puntuación sin dejar espacio: `Vision.001.cbr` queda en `vision001cbr` y la palabra «vision» no aparece.
El resultado se descarta aunque sea de la serie pedida. Viene de `37f63063` (2026-11-15, palabras completas
para que «DC K.O.» no aceptara «Konar»).

Visto en la Pi el 2026-12-27 con «Vision» (2016). Medido con los 4848 archivos ya enlazados de esa biblioteca
(282 series), comparando cada nombre con el título de su serie:

| Nombre | Pasan hoy | Pasarían |
|---|---|---|
| Tal cual está en disco | 2899 | 2951 |
| El mismo, con puntos en vez de espacios | **0** | 2951 |

Las que siguen sin pasar no llevan el título de la serie en el nombre: no son parte de esta historia.
Los nombres con puntos son una simulación; no se ha medido cuántos resultados de las fuentes se han perdido.

## 2. Contrato

Para decidir si un nombre contiene una palabra del título se usan las palabras de **dos lecturas**:

1. la de hoy, `normalize_series_name(nombre)`;
2. la del nombre separado: `_` es un espacio; se quita el punto entre letras sueltas
   (`K.O.` → `KO`, `S.H.I.E.L.D.` → `SHIELD`); cualquier otro punto es un espacio. Después,
   `normalize_series_name`.

La unión es un superconjunto de lo de hoy: **nada que hoy pasa deja de pasar**. Los términos siguen saliendo
del título como hasta ahora y se siguen exigiendo todos, como palabras completas.

- Vive en una función pura de `utils/naming.py`; `normalize_series_name` **no cambia** (la usan el parser,
  el seguimiento, las mejoras y la identidad de la descarga).
- La usan `_relevantes` (ciclo, «Buscar», «Lo quiero») y `_score` (orden de candidatos).
- El feed del blog no cambia: compara por contención y no tiene este fallo.
- No cambian textos de pantalla, base de datos ni ajustes.

## 3. Consecuencia que hay que aceptar

Un nombre con puntos y con el número pedido (`Vision.001.cbr`) pasará a ser **seguro** para
`core/identidad_descarga.py::es_seguro`, que ya lee bien los puntos: el ciclo **lo enviará solo**, como hace
hoy con `Vision 001.cbr`. Las reglas de envío no cambian ni se relajan.

## 4. Fuera de alcance

Elegir a mano lo descartado, incluido el archivo sin número de King y Walta (BL-QUIERO2). Los libros de
informática que devuelve Prowlarr. El filtro por número.

## 5. Pruebas (una por criterio)

| Criterio | Prueba |
|---|---|
| Un nombre con puntos pasa el filtro | `test_relevantes_acepta_nombres_con_puntos` (`Vision.001.cbr`, `The.Vision.001.(2016).cbz`) |
| Guion bajo, igual | `test_relevantes_acepta_guion_bajo` |
| Las siglas no se parten | `test_relevantes_siglas_con_puntos` (`DC.K.O.001`, `S.H.I.E.L.D..001`) |
| «DC K.O.» sigue sin aceptar «Konar» | pruebas existentes de `test_orchestrator.py` |
| Una palabra pegada a otra no cuenta | `test_relevantes_no_acepta_subcadenas` (`Television.001` no es «Vision») |
| Lo que hoy pasa, sigue pasando | `test_las_dos_lecturas_son_un_superconjunto` |
| El orden trata igual puntos y espacios | `test_score_igual_con_puntos` |
| Un nombre con puntos y número se envía solo | `test_ciclo_envia_nombre_con_puntos` |

## 6. Comprobación tras desplegar

Repetir en la Pi la búsqueda de una grapa que hoy no encuentre nada y anotar en el backlog cuántos deseos
pasan a tener candidato.
