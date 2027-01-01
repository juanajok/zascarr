/* #1115: panel de filtros debajo del disparador y cierre por fuera/Escape. */
(() => {
  const panel = document.getElementById("panel-filtros");
  if (!panel) return;
  const boton = panel.querySelector("summary");
  const escritorio = window.matchMedia("(min-width: 861px)");
  const rejilla = document.getElementById("rejilla");
  const esDeLaRejilla = (ctx) => !!ctx && (typeof ctx.target === "string" ? document.querySelector(ctx.target) : ctx.target) === rejilla;
  let focoEnPanel = false;
  function colocar() {
    // El OOB de HTMX sustituye #filtros-campos: se reconsulta en cada llamada.
    const caja = panel.querySelector(".barra-panel-campos");
    if (!panel.open || !caja || !boton) return;
    if (!escritorio.matches) { caja.style.removeProperty("--panel-filtros-top"); return; }
    const borde = boton.getBoundingClientRect().bottom + 8;
    caja.style.setProperty("--panel-filtros-top", `${Math.round(borde)}px`);
  }

  panel.addEventListener("toggle", colocar);
  window.addEventListener("resize", colocar);
  window.addEventListener("scroll", colocar, { passive: true });
  document.body.addEventListener("htmx:afterSwap", colocar);
  document.addEventListener("click", (evento) => {
    // UXA-08: «Cerrar filtros» (delegado: el OOB de HTMX sustituye el contenido del panel).
    const cerrar = evento.target instanceof Element ? evento.target.closest("[data-cerrar-filtros]") : null;
    if (cerrar && panel.contains(cerrar)) {
      panel.open = false;
      boton.focus();
      return;
    }
    if (panel.open && !panel.contains(evento.target)) panel.open = false;
  });
  document.addEventListener("keydown", (evento) => {
    if (evento.key !== "Escape" || !panel.open) return;
    panel.open = false;
    boton.focus();
  });
  // H-21: al aplicar, el panel deja de tapar los resultados y el foco pasa a la rejilla si estaba dentro.
  document.addEventListener("htmx:before:swap", (evento) => {
    focoEnPanel = esDeLaRejilla(evento.detail && evento.detail.ctx) && panel.open
      && panel.contains(document.activeElement);
  });
  document.addEventListener("htmx:after:swap", (evento) => {
    if (!esDeLaRejilla(evento.detail && evento.detail.ctx)) { focoEnPanel = false; return; }
    if (panel.open) panel.open = false;
    if (focoEnPanel && rejilla) rejilla.focus();
    focoEnPanel = false;
  });
})();

/* #1120: si la petición que actualiza la rejilla falla, se avisa y se deja la lista anterior;
   htmx 4 sustituiría las respuestas 4xx/5xx, así que aquí se cancela ese intercambio. */
(() => {
  const region = document.getElementById("busqueda-fallo");
  const plantilla = document.getElementById("busqueda-fallo-plantilla");
  const rejilla = document.getElementById("rejilla");
  if (!region || !plantilla || !rejilla || !window.htmx) return;

  let ultima = null;
  let pendientes = 0;
  const esDeLaRejilla = (ctx) => {
    if (!ctx) return false;
    const destino = typeof ctx.target === "string" ? document.querySelector(ctx.target) : ctx.target;
    return destino === rejilla;
  };
  const ocultar = () => {
    region.replaceChildren();
    delete rejilla.dataset.obsoleta;
  };
  const mostrar = () => {
    const habiaFoco = region.contains(document.activeElement);
    region.replaceChildren(plantilla.content.cloneNode(true));
    const campo = document.getElementById("f-q");
    const consulta = region.querySelector("[data-consulta]");
    if (consulta && campo && campo.value.trim()) consulta.textContent = ` «${campo.value.trim()}»`;
    rejilla.dataset.obsoleta = "true";
    const boton = region.querySelector("[data-reintentar]");
    if (!boton) return;
    boton.addEventListener("click", () => {
      if (!ultima) return;
      boton.disabled = true;
      boton.textContent = "Reintentando…";
      window.htmx.ajax("GET", ultima, { target: "#rejilla", swap: "innerHTML" });
    });
    if (habiaFoco) boton.focus();
  };

  document.addEventListener("htmx:before:request", (evento) => {
    const ctx = evento.detail && evento.detail.ctx;
    if (!esDeLaRejilla(ctx)) return;
    ultima = ctx.request && ctx.request.action;
    pendientes += 1;
    rejilla.setAttribute("aria-busy", "true");
  });
  document.addEventListener("htmx:finally:request", (evento) => {
    if (!esDeLaRejilla(evento.detail && evento.detail.ctx)) return;
    pendientes = Math.max(0, pendientes - 1);
    if (!pendientes) rejilla.removeAttribute("aria-busy");
  });
  document.addEventListener("htmx:after:request", (evento) => {
    const ctx = evento.detail && evento.detail.ctx;
    if (esDeLaRejilla(ctx) && ctx.response && ctx.response.status < 400) ocultar();
  });
  document.addEventListener("htmx:response:error", (evento) => {
    const ctx = evento.detail && evento.detail.ctx;
    if (!esDeLaRejilla(ctx)) return;
    ctx.swap = "none";
    mostrar();
  });
  document.addEventListener("htmx:error", (evento) => {
    const { ctx, error } = evento.detail || {};
    // Una petición cancelada por otra más reciente (hx-sync="replace") no es un fallo.
    if (!esDeLaRejilla(ctx) || (error && error.name === "AbortError")) return;
    mostrar();
  });
})();

/* UXA-08c (#1214) + U41: al buscar, los resultados quedan a la vista; si el envío fue con Intro,
   además reciben el foco. Un filtro, un clic en «Buscar» o un fallo no lo mueven. */
(() => {
  const formulario = document.getElementById("filtros");
  const rejilla = document.getElementById("rejilla");
  if (!formulario || !rejilla || !window.htmx) return;

  let buscando = false;
  let porTeclado = false;
  const esDeLaRejilla = (ctx) => {
    if (!ctx) return false;
    const destino = typeof ctx.target === "string" ? document.querySelector(ctx.target) : ctx.target;
    return destino === rejilla;
  };

  formulario.addEventListener("keydown", (evento) => {
    porTeclado = evento.key === "Enter" && evento.target?.id === "f-q";
  });
  formulario.addEventListener("submit", () => { buscando = true; });
  document.addEventListener("htmx:after:swap", (evento) => {
    if (!buscando || !esDeLaRejilla(evento.detail && evento.detail.ctx)) return;
    if (porTeclado) rejilla.focus({ preventScroll: true });
    const alto = window.innerHeight || document.documentElement.clientHeight;
    if (rejilla.getBoundingClientRect().top < alto * 0.55) return;   // ya se ve
    const sinMovimiento = window.matchMedia
      && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    rejilla.scrollIntoView({ block: "start", behavior: sinMovimiento ? "auto" : "smooth" });
  });
  // Una búsqueda que falla o se cancela no debe dejar la marca puesta para el siguiente cambio de filtro.
  document.addEventListener("htmx:finally:request", (evento) => {
    if (esDeLaRejilla(evento.detail && evento.detail.ctx)) { buscando = false; porTeclado = false; }
  });
})();
