# Especificación BL-MATCH1 — Guarda de volumen del matcher

> **Estado:** **aprobada por el PO el 2026-11-30**, con D1–D4 según la propuesta de §7 y las enmiendas E1 y E2
> del [benchmark](benchmark-BL-MATCH1-guarda-volumen.md).
> **Hecha:** fusionada en #1345 (`8e3a0f3a`) y #1346 (`8b3139ff`) y **aceptada en la Pi el 2026-11-30**
> (resultado al final de §6). La medición con volúmenes declarados no se ha ejecutado.
> **Origen:** [BL-VINC1](especificacion-BL-VINC1.md) §5.4 y §7: el matcher de hoy volvería a hacer 80 de los
> 161 enlaces erróneos de su clasificación provisional.
> **Código de referencia:** `main` en `d1ec7760`.
> **Principio:** el sistema informa, la persona decide. La guarda **solo frena** un enlace automático: no
> elige otra serie y no cambia vínculos que ya existan.

## 1. Problema

El matcher decide la serie por el título. El volumen solo le sirve para **desempatar** entre varias
candidatas: si queda una sola, la enlaza aunque el nombre o la carpeta declaren otro volumen. En una prueba
local con datos sintéticos, un archivo de una carpeta «Vol. 2» se enlaza como `direct` a una serie con
`volume = 1`, y la nota del informe dice «desempatado por la carpeta».

Consecuencia: corregir a mano los vínculos erróneos no sirve de mucho, porque un archivo nuevo (o el mismo,
al volver a registrarse) con el mismo nombre y carpeta se enlaza igual.

## 2. Alcance

- **Dentro:**
  - Una guarda en el matcher: si el archivo declara un volumen y la serie elegida declara otro, no se enlaza
    solo y el archivo queda en «Por revisar» con el motivo a la vista.
  - Un campo **Volumen** en la edición de la serie, para que el coleccionista pueda declarar el de una ficha
    (si D2 se aprueba).
  - Las funciones del volumen declarado pasan a un sitio común para el matcher y BL-VINC1.
- **Fuera:**
  - Cambiar o deshacer vínculos existentes (BL-VINC2, sin especificar).
  - Elegir sola otra serie cuando la guarda frena.
  - Deducir el volumen de una ficha a partir de sus archivos (regla C, §5; D1).
  - El `<Volume>` de ComicInfo (R1) y las guardas de año, formato o tipo de edición. El anual ya tiene la suya.
  - La nota «desempatado por la carpeta» que hoy se añade aunque no haya habido empate: se anota aquí y no
    se toca.
  - Migraciones: `series.volume` ya existe (migración 0030, que solo lo rellenó desde el título).

## 3. Reglas

### R1. Volumen declarado del archivo

Parte de BL-VINC1 R4 y comparte sus funciones. La exclusión del primer punto, como E1 y E2, es **solo de la
guarda**: la señal de BL-VINC1 no la tiene (R5).

- el del **nombre**, salvo que ese marcador sea el que hace de número del archivo («Serie Tomo 2»: es el
  tomo 2, no el volumen 2 de la serie);
- si el nombre no declara ninguno, el de la **carpeta**, y solo si el título de la carpeta habla de la serie
  de destino (guarda de título, BL-VINC1 R6).

Dos excepciones, **solo para la guarda** (BL-VINC1 no cambia):

- **E1.** Un número **entre 1900 y 2099** es un año («v2016», «Vol 2016»), no un volumen ordinal: no se
  compara. Si viene del nombre, tampoco se pasa a la carpeta: el nombre ya dijo lo suyo.
- **E2.** Un **«Tomo N» de la carpeta** no es el volumen de la serie: la carpeta solo cuenta con «Vol»,
  «Volumen», «Volume» o «v».

El `<Volume>` de ComicInfo **no** cuenta para la guarda: no se ha medido, y la captura no abre archivos. El
desempate que ya lo usa no cambia.

### R2. Volumen explícito de la serie

`Series.volume` o, si está vacío, el del título («Batman Vol 1»). Nunca la mayoría de sus archivos.

