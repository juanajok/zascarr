# Piloto de G0-b con el agente: guía para la Pi (`elegir_edicion`)

La ejecuta el PO. Contrato: `especificacion-BL-IA03.md` §8 y §8.1. **El paso 5 envía datos a tu proveedor
de IA y gasta dinero**; los anteriores no envían nada ni gastan.

Necesitas en la Pi, en `~/g0b/`, el `expediente.json` con el resultado del botón y el CSV de anotación sellado,
renombrado a `anotacion.csv`. Los dos tienen datos de tu biblioteca: no los subas al repo.

Todos los comandos se ejecutan **desde la carpeta del repo en la Pi**. Las líneas de registro (`[info ]`, `[warning ]`) que salen junto al resultado son normales.

Ensayada el 2026-12-10 en contenedores locales sin salida a internet, con un proveedor simulado y datos sintéticos (pasos 3 a 6). El paso 1 y las pantallas de Ajustes no se ensayaron.

## 1. Desplegar `main`

Hace copia de la base antes y aplica las migraciones.

```bash
sudo bash scripts/update.sh --rama main
```

## 2. Configurar la IA

En **Ajustes → Investigar con IA**: activa la función y rellena la dirección, la clave y el modelo. Para que
el tope en euros sirva, elige **pago por uso** y pon las dos tarifas y un presupuesto mensual. Deja encendidas
las mismas fuentes de metadatos que tenías al congelar el expediente.

## 3. Copiar los scripts y los datos al contenedor

La imagen no incluye los scripts de medición.

```bash
sudo docker exec zascarr-orquestador mkdir -p /tmp/g0b
```

```bash
sudo docker exec -i zascarr-orquestador sh -c 'cat > /tmp/g0b/g0b.py' < scripts/medicion/g0b.py
```

```bash
sudo docker exec -i zascarr-orquestador sh -c 'cat > /tmp/g0b/medir_ambiguedad_cola.py' < scripts/medicion/medir_ambiguedad_cola.py
```

```bash
sudo docker exec -i zascarr-orquestador sh -c 'cat > /tmp/g0b/expediente.json' < ~/g0b/expediente.json
```

```bash
sudo docker exec -i zascarr-orquestador sh -c 'cat > /tmp/g0b/anotacion.csv' < ~/g0b/anotacion.csv
```

## 4. Comprobación previa (no envía nada)

No muestra la clave. Di «no» a continuar si alguna línea no es la que esperas.

```bash
sudo docker exec -i zascarr-orquestador python - <<'PY'
import asyncio, sys
sys.path.insert(0, "/tmp/g0b")
import g0b
from zascarr.services import ia_coste, ia_mensaje, ia_saneado
from zascarr.services.ia_ajustes import ia_configurada
from zascarr.services.investigar_pendiente import carpeta_utilizable

async def main():
    await g0b._recargar_ajustes(g0b._url_de_la_base())
    a = g0b._ajustes_de_la_instalacion()
    exp = g0b.cargar_expediente("/tmp/g0b/expediente.json")
    t = exp["tareas"]["elegir_edicion"]
    g0b.comprobar_sellado("/tmp/g0b/anotacion.csv", t.get("huella_anotacion"))
    fuentes = [f for f, c in {"comic_vine": "comicvine_enabled", "anilist": "anilist_enabled",
               "tebeosfera": "tebeosfera_enabled", "gcd": "gcd_enabled"}.items() if getattr(a, c, False)]
    valores = ia_saneado.valores_de_la_instalacion(a)
    sin_carpeta = sum(1 for c in t["muestra"]
                      if t["foto"][c].get("carpeta") and not carpeta_utilizable(t["foto"][c]["carpeta"], valores))
    n = len(t["muestra"])
    print("IA activada y configurada:", bool(a.ia_enabled and ia_configurada(a)))
    print("Modo de coste:", a.ia_modo_coste, "| presupuesto mensual:", a.ia_presupuesto_mensual_eur, "EUR")
    print("Fuentes encendidas:", fuentes, "| al congelar:", exp["fuentes"])
    print("Casos:", n, "| anotación sellada: sí | botón evaluado:", len(t["propuestas"].get("boton", {})) == n)
    print("Casos cuya carpeta no usará el agente:", sin_carpeta)
    if a.ia_modo_coste == "por_uso":
        llamada = ia_coste.estimar(b"x" * ia_mensaje.TOPE_BYTES, settings=a).eur
        print("Peor caso por llamada:", llamada, "EUR | de toda la tarea:", llamada * 2 * n, "EUR")

asyncio.run(main())
PY
```

