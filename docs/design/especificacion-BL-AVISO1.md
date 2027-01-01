# Especificación — BL-AVISO1: Inicio avisa si las búsquedas se pararon porque cambió el aviso legal

> **Issue:** [#1709](https://github.com/juanajok/zascarr/issues/1709) · P1 · S · 2027-01-01
> **Base:** apilada sobre BL-DESC1 (#1708). Relacionado: #1687, que trata la pantalla de Deseados.

## 1. Contrato

- `legal.aceptacion_caducada(db)`: cierto si hay alguna aceptación guardada y ninguna es de la versión
  vigente del aviso. Solo lee.
- Inicio enseña el aviso si además hay una fuente de búsqueda encendida (`hay_fuente_de_busqueda`): «Las
  búsquedas están en pausa. El aviso legal ha cambiado: hasta que lo leas y lo aceptes no se busca ni se
  descarga nada.», con el enlace «Leer y aceptar» a `/ui/legal`.
- Quien nunca lo aceptó sigue viendo el paso opcional de siempre, sin aviso.
- Nada se acepta solo y el texto legal no se toca.

## 2. Pruebas

| Criterio | Prueba |
|---|---|
| C01 | `test_inicio_avisa_si_la_aceptacion_ha_caducado` |
| C02, C03 | `test_cuando_no_hay_aviso` |
| C04 | `test_mirar_inicio_no_acepta_nada` |
