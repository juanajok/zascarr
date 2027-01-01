# Especificación — BL-LEC13: descargar una serie entera al dispositivo

> **Estado: APROBADA por el PO el 2026-12-23** (D1–D6, con la recomendación).
> **Base contrastada:** `origin/main` = `bc72a1c1` (2026-12-23).
> **Origen:** D4 de [BL-LEC11](especificacion-BL-LEC11.md) dejó fuera la serie entera hasta ver si bajar los números uno a
> uno se quedaba corto. El PO la echa en falta (2026-12-23).

**Historia.** Como coleccionista, quiero descargar de una vez los números que tengo de una serie, para llevármela en el
móvil o la tablet sin entrar en la ficha de cada número.

## 1. Datos de partida

**Biblioteca real** (consulta de solo lectura en la Pi, 2026-12-23), con el archivo mayor de cada número:

| Medida | Valor |
|---|---|
| Series con archivos disponibles | 282 (4.553 números) |
| Tamaño por serie: mediana / 90 % / 99 % / máximo | 199 MiB / 1,0 GiB / 5,4 GiB / 9,3 GiB |
| Números por serie: mediana / 90 % / máximo | 6 / 35 / 414 |
| Series de más de 1 GiB | 30; de más de 4 GiB, 5 |
| Números con más de un archivo | 217 (hasta 3) |
| Nombres de archivo repetidos dentro de una serie | 3 |

**ZIP al vuelo con la biblioteca estándar** (portátil, Python 3.14, 12 archivos de 50 MiB, `ZIP_STORED` sobre una salida
sin retroceso): el tamaño calculado antes de empezar coincide **al byte** con el generado, ningún trozo pasa de 65.600
bytes y la memoria no crece. El ZIP resultante se comprueba entero. **Sin medir:** Python 3.11, la Pi y su CPU.

**Referencias:**

| Referencia | Qué hace | Decisión |
|---|---|---|
| Komga (`83356fe9`, `SeriesController.downloadSeriesAsZip`) | ZIP al vuelo sin comprimir; si falta un archivo lo omite y solo lo anota en el registro | **Adoptar** el ZIP al vuelo; **descartar** la omisión callada |
| Kavita (`40032ff0`, `DownloadController.DownloadFiles`) | Crea antes un ZIP temporal y lo sirve con reanudación | **Descartar:** duplica hasta 9,3 GiB en la Pi y hace esperar |

No se copia código de ninguna. No se ha comprobado su comportamiento en marcha, solo su código.

## 2. Cómo funciona

1. En la ficha de la serie, «Descargar la serie al dispositivo» abre una pantalla con lo que se va a bajar.
2. La serie se reparte en **partes de hasta 1 GiB**, en orden de lectura y sin partir ningún número. Con los datos de
   §1, 252 de 282 series caben en una sola.
3. Cada parte es un enlace que baja un ZIP con los archivos originales, sin convertir ni comprimir.
4. Un archivo que por sí solo pasa de 1 GiB, o cuyo tamaño no consta en la BD, no va en ningún ZIP: se ofrece con su
   propia descarga de BL-LEC11.

**Qué archivo entra por número.** Uno: el que abriría «Leer» (`services/lector.py::archivos_por_defecto`: preferido,
luego el del progreso, luego el primero por nombre). Si el lector no puede abrir ninguno (PDF, EPUB…), el primero por
nombre. Los tomos, especiales y publicaciones sin número también entran.

**Qué se queda fuera y se dice.** Los archivos marcados «Por confirmar» no entran; la pantalla dice cuántos números
faltan por eso.

## 3. Contrato HTTP

### 3.1 `GET /ui/series/{series_id}/descargar`

La pantalla de §4. `Cache-Control: no-store`. `404` si la serie no existe. No toca el disco: usa los tamaños de la BD.

### 3.2 `GET /ui/series/{series_id}/descargar/{parte}?v={version}`

