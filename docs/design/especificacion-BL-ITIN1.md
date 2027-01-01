# BL-ITIN1: itinerarios de lectura (#1652)

Marco: ADR 0031, ADR 0035. Se apoya en BL-REDESC1 (permiso, gasto, cliente). Sin migración ni dependencias.

**Aprobación:** el PO pidió implementarlo (2026-12-28); el contrato lo redacta el agente y se revisa con la PR.

## 1. Qué hace

En `/ui/itinerarios` la persona escribe qué le apetece leer. El proveedor ordena **hasta 12 pasos**, y cada paso
es una serie o una saga **de su biblioteca**, con un motivo. Las lagunas las calcula el código: en cada paso de
saga se dice cuántos números de esa saga faltan. Puede guardarlo como lista de lectura. No busca ni descarga, y
no nombra nada que no esté en la biblioteca (ADR 0031, punto 5).

## 2. Permiso

Propio (`ia_itinerario_permiso`), con la misma regla que Redescubrir: ligado al proveedor, pide la contraseña
actual, apagado por defecto. Aviso: «Se enviarán a {proveedor} lo que escribas y los títulos de tus series y
sagas, con su editorial y año. No escribas datos personales. No se envía qué has leído, ni archivos, nombres de
archivo, carpetas ni portadas.»

Como en BL-REDESC1 (añadido el 2027-01-01, al integrar sus últimos arreglos): activar y proponer exigen la
aceptación legal vigente; el permiso se borra al cambiar de proveedor, así que volver al anterior no lo
reactiva; y con `http://` la pantalla avisa de que los datos viajan sin cifrar.

## 3. Datos que salen

Lista cerrada: `interes` (texto de la persona), `series` (`ref`, `titulo`, `editorial`, `anio`; ≤ 300) y
`sagas` (`ref`, `titulo`; ≤ 60). Todo por `ia_saneado.sanear_campo`; cuerpo ≤ 32 KiB. Si no caben, van
primero las series y sagas cuyo título comparte una palabra (≥ 4 letras) con el interés. Si tras sanear no
queda ninguna serie ni saga, no hay llamada.

### Texto libre: riesgo residual (ADR 0031, punto 4)

El interés es el primer texto libre de la persona que sale de la instalación. El saneado quita rutas, IP, URL,
correos y valores de la instalación, pero **no** reconoce nombres, direcciones postales, salud u otros datos
personales que se escriban. Mitigación: ≤ 120 caracteres, aviso junto al campo, envío solo al pulsar, y no se
guarda ni se registra. Si el saneado lo vacía, no hay llamada.

Además: solo entran series y sagas con algún número disponible, y **nunca** las sagas de Comic Book Reading
Orders ni de Continuity Guide (`LEGAL.md`: no se usan en IA). El interés se limita a 120 caracteres en el
servidor, va dentro del JSON de datos y, si el saneado lo vacía, se dice: «Escribe qué te apetece leer, sin
rutas, direcciones ni barras.» El permiso se vuelve a comprobar justo antes de enviar.

## 4. Respuesta

`{"titulo":"…","pasos":[{"ref":"s1","motivo":"…"}]}`, estricta. Referencia no enviada o repetida: fuera.
Sin pasos válidos: error. Título ≤ 120, motivo ≤ 200, texto plano.

El título y el motivo se sanean. El título solo se enseña: el nombre por defecto de la lista es «Itinerario de
lectura», para no guardar lo que la persona escribió.

## 5. Guardar como lista

La persona pulsa «Guardar como lista», con el nombre editable. El formulario lleva `serie:<id>` o `saga:<id>`;
el servidor los vuelve a leer y arma la lista: de una saga, sus números disponibles en su orden; de una serie,
sus números con archivo por orden de número. Sin repetidos, como mucho 500. Id desconocido: se ignora. Sin
ningún número: no se crea. Guardar no llama al proveedor ni exige el permiso de itinerarios: los números se
releen de la biblioteca.

## 6. Pruebas (`tests/test_itinerarios.py`, `tests/test_itinerarios_pg.py`)

Permiso propio y sin llamada sin él; interés vacío o saneado a nada sin llamada; sin obras saneables no hay
llamada; el mensaje lleva solo la lista cerrada y ninguna lectura; prioridad por palabras y tope de series y
sagas; respuesta no válida y referencia inventada; lagunas de saga; pantalla escapada; guardado de la lista
(sin permiso y con el nombre por defecto); tope de 500 y consultas de obras en Postgres.

## 7. Fuera

Obras que no tienes, descargas, conversación de varios turnos, historial de intereses.
