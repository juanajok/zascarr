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

## 3. Pruebas (rojo primero)
X1 el tope máximo es 60 y un plan > tope se rechaza sin enviar · X2 el plan cuenta las páginas extra · X3 página extra solo si `lista_total>100` y cabe · X4 reanálisis sin red no cuenta peticiones y falla si falta la captura · X5 Tebeosfera guarda la observación y no el HTML · X6 la forma de un literal rechazado se registra sin nombres · X7 fuente apagada ⇒ no se envía nada (código 64) · X8 la clasificación exige dos señales independientes · X9 una sola señal ⇒ `no_concluyente` · X10 los saltos de redirección cuentan en el tope · X11 carpeta nueva y permisos 0700/0600 · X12 el contrato de salida no contiene URLs.

## 4. Revisión y lanzamiento
Dictamen de SecOps sobre el SHA final del ejecutor; después lista de comandos para la Pi y «sí» expreso; `/tmp/g0b3` se borra al terminar; resultado en `docs/design/resultado-E4-2b-BL-IA08b.md` con agregados. Las consultas externas esperan a la lista, el presupuesto y SecOps.