`parte` empieza en 1. `version` identifica el contenido de esa parte (archivos, orden y tamaños): si la serie ha cambiado
desde que se abrió la pantalla, no se entrega otra cosa distinta de la anunciada.

| Respuesta | Cuándo |
|---|---|
| `200` | El ZIP completo |
| `404` | La serie o la parte no existen |
| `409` | `version` no coincide, o un archivo ya no está o ha cambiado de tamaño en el disco |
| `429` | Ya hay otra descarga de serie en curso (D5) |

Los errores son páginas de ZascArr con los textos de §4, sin rutas y con `no-store`.

**Cabeceras de `200`:** `Content-Type: application/octet-stream` (excluido de gzip en `main.py`), `Content-Disposition:
attachment`, `Content-Length` exacto, `Accept-Ranges: none`, `Cache-Control: private, no-store` y
`X-Content-Type-Options: nosniff`.

**Sin reanudación** (D6): si se corta, esa parte se vuelve a empezar. Por eso se reparte.

### 3.3 Nombres

- ZIP: «Serie.zip», o «Serie (1 de 3).zip» si hay varias partes, saneado como en BL-LEC11 §2.1. Sin título útil,
  «serie.zip».
- Dentro: el nombre de cada archivo, sin carpetas, saneado igual. Si dos coinciden sin distinguir mayúsculas ni la forma
  de codificar los acentos (Unicode NFC), el segundo lleva « (2)» antes de la extensión. Nunca una ruta absoluta, `..` ni barras.

## 4. Interfaz y textos

**En la ficha de la serie**, enlace neutro `btn sm` en la fila de acciones de la cabecera, solo si hay algún archivo
disponible.

| Dónde | Texto exacto |
|---|---|
| Enlace de la ficha | «Descargar la serie al dispositivo» |
| `h1` | «Descargar la serie» |
| Entrada | «{Serie}: {N} números, {tamaño} en total. Se descargan los archivos originales.» |
| Varias partes | «Va en {P} partes para que, si se corta, no tengas que empezar de cero.» |
| Botón de cada parte | «Descargar» si es única; si no, «Descargar la parte {n}», con «números {a} a {b} · {tamaño}» al lado |
| Ayuda | «Cada descarga es un ZIP. Descomprímelo en tu dispositivo antes de abrir los tebeos con tu app. Lo que leas fuera no se marca en ZascArr.» |
| Sin números en una parte, o uno solo | «número {a}»; si ninguno lleva número, «{n} publicaciones» |
| Archivo de más de 1 GiB o sin tamaño | «{archivo} ({tamaño}) se descarga aparte», con «Descargar al dispositivo»; sin tamaño, sin paréntesis |
| Nada que descargar | «Ahora mismo no hay archivos de esta serie que se puedan descargar.» |
| Archivos por confirmar | «{K} números no se incluyen porque su archivo quizá no esté en el disco.» |
| Hay CBR | «Si tu app no abre CBR, usa antes «Convertir los CBR» en la ficha de la serie.» |
| Entrada por `http://` | La frase y la regla de BL-LEC11 §3.1, sin duplicarlas en el código |
| `409` por versión | «La serie ha cambiado desde que abriste esta pantalla. Vuelve a abrirla para descargarla.» |
| `409` por el disco | «Un archivo de esta serie ha cambiado o ya no está en el disco. Usa «Actualizar la biblioteca» y vuelve a intentarlo.» |
| `404` | «No se puede descargar. La serie ya no está o ha cambiado: vuelve a abrirla desde la Biblioteca.» |
| `429` | «Ya se está descargando otra serie. Espera a que termine y vuelve a intentarlo.» |

El botón principal (`primary`) solo existe si hay una única parte; con varias, todos son neutros. Con un solo número
descargable se enlaza su descarga directa, sin ZIP. Singulares y plurales, bien resueltos. Sin HTMX ni JavaScript.

## 5. Condiciones técnicas

