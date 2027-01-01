(() => {
  const lista = document.getElementById("wishlist-list");
  const busqueda = document.getElementById("busqueda-lote");
  const formulario = document.getElementById("form-lote");
  const controles = document.getElementById("seleccion-lote");
  const marcar = document.getElementById("marcar-lote");
  const desmarcar = document.getElementById("desmarcar-lote");
  const estado = document.getElementById("estado-seleccion-lote");
  const maximo = Number(formulario.dataset.maxLote);
  const selector = 'input[type="checkbox"][name="item_id"]';
  const casillas = () => [...lista.querySelectorAll(selector)];

  function actualizar() {
    const disponibles = casillas();
    const marcadas = disponibles.filter(casilla => casilla.checked);
    // El navegador puede restaurar marcas al volver por el historial.
    for (const casilla of marcadas.slice(maximo)) casilla.checked = false;
    const cuenta = Math.min(marcadas.length, maximo);
    // U32: si hay menos deseos que el tope, el denominador es lo que hay,
    // no el máximo de la tanda. El tope de 8 no cambia.
    const total = Math.min(disponibles.length, maximo);
    const limite = cuenta === maximo;
    for (const casilla of disponibles) casilla.disabled = limite && !casilla.checked;
    if (disponibles.length) busqueda.hidden = false;
    formulario.hidden = disponibles.length === 0;
    marcar.textContent = disponibles.length > maximo ? "Marcar hasta " + maximo : "Marcar todos";
    const texto = cuenta + " de " + total + " seleccionados."
      + (limite ? " Has alcanzado el límite por tanda." : "");
    if (estado.textContent !== texto) estado.textContent = texto;
  }

  marcar.addEventListener("click", () => {
    const disponibles = casillas();
    const huecos = maximo - disponibles.filter(casilla => casilla.checked).length;
    for (const casilla of disponibles.filter(casilla => !casilla.checked).slice(0, huecos)) {
      casilla.checked = true;
    }
    actualizar();
  });
  desmarcar.addEventListener("click", () => {
    for (const casilla of casillas()) casilla.checked = false;
    actualizar();
  });
  lista.addEventListener("change", evento => {
    if (evento.target.matches(selector)) actualizar();
  });
  // HTMX añade, elimina o sustituye las filas directamente en esta lista.
  new MutationObserver(actualizar).observe(lista, { childList: true });
  window.addEventListener("pageshow", actualizar);
  actualizar();
  controles.hidden = false;
})();
