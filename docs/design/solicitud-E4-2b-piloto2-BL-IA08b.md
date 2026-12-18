# Solicitud E4-2b — Piloto 2 de numeraciones irregulares (BL-IA08b)

> Estado: **autorizada en alcance** por el PO el 2026-12-18; **la ejecución en la Pi espera la
> lista de objetivos y un «sí» expreso**. Solo lectura. 0 € de IA, sin llamadas al modelo.

## 1. Pregunta principal
¿Existen **contraejemplos** que invaliden una regla de exhaustividad aparentemente razonable?
Un contraejemplo bien acreditado vale más que veinte colecciones consecutivas del 1 al N.

Reglas candidatas que se intentan refutar:
- R-a: «cantidad declarada = nº de números observados ⇒ no faltan números».
- R-b: «primero/último publicados son extremos editoriales».
- R-c: «colección cerrada ⇒ lista exhaustiva».
- R-d: «los números son enteros consecutivos desde el primero».

## 2. Familias de la muestra (deliberadamente difícil)
Numeración desde cero · decimales (22.1, 0.5, 1.5) · sufijos oficiales (12A, 12B, portadas
variantes) · renumeraciones y numeración acumulada · huecos y saltos editoriales · anuales y
especiales (numeración propia, ¿cuentan en el recuento?) · numeración desplazada (empieza ≠ 1)
· colecciones abiertas y cerradas.

## 3. Límites (duros)
- **60 peticiones HTTP en total**, reintentos y redirecciones incluidos; ejecutor con tope
  máximo 60 (el de E4-2 era 30) y plan comprobado antes de enviar.
- Comic Vine: 2 por volumen (detalle + lista de números, límite 100 por lista: **si
  `lista_total` > 100 se anota y no se pagina** salvo que quepa en el tope); Tebeosfera: 1 por colección.
- Plan inicial: ~16 volúmenes CV (32) + ~20 colecciones Tebeosfera (20) = 52; reserva de 8
  para reintentos.
- Cortesía compartida (`utils/cortesia.py`): Tebeosfera ≥ 2,5 s; Comic Vine 1,0 s. Fuente apagada
  en Ajustes ⇒ no se envía nada (ADR 0013).
- Solo **ids públicos de Comic Vine y slugs públicos de Tebeosfera**: ni nombres de archivo,
  ni rutas, ni contexto de carpeta. Los objetivos se eligen a partir de identificadores ya
  presentes en datos locales y de conocimiento bibliográfico público; **la selección no hace
  peticiones** (si hiciera falta una búsqueda, se pide aparte y se descuenta del tope).
- Salida a carpeta nueva `0700`, ficheros `0600`; respuestas crudas solo locales, ≤ 30 días,
  fuera del repo; nunca la URL de la petición, claves ni cabeceras. Al repo solo van
  **agregados** y fixtures sintéticos.

## 4. Qué se mide (por objetivo, sin transmitir nada más)
Existencia del 0 y significado de los extremos · literales no enteros observados · ¿coincide
la cantidad con los observados? · ¿los especiales/anuales entran en el recuento? · huecos
detectados · sistemas de numeración presentes (portada/acumulada/de etapa) · comportamiento
con listas > 100 · apertura/cierre y su relación con la cobertura.
Cada hallazgo se registra como **contraejemplo acreditado / sin contraejemplo / no concluyente**
con el criterio de acreditación escrito antes de mirar (§5).

## 5. Criterio de acreditación de un contraejemplo
Se acredita solo si dos señales **independientes** lo sostienen (p. ej. dos campos distintos de
la misma fuente que no derivan del mismo registro, o las dos fuentes entre sí) o el literal
observado contradice directamente la regla (p. ej. aparece `0` o `22.1` bajo la regla R-d). Una
sola señal ⇒ «no concluyente».

## 6. Código y revisión (SDD)
1. Esta solicitud y los objetivos (hash) se revisan antes de tocar código.
2. Ejecutor `scripts/medicion/e4_2b_ia08b.py` reutiliza `e4_2_ia08b.py` (tope máximo 60
   parametrizado; validación y limitador sin cambios de contrato); `test:` en rojo primero.
3. Dictamen de SecOps sobre el SHA final (red + datos) antes de lanzar, como en E4-2.
4. Lanzamiento en la Pi: lista de comandos mostrada y «sí» expreso; `/tmp/g0b3` borrado después.
5. Resultado: `docs/design/resultado-E4-2b-BL-IA08b.md` con agregados y la lista de
   contraejemplos; nada de nombres de series sin necesidad.

## 7. Fuera de alcance
Llamadas al modelo, cambios de prompt, implementación E4-3, relajar el contrato `EXHAUSTIVA`,
cambios en producción.
