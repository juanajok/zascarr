# Número visible en Deseados

La referencia de un deseo muestra el número de su publicación cuando existe. Si la publicación no tiene número,
o el deseo no tiene publicación, muestra el número guardado en el propio deseo, incluido el cero. Si tampoco existe,
la referencia contiene solo la serie. La referencia se comparte con los nombres accesibles y el progreso.

La corrección se verifica con `test_indice_distingue_numeros_guardados_en_el_deseo` y las pruebas existentes
de referencia de publicación y de deseo sin número. No cambia los deseos ni las búsquedas.
