# Benchmark de Perfect Viewer — visor y clientes de red (2026-12-05)

> **Petición del PO (2026-12-05):** repetir con Perfect Viewer el ejercicio hecho con YACReader
> ([`benchmark-yacreader-2026-12-02.md`](benchmark-yacreader-2026-12-02.md)).
> **No es una historia:** benchmark exploratorio. **Insumo, no aprobación** (CLAUDE.md §13): cada
> idea propone un resultado; decide el PO.

| Dato | Valor |
|---|---|
| Referencia | Perfect Viewer (RookieStudio), Android. Clásica **5.0.4.5** (ficha de Play, 2026-03-12) y **Perfect Viewer X** (de pago; ficha de Play actualizada el 2026-11-21) |
| Licencia | **Propietaria; código cerrado.** No hay código ni esquema que leer |
| ZascArr contrastado | `origin/main` `fe6317e2` |
| Método | Fichas oficiales de Google Play, web del autor (historial de cambios hasta 2.3.2.1, 2014) y lectura del código de ZascArr. **Perfect Viewer no se ha ejecutado** |
| Nivel | Exploratorio (sin matriz) |
| Caduca | 2027-02-03 (~60 días) |

**Límite principal:** al ser cerrado, de Perfect Viewer solo se sabe **qué dice ofrecer**, no cómo
decide. Este benchmark es bastante más débil que el de YACReader: no hay contratos, pruebas ni
casos límite que comparar.

---

## 1. Resumen para decidir

| # | Idea | Resultado propuesto | Coste | Prioridad |
|---|---|---|---|---|
| **F1** | **Fallo propio hallado al contrastar:** «Ajustar al ancho» se pinta igual que «Ajustar a la pantalla» (§2) | **Corregir** | S | **Alta** |
| P1 | Comprobar si Perfect Viewer lee de nuestro catálogo OPDS (§4) | **Medir primero** | S (prueba manual) | Media |
| P2 | Partir en dos las páginas dobles escaneadas cuando se lee en vertical | **Adaptar, medir primero** | M | Media |
| P3 | Doble página automática según la orientación | **Adaptar** (decisión PO) | S | Baja |
| P4 | Recorte automático de bordes blancos | **Mantener aplazado**; reabrir solo con medición | M | Baja |
| P5 | Mantener la pantalla encendida al leer | **Aplazar** (exige HTTPS) | XS | Baja |
| — | Resto (§3) | **Construir sobre lo propio** o **Descartar** | — | — |

**Conclusión:** Perfect Viewer aporta pocas ideas nuevas para el lector web. Lo más valioso del
ejercicio es el fallo F1 y la pregunta de si un cliente Android externo puede leer de ZascArr.

---

## 2. F1 — «Ajustar al ancho» no ajusta al ancho (reproducido)

**Reproducido el 2026-12-05** en la app local (QA con Postgres, CBZ sintético de páginas
800×1200), navegador integrado (Chromium), `origin/main` `fe6317e2`.

| Ventana | Modo | Página pintada | Desplazamiento posible |
|---|---|---|---|
| 1280×800 | Pantalla | 533×800 | ninguno |
| 1280×800 | **Ancho** | **533×800** (se esperaba 1280×1920) | **ninguno** |
| 844×390 (móvil apaisado) | Pantalla | 260×390 | ninguno |
| 844×390 | **Ancho** | **260×390** (se esperaba 844×1266) | **ninguno** |

- **Causa (leída):** en la escena inmersiva, las reglas de `web.css`
  `.lector-escena[data-modo="ancho"] .lector-pagina` y `…[data-modo="pantalla"]…` son idénticas
  (`max-height: 100dvh`) y `.lector-lienzo` lleva `overflow: hidden`.
- **Origen:** la regla entra con `8fd5d70b` (cascarón inmersivo, BL-LECUX6).
- **Efecto:** uno de los tres modos del menú no hace nada distinto. En un móvil apaisado, que es
  donde más sirve, la página se ve a un tercio del ancho. El comentario de BL-LECUX11 en
  `lector.js` da por hecho que «en Ancho la rueda sigue desplazando la página»: no hay nada que
  desplazar.
- **Casos de prueba antes de corregir:** en «Ancho» la página ocupa el ancho del lienzo y se puede
  desplazar en vertical (rueda, dedo y teclado); al pasar página se empieza **arriba**; el
  deslizamiento horizontal y las zonas de toque siguen pasando página; «Pantalla» y «Doble» no
  cambian.
