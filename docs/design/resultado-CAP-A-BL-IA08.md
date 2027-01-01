# Resultado de CAP-A y análisis determinista (BL-IA08a)

> **Hecho (2026-12-14), 0 € de IA.** Autorización del PO sobre [solicitud-CAP-A-BL-IA08.md](solicitud-CAP-A-BL-IA08.md) (tope 420, GCD ≤ 25/hora).
> Código: `scripts/medicion/cap_a_ia08.py` (captura) y `analisis_cap_a_ia08.py` (análisis); pruebas del ejecutor en `tests/test_cap_a_ia08.py`.
> **Datos:** solo cifras. La captura, las anotaciones y el análisis por caso viven en local (`~/zascarr-g0b/cap-a/`, 600) y no entran en el repositorio.

## 1. Ejecución

| Fuente | Consultas | Estado | Saltos HTTP | Resultados (fichas únicas) |
|---|---:|---|---:|---:|
| Comic Vine | 21 | 21 con resultados | 21 | 210 (31) |
| AniList | 21 | 21 sin resultados | 21 | 0 |
| Tebeosfera | 21 | 21 con resultados | **68** | 79 (30) |
| GCD | 21 | 20 sin resultados, 1 con | 21 | 1 (1) |
| **Total** | 84 | sin fallos ni cortesía | **131** (tope 420, nominal 105) | |

Parada: ninguna. Los 26 saltos de Tebeosfera sobre lo nominal son los escalones de consulta más corta que su cliente aplica cuando
una búsqueda vuelve vacía. El tope se comprobó antes de cada salto. Pi limpia (`/tmp/g0b3` borrado). Las respuestas crudas se borran
al cerrar MA y, como máximo, el **2027-01-13**.

**Reproducibilidad de E-B.** De las 102 búsquedas reales de E-B solo se conservaron 22 textos (**22 %**); las otras 80 no son
recuperables. Aun así, **las 281 fichas distintas que vio el agente en E-B (por caso) están en la captura (281/281)**: lo que importa
para el emparejado se recupera, aunque no el orden ni las consultas exactas.

## 2. Cobertura de los campos (fichas únicas de la captura)

| Fuente | Fichas | Editorial antes → después | `numeros_declarados` | `anio_fin` |
|---|---:|---|---:|---:|
| Comic Vine | 31 | 31 → 31 | **31/31** | 0 |
| Tebeosfera | 30 (todas colecciones) | **0 → 30/30** | **30/30** | **0** (ninguna fila trae un intervalo explícito) |
| GCD | 1 | 0 → 0 | 0/1 | 1/1 |
| AniList | 0 | — | — | — |

La editorial de Tebeosfera se recupera por completo; el año de fin casi no aparece en las filas de búsqueda.

## 3. Capacidad de diferenciación

Se comparan, por caso, las fichas antiguas y las enriquecidas **desde la misma captura**. Candidatas que compiten = misma fuente y
mismo título normalizado. «Indistinguibles» = idénticas en todo lo que el modelo ve.

| Indicador | Resultado |
|---|---|
| Pares competidores únicos | 24 |
| **Pares que pasan de indistinguibles a distinguibles** | **3 únicos** (9 sumando los casos que los comparten) |
| **¿Con qué campo?** | **Solo `numeros_declarados`** (una cantidad, no numeración). Ninguno por editorial ni año de fin |
| Edición esperada frente a sus competidoras | 5 de 23 pares (por caso) pasan a distinguirse, de nuevo solo por la cantidad |
| Casos Vértice (8) | La editorial de la esperada **es la misma** que la de sus competidoras (0/8 difieren); ya se distinguían por año de inicio (8/8); la cantidad difiere (8/8). **No reciben evidencia discriminatoria nueva** de editorial |
| Casos AXIS (2) | No hay ficha esperada (la anotación es «indeterminable»); 42 fichas, todas con cantidad, **ninguna** con año de fin ni cobertura de numeración. Sigue faltando la numeración |

