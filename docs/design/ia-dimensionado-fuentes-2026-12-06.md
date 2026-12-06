# Dimensionado previo del agente «Investigar pendiente» (BL-IA01b) — 2026-12-06

- **Historia:** BL-IA01b · **Especificación:** [`especificacion-BL-IA01b.md`](especificacion-BL-IA01b.md) · **Diseño:** `diseno-agente-investigar-pendiente.md` (PR #1438).
- **Qué es esta medición:** un **dimensionado sin respuesta correcta**. Dice cuántos pendientes alcanza una búsqueda determinista y cuántos quedarían para un agente; **no dice si las respuestas serían correctas**. Según el diseño revisado del PO (2026-12-06), **G0-b es otra cosa**: una evaluación con muestra revisada a mano y tres versiones. El campo `veredicto_g0b` del JSON se conserva por compatibilidad con la especificación, pero **no es la decisión de G0-b**.
- **Dónde y cuándo:** la Pi, dentro del contenedor de la app (programa de `empaquetar.py` por stdin). Terminó el 2026-12-06 a las 23:06:17 UTC; duró unos 22 minutos (no llegó al tope de 45).
- **Versión desplegada:** `affc82e2f68b2b4833d699702132c7f1cd771b8d` · **Migración:** `0053` · **Script:** rama `feat/bl-ia01b-fuentes` en `83e330c8`.
- **Garantías de la fase de base de datos:** solo lectura `on`, aislamiento `repeatable read`; la conexión se cerró antes de las búsquedas.
- **Fuentes encendidas:** Comic Vine, AniList, Tebeosfera y GCD. **Nada se envió a ningún proveedor de IA.**
- Solo agregados: ni nombres, ni carpetas, ni títulos buscados, ni resultados.

## Resultado

Población: **527** pendientes (308 sin serie candidata y 219 sin título) de una cola de 614. Muestra aleatoria de **100** (semilla 1299).

| Clase | Muestra | Qué significa |
|---|---:|---|
| `en_catalogo` | 8 | La serie ya está en el catálogo con un único título que coincide. |
| `claro` | 12 | Alguna fuente tiene exactamente una coincidencia exacta. |
| **Sin IA (suma)** | **20** | Lo resolvería un botón determinista. |
| `varios_plausibles` | 31 | Alguna fuente tiene ≥ 2 coincidencias exactas (varias ediciones). |
| `solo_parecidos` | 47 | Las fuentes devuelven resultados, pero ninguno con el título exacto. |
| **Terreno del agente (suma)** | **78** | |
| `nada` | 2 | Ninguna fuente devolvió nada. |
| `sin_senal` / `no_evaluable` | 0 / 0 | |

**Estimación en los 527 (Wilson al 95 %):**

- terreno del agente: **78 %** (69 %–85 %), entre **363 y 448** pendientes;
- resoluble sin IA: **20 %** (13 %–29 %), entre **70 y 153** pendientes.

### Por grupo

| Grupo | en catálogo | claro | varios plausibles | solo parecidos | nada |
|---|---:|---:|---:|---:|---:|
| Sin serie candidata (56 en la muestra) | 1 | 5 | 23 | 26 | 1 |
| Sin título (44 en la muestra) | 7 | 7 | 8 | 21 | 1 |

### Por fuente

| Fuente | ok | sin resultados | límite de cortesía | tiempo |
|---|---:|---:|---:|---:|
| Comic Vine | 97 | 3 | 0 | 50 s |
| AniList | 21 | 79 | 0 | 18 s |
| Tebeosfera | 92 | 8 | 0 | 1 240 s |
| GCD | 7 | 26 | **67** | 20 s |

## Lectura

1. **Hay volumen para un agente.** En el dimensionado, unos 4 de cada 5 pendientes de estos grupos quedan con resultados que una búsqueda literal no resuelve: varias ediciones con el mismo título (31) o solo títulos parecidos (47).
2. **Un botón determinista resolvería una parte**, en torno a 1 de cada 5. Encaja con el diseño: activar la IA solo donde la búsqueda normal no llega.
3. **Los «sin título» no lo son hoy.** Los 44 de la muestra tienen título con el analizador **actual** (todos con señal del nombre, ninguno de la carpeta), y 7 de ellos ya están en el catálogo con un único título. Su decisión guardada es de una versión anterior: **volver a clasificarlos con el emparejador de hoy** (sin IA) podría resolver una parte antes de investigar nada.
4. **Este dimensionado no mide aciertos.** «Claro» no garantiza que sea la edición correcta, ni «varios plausibles» que el agente acertaría. Eso lo dirá G0-b con la muestra revisada a mano.

## Límites

- **GCD apenas respondió:** 67 de 100 consultas acabaron en límite de cortesía. Algunos «solo parecidos» o «varios plausibles» podrían cambiar con GCD.
- **Tebeosfera** respondió en todas las consultas, pero registró 14 peticiones fallidas a tablas internas y una redirección rechazada por la guarda de redirecciones; tardó 1 240 s por su espaciado de 2,5 s.
- **Una sola consulta literal** por fuente: sin variantes ni editorial. Es la «búsqueda actual»; la «determinista mejorada» de G0-b podría mover casos de «solo parecidos» a «claro».
- Los **avisos del registro de la app salen por la misma salida** que el JSON (sin datos sensibles; solo la tabla de Tebeosfera). Hubo que separarlos para leer el resultado.

## Salida completa del script

```json
{
  "version_esquema": 1,
  "fecha_utc": "2026-12-06T23:06:17+00:00",
  "sha_desplegado": "affc82e2f68b2b4833d699702132c7f1cd771b8d",
  "alembic": "0053",
  "garantias": {
    "solo_lectura": true,
    "aislamiento": "repeatable read"
  },
  "semilla": 1299,
  "total_cola": 614,
  "tamano_q": 527,
  "n_muestra": 100,
  "fuentes_encendidas": [
    "comic_vine",
    "anilist",
    "tebeosfera",
    "gcd"
  ],
  "tope_minutos": 45,
  "tope_alcanzado": false,
  "umbral": {
    "numero": 100,
    "porcentaje": 15
  },
  "por_clase": {
    "en_catalogo": 8,
    "claro": 12,
    "varios_plausibles": 31,
    "solo_parecidos": 47,
    "nada": 2,
    "sin_senal": 0,
    "no_evaluable": 0
  },
  "por_clase_origen": {
    "no_ambiguo:sin_candidatos": {
      "en_catalogo": 1,
      "claro": 5,
      "varios_plausibles": 23,
      "solo_parecidos": 26,
      "nada": 1,
      "sin_senal": 0,
      "no_evaluable": 0
    },
    "no_ambiguo:sin_titulo": {
      "en_catalogo": 7,
      "claro": 7,
      "varios_plausibles": 8,
      "solo_parecidos": 21,
      "nada": 1,
      "sin_senal": 0,
      "no_evaluable": 0
    }
  },
  "por_origen_senal": {
    "nombre": {
      "en_catalogo": 8,
      "claro": 12,
      "varios_plausibles": 31,
      "solo_parecidos": 47,
      "nada": 2,
      "sin_senal": 0,
      "no_evaluable": 0
    },
    "carpeta": {
      "en_catalogo": 0,
      "claro": 0,
      "varios_plausibles": 0,
      "solo_parecidos": 0,
      "nada": 0,
      "sin_senal": 0,
      "no_evaluable": 0
    },
    "ninguna": {
      "en_catalogo": 0,
      "claro": 0,
      "varios_plausibles": 0,
      "solo_parecidos": 0,
      "nada": 0,
      "sin_senal": 0,
      "no_evaluable": 0
    }
  },
  "catalogo_varias": 0,
  "por_fuente": {
    "comic_vine": {
      "consultas": 100,
      "estados": {
        "ok": 97,
        "sin_resultados": 3
      },
      "segundos": 50.0
    },
    "anilist": {
      "consultas": 100,
      "estados": {
        "sin_resultados": 79,
        "ok": 21
      },
      "segundos": 18.0
    },
    "tebeosfera": {
      "consultas": 100,
      "estados": {
        "ok": 92,
        "sin_resultados": 8
      },
      "segundos": 1239.9
    },
    "gcd": {
      "consultas": 100,
      "estados": {
        "sin_resultados": 26,
        "ok": 7,
        "limite_de_cortesia": 67
      },
      "segundos": 20.0
    }
  },
  "proporciones": {
    "agente_min": {
      "k": 78,
      "p": 0.78,
      "inf": 0.6893,
      "sup": 0.85
    },
    "agente_max": {
      "k": 78,
      "p": 0.78,
      "inf": 0.6893,
      "sup": 0.85
    },
    "sin_ia": {
      "k": 20,
      "p": 0.2,
      "inf": 0.1334,
      "sup": 0.2888
    }
  },
  "estimacion_en_q": {
    "agente_min": [
      363,
      448
    ],
    "agente_max": [
      363,
      448
    ],
    "sin_ia": [
      70,
      153
    ]
  },
  "veredicto_g0b": "alcanzado"
}
```