La lógica va en `services/descarga_serie.py`; el router queda fino y reutiliza el saneado de BL-LEC11.

1. **La conexión a la BD se devuelve antes del primer byte** (`Depends(get_db, scope="function")`), como en BL-LEC11.
2. **Memoria constante:** tramos de 64 KiB. Prohibido el ZIP temporal y cargar un archivo entero.
3. **Disco fuera del bucle:** abrir, leer y calcular el CRC va en hilos, tramo a tramo; un cliente lento frena la lectura.
4. **Se entrega lo que se comprueba.** Antes de responder se comprueban todos los archivos de la parte. Al llegar el
   turno de cada uno se abre una sola vez, sin seguir un enlace simbólico final, y ese mismo descriptor se compara con lo
   comprobado y se lee. Así no repite S1 (juanajok/zascarr#1588).
5. **Un fallo a mitad no parece un éxito.** Si un archivo cambia, se acorta o desaparece durante el envío, se corta la
   conexión: con `Content-Length` el navegador la da por fallida. No se rellena ni se salta nada. El registro anota la
   serie y el motivo, sin rutas.
6. **El hueco de D5 se libera siempre:** al acabar, al fallar y cuando el navegador corta. Se toma al empezar a enviar,
   no antes, para que un fallo intermedio no lo deje ocupado. Si el navegador deja de recibir durante 5 minutos seguidos (descarga en pausa,
   móvil sin red), ZascArr deja de enviar, el hueco queda libre y hay que repetir esa parte. La conexión puede seguir
   abierta hasta que el navegador la cancele o la red la dé por perdida (B2, juanajok/zascarr#1589). Una descarga lenta
   que avanza no se corta, salvo a muy pocos KB/s: el servidor no ve cada byte que recibe el navegador (N5 de SecOps,
   umbral estimado de 4–8 KB/s).
7. **Sin ZIP64:** ninguna parte supera 1 GiB más las cabeceras.
8. Solo lectura. Sin migración, ajustes nuevos ni dependencias.

El límite de 1 GiB cuenta los tamaños de los archivos.

## 6. Seguridad y marco legal

- Misma sesión que el resto de `/ui`. El identificador y la versión no son permisos: sin sesión, al login.
- Las rutas salen solo de la BD. Ni la respuesta, ni el ZIP, ni el registro muestran carpetas del disco.
- Más carga que BL-LEC11: cada parte lee hasta 1 GiB del disco compartido con Transmission y aMule. D5 lo acota.
- No se aplica la puerta legal ni se cambia `LEGAL.md`, por lo mismo que en BL-LEC11 (D5): es una copia de sus archivos
  para el operador. No es asesoramiento jurídico.
- Una descarga larga en curso agrava juanajok/zascarr#1589 (apagado ordenado). Conviene resolverlo antes de desplegar.
- SecOps dictamina el SHA final.

## 7. Decisiones del PO (aprobadas con la recomendación)

- **D1 — Cómo se baja.** Un ZIP por parte. *Recomendado:* un toque en vez de decenas. A cambio hay que descomprimirlo en
  el dispositivo. La alternativa es una lista de enlaces sueltos: no hay que descomprimir y se reanuda, pero son hasta
  414 toques.
- **D2 — Tamaño de cada parte.** 1 GiB. *Recomendado:* deja en una parte al 89 % de las series y limita lo que se pierde
  en un corte. Con 500 MiB se pierde menos, pero hay más partes.
- **D3 — Varios archivos por número.** Solo el que abriría «Leer». *Recomendado:* evita copias repetidas en 217 números.
  La alternativa es incluirlos todos.
- **D4 — Qué números.** Todos los que tengas. *Recomendado* para empezar. Elegir un tramo o solo los no leídos quedaría
  para otra historia.
- **D5 — Descargas a la vez.** Una de serie en toda la instalación; las de números sueltos no cuentan. *Recomendado*
  hasta tener la medida M4 en la Pi.
- **D6 — Si se corta.** Se repite la parte. *Recomendado:* reanudar un ZIP al vuelo complica bastante el código.

## 8. Pruebas y comprobación

En rojo antes de implementar, en `tests/test_descarga_serie.py`.

| # | Criterio | Prueba |
|---|---|---|
| P1 | El ZIP se abre, pasa la comprobación y cada archivo es idéntico al del disco | `test_serie_zip_contiene_los_originales` |
| P2 | `Content-Length` coincide al byte, con acentos y sin gzip (app completa) | `test_serie_zip_anuncia_su_tamano_exacto` |
| P3 | Partes de hasta el límite, en orden de lectura, sin partir ni perder números | `test_serie_se_reparte_en_partes` |
| P4 | Un archivo mayor que el límite va aparte, con su descarga directa | `test_serie_archivo_grande_va_aparte` |
| P5 | Un archivo por número con la regla de «Leer»; PDF y EPUB también entran | `test_serie_elige_un_archivo_por_numero` |
| P6 | Nombres saneados y repetidos numerados | `test_serie_nombres_dentro_del_zip` |
| P7 | Serie o parte inexistentes dan `404`; versión antigua o archivo cambiado, `409` sin rutas | `test_serie_errores_antes_de_enviar` |
| P8 | Un archivo que se acorta, se sustituye o desaparece durante el envío corta la respuesta | `test_serie_fallo_a_mitad_no_parece_completo` |
| P9 | La segunda descarga da `429`; el hueco se libera al acabar, fallar y cortar | `test_serie_una_descarga_a_la_vez` |
| P16 | Sin avance durante el límite se corta y se libera el hueco; una lenta que avanza termina | `test_serie_parada_se_corta_y_lenta_no` |
| P17 | Dos descargas que empiezan a la vez: solo una se envía | `test_serie_dos_a_la_vez_solo_envia_una` |
| P10 | La sesión de BD se cierra antes del primer byte | `test_serie_libera_la_bd_antes_de_enviar` |
| P11 | No se acumula el ZIP: con un cliente parado, se deja de leer el disco | `test_serie_no_acumula_en_memoria` |
| P12 | Sin sesión, al login | `test_serie_exige_sesion` |
| P13 | No escribe en la BD ni cambia los archivos | `test_serie_no_modifica_nada` |
| P14 | Textos de §4, plurales, avisos condicionados y un solo botón principal | `test_serie_pantalla_de_descarga` |
| P15 | La ficha solo ofrece el enlace si hay algo que descargar | `test_ficha_de_serie_ofrece_la_descarga` |

**A mano, tras desplegar:**

- **M1:** bajar una serie de una parte en Android y en iPhone o iPad, descomprimirla y leerla en modo avión. Anotar cuántos
  pasos hacen falta y con qué app. **Si descomprimir resulta incómodo, se revisa D1.**
- **M2:** bajar una parte de cerca de 1 GiB en la Pi: tiempo, CPU, memoria del contenedor y si la interfaz responde.
- **M3:** cortar a mitad: el navegador la da por fallida y se puede volver a pedir enseguida.

## 9. No entra

- Elegir números, solo los no leídos, o descargar listas, colecciones o sagas.
- Convertir a CBZ al vuelo, reducir la calidad o cambiar nombres.
- Reanudar una parte, preparar el ZIP en segundo plano o guardarlo en la Pi.
- OPDS (BL-LEC12) y servir ZascArr por HTTPS.

## 10. Al implementar

- Parte de `main` con la frase de aviso de BL-LEC11 (§3.1) ya fusionada.
- `CLAUDE.md` §14 y `governance/glossary.md`: «descargar al dispositivo» pasa a incluir la serie.
- `docs/design/ui-migracion.md` (pantalla y rutas nuevas), `docs/BACKLOG.md` y D4 de BL-LEC11, con enlace aquí.