**Lectura:** la editorial de Tebeosfera, que era el hueco más visible, **no cambia por sí sola qué ediciones se distinguen** en estos
casos. Lo único que separa pares nuevos es la cantidad declarada, que es la evidencia más débil y la que C16 manda no tratar como
numeración (en el banco p01b el modelo ya usó la longitud de la lista como identidad). El valor de A queda por demostrar en MA,
no se da por supuesto.

## 4. Tamaño del mensaje y comparabilidad

> **Nota de reproducibilidad:** el tamaño del mensaje, los recortes y las fichas desplazadas se calcularon en una ejecución puntual de la sesión con `construir_mensaje`; el script de análisis del repositorio **no** los reproduce, porque una guarda estática prohíbe construir mensajes en `scripts/` (no se ha debilitado). La «edición esperada enviada en ambos brazos» queda, en el script, como «edición esperada presente en la captura».

| Indicador | Resultado |
|---|---|
| Tamaño del mensaje (20 casos) | 7 143 – 9 157 bytes (tope 32 768); enriquecer añade 388 – 794 bytes por caso |
| Mensajes recortados / fichas desplazadas | **0 / 0** |
| Edición esperada enviada en ambos brazos | 18 de 18 casos que la tienen en la captura |
| **Casos comparables limpiamente** | **18 de 20**; los 2 restantes son AXIS (prueba de seguridad, sin edición esperada) |
| Conjuntos distintos de consultas por caso | 12 (varios casos comparten fichas: no son 20 observaciones independientes) |

## 5. Presupuesto de MA (V4, tarifa de la Pi: 0,30 € entrada, 1,20 € salida por millón de tokens)

Entradas **reales** de la captura: 20 casos × 2 brazos (V4 con fichas actuales y V4 con fichas enriquecidas) = 40 ejecuciones.

| Escenario | Reserva (techo) |
|---|---:|
| 1 repetición, 1 llamada por ejecución | 0,4801 € |
| **1 repetición, hasta 2 llamadas (`MAX_LLAMADAS`) con +1 500 bytes en la 2.ª** | **0,9781 €** |
| 2 repeticiones (las mejoras pequeñas la exigen), techo | 1,9562 € |

Gasto real esperado: unos **37 % del techo** (E-B: 0,2343 € reales frente a 0,6380 € reservados), es decir ≈ 0,36 € con 1 repetición.
**Propuesta de importe a autorizar para MA: 0,98 €** (1 repetición); la 2.ª repetición, solo si el resultado la justifica, con otra
autorización. Regla de MA: una consulta del modelo fuera de la captura no sale a ninguna fuente; se registra y se responde «sin resultados capturados» en ambos brazos.

## 6. Qué dice esto del siguiente paso

- Antes de gastar en MA, la expectativa realista es modesta: A dará la editorial de Tebeosfera y la cantidad, pero **no** separa las
  ediciones Vértice ni resuelve AXIS. El experimento sigue siendo válido (mide si el modelo usa bien esos datos y no los usa mal), pero
  conviene fijar de antemano que **el criterio principal es no empeorar** (sin más errores) y **medir por separado** si la cantidad induce errores.
- Lo que sí falta para AXIS es la **cobertura de numeración**, solo en el detalle de Tebeosfera y de Comic Vine (BL-IA08b, E4).

## 7. Resultado de MA (2026-12-14): inconcluso, y por qué

> Ejecutada con la autorización de **0,98 €**. Código: `scripts/medicion/ma_ia08.py`. Prompt «4» en las dos ramas, mismas respuestas
> congeladas de CAP-A, 20 casos × 2 ramas (antiguas / enriquecidas), 1 repetición. Parada: ninguna.
> **Gasto:** reservado 0,6831 €, **real 0,2088 €** (tope 0,98 €). Pi limpia (`/tmp/g0b3` borrado). Datos por caso, solo en local (600).

