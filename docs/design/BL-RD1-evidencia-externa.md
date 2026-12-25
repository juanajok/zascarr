# BL-RD1 — Anexo de evidencia externa (aportada por el operador)

**No es una aprobación ni una revisión independiente.** Los revisores del pipeline no ejecutan pruebas y no pueden reproducir estos resultados desde el snapshot. Este anexo es **contexto declarado por el operador**, no evidencia verificada por ellos. Cualquier afirmación de cobertura debe contrastarse con la SPEC y con las limitaciones de §6.

## 1. Referencias

- Base de ensayo del run: `d895b2ef2e931d851026b85d6488f20e64b1b5f2` (rama `bl-rd1-base-ensayo`).
- Implementación de referencia observada: `f29f105d97303b85635f86bfb4c6f47e0d508600`. Sus archivos `src/` y `tests/` son idénticos a `644f0ab4cc6ed4dbea87edfe54cfb72934f83586`; solo difiere en documentación.
- La evidencia de §2 se obtuvo sobre ese contenido de `src/` y `tests/`, no sobre una salida del pipeline. El run generaría código nuevo que no está cubierto por este anexo.

## 2. Resultados declarados

| Comprobación | Resultado | Nota |
|---|---|---|
| Suite local aislada (BL-RD1 web/elegibilidad, purga de borradores, contraste CSS, tokens) | **335 aprobadas** | Sin red; código montado en solo lectura. |
| PostgreSQL, cinco suites del asistente/confirmación/masivo/número ocupado/BL-RD1 | **132 aprobadas** | Base efímera `zascarr_test`, red interna, sin puertos publicados. Incluye la prueba de publicaciones indistinguibles. |
| PostgreSQL, grupo amplio de vinculación (previa, #183, servicio, en su sitio, recuperación, resultado, límite, número ocupado) | **221 aprobadas** | Ejecución separada; cubre regresiones del servicio. |
| Suite offline completa | 8135 aprobadas, 500 fallos, 2593 omitidas, 13 errores | **No está en verde.** Se conservaron los nombres de los 500 fallos (despliegue, copias/restauración, RAR, red, aislamiento), no sus detalles ni los 13 errores; no se atribuyen todos al entorno. |
| Navegador (Playwright, datos sintéticos) | Pasó en una ejecución anterior a 360 y 1280 px | Comprobó foco, `role="status"` y que una interrupción de red oculta la confirmación. La imagen se eliminó del daemon y no se ha repetido. |
| Navegador (Chrome local) | No ejecutado | Abortó por el sandbox SUID y por acceso denegado a informes; no se reintentó sin sandbox. |
| Medición de activaciones de los tres escenarios de utilidad | No realizada | No se declara validación con coleccionistas. |

## 3. Receta declarada de PostgreSQL

- Imagen de pruebas: `zascarr-123b-zascarr:latest`, ID `sha256:540dad5b89306c63d2c71b36208d38c1da0ffdd8b05632563265e270babc8e77`.
- PostgreSQL `postgres:15-alpine`, usuario/base sintéticos y contraseña solo de prueba; red Docker interna; `TEST_DATABASE_URL=postgresql+asyncpg://…/zascarr_test`.
- Contenedor de pruebas con `--read-only`, usuario `65534:65534`, código montado en solo lectura y dependencias de pytest desde la caché local; `--basetemp=/tmp/pytest` sobre `tmpfs`.
- Comando: `python -m pytest -q --tb=line -p no:cacheprovider` sobre los archivos indicados en §2.

**Límite del entorno:** el directorio temporal estaba en `tmpfs`, no en el mismo dispositivo que `/`, contrario a la recomendación del proyecto para pruebas que dependen del dispositivo. No se repitió con un temporal en el disco raíz. La receta usa rutas de caché del host y no está fijada por digest propio.

## 4. Cobertura declarada de los cambios revisados

Pruebas PostgreSQL añadidas o ejecutadas para los hallazgos de revisión: cambio de número/ruta entre evaluaciones, cambio de `stat`, cambio de snapshot editorial con el mismo `Issue`, candidato ausente con otro estable y su edición posterior, grupo entero desaparecido, colisión tardía, crecimiento a 100→101, propuesto desplazado a la página 2 y publicaciones indistinguibles con corrección explícita. Están en `tests/test_bl_rd1_pg.py`, y las aisladas en `tests/test_bl_rd1_web.py` y `tests/test_bl_rd1_elegibilidad.py`.

## 5. Ensayo posterior de navegador (2026-12-02)

Sobre el código de aplicación del commit `9167c5eeca7796c5b09f8607e90d462ba7ab99ed` y el ensayo de teclado actualizado en esta rama, Playwright 1.65.2 con Chromium headless pasó a **360 y 1280 px**. El ensayo pulsó Intro dentro de un campo de número inicialmente sin marcar y comprobó que el resumen no ofrece un token; también comprobó foco, estado, error de revisión y ocultación de la confirmación al interrumpir una petición. La aplicación empleó un servicio simulado con un solo archivo, no PostgreSQL ni datos reales.

La ejecución usó dos contenedores Docker con red interna sin acceso externo ni puertos publicados, usuario 65534 y código montado en solo lectura. El navegador corrió con todas las capacidades eliminadas y `no-new-privileges`; su sandbox interno estaba desactivado, con autorización explícita, porque la creación de namespaces de usuario fallaba. El resultado no demuestra aislamiento absoluto ni sustituye pruebas con lector de pantalla, con varios archivos, sin HTMX o con datos reales. La dependencia Playwright y el navegador se instalaron localmente, fuera de las dependencias del proyecto; la receta no está fijada por digest.

## 6. Lo que este anexo no acredita

- No sustituye la ejecución del pipeline ni sus controles; el run fue cancelado por las limitaciones del motor y el operador aceptó el candidato sin pipeline.
- No acredita C2–C6 completos, accesibilidad real con lector de pantalla, idempotencia bajo concurrencia real ni la suite completa en verde.
- No acredita aislamiento de agentes ni separación del almacén: el directorio del run tiene permisos `0700`, pero otros procesos del mismo UID pueden acceder.
- No acredita la procedencia, receta ni reproducibilidad de la imagen; solo se observaron su ID, fecha, etiquetas de Compose y Python 3.11.18.
- No es una revisión independiente: fue producido por el mismo agente que implementó y corrigió el código. Las revisiones por agentes autorizadas sin aislamiento tampoco equivalen a las puertas de QA, SecOps y UI/UX del pipeline.
- No autoriza fusión ni despliegue. La aprobación debe ligarse al SHA final y a las revisiones correspondientes.
