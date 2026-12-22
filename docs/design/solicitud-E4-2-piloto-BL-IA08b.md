# Solicitud E4-2 — piloto de lectura de numeración en Comic Vine y Tebeosfera (BL-IA08b)

> **Autorizada por el PO el 2026-12-15** (prioridad 2) con estas condiciones. Solo lectura, **0 € de IA**, sin llamadas al modelo.
> Código: `scripts/medicion/e4_2_ia08b.py` (reutiliza el limitador y el registro de CAP-A). Resultado en `docs/design/resultado-E4-2-BL-IA08b.md` (solo agregados).

## 1. Límites autorizados

| Concepto | Valor |
|---|---|
| Fuentes | Comic Vine y Tebeosfera (GCD, AniList y el modelo, **no**). Si una de las pedidas está **apagada en Ajustes** (ADR 0013), el ejecutor para sin enviar nada |
| Tope absoluto | **30 peticiones HTTP, máximo no ampliable por parámetro**, incluidos reintentos y redirecciones; se comprueba **antes de cada salto** |
| Gasto en IA | 0 € |
| Se transmite | solo identificadores públicos de serie/colección (id de volumen de Comic Vine, slug de colección de Tebeosfera). **Nunca** nombres de archivo, rutas ni carpetas |
| Cortesía | la de cada proveedor, compartida por proceso (`utils/cortesia.py`): Comic Vine 1,0 s, Tebeosfera ≥ 2,5 s; un solo proceso |
| Escrituras | ninguna en BD ni biblioteca |
| Ejecución | en la Pi, dentro de `zascarr-orquestador`, directorio temporal `/tmp/g0b3` (0700) que se borra al terminar; ajustes de fuentes leídos en solo lectura |

## 2. Qué se pide (22 nominales, 8 de margen para reintentos)

Prioridad: **AXIS, Vértice, casos de control**. Los objetivos salen de la captura CAP-A (ya local); su lista concreta queda **en local** (`~/zascarr-g0b/cap-a/e4-2-objetivos.json`, 0600, con su hash en el informe) y no entra en el repositorio.

| Fuente | Qué | Peticiones | Para qué |
|---|---|---:|---|
| Comic Vine | Detalle de volumen (`/volume/…`: cantidad, `first_issue`, `last_issue`) × 6 volúmenes | 6 | ¿son los extremos publicados fiables? |
| Comic Vine | Lista de números del volumen (`/issues/` filtrada, 100 por página) × 6 volúmenes de ≤ 100 números | 6 | ¿la lista cuadra con la cantidad y los extremos? ¿hay huecos, decimales, sufijos? |
| Tebeosfera | Ficha de colección × 10 (2 Vértice; 2 AXIS; 2 de 5 números; 2 de otra editorial; 2 «época») | 10 | ¿«Numeración» es un rango editorial? ¿los enlaces `/numeros/` agotan la serie? |
| **Total** | | **22** | tope absoluto **30** |

**Casos de control.** Se incluyen series pequeñas (3, 5 y 6 números) en las que la lista se puede verificar por completo, y dos con «época» (posible renumeración).

## 3. Lo que quiero responder

1. ¿Los `first_issue`/`last_issue` de Comic Vine y la `Numeración` de Tebeosfera son **extremos editoriales fiables** (coinciden con la lista)?
2. ¿Alguna fuente permite **acreditar exhaustividad** (lista completa declarada o cantidad + lista consistentes + serie cerrada)?
3. ¿Cómo representan especiales, decimales, sufijos y renumeraciones?
4. ¿Cuántas peticiones por serie cuesta y qué puede cachearse?

## 4. Datos que se conservan

- **Respuestas crudas**: solo en local (`~/zascarr-g0b/cap-a/e4-2/`, 0700/0600), **máximo 30 días**, **sin la URL de la petición, claves ni cabeceras** (el cuerpo crudo puede contener URL propias de la fuente).
- **Condiciones de las fuentes** (CLAUDE.md §5.3, LEGAL.md): uso privado; Tebeosfera tiene derecho sui generis. **No se copian respuestas reales al repositorio.** Las pruebas reproducibles usan **fixtures sintéticos** con la misma estructura (E4-1 y siguientes). El informe del repo lleva **solo cifras agregadas**.
- Sin telemetría ni redistribución.

## 5. Errores y parada

La carpeta de salida debe ser **nueva** (no se reutiliza ni se le cambian los permisos). Una ficha ausente (404, HTML sin ficha) se anota `sin_datos`, no `ok`. Un fallo de una petición se anota y se continúa con la siguiente; se registra el estado (`ok`, `sin_resultados`, `error`). Si se alcanza el tope, se **para** y se guarda lo recibido (código 75). No se amplía el tope ni se reintenta fuera de él.

El tope de 30 es **por ejecución**: si el piloto se repite, se descuentan las peticiones ya hechas (hoy se ejecuta una sola vez).

## 6. Limpieza

Al terminar: copiar la captura a local, **borrar `/tmp/g0b3` en la Pi y comprobarlo**, y comunicarlo.
