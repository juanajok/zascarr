# Especificación — BL-AMULE1: comprobar que aMule ha añadido la descarga

> **Issue:** [#1746](https://github.com/juanajok/zascarr/issues/1746) · P1 · S · 2027-01-02
> **Base:** BL-FORO4 (#1742) y el contrato de `EnlaceNoSirveError` de BL-ENVIO1 (#1705).

## 1. Contrato

- `AMuleClient.add_ed2k_link`, tras enviar el enlace, busca su identificador (32 cifras hexadecimales, sin distinguir
  mayúsculas) en la página de descargas y, si no está, en la de compartidos. Hasta 3 intentos, con 1 s entre ellos.
- Está: devuelve `True`. No está: lanza `EnlaceNoSirveError("amule_no_lo_anadio")`; el orquestador ya prueba el siguiente.
- Identificador o tamaño mal formados: la misma excepción (`ed2k_mal_formado`), sin llamar a aMule.
- Una página se reconoce por `formCommandSubmit`, presente en la plantilla de serie. Si no se reconoce o falla al leerse,
  se devuelve `True` y se registra `amule.sin_confirmar`.
- El registro no lleva el enlace ni el nombre del archivo.

## 2. Pruebas (`tests/test_amule_confirmar.py`)

| Criterio | Prueba |
|---|---|
| C01, C02 | `test_se_da_por_enviado_si_aparece` |
| C01 | `test_se_espera_un_momento_a_que_aparezca` |
| C03 | `test_si_no_aparece_el_enlace_no_sirve`, `test_un_enlace_mal_formado_no_llega_a_amule` |
| C03 | `test_el_ciclo_prueba_el_siguiente` |
| C04 | `test_una_plantilla_desconocida_se_da_por_buena` |
