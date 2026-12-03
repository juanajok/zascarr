# Especificación — verificación efectiva de la barrera M4 (#443)

> **Estado: propuesta para revisión de SecOps.** No levanta el bloqueo de la
> CLI: la migración nueva sigue respondiendo `70 barrera_no_acreditada`. Quitar
> ese bloqueo es decisión de SecOps sobre el SHA final, con esta evidencia.

## 1. Problema

`guarda_ops4.verificar` acredita la guarda comprobando que el drop-in
`zz-ops4-guarda.conf` tiene los bytes esperados y que systemd lo lista en
`DropInPaths`. La propuesta ya advertía que eso **no acredita la condición
efectiva**. Una matriz en systemd 257 real (Debian 13; evidencia en
[ops4-evidencia-vm-barrera-2026-12-03.md](ops4-evidencia-vm-barrera-2026-12-03.md))
lo confirma: con la guarda instalada y listada, la unidad **se ejecuta** si otro
drop-in anula la lista de condiciones con `ConditionPathExists=` vacío y se
ordena después. Pasa con ese drop-in en `/etc`, en `/run`, en `service.d/` (de
tipo), en un prefijo (`zascarr-.service.d/`), en la plantilla, en una instancia
concreta o con el mismo nombre en `system.control`, que tiene más prioridad que
`/etc`.

`systemctl show -p Conditions` no sirve (imprime `[unprintable]`) y
`systemctl start` devuelve 0 aunque la condición impida ejecutar.

## 2. Oráculo

La propiedad D-Bus `org.freedesktop.systemd1.Unit.Conditions` (`a(sbbsi)`:
tipo, *trigger*, negada, parámetro, estado) es la lista **efectiva** tras
combinar fragmento y drop-ins. En los 16 casos de la matriz, la unidad no se
ejecutó si y solo si la lista contenía
`("ConditionPathExists", false, true, <marcador>, _)`. Una condición adicional
no la debilita (las no-*trigger* se combinan con Y).

## 3. Contrato — `guarda_ops4`

### 3.1 `consultar_condiciones(unidad) -> list[tuple]`

- `busctl call org.freedesktop.systemd1 /org/freedesktop/systemd1
  org.freedesktop.systemd1.Manager LoadUnit s <unidad>` → ruta del objeto.
- `busctl --json=short get-property org.freedesktop.systemd1 <ruta>
  org.freedesktop.systemd1.Unit Conditions`.
- Sin shell, `PATH` fijo, `LC_ALL=C`, plazo de 10 s. La ruta debe empezar por
  `/org/freedesktop/systemd1/unit/`; el JSON debe ser `{"type":"a(sbbsi)",
  "data":[...]}` con tuplas de 5 elementos de esos tipos. Si no → `ValueError`.

### 3.2 `verificar_efectiva(...) -> Informe`

Unidades consultadas:

| Unidad | Por qué |
|---|---|
| `zascarr-actualizar.service` | unidad fija |
| `zascarr-actualizar.socket` | socket |
| `zascarr-actualizar@ops4-sonda.service` | sonda de la plantilla del auxiliar |
| `zascarr-actualizar-trabajo@00000000000000000000000000000000.service` | sonda de la plantilla de trabajo |

Las sondas ven los drop-ins de plantilla, de prefijo y de tipo que heredaría
cualquier instancia. Para cada una, la guarda debe estar en la lista efectiva;
si falta → `Informe(False, "guarda_anulada")`; consulta fallida o ilegible →
`Informe(False, "guarda_ilegible")`.

Los drop-ins **de una instancia concreta** solo afectan a esa instancia y no
los ve ninguna sonda (caso C11). Por eso, además, se buscan en los directorios
de unidades de systemd (`/etc/systemd/system.control`,
`/run/systemd/system.control`, `/run/systemd/transient`,
`/run/systemd/generator.early`, `/etc/systemd/system`,
`/etc/systemd/system.attached`, `/run/systemd/system`,
`/run/systemd/generator`, `/usr/local/lib/systemd/system`,
`/usr/lib/systemd/system`, `/run/systemd/generator.late`) entradas
`zascarr-actualizar*@<algo>.service.d` o `.socket.d` con instancia no vacía. Si
existe alguna → `Informe(False, "dropin_de_instancia")`.

### 3.3 `verificar(...)`

Sigue exigiendo los bytes del drop-in en `/etc` **y además**
`verificar_efectiva(...).ok`. Lo llaman M4 y M6 del ejecutor (sin cambios en
su firma: devuelve `bool`).

## 4. Pruebas

| ID | Criterio | Prueba |
|---|---|---|
| BAR-1 | Guarda en la lista efectiva de las cuatro unidades → `ok` | `test_guarda_efectiva_en_todas` |
| BAR-2 | Lista vacía en una unidad → `guarda_anulada` | `test_lista_vacia_es_guarda_anulada` |
| BAR-3 | Otro marcador, no negada o con *trigger* → `guarda_anulada` | `test_condicion_parecida_no_vale` |
| BAR-4 | Condición adicional junto a la guarda → `ok` | `test_condicion_adicional_no_debilita` |
| BAR-5 | Consulta que falla o devuelve basura → `guarda_ilegible` | `test_consulta_fallida_es_ilegible` |
| BAR-6 | Drop-in de instancia en algún directorio → `dropin_de_instancia` | `test_dropin_de_instancia` |
| BAR-7 | Se consultan exactamente las cuatro unidades | `test_consulta_las_cuatro_unidades` |
| BAR-8 | `consultar_condiciones` analiza la salida real de `busctl` y rechaza tipos o rutas ajenos | `test_consultar_condiciones_analiza_busctl` |
| BAR-9 | `verificar` falla si la efectiva falla aunque el fichero sea correcto | `test_verificar_exige_efectiva` |
| BAR-VM | Matriz C0–C16 en systemd real | [evidencia](ops4-evidencia-vm-barrera-2026-12-03.md) |

## 5. Límites

- Root puede crear un drop-in entre la verificación y la sustitución; queda fuera
  del modelo (como cualquier edición manual de unidades con OPS4 en marcha). La
  verificación se repite en M6.
- Unidades transitorias propias (`systemd-run`) no usan nuestras unidades: fuera
  del modelo (C13).
- La evidencia es de systemd 257 (Debian 13, x86_64). La Pi (Raspberry Pi OS,
  aarch64) puede llevar otra versión: hay que repetir la matriz allí antes de
  activar.