### R3. La guarda

Si se conocen R1 y R2 y son distintos, la decisión es `unsorted`:

- sin `series_id` ni `issue_id`, con las candidatas de siempre;
- antes de mirar el número: tampoco se crea ni se rellena ninguno;
- sin pasar a la siguiente candidata;
- en **todas** las vías automáticas de `decide()`: alias aprendido (D3), serie alternativa, candidata única
  y desempates;
- con una nota en el resultado y un motivo para la persona (§4).

Si falta cualquiera de los dos datos, no hay cambio. La asignación **a mano** nunca se frena.

La guarda vale para todo lo que usa `decide()`: el importador, el registro y la actualización de la
biblioteca. El importador trata el archivo frenado como cualquier otro sin clasificar (va a `_Unsorted/`).

### R4. Campo «Volumen» en la edición de la serie (D2)

- Entero opcional entre 1 y 999. Vacío significa «sin dato», no 0.
- No es identidad de la serie (así lo declara ya el modelo): no dispara el aviso de series parecidas.
- Pasa por el esquema Pydantic y `services/edicion_serie.py`, como los demás campos.
- Cambiarlo **no** revisa ni cambia vínculos. Solo afecta a las decisiones siguientes. Los vínculos que ya
  lo contradigan salen en la siguiente búsqueda de vínculos dudosos (BL-VINC1 R4).
- La columna manda sobre el «Vol N» del título (R2).
- Cambia también la referencia calculada de la serie (`reference_name`), que ya incluye el volumen.

### R4b. Una sinopsis que no se cambia no impide guardar

> Añadida el 2026-11-30, después de la aceptación. Al declarar los volúmenes en la Pi, una ficha no se podía
> guardar: su sinopsis, de una fuente, tiene 13.083 caracteres y el formulario la validaba aunque no se
> tocara. El PO aprobó este arreglo el mismo día.

- La sinopsis **no ha cambiado** si lo enviado es igual a lo guardado sin contar los espacios de los extremos
  ni el tipo de salto de línea (el navegador envía CRLF).
- Si no ha cambiado, no se valida, no se reescribe y no se marca como manual ni protegida, tenga el tamaño
  que tenga.
- Si ha cambiado, sigue el límite de 10.000 caracteres y su error junto al campo.
- Solo el formulario de la **serie**. El de un número tiene la misma comprobación y no se toca aquí.

### R5. BL-VINC1 no cambia

`base_titulo`, `habla_de`, el volumen declarado y el explícito pasan a `core/` (que no importa `services/`) y
BL-VINC1 los importa de allí. Sus señales dan lo mismo con los mismos datos.

## 4. Dónde se ve y qué dice

La tarjeta de «Por revisar» enseña hoy `files.metadata["review_motivo"]`, **no** las notas del matcher. La
sugerencia de la tarjeta sale de la primera candidata, que puede ser justo la serie frenada, con el número
ya escrito. Por eso el motivo tiene que verse en la misma tarjeta: sin él, un clic rehace el error.

| Dónde | Texto |
|---|---|
| Motivo en la tarjeta | `El archivo dice vol. {N}; «{serie}» es vol. {M}. Comprueba la serie antes de organizar.` |
| Nota del resultado (informe) | `volumen distinto: el archivo dice vol. {N} y «{serie}» es vol. {M}; no se enlaza` |
| Campo de la edición (D2) | etiqueta `Volumen`; ayuda `El de esta serie, si tiene varios con el mismo título. Déjalo vacío si no lo sabes.` |
| Error del campo | `El volumen es un número entre 1 y 999.` |

El motivo se guarda al importar y al registrar. Si el archivo ya tenía otro `review_motivo` puesto por una
acción de la persona, no se pisa. Si al volver a clasificar el archivo la guarda ya no frena, se quita **su**
motivo y ningún otro; para distinguirlo, se anota también en `review_motivo_guarda`. Con D2, «Volumen» se añade al glosario (CLAUDE.md §14) antes de usarlo, sin
convertirlo en sinónimo de «edición».

