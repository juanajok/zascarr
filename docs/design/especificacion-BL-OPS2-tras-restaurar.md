# Especificación — después de restaurar, no acabar en «Algo ha fallado» (BL-OPS2, #443)

> **Estado: aprobada por el PO el 2026-12-05** («Sí, apruébala»). Sale de la prueba controlada en la Pi del
> 2026-12-05 (evidencia en #443): la restauración terminó `hecha`, pero la persona acabó en
> «Algo ha fallado». Lleva las condiciones de SecOps de ese mismo día. Sin código.

## 1. Qué pasó (registro de la app, Pi en `cd5661e0`)

1. `POST /ui/copias/restaurar` → 200. Se pinta `_restaurar_resultado.html`: «Cuando vuelva,
   entra: el resumen te espera.». Con la solicitud aceptada **no hay ningún enlace**: solo el
   texto, en una página cuya URL solo admite POST.
2. La app se para unos 9 s y vuelve con `auth_session_version` + 1 (FR-35b), así que la sesión
   anterior ya no vale. La persona recarga o vuelve a la URL: `GET /ui/copias/restaurar` →
   **303** a `/login?next=%2Fui%2Fcopias%2Frestaurar`.
3. Entra con su contraseña. `_next_seguro` acepta el destino (es una ruta local), y el
   navegador hace `GET /ui/copias/restaurar` → **405**, que se pinta como «Algo ha fallado».

Por lo tanto el fallo no está en la restauración ni en la validación de `next`. Está en que la
página de resultado no ofrece a dónde ir y en que una URL solo POST acaba como destino tras
entrar.

Hay un caso general con la misma causa: cualquier formulario enviado con la sesión caducada
(`POST` sin sesión) recibe hoy 303 a `/login?next=<ruta del POST>`, y tras entrar acaba en
405 si esa ruta no tiene GET.

## 2. Reglas

| ID | Regla |
|---|---|
| TR-1 | Con la solicitud aceptada, `_restaurar_resultado.html` muestra el texto de siempre y **un enlace** «Ir a Estado» a `/estado#copias`. Ahí se ve el estado de la restauración y, al terminar, su resumen. Si la sesión ya no vale, el acceso devuelve después a Estado. No hay ningún otro cambio de texto. |
| TR-2 | `GET /ui/copias/restaurar` (sin copia) responde **303 a `/estado#copias`**, con `Cache-Control: no-store`. **Solo muestra**: no lee el formulario, no pide nada al equipo y no restaura (condición de SecOps). `GET /ui/copias/restaurar/{copia}` (la confirmación) no cambia. |
| TR-3 | En `AuthMiddleware`, sin sesión y **sin** `HX-Request`, el `next` de la redirección a `/login` se construye solo para `GET` y `HEAD`. Para cualquier otro método (`POST`, `PUT`, `PATCH`, `DELETE`), `next` es `/`. Así el destino tras entrar **nunca** es la URL de un formulario enviado (condición de SecOps). La rama de htmx no cambia: ya usa `HX-Current-URL` validada. |
| TR-4 | `_next_seguro` **no cambia**: ruta local que empieza por «/», no por «//», sin «\\» y sin esquema (condición de SecOps). Ninguna regla de esta especificación amplía lo que acepta. |

## 3. Fuera de alcance
- Cambiar la página genérica de 405, «Algo ha fallado», por otra que sugiera una acción. Es una
  mejora general, no de esta historia.
- Que la página de resultado espere sola a que la app vuelva. El panel de Estado ya lo hace
  con la restauración.

## 4. Pruebas

| ID | Prueba |
|---|---|
| TR-1 | `test_resultado_aceptada_enlaza_a_estado` (aceptada: enlace a `/estado#copias`; el resto de resultados conserva «Volver a Estado») |
| TR-2 | `test_get_restaurar_sin_copia_vuelve_a_estado_sin_pedir_nada` (303 a `/estado#copias`, `no-store`; `ops_host` y `restauracion.solicitar` no se llaman) |
| TR-3 | `test_post_sin_sesion_no_deja_next_a_la_ruta_del_formulario` (POST sin sesión → `/login?next=%2F`), `test_get_sin_sesion_conserva_next` (GET sin sesión → `next` = ruta y query, como hoy) y `test_htmx_sin_sesion_no_cambia` |
| TR-4 | Las pruebas actuales de `_next_seguro` siguen en verde sin tocarlas |
| Regresión | `test_secuencia_tras_restaurar_no_acaba_en_405`: sin sesión, `GET /ui/copias/restaurar` → `/login?next=…`; tras entrar, el destino resuelve a 303 → `/estado#copias` y nunca a 405 |
