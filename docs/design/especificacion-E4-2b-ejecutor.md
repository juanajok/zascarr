# Especificación del ejecutor del piloto 2 (E4-2b, BL-IA08b)

> Estado: **PROPUESTA (SDD paso 1)**; no se programa hasta su aprobación. Complementa
> `solicitud-E4-2b-piloto2-BL-IA08b.md`. Sin llamadas al modelo. Los objetivos concretos son datos locales (0600) y no van al repositorio.

## 1. Reutiliza
`scripts/medicion/e4_2_ia08b.py` (validación de objetivos, limitador compartido, parada por fuente apagada, carpeta nueva 0700, escritura privada, códigos 75/64) y el parser `core/numeros_coleccion.py` (BL-IA08c).

## 2. Cambios de contrato
| Cambio | Detalle |
|---|---|
| Tope | `TOPE_PILOTO = 60` como máximo duro; el plan debe caber **antes** de enviar |
| Plan | `peticiones_previstas` = 2 por volumen CV + páginas extra pedidas (`paginas_extra_comic_vine`, 0–2 por volumen) + 1 por colección Tebeosfera |
| Paginación CV | solo con `lista_total > 100` y página extra declarada en el plan: `offset=100·k`; si no cabe, se anota «lista truncada» y no se pide |
| Tebeosfera | se guarda `ObservacionColeccion` (literales, incidencias, extremos, recuento, cobertura) y los literales rechazados **como forma** (p. ej. `variante_N`), no el HTML |
| Reanálisis sin red | `reanalizar_sin_red`: slugs ya capturados en una carpeta local de e4-2; no consume tope ni toca la red; error si no están |
| Clasificación | cada objetivo termina en `contraejemplo_acreditado` / `sin_contraejemplo` / `no_concluyente` con las reglas R-a…R-d de la solicitud §1 y el criterio de dos señales independientes §5 |
| Salida | carpeta nueva 0700, fichero 0600; respuestas crudas solo locales ≤ 30 días; sin URL, claves ni cabeceras |

## 2b. Enmiendas del PO (2026-12-19), vinculantes
**Aprobación ligada al fichero de objetivos** (SHA-256 `424b6627090b49b4b61e48ed13694cb97a294b43e975787f82a478f3b6f269c4`): el ejecutor recibe `--aprobado-sha256` y no envía nada (código 64) si el hash del fichero no coincide. Plan aprobado: 12 + 14 = 26 peticiones (+ 3 reanálisis sin red); tope absoluto 60; no se amplía la muestra para consumir la reserva.

**E1. Paginación de Comic Vine.** Por volumen se registra: total declarado, registros recibidos por página, identificadores únicos tras deduplicar, duplicados entre páginas y si los extremos del volumen (`first_issue`/`last_issue`) coinciden con los de la enumeración recuperada. Si quedan registros pendientes ⇒ cobertura `parcial`. Agotar la paginación da `agotada_sin_pendientes` y **nunca** exhaustividad editorial (`exhaustividad_editorial` es siempre `false`).

**E2. Criterio de contraejemplo.** Un contraejemplo se acredita por **contradicción directa** (un solo hecho que niega la regla) o por **dos señales independientes**. Una señal indirecta sola ⇒ `no_concluyente`. Contradicciones directas admitidas: un literal no entero niega la numeración entera; un primer número ≠ 1 niega «empieza en 1»; una variante o extra niega la equivalencia entre registros y números ordinarios (sin demostrar por sí sola que falten entregas). Un `0` niega «empieza en 1» pero es compatible con una secuencia entera consecutiva.

**E3. Dictamen por regla.** R-d se separa en **R-d1** (numeración entera consecutiva) y **R-d2** (empieza en 1). La salida lleva el dictamen de cada regla (`R-a`, `R-b`, `R-c`, `R-d1`, `R-d2`), con sus señales y la vía (`contradiccion_directa` | `dos_senales`), y un resumen por objetivo (`contraejemplo_acreditado` si alguna lo es; `sin_contraejemplo` si todas deciden sin contraejemplo; si no, `no_concluyente`).

| Regla | Enunciado | Contraejemplo | Sin contraejemplo |
|---|---|---|---|
| R-a | registros observados = números ordinarios declarados | variante/extra presente (directa) | cantidad declarada = registros y sin variantes/extras |
| R-b | primero/último publicados son extremos editoriales | extremos del volumen/campo ≠ extremos de la enumeración (dos señales) | coinciden |
| R-c | colección cerrada ⇒ lista exhaustiva | cerrada y recuento/extremos discrepan (dos señales: cierre + discrepancia) | cerrada y consistente |
| R-d1 | numeración entera consecutiva | literal no entero (directa); o huecos enteros con cantidad declarada igual a lo observado (dos señales) | enteros consecutivos |
| R-d2 | empieza en 1 | primer número ≠ 1 (directa) | empieza en 1 |
Sin datos suficientes ⇒ `no_concluyente` en esa regla.

## 3. Pruebas (rojo primero)
X1 el tope máximo es 60 y un plan > tope se rechaza sin enviar · X2 el plan cuenta las páginas extra (26 con los objetivos aprobados) · X3 página extra solo si `lista_total>100`, declarada en el plan y con `offset < total` · X4 reanálisis sin red: no cuenta peticiones y falla si falta la captura · X5 Tebeosfera guarda la observación y no el HTML · X6 la forma de un literal rechazado se registra sin nombres (`variante_N`) · X7 fuente apagada ⇒ no se envía nada (código 64) · X8 contradicción directa acredita sin segunda señal · X9 una señal indirecta sola ⇒ `no_concluyente` · X10 los saltos de redirección cuentan en el tope · X11 carpeta nueva y permisos 0700/0600 · X12 la salida no contiene URLs · X13 hash distinto del aprobado ⇒ código 64 y nada enviado · X14 paginación: total, por página, únicos, duplicados entre páginas y extremos · X15 pendientes ⇒ `parcial`; agotada ⇒ `agotada_sin_pendientes` con `exhaustividad_editorial=false` · X16 `22.1` ⇒ R-d1 contraejemplo directo · X17 `0..N` ⇒ R-d2 contraejemplo y R-d1 sin contraejemplo · X18 variante/extra ⇒ R-a contraejemplo directo · X19 dictamen individual por regla y resumen del objetivo · X20 `paginas_extra` solo para ids del plan.

## 4. Revisión y lanzamiento
Dictamen de SecOps sobre el SHA final del ejecutor; después lista de comandos para la Pi y «sí» expreso; `/tmp/g0b3` se borra al terminar; resultado en `docs/design/resultado-E4-2b-BL-IA08b.md` con agregados. Las consultas externas esperan al dictamen y a la autorización final. Las familias sin candidatos locales (decimales, sufijos de portada, huecos documentados, numeración acumulada documentada) quedan como **lagunas de cobertura** para una investigación posterior.