- **NOT RUN:** Firefox, Safari y un móvil real; la Pi.

---

## 3. Visor: idea por idea

Fuentes: [P] ficha de Play de la clásica · [X] ficha de Play de X · [C] historial de cambios del
autor.

| Idea (fuente) | ZascArr hoy | Resultado | Motivo |
|---|---|---|---|
| Ajustar a pantalla, ancho, alto, tamaño real, fijo, estirado [P] | Pantalla, Ancho (**roto**, F1), Doble y zoom 1–4× | **Corregir F1**; el resto **Descartar** | El zoom cubre el tamaño real |
| Página simple/doble automática y por orientación [P]; por proporción [X] | El modo se elige a mano y se recuerda por dispositivo | **Adaptar (P3)** | Un modo «Automático» (doble en apaisado) evita ir a «Opciones» al girar la tableta. No debe pisar una elección explícita |
| Partir en dos un escaneo de doble página [C 1.1; la ficha actual no lo menciona] | La apaisada se muestra sola y entera | **Adaptar, medir primero (P2)** | En un móvil en vertical una doble queda muy pequeña. Se puede hacer solo en el cliente (recorte por CSS, respetando el sentido de lectura), sin coste en la Pi. Antes: cuántas páginas apaisadas hay |
| Recorte de bordes blancos [P], [X] | No existe | **Mantener aplazado (P4)** | La ficha de mercado lo dejó en «Descartar por ahora» (riesgo de cortar arte o bocadillos; análisis de cada página). No hay evidencia nueva. En cliente costaría 0 en la Pi, pero sin medir cuántos tebeos tienen márgenes grandes no se reabre |
| Brillo, contraste, gamma, invertir, grises [P], [C] | Brillo, contraste, sepia, invertir, por serie | **Construir sobre lo propio** | Ya cubierto (LECUX1, BL-LECUX12) |
| Contraste y color automáticos, tono, saturación, nitidez [X], [C] | No | **Descartar** | Cálculo por píxel; sin demanda |
| Colorear blanco y negro (solo donantes) [P] | No | **Descartar** | Altera la obra; cálculo por píxel |
| Suavizado a elegir (Lanczos3…) [P] | Lo hace el navegador | **Descartar** | No aplica a la web |
| Lupa y lupa de bocadillo [P], [X] | Zoom propio con arrastre y pellizco | **Descartar** | Cubierto por el zoom |
| Zonas táctiles, teclas y barra rápida configurables [X], [C] | Zonas fijas 30/40/30, deslizar, teclado | **Descartar** | Para el Coleccionista, configurar gestos es contrato, no tarea |
| Control de luz de fondo / pantalla encendida [C 1.4.5] | No | **Aplazar (P5)** | En la web es la *Screen Wake Lock API*, que solo existe en contexto seguro: por HTTP en la LAN no está disponible |
| Desplazamiento vertical u horizontal continuo [P], [X] | No | **Descartar** | Decidido en la épica del lector |
| Efectos de paso de página, curvatura [X, novedades]; pase de diapositivas [P] | No | **Descartar** | Adorno; coste de JS |
| Sombra de pliegue en doble página [X, novedades de noviembre de 2026] | Sí (BL-LECUX14) | **Ya hecho** | — |
| Caché de la página anterior y siguiente [P] | Precarga de las siguientes | **Construir sobre lo propio** | Ya estudiado (LECUX3) |
| Pasar al siguiente tebeo desde el último [C 2.1] | Página de fin con siguiente número y, desde una lista, el de la lista (BL-LEC9) | **Construir sobre lo propio** | Más explícito que saltar solo |
| Marcadores y favoritos [P] | Progreso; sin marcadores | **Descartar** | Ya descartado (ficha de mercado) |
| Marca de leído con página o porcentaje [C 2.2] | Estado y porcentaje en Biblioteca | **Construir sobre lo propio** | Ya cubierto |
| Sentido de lectura recordado por tebeo [C 2.3] | Por serie, con ComicInfo y tradición | **Construir sobre lo propio** | Nuestro orden de prioridad es mejor para una colección |
| Estantería con portada propia [C] | Biblioteca, portada elegible | **Construir sobre lo propio** | Ya cubierto |
| Gestión de archivos (borrar, renombrar, extraer) [P] | ZascArr no borra | **Descartar** | Invariante: conservar los archivos |
| EPUB, MOBI, PDF, DjVu, AVIF, HEIF, JXL, LZH… [P], [X] | CBZ y CBR (CB7 por RAR) | **Descartar** | Biblioteca de la Pi (extensiones, medido en local sobre la exportación de B3, 2026-12-04): 4.540 `.cbr`, 555 `.cbz`, 3 `.pdf`, 1 `.cb7` |
| Chromecast [P] | No | **Descartar** | Sin demanda |
| Contraseña al abrir [C 2.2]; copia de ajustes en Drive [C 2.3] | Autenticación propia; copias (BL-OPS1) | **Construir sobre lo propio** | Ya cubierto |