## 5. Medición (Pi, 2026-11-30)

Una tanda de solo lectura autorizada por el usuario: el matcher desplegado sobre las rutas guardadas, en una
transacción `SET TRANSACTION READ ONLY` terminada en `ROLLBACK`, sin abrir archivos. 22 s, 0 errores. Las
reglas se evaluaron después en el portátil sobre la captura, que no sale de él. Aquí solo van cifras.

Base: 5.096 archivos presentes, 4.506 vinculados y 590 sin vínculo; 271 series, **47** con volumen explícito.

- El matcher reproduce hoy el mismo vínculo en **4.198** archivos.
- Se confirman los **80** erróneos reproducidos de BL-VINC1 §5.4: 70 están entre sus 128 casos por id y 10
  fuera (3 de Green Lantern y 7 de Batman: Odyssey). De los 128 reproduce 76; los otros 6 son los
  discutibles de Peacemaker.
- Enlazaría hoy **11** de los archivos sin vínculo.

«Frenados erróneos» y «frenados no erróneos» usan la **clasificación provisional** de BL-VINC1 por ficha y
volumen; no hay verdad de referencia archivo por archivo.

| Regla | Frenados erróneos (de 80) | Frenados no erróneos (de los 4.198) | Pendientes frenados (de 11) |
|---|---:|---:|---:|
| **A.** Volumen explícito (R1–R3) | **51** | **0** | 0 |
| A solo con el volumen del nombre (sin carpeta) | 0 | 0 | 0 |
| Solo el año de la carpeta (guarda de título, margen 1) | 0 | 0 | 0 |
| A + año | 51 | 0 | 0 |
| **C.** A + «sin volumen en la ficha y ≥ 2/3 de sus otros archivos declaran otro» | 62 | 0 | 3 |
| C con umbral ≥ 75 % | 58 | 0 | 3 |
| C con umbral ≥ 60 % | 62 | 12 | 3 |
| C con umbral > 50 % | 65 | 18 | 3 |
| A + «la ficha sin volumen ya mezcla o declara otro» | 80 | 199, en 5 series | 3 |
| **A con el volumen declarado en 4 fichas** (R4; valores supuestos) | **80** | **0** | 0 |

- **Todo lo aporta la carpeta.** Con solo el nombre, A no frena nada.
- **El año no aporta** ningún enlace erróneo, así que se descarta.
  *(2026-12-26: [BL-MATCH3](especificacion-BL-MATCH3.md) propone reabrirlo solo para las carpetas cuyo nombre es un año, que aquí no se midieron.)*
- **A frena 51**, todos de la carpeta del vol. 2 de Batman. Es la única ficha de los casos con un volumen
  explícito contradicho. Las otras cuatro (Green Lantern, Peacemaker, Superman de Zinco y Batman: Odyssey) no
  declaran ninguno.
- **C frena 11 más** (7 de Superman y 4 de Peacemaker) sin perder nada en esta captura. No alcanza Green
  Lantern (11) ni Batman: Odyssey (7), donde ningún volumen domina. Depende de lo que ya haya en la ficha:
  no protege una ficha vacía, y si los archivos erróneos llegan primero, protege al lado equivocado.
- Los **3 pendientes** que C frena están en una carpeta de otra serie, declaran el vol. 2 y los 18 archivos
  de la ficha de destino declaran el 3. Nadie ha comprobado todavía si C acierta con ellos.
- **Con volumen en las 4 fichas**, A frena los 80 exactos: 51 de Batman, 11 de Green Lantern, 7 de
  Batman: Odyssey, 7 de Superman y 4 de Peacemaker. Valores **supuestos** para la simulación: 4, 1, 2 y 1.
  Green Lantern es el vol. 4 en Comic Vine (BL-VINC1 §5.1). En Peacemaker, qué volumen es la ficha es
  discutible. Los confirma el PO.
- **Antes de mirar el número:** de las 4.260 decisiones con serie, 51 no tienen número registrado, y la
  guarda no frena ninguna, ni hoy ni con las 4 fichas.