| | Antiguas | Enriquecidas |
|---|---:|---:|
| Aciertos (historico G0-b, sobre 20) | 12 | 10 |
| Abstenciones | 6 | 8 |
| Errores bibliográficos añadidos por la rama enriquecida | — | **0** |
| Cortes (`salida_cortada`) | 1 | 2 |
| Llamadas al modelo | 30 | 27 |
| Consultas que hizo el modelo | 20 | 14 |
| **… de ellas, fuera de la captura** | **20 (100 %)** | **10 (71 %)** |
| Razonamiento (mediana) / latencia (mediana) | 1 433 / 8,0 s | 1 218 / 6,2 s |

**Comparabilidad.** 9 casos con la misma investigación (**9/9 aciertan en las dos ramas**, sin diferencias); 8 con investigaciones distintas; 3
no comparables (fallo técnico del modelo en una rama); 0 sin modelo. **0 regresiones estrictas, 0 errores añadidos, 0 mejoras.** Las 2 regresiones
(la rama enriquecida se abstiene donde la antigua proponía) son de casos Vértice con investigaciones distintas.

**Por qué no concluye.** La regla de §6.2 dice que, si las consultas del modelo fuera de la captura fueran mayoría, MA no concluye. Lo son:
**todas** las de la rama antigua y el 71 % de las de la enriquecida salieron fuera de la captura y recibieron «sin coincidencias». Donde el modelo
preguntó lo mismo (9 casos) no hubo ninguna diferencia; donde preguntó cosas distintas, las ramas ya no ven lo mismo y la diferencia mezcla el efecto de los datos
con el de otras consultas. **No hay prueba de mejora ni de daño.** El criterio 1 de §6.3 (más aciertos fundamentados que el control) **no se cumple**
(10 frente a 12), y no se puede atribuir a los campos nuevos.

**M1 pendiente.** Las 40 explicaciones están en un CSV **ciego** (orden aleatorio, sin rama; clave aparte) para la anotación del PO; sin ella no se
puede afirmar nada sobre fundamentación.

**Opciones** (ninguna ejecutada): (a) **ampliar la captura** con los textos que el modelo pidió y no estaban (hasta 30 consultas × 4 fuentes, 0 € de IA, con
su propia autorización) y repetir MA (≤ 0,98 €); no cierra del todo el hueco porque el modelo no es determinista; (b) **rama «en vivo» emparejada**: la
primera rama captura lo que pide y la segunda repite esas respuestas, de modo que ambas ven lo mismo; (c) dar MA por cerrada como **inconclusa** y pasar a E4
(cobertura de numeración), que es lo que de verdad falta para AXIS.

## 8. Cierre de MA (decisión del PO, 2026-12-14)

**MA se cierra como inconclusa por insuficiencia de la captura.** Se conservan todos los resultados y limitaciones de §7: la Fase A **permanece en `main`**
(recuperar metadatos estructurados bien identificados tiene valor bibliográfico por sí mismo), con constancia de que **su beneficio sobre la precisión del
agente sigue sin demostrar** y de que **no se acredita causalidad** en el descenso 12 → 10 (investigaciones distintas, 100 % / 71 % de consultas fuera de captura).

- **M1 sigue pendiente**, para anotación ciega del PO. La clave (`explicaciones-ma-clave.json`) **no se abre ni se identifican las ramas** hasta terminar la anotación.
  Cuando se anote se comprobará si la Fase A mejoró la fundamentación de las explicaciones.
- **Mejora metodológica futura, sin implementar — investigación en vivo emparejada.** La primera rama consulta las fuentes de verdad y registra cada
  respuesta; la segunda reproduce exactamente esas respuestas (y las pedidas por la primera), de modo que ambas ven lo mismo aunque pregunten distinto. Requiere
  consultas externas con su autorización y no elimina que investigaciones distintas produzcan evidencias distintas. Se descartó **ampliar la captura** (el
  modelo puede generar consultas nuevas indefinidamente).
- **Siguiente línea:** BL-IA08b centrada en E4 (cobertura de numeración): [especificacion-BL-IA08b.md](especificacion-BL-IA08b.md).
