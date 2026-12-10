# Medición de la cola «Por revisar» para la puerta G0 (BL-IA01) — 2026-12-06

- **Historia:** #1299 · **Especificación:** [`especificacion-BL-IA01.md`](especificacion-BL-IA01.md) · **Marco:** ADR 0031, punto 12.
- **Dónde y cuándo:** la Pi, 2026-12-06 22:28:57 UTC, dentro del contenedor de la app (`docker exec -i … python - < scripts/medicion/medir_ambiguedad_cola.py`).
- **Versión desplegada:** `affc82e2f68b2b4833d699702132c7f1cd771b8d` · **Migración:** `0053` · **Script:** rama `feat/bl-ia01-medicion` en `f0fb3820`.
- **Garantías comprobadas por la propia transacción:** solo lectura `on`, aislamiento `repeatable read`.
- **Umbral usado (D-6, propuesto):** ≥ 100 pendientes ambiguos **o** ≥ 15 % de la cola.
- Este informe contiene **solo agregados**: ni nombres, ni rutas, ni títulos, ni identificadores.

## Resultado

**Veredicto G0: `no_alcanzado`.** Incluso en el peor caso, contando como ambiguo todo lo que no se puede evaluar, la cola queda por debajo del umbral: 87 pendientes (14,2 %), frente a 100 o 15 %.

| | Pendientes | % de la cola |
|---|---:|---:|
| **Cola «Por revisar»** | **614** | 100,0 |
| Ambiguos (cota inferior) | 5 | 0,8 |
| Ambiguos + no evaluables (cota superior) | 87 | 14,2 |

## Desglose por clase

| Clase | Pendientes | Qué significa |
|---|---:|---|
| `ambiguo:empate` | 0 | Ningún pendiente quedó por un empate entre candidatos. |
| `ambiguo:bajo_umbral` | 5 | Candidatos por debajo del umbral, con al menos uno vigente. Los 5 tienen **un solo** candidato vigente, de tradición `american`. |
| `no_ambiguo:sin_candidatos` | 308 | El emparejador no encontró ninguna serie parecida: la serie no está en el catálogo. |
| `no_ambiguo:sin_titulo` | 219 | Del nombre y del ComicInfo no salió ni título ni número. |
| `no_ambiguo:*` (resto) | 0 | Sin casos por guardas de volumen, edición, colección, especial, anual, «sin número» ni número no creado. |
| `no_evaluable:motivo_desconocido` | 52 | Ninguna nota empieza por un motivo conocido (probablemente notas de versiones anteriores del emparejador). |
| `no_evaluable:obsoleto` | 21 | Sus candidatos apuntan a series que ya no existen. |
| `no_evaluable:devuelto` | 9 | Vueltos a revisión al borrar una serie o en la limpieza L3; sus notas son de la decisión anterior. |
| `no_evaluable:sin_datos` | 0 | — |

## Lectura

1. **La sugerencia con IA tal como está diseñada no tiene casi dónde actuar.** El diseño aprobado (ADR 0031, puntos 6 y 12) envía al modelo **candidatos ya calculados** para que elija uno o se abstenga. En la cola real solo hay 5 casos así, y en los 5 hay un único candidato: no hay elección entre varios.
2. **El problema real de la cola es otro.** El 86 % (527 de 614) son pendientes **sin serie candidata** (308) o **sin título** reconocible (219). Ahí lo que falta es la serie en el catálogo o un nombre interpretable, no un desempate.
3. **El veredicto es robusto respecto a lo no evaluable:** aunque los 82 no evaluables fueran todos ambiguos, no se llegaría al umbral. Aun así, la cota superior (14,2 %) queda cerca del 15 %; si el PO fija un umbral D-6 más bajo, el veredicto podría pasar a `no_evaluable`.

## Límites de esta medición

- Mide la **decisión guardada** de cada pendiente, no lo que haría hoy el emparejador.
- Los 52 «motivo desconocido» no se han investigado: hacerlo exigiría leer notas que incluyen títulos. Si importa, es una medición aparte.
- No mide la calidad de las decisiones (eso es BL-IA02, #1300).

## Salida completa del script

```json
{
  "version_esquema": 1,
  "fecha_utc": "2026-12-06T22:28:57+00:00",
  "sha_desplegado": "affc82e2f68b2b4833d699702132c7f1cd771b8d",
  "alembic": "0053",
  "garantias": {
    "solo_lectura": true,
    "aislamiento": "repeatable read"
  },
  "umbral": {
    "numero": 100,
    "porcentaje": 15
  },
  "total": 614,
  "por_clase": {
    "ambiguo:empate": 0,
    "ambiguo:bajo_umbral": 5,
    "no_ambiguo:sin_candidatos": 308,
    "no_ambiguo:sin_titulo": 219,
    "no_ambiguo:sin_numero": 0,
    "no_ambiguo:anual_sin_serie": 0,
    "no_ambiguo:guarda_volumen": 0,
    "no_ambiguo:guarda_edicion": 0,
    "no_ambiguo:guarda_coleccion": 0,
    "no_ambiguo:guarda_especial": 0,
    "no_ambiguo:numero_no_creado": 0,
    "no_evaluable:sin_datos": 0,
    "no_evaluable:devuelto": 9,
    "no_evaluable:motivo_desconocido": 52,
    "no_evaluable:obsoleto": 21
  },
  "ambiguos": 5,
  "no_evaluables": 82,
  "cotas": {
    "min": 5,
    "max": 87,
    "pct_min": "0,8",
    "pct_max": "14,2"
  },
  "veredicto_g0": "no_alcanzado",
  "descriptivo": {
    "diferencia": {
      "menos_de_0,05": 0,
      "0,05_a_0,10": 0,
      "0,10_a_0,15": 0,
      "0,15_o_mas": 0,
      "un_solo_candidato": 5
    },
    "tradicion": {
      "american": 5
    }
  }
}
```