- Ningún enlace reproducido pasa por un alias aprendido.

**Límites:** sin ComicInfo (como BL-VINC1); la fila de las 4 fichas aplica la guarda sobre las decisiones de
hoy, sin volver a ejecutar el matcher con esos volúmenes (que también intervienen en el desempate); y los 80
son los casos con los que se ha diseñado la regla, no una muestra independiente.

## 6. Criterios de aceptación y pruebas

Datos sintéticos. Cada criterio, una prueba con su nombre; rojo acreditado antes de implementar.

| # | Criterio |
|---|---|
| C1 | Carpeta «vol. 2» de la serie y ficha con `volume = 1`: `unsorted`, sin `series_id` ni `issue_id`, con candidatas |
| C2 | El mismo caso con el volumen en el título de la ficha («… Vol 1») y sin columna: igual que C1 |
| C3 | Volumen en el nombre distinto del de la ficha: frena. Iguales: enlaza como hoy |
| C4 | El nombre manda sobre la carpeta |
| C5 | «Serie Tomo 2» (el tomo es el número) contra una ficha vol. 1: no frena por el nombre |
| C6 | Carpeta de otra serie con su propio «Vol»: no frena (guarda de título) |
| C7 | Ficha sin volumen explícito, o archivo sin volumen: decisión idéntica a la de hoy |
| C8 | La columna manda sobre el título de la ficha |
| C9 | Frena por las vías de alias (D3), serie alternativa, candidata única y desempates |
| C10 | Frenada la elegida, no se enlaza otra candidata, aunque su volumen coincida |
| C11 | Frena sin número registrado: el importador no crea ningún número |
| C12 | El `<Volume>` de ComicInfo no activa la guarda |
| C13 | Importador y registro guardan el motivo de §4 y la tarjeta lo enseña; no pisan un motivo de una acción de la persona |
| C14 | La asignación a mano a la serie frenada sigue funcionando |
| C15 | BL-VINC1: sus pruebas pasan sin cambios usando las funciones comunes (R5) |
| C16 | (D2) La edición guarda, vacía y valida el volumen; los errores se ven junto al campo |
| C17 | (D2) Cambiar el volumen no cambia vínculos ni dispara el aviso de series parecidas |
| C18 | (E1) «… v2016» en el nombre o «Vol 2016» en la carpeta contra una ficha `volume = 2`: no frena |
| C19 | (E2) Carpeta «Serie Tomo 2» y archivo sin volumen contra una ficha `volume = 1`: no frena |
| C20 | (R4b) Con una sinopsis guardada de más de 10.000 caracteres sin tocar, se guarda el volumen y es el único cambio y la única protección |
| C21 | (R4b) Una sinopsis con varios párrafos enviada con CRLF, o guardada con espacios en los extremos, no cuenta como cambiada |
| C22 | (R4b) Cambiar una sinopsis y dejarla por encima del límite da el error y no escribe nada; acortarla se guarda |

Postgres real para C1, C2, C9, C11 y C17; el resto, unitarias o web con `FakeSession`.

**Aceptación en datos reales** (tras desplegar, con autorización para la tanda en la Pi; solo lectura):

- repetir la captura con el código desplegado y compararla con la del 2026-11-30;
- dejan de reproducirse **al menos los 51** de A, y **ningún** otro vínculo reproducido deja de estarlo,
  salvo los explicados por cambios en las fichas o en los vínculos entre las dos capturas, que se informan
  aparte;
- ninguna decisión pasa a enlazar una serie **distinta** de la de antes;
- con D2, después de que el PO declare los volúmenes que decida, se repite la captura y se informa de cuántos
  de los 80 dejan de reproducirse y de cualquier otro cambio. El objetivo de 80 **no** es un criterio de
  PASS: depende de datos que decide el PO;
- PASS, FAIL y NOT RUN por separado.