---

## 4. Perfect Viewer como cliente de ZascArr (P1)

La clásica anuncia abrir archivos por **SMB, FTP, SFTP, FTPS y OPDS** [P]. X anuncia SMB, FTP,
FTPS, SFTP, WebDAV y Google Drive, y **no menciona OPDS** [X].

Lo que se sabe de nuestro lado (`api/opds.py`, `services/lector.py`):

- Nuestro catálogo **no ofrece descargar el archivo** (decisión de BL-LEC5): solo se lee con la
  extensión de páginas **OPDS-PSE**. Un cliente OPDS sin PSE puede navegar, pero no leer nada.
- Un `.cbr` que es RAR **solo se anuncia con PSE si su caché ya está preparada** (nunca se prepara
  desde OPDS). Con 4.540 de 5.099 archivos con extensión `.cbr`, la parte legible desde un cliente
  externo puede ser pequeña. Cuántos son RAR de verdad: **NOT RUN**.
- **Que Perfect Viewer admita OPDS-PSE no está acreditado**: no aparece en sus fichas ni se ha
  encontrado en otra fuente fiable. No se infiere ni que sí ni que no.

**Resultado: medir primero.** Prueba manual en un Android: añadir el catálogo `/opds` (con su
usuario y contraseña, que teclea el PO), navegar y abrir un número CBZ y uno CBR. Salidas
posibles: lee (documentarlo como cliente compatible), navega pero no lee (documentarlo) o no
conecta. Publicar descargas para darle soporte **no** se propone: es una decisión ya tomada y la
reabre el PO si quiere.

Leer por SMB la carpeta de tebeos funciona al margen de ZascArr: no actualiza el progreso. No es
una integración.

---

## 5. Invariantes de ZascArr que mandan sobre la adaptación

- No borrar ni modificar archivos: P2 y P4, si llegan, solo cambian **cómo se pinta**.
- Medir antes de automatizar: P2 y P4 requieren contar casos en la biblioteca real.
- Coste en la Pi: nada de analizar todas las páginas en el servidor.
- Sin dependencias ni JavaScript fuera del lector (ADR 0001/0021).

## 6. Notas para SecOps

- P1 usa la autenticación Basic de `/opds`: la prueba se hace en la LAN y las credenciales las
  teclea la persona; no se registran.
- P2 y P4, si se hicieran en cliente, no añaden superficie en el servidor.

## 7. NOT RUN

- Perfect Viewer (clásica y X) no se ha instalado ni ejecutado.
- P1: OPDS y PSE con Perfect Viewer.
- Comportamiento actual de la partición de páginas y del recorte en Perfect Viewer: las fichas
  solo los nombran; la partición solo consta en el historial antiguo y en prensa de 2010.
- Páginas apaisadas y tebeos con márgenes grandes en la biblioteca: no contados.
- F1 en Firefox, Safari, móvil real y la Pi.

## 8. Barrera legal

Producto propietario: no hay código que reutilizar ni se ha desensamblado nada. Esta ficha solo
nombra funciones publicadas por su autor.

## 9. Fuentes

- Google Play, clásica: <https://play.google.com/store/apps/details?id=com.rookiestudio.perfectviewer>
- Google Play, X: <https://play.google.com/store/apps/details?id=com.rookiestudio.perfectviewerx>
- Web del autor: <https://sites.google.com/site/rookiestudio/perfect-viewer> y
  <https://sites.google.com/site/rookiestudio/perfect-viewer/changelog> (llega a 2014)
- Ficha previa: [`benchmark-BL-LEC-mercado-lectores-2026.md`](benchmark-BL-LEC-mercado-lectores-2026.md)
  (dejaba OPDS, PSE y versión de Perfect Viewer como NOT RUN)
