# Especificación — orígenes auditados en el código (#443)

> **Estado: propuesta para aprobación del PO y revisión de SecOps.** No habilita,
> no instala y no despliega OPS4. Cierra los hallazgos B y C de la segunda
> revisión (2026-12-02, base `5e2f31ec`). Decisión del PO del 2026-12-02: la
> lista de versiones de origen admitidas vive **en el código**, no en una
> variable de entorno.

## 1. Problema

En `5e2f31ec` la CLI admite como origen cualquier identidad que el operador ponga
en `ZASCARR_ORIGEN_ADMITIDO`, y `--origen` imprime la identidad instalada: basta
copiarla para admitir lo que haya en el host. La propuesta lo prohíbe («No se
genera la lista de orígenes permitidos a partir de lo que se encuentre
instalado»). Además (C), `--si` trata la variable como lista separada por comas,
pero el manifiesto compara su `origen` con la variable entera, así que con dos
orígenes `--si` siempre falla.

## 2. Por qué la lista guarda commits y no identidades

La identidad de una generación instalada se calcula sobre los bytes **ya
renderizados** (rutas, repositorio y grupo de cada host). Dos instalaciones de
la misma versión con perfiles distintos dan identidades distintas, así que una
lista fija de identidades no serviría. Por eso la lista guarda el **SHA del
commit auditado**: el migrador reconstruye en cada host la identidad que esa
versión tendría con su perfil y la compara con la instalada.

## 3. Contrato

### 3.1 Lista — `deploy/ops/origenes_ops4.py`

```python
@dataclass(frozen=True)
class OrigenAuditado:
    sha: str        # commit auditado, 40 hex minúsculas
    dictamen: str   # referencia breve al dictamen de SecOps que lo admite

ORIGENES_AUDITADOS: tuple[OrigenAuditado, ...] = ()
```

- **Vacía en este cambio**: ninguna generación OPS4 se ha auditado ni
  desplegado. Mientras esté vacía, toda migración se rechaza con
  `65 origen_no_admitido` (falla cerrada).
- Añadir una entrada es un cambio de código revisado y ligado al dictamen de
  SecOps del SHA que la añade. `validar(origenes)` rechaza con `ValueError` un
  SHA que no sea de 40 hex minúsculas, SHA repetidos o un `dictamen` vacío; la
  CLI lo invoca y, si falla, responde `70 origenes`.
- El instalador copia el módulo con los demás y `--quitar` lo retira.

### 3.2 Admisión — `_origen_admitido(repo, render, identidad, *, auditados, snapshot_fn) -> str | None`

Para cada `OrigenAuditado`, en orden:

1. Copiar sus 14 artefactos con `_extraer_snapshot(repo, origen.sha)` (H3-bis:
   solo fontanería de Git). Si el commit no está en el repositorio, o no tiene
   exactamente el catálogo actual de 14 artefactos, esa entrada no se puede
   admitir y se pasa a la siguiente.
2. `plan_ops4.planificar(snapshot, render=render)` con el perfil del host.
3. Si `plan.identidad_generacion == identidad`, devolver `origen.sha`.
4. Borrar siempre el snapshot.

Sin coincidencias, `None`. No lee variables de entorno.

Límite aceptado: una versión cuyo catálogo de artefactos sea distinto del
actual no se puede declarar origen; habrá que tratarla aparte cuando exista.

### 3.3 Uso en la CLI

- `--seco`, `--si` y `--manifiesto` calculan la identidad instalada
  (`origen_fn`) y la pasan a `admitir_fn` (por defecto `_origen_admitido`).
  `None` → `65 origen_no_admitido`, sin marcador ni registro.
- `ZASCARR_ORIGEN_ADMITIDO` deja de leerse. Si está definida, la CLI responde
  `64 entorno` antes de hacer nada: evita que un operador crea que la sigue
  gobernando.
- **Manifiesto (C):** `--manifiesto` escribe como `origen` la identidad
  instalada (ya admitida). `--si` exige `manifiesto["origen"] ==` la identidad
  instalada; una sola identidad, sin listas.
- `--origen` sigue siendo un diagnóstico y no admite nada.

## 4. Pruebas (una por criterio)

| ID | Criterio | Prueba |
|---|---|---|
| ORG-1 | La lista publicada está vacía y es válida | `test_lista_publicada_vacia_y_valida` |
| ORG-2 | `validar` rechaza SHA mal formado, repetido o dictamen vacío | `test_validar_rechaza_entradas_invalidas` |
| ORG-3 | Un commit auditado cuya generación renderizada coincide se admite | `test_admite_commit_auditado_que_coincide` |
| ORG-4 | Misma versión, otro perfil de render → no admitida | `test_otro_render_no_coincide` |
| ORG-5 | Commit auditado ausente del repositorio → se salta, sin restos | `test_commit_ausente_se_salta` |
| ORG-6 | Identidad que no sale de ningún commit auditado → `None` | `test_identidad_no_auditada_no_se_admite` |
| ORG-7 | `--seco` y `--si` rechazan con `65 origen_no_admitido` si `admitir_fn` da `None` | `test_cli_rechaza_origen_no_admitido` |
| ORG-8 | `ZASCARR_ORIGEN_ADMITIDO` definida → `64 entorno`, sin preparar | `test_cli_rechaza_variable_retirada` |
| ORG-9 | El manifiesto compara su `origen` con la identidad instalada | `test_manifiesto_compara_origen_con_la_instalada` |
| ORG-10 | `--manifiesto` escribe como `origen` la identidad instalada admitida | `test_generar_manifiesto_usa_la_instalada` |
| ORG-11 | Lista inválida → `70 origenes` | `test_cli_lista_invalida` |
| ORG-12 | El instalador copia y retira `origenes_ops4.py` | `test_instalador_incluye_origenes` (en `tests/test_instalar_ops4.py`) |

ORG-3 a ORG-6 usan un repositorio Git real en un temporal con los 14
artefactos.

## 5. Fuera de alcance

- El canal independiente para publicar el digest del manifiesto sigue
  pendiente.
- La barrera de systemd de M4 sigue sin acreditar: la migración nueva sigue
  bloqueada con `70 barrera_no_acreditada`.