**Resultado (2026-11-30, con la guarda desplegada en la Pi).** Se confirmó que el código desplegado la
incluye y se repitió la captura de §5 (`READ ONLY` y `ROLLBACK`, 22 s, 0 errores). Entre las dos capturas no
cambiaron las rutas, los vínculos ni los datos comparados de las fichas: no hay diferencias que explicar
aparte. La comparación se hizo en el portátil.

| Criterio | Resultado |
|---|---|
| Dejan de reproducirse al menos los 51 de A | **PASS**: exactamente 51 (de 4.198 a 4.147), todos con la nota de la guarda y entre los 128 casos conocidos de BL-VINC1 (carpeta del vol. 2 de Batman) |
| Ningún otro vínculo reproducido deja de estarlo | **PASS**: las 51 son las únicas decisiones que cambian de estado, serie o número; los parseos son los mismos, y las frenadas conservan sus candidatas |
| Ninguna decisión pasa a enlazar una serie distinta | **PASS**: 0 |
| Los vínculos guardados no cambian | **PASS**: el conjunto de pares (archivo, número) de la captura es idéntico |
| Medición con los volúmenes que declare el PO | **NOT RUN**: el PO pidió registrar la aceptación sin esperar a declararlos |
| El motivo en «Por revisar» con un archivo real recién importado | **NOT RUN** en la Pi; probado en CI y en el navegador con datos sintéticos |
| Búsqueda de vínculos dudosos en la Pi (R5) | **NOT RUN** en la Pi; sus pruebas pasan en CI |

La captura calcula decisiones sobre las rutas guardadas: no importa ni registra ningún archivo.

## 7. Decisiones para el PO

> **Fijadas el 2026-11-30:** el PO aprobó la especificación sin corregir ninguna propuesta. D1: solo la regla
> A. D2: campo «Volumen» dentro de esta historia. D3: la guarda vale para los alias. D4: motivo en la tarjeta,
> sin ocultar la sugerencia.

- **D1. Qué frena.** Propuesta: **solo A** (datos explícitos) y D2 para llegar a las otras cuatro fichas.
  - A favor de C: frena 11 erróneos más sin pérdidas en esta captura y sin que el PO haga nada.
  - En contra: **choca con una decisión aprobada**. BL-VINC1 R4b dice que la mezcla de volúmenes «tampoco
    sirve para vetar un enlace futuro», y su segunda revisión rechazó deducir el volumen de la ficha de sus
    archivos porque no demuestra su identidad editorial. C lo haría, con otro uso (vetar, no señalar). Con
    umbrales más bajos pierde enlaces no erróneos: al bajar del 66,7 % al 60 % pasa de 0 a 12 sin frenar ningún
    erróneo más. El margen es de pocos puntos y el umbral estaría ajustado a esta captura.
- **D2. Campo «Volumen» en la edición de la serie.** Propuesta: **sí**, dentro de esta historia. Hoy no hay
  ninguna pantalla para declararlo, salvo escribirlo en el título, que es un cambio de identidad.
  Alternativa: historia aparte; la guarda se queda en 51 de 80.
- **D3. Alias aprendidos.** Propuesta: la guarda también vale para ellos. Un alias dice qué serie es un
  título, no qué volumen. Hoy no afecta a ningún enlace.
- **D4. Motivo en la tarjeta.** Propuesta: el de §4, sin ocultar la sugerencia. Alternativa: no sugerir la
  serie frenada; se perdería la pista cuando la ficha es la correcta y el «Vol» del archivo no lo es.

**Benchmark** (CLAUDE.md §13): [ficha](benchmark-BL-MATCH1-guarda-volumen.md), hecha el 2026-11-30. El PO
**aprobó el mismo día** sus dos enmiendas, E1 y E2, recogidas en R1. En la captura ninguna cambia el
resultado: A sigue frenando 51 y ningún no erróneo.

## 8. Orden de los commits (SDD + TDD)

1. `spec:` esta especificación, aprobada.
2. `test:` C1–C19 en rojo.
3. Implementación: funciones comunes en `core/`, guarda, motivo y, con D2, el campo.
4. `refactor:` con todo en verde.
5. Comprobación en el navegador (datos sintéticos) y tanda de aceptación en la Pi.
