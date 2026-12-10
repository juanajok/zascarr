/* La elección es local a este navegador; sin elección manda el dispositivo. */
(() => {
  const clave = "zascarr-tema";
  const raiz = document.documentElement;
  let tema = "auto";
  try {
    const guardado = localStorage.getItem(clave);
    if (guardado === "claro" || guardado === "oscuro") tema = guardado;
  } catch (_) { /* El dispositivo manda si no se puede leer. */ }

  function aplicar(valor) {
    tema = valor === "claro" || valor === "oscuro" ? valor : "auto";
    if (tema === "auto") raiz.removeAttribute("data-tema");
    else raiz.setAttribute("data-tema", tema);
  }
  aplicar(tema);

  document.addEventListener("DOMContentLoaded", () => {
    const controles = document.querySelectorAll("[data-tema-control]");
    controles.forEach((control) => {
      const selector = control.querySelector("select");
      selector.value = tema;
      control.hidden = false;
      selector.addEventListener("change", () => {
        aplicar(selector.value);
        try {
          if (tema === "auto") localStorage.removeItem(clave);
          else localStorage.setItem(clave, tema);
        } catch (_) { /* La selección sigue activa hasta salir de la página. */ }
        controles.forEach((otro) => { otro.querySelector("select").value = tema; });
      });
    });
  });
})();
