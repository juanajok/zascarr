# Pantalla completa accesible en el lector

Estado: aprobado por el PO; acabado armónico y minimalista conforme al sistema de diseño.

## Contrato

Cuando el tebeo está listo y el navegador ofrece la API de pantalla completa, la barra del lector muestra directamente el botón «Pantalla completa», sin abrir «Opciones». El botón conserva su identificador y alterna la pantalla completa mediante el comportamiento existente. Al entrar se ocultan los controles; al salir se recuperan según el comportamiento actual. La lengüeta «Controles» permite volver a mostrar la barra. El atajo de teclado existente sigue funcionando.

El botón se oculta si la API no está disponible y no se muestra durante la preparación. Si el navegador rechaza la petición, el lector sigue funcionando. La acción no modifica datos ni preferencias persistidas. El control debe poder usarse con teclado y mantener su nombre accesible, también en móvil sin desbordar la barra.

El control usa el mismo estilo discreto y tamaño que «Opciones», sin añadir colores ni adornos nuevos.

## Criterios y pruebas previstas

- `test_pantalla_completa_visible_en_barra`: el botón está en la barra y fuera de «Opciones», solo cuando el lector está preparado.
- `test_lector_js_fullscreen_doble_y_teclado`: con API disponible se muestra el botón y la entrada oculta los controles; sin API permanece oculto. Comprueba también la recuperación de controles y el atajo de teclado.
- El botón nativo conserva su nombre accesible y activación mediante teclado. El rechazo de la petición conserva el manejo existente; estos casos no tienen prueba nueva específica.
- La comprobación visual en móvil queda excluida de esta entrega por decisión del PO; la barra conserva su ajuste existente en pantallas pequeñas.
