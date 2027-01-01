# U34 — Mejoras dice si puede buscar o descargar antes de prometerlo

Estado: aprobada por el PO al fusionar la PR #1663 (squash `bd922268`); desplegada en la Pi el 2026-12-29 (`bd92226`).

## Problema

La pantalla de Mejoras mostraba una propuesta con «Descargar esta copia» y un botón «Buscar
mejoras ahora» sin explicar que en esa instalación no había fuente de búsqueda (Prowlarr) ni
cliente de descarga. En Descubrir y Novedades el mismo estado se explica; aquí la persona tenía que
pulsar para descubrir que la acción no podía completarse.

## Contrato

- **U34-C01.** La pantalla muestra el motivo de `motivo_sin_escaneo()` cuando existe, antes de los
  botones que dependen de él. El texto no inventa causas: es el motivo del servicio.
- **U34-C02.** Si no hay un cliente de descarga activo (Transmission o aMule), la pantalla lo dice
  antes de las propuestas; no afirma que la descarga vaya a funcionar.
- **U34-C03.** Cuando ambos están disponibles no se añaden avisos. No cambian las acciones, los
  banners de éxito/error ni el historial. La descarga y la búsqueda se siguen validando en servidor.

## Pruebas de aceptación

| Criterio | Prueba |
|---|---|
| U34-C01/C02 | `tests/test_web_mejoras_lista.py::test_mejoras_avisa_si_no_hay_fuente_ni_cliente`: se fuerza `motivo_sin_escaneo` y los dos clientes apagados; la página muestra ambos avisos. |
| U34-C03 | `tests/test_web_mejoras_lista.py::test_lista_de_mejoras_y_estado_vacio` y `test_mejoras_avisa_si_no_hay_fuente_ni_cliente` con ambos disponibles: no aparecen los avisos; las acciones siguen igual. |

## Fuera de alcance

- Cambiar la detección de Prowlarr, la calidad o el lote de escaneo.
- Cambiar el comportamiento de los endpoints de descarga.
- Explicar la escala de calidad o el significado de «semillas» (queda como observación).

## Notas de implementación

- `web/mejoras.py` añade al contexto `aviso_escaneo` y `aviso_descarga`; el primero es el resultado de
  `motivo_sin_escaneo()`, el segundo comprueba `transmission_enabled`/`amule_enabled`.
- La plantilla pinta los avisos con `ui.aviso("info", ...)` antes del botón de escanear.
