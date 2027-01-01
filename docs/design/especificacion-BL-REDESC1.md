# BL-REDESC1: redescubrir la biblioteca (#1651)

Marco: ADR 0031 y [0036](../adr/0036-funciones-de-ia-sin-esperar-a-la-primera.md). Reutiliza el cliente, el
saneado, los ajustes y el libro de gasto de BL-IA03. Sin migración ni dependencias.

**Aprobación:** el PO pidió implementarlo de la forma más autónoma posible (2026-12-28); este contrato lo
redacta el agente y se revisa con la PR. Falta el dictamen de SecOps.

## 1. Qué hace

En `/ui/redescubrir`, al pulsar «Proponme qué leer», ZascArr elige series que ya tienes, pide al proveedor que
escoja **hasta 4** y diga por qué, y las enseña con enlace a su ficha. No guarda la respuesta, no marca nada,
no busca ni descarga.

## 2. Permiso

- La pantalla solo existe con «Investigar con IA» configurada; si no, redirige a `/ui/biblioteca` y no hay
  enlace a ella. Con ella, el enlace va en la cabecera de Biblioteca, en los dos modos y aunque no haya actividad.
- Permiso propio, apagado: `ia_redescubrir_permiso` (ajuste en BD) guarda la marca del aviso del origen del
  proveedor (`ia_ajustes.marca_aviso`). Vale solo mientras coincida: **cambiar de proveedor lo borra**; aunque
  se vuelva al anterior, hay que activarlo otra vez.
- Activarlo exige la contraseña actual, si hay. Desactivarlo, no.
- Aviso antes de activar: «Se enviarán a {proveedor} hasta 30 series con su título, editorial, año, tradición,
  cuántos números tienes, cuáles has leído y hace cuánto, y favoritas, y hasta 8 títulos que has leído hace poco. No se envían archivos,
  nombres de archivo, carpetas ni portadas. ZascArr intenta quitar rutas y datos de la instalación, sin poder
  garantizarlo.» Se repite junto al botón de enviar; si el proveedor es `http://`, se avisa de que los datos
  viajan sin cifrar por la red.
- `LEGAL.md` lo describe (cambia su versión y se vuelve a pedir la aceptación). Activar y enviar pasan por la
  aceptación legal vigente; tras aceptar se vuelve a esta pantalla.

## 3. Candidatos (código, una consulta)

Series con algún archivo disponible, cada una en una situación:

| situación | condición |
|---|---|
| `sin_empezar` | ningún número leído ni en lectura |
| `a_medias` | algo leído, no todo, y la última lectura hace ≥ 30 días |
| `terminada` | todos los números con archivo leídos y hace ≥ 180 días |

Las demás no entran. Como mucho **30**, repartidas entre las tres por turnos; dentro de cada una, el orden sale
de una huella de la fecha y la serie (cambia cada día). Sin candidatos no hay llamada.

## 4. Mensaje

Lista cerrada: por candidato `ref`, `titulo`, `editorial`, `anio`, `tradicion`, `numeros` (con archivo
disponible), `situacion`, `meses_sin_leer` (si consta) y `favorita`; más `leido_ultimamente` (≤ 8 títulos).
Todo texto pasa por
`ia_saneado.sanear_campo`; un candidato sin título saneable no sale. Cuerpo ≤ 32 KiB, recortando candidatos
por el final. Los datos van en JSON como mensaje de usuario y el de sistema dice que no son instrucciones.

## 5. Respuesta

`{"propuestas":[{"ref":"r1","motivo":"…"}]}`, esquema estricto. Si no valida, se descarta entera. Una `ref`
que no se envió o repetida se descarta; también un motivo vacío tras sanear. Máximo 4; el motivo, ≤ 200
caracteres y en texto plano.

## 6. Gasto y concurrencia

Solo por `ia_coste.llamar_con_reserva` (mismo presupuesto mensual que «Investigar»). Una petición a la vez.
La transacción se libera (commit) antes de llamar. El permiso se vuelve a comprobar justo antes de reservar y
otra vez justo antes de enviar. Si el cliente garantiza que la petición no salió (sin IA, permiso retirado o
ajustes cambiados), se devuelve la reserva. El registro dice `funcion="redescubrir"`, sin texto enviado.

## 7. Textos de error

| caso | texto |
|---|---|
| sin candidatos | «Todavía no hay nada que redescubrir: vuelve cuando lleves un tiempo leyendo.» |
| presupuesto agotado | «Se ha llegado al presupuesto del mes. Se reanuda el mes que viene.» |
| proveedor no responde | «El proveedor no responde. Inténtalo más tarde.» |
| respuesta no válida | «El proveedor ha respondido algo que no se puede usar.» |
| ya hay una en marcha | «Ya se está preparando una propuesta.» |
| otro | «No se ha podido preparar la propuesta. Revisa «Investigar con IA» en Ajustes.» |

Los fallos locales del cliente (`no_configurada`, `ajustes_cambiados`) caen en «otro», no en «proveedor no responde».

## 8. Pruebas

`tests/test_redescubrir.py`: apagada por defecto; sin permiso no hay llamada; el permiso se borra al cambiar de
proveedor y no vuelve solo; activar exige contraseña; la aceptación legal bloquea activar y enviar; el aviso de
activación y el de enviar llevan la limitación del saneado y el de `http://`; el mensaje lleva solo los campos
de §4 y ni rutas ni datos de la instalación; cargas de inyección en un título no cambian la forma del mensaje;
respuesta no válida, referencia inventada y repetida; HTML en el motivo sale escapado; sin candidatos no hay
llamada; presupuesto y proveedor caído; los fallos locales se mapean a «otro»; la reserva se devuelve si no se
envió; reparto y situaciones; pantalla sin IA redirige.
`tests/test_redescubrir_candidatos_pg.py`: la consulta de candidatos sobre Postgres real.

## 9. Fuera

Guardar propuestas, sugerir lo que no tienes, tarea periódica, texto libre de la persona, historial de
«no me interesa».