## 5. Ejecutar (gasta)

**Sobre el tope.** Una tarea se evalúa entera: si el tope no alcanza, la ejecución para con 75, **lo gastado
queda gastado** y no se guarda ninguna propuesta. Por eso conviene poner como tope el «peor caso de toda la
tarea» del paso 4 (el gasto real suele ser mucho menor, porque la estimación supone el mensaje máximo y dos
llamadas por caso) y un presupuesto mensual igual o mayor. Si ese importe te parece demasiado, no ejecutes.

Puede tardar hasta 2 minutos por caso: lánzalo dentro de `tmux` o `screen` para que no dependa de la conexión.
Cambia `1.00` por tu tope.

```bash
sudo docker exec zascarr-orquestador python /tmp/g0b/g0b.py evaluar --expediente /tmp/g0b/expediente.json --tarea elegir_edicion --estrategia agente --tope-eur 1.00 --salida /tmp/g0b/expediente-agente.json
```

```bash
echo $?
```

| Código | Qué ha pasado |
|---|---|
| 0 | Terminada. El resultado está en `expediente-agente.json`; el original no se toca |
| 64 | Falta el tope o no es válido. No se envió nada |
| 65 | El expediente no vale (sin sellar o alterado). No se envió nada |
| 69 | La IA está apagada o incompleta. No se envió nada |
| 75 | Parada a mitad (el mensaje dice por qué). No hay propuestas; el gasto queda apuntado en Ajustes |
| 1 | Error inesperado. Tampoco guarda propuestas |

## 6. Guardar el resultado y ver el informe

```bash
sudo docker exec zascarr-orquestador cat /tmp/g0b/expediente-agente.json > ~/g0b/expediente-agente.json
```

```bash
sudo docker exec zascarr-orquestador python /tmp/g0b/g0b.py informe --expediente /tmp/g0b/expediente-agente.json --tarea elegir_edicion --csv /tmp/g0b/anotacion.csv
```

Si el informe sale con **65** y dice «falta el acta sellada de revisión», pide la **revisión ciega** (hay propuestas sobre casos que anotaste como indeterminables):

```bash
sudo docker exec zascarr-orquestador python /tmp/g0b/g0b.py revision-exportar --expediente /tmp/g0b/expediente-agente.json --tarea elegir_edicion --csv /tmp/g0b/anotacion.csv --revision /tmp/g0b/revision.csv
```

```bash
sudo docker exec zascarr-orquestador cat /tmp/g0b/revision.csv > ~/g0b/revision.csv
```

Rellena la columna `veredicto` (`es_la_edicion`, `no_lo_es` o `no_se_puede_saber`), súbelo y séllalo:

```bash
sudo docker exec -i zascarr-orquestador sh -c 'cat > /tmp/g0b/revision.csv' < ~/g0b/revision.csv
```

```bash
sudo docker exec zascarr-orquestador python /tmp/g0b/g0b.py revision-sellar --expediente /tmp/g0b/expediente-agente.json --tarea elegir_edicion --revision /tmp/g0b/revision.csv
```

```bash
sudo docker exec zascarr-orquestador python /tmp/g0b/g0b.py informe --expediente /tmp/g0b/expediente-agente.json --tarea elegir_edicion --csv /tmp/g0b/anotacion.csv --revision /tmp/g0b/revision.csv
```

El sello modifica el expediente: vuelve a guardarlo con el primer comando de este paso.

## 7. Limpiar

Cuando tengas copiado el resultado:

```bash
sudo docker exec zascarr-orquestador rm -rf /tmp/g0b
```

La función puede quedarse activada o desactivarse en Ajustes; hoy ninguna pantalla la usa para investigar.
