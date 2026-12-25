# U24 — Las copias sin registro no se presentan como fallidas

Estado: implementada y probada en la corrección de la ronda (2026-12-20); pendiente de revisión del PO antes de fusionar.

## Problema

En una instalación sin el temporizador de copias ni el auxiliar de OPS, `/estado` y el bloque de
copias dicen a la vez cosas incompatibles:

- «Hacer copias desde aquí no está activado en este equipo. Las copias de cada noche siguen
  funcionando.»
- «Copias de seguridad — La última copia falló» y «No hay registro de copias: el timer no ha
  corrido o no está instalado».
- Lo mismo ocurre con «Comprobación de restauración».

Captura: [Estado, bloque de copias](auditoria-ux-masiva-2026-12-19/estado-copias.jpg).
El auxiliar de OPS no puede saber si el temporizador nocturno está instalado; por tanto la frase
«siguen funcionando» no está acreditada. Que no haya registro no demuestra que una copia haya
fallado: puede ser una instalación pendiente.

## Contrato

- **U24-C01.** `checks.backup` y `checks.restore` de `/api/health` usan un valor propio
  `no_record` cuando falta el fichero de estado. Solo se usa `error` cuando hay un registro de una
  copia o restauración que falló. `ok`, `warning` y el resto de los estados no cambian.
- **U24-C02.** `/estado` pinta `no_record` como «Sin copias registradas» y «Sin comprobación de
  restauración», con el detalle que explique que aún no se ha instalado o ejecutado, no como «La
  última copia falló». La cabecera puede seguir diciendo «Atención» si el resto del sistema lo
  justifica, pero no atribuye un fallo que no consta. Un registro real con fallo sigue diciendo
  «falló».
- **U24-C03.** El texto de «Hacer copias desde aquí no está activado» deja de afirmar que las
  copias nocturnas siguen funcionando salvo que el estado real lo acredite. La UI muestra el
  estado leído, no una promesa fija.
- **U24-C04.** No se modifica `backup.sh`, el temporizador, `instalar_ops.sh` ni el protocolo del
  auxiliar. El cambio es de lectura, estado y texto. No hay migración.

## Pruebas de aceptación

| Criterio | Prueba |
|---|---|
| U24-C01 | `test_health_copias_sin_registro_no_es_error`: sin ficheros de estado, `checks.backup` y `checks.restore` son `no_record`; con un status `failed` siguen siendo `error`; con uno válido, `ok`. |
| U24-C02 | `test_estado_copias_sin_registro_no_dice_que_fallo`: la página y la respuesta incremental no contienen «La última copia falló» ni «falló» para `no_record`; muestran «Sin copias registradas»; el caso `error` existente conserva su texto. |
| U24-C03 | `test_copias_sin_activar_no_promete_copias_nocturnas`: el bloque de copias no incluye «siguen funcionando» cuando el estado no lo acredita, y sí puede mostrar la situación observada. |
| U24-C04 | Pruebas de `test_ops_host.py`, `test_backup_script.py` y `test_web_estado.py`: sin cambios en scripts, temporizadores ni esquema. |

## Fuera de alcance

- Activar las copias desde la interfaz o instalar el temporizador nocturno.
- Decidir si la falta de copias debe encender el punto del menú; eso ya lo regula la decisión de
  #1219.
- Cambiar la semántica de una copia que existió y falló.

## Notas de implementación

- `checks.backup` y `checks.restore` devuelven `no_record` cuando falta el fichero de estado;
  la UI lo pinta como «Sin copias registradas» y «Sin comprobación de restauración».
- `MSG_NO_ACTIVADO` ya no afirma que las copias nocturnas sigan funcionando. No se tocan scripts,
  temporizadores ni el protocolo del auxiliar.
- Pruebas: `tests/test_health.py::TestHealthBackup::test_fichero_ausente_es_no_record_sin_500`,
  `tests/test_health.py::TestHealthRestore::test_fichero_ausente_es_no_record_sin_500` y
  `tests/test_copias_ops.py::test_sin_socket_no_activado_y_sin_boton`.
