# Especificación — lectura de artefactos sin filtros de Git (H3-bis, #443)

> **Estado: propuesta para aprobación del PO y revisión de SecOps.** No habilita,
> no instala y no despliega OPS4. Cierra el hallazgo A de la segunda revisión
> (2026-12-02, base `5e2f31ec`). Completa «Ancla inmutable de los bytes (H3)» de
> [propuesta-ops4-migracion-entre-generaciones.md](propuesta-ops4-migracion-entre-generaciones.md).

## 1. Problema

`zascarr-migrar-ops4` corre como root sobre un checkout que es de otro usuario.
En `5e2f31ec` ejecuta allí dos órdenes de Git que obedecen la configuración
**local** del repositorio aunque se desactiven `core.fsmonitor`, los hooks y la
configuración global y de sistema:

| Orden | Dónde | Qué ejecuta |
|---|---|---|
| `git archive --format=tar <sha>` | `_extraer_snapshot` | `filter.<x>.smudge` de `.git/config` para rutas con `filter=<x>` en `.gitattributes` |
| `git status --porcelain` | `_arbol_limpio` | `filter.<x>.clean` cuando el stat del índice no coincide |

Reproducido con git 2.53. Quien pueda escribir en `.git/config` y
`.gitattributes` ejecuta comandos como root. Git no permite anular «todos los
filtros» con `-c`: hay que conocer cada nombre.

La propuesta vigente ya dice: «Root no ejecuta Git en un checkout mutable ni
toma de allí los bytes». El código no lo cumplía.

## 2. Contrato

Root solo usa órdenes de Git **de fontanería que no aplican atributos ni
filtros**: `rev-parse`, `ls-tree` y `cat-file blob` (sin `--filters` ni
`--textconv`). Ninguna otra orden de Git se ejecuta como root en el checkout.
Se mantienen `safe.directory=<repo>` acotado, `core.fsmonitor=`,
`core.hooksPath=/dev/null` y el entorno cerrado (`GIT_CONFIG_NOSYSTEM=1`,
`GIT_CONFIG_GLOBAL=/dev/null`, `HOME=/nonexistent`, `GIT_OPTIONAL_LOCKS=0`).

### 2.0 Propuesta para SecOps: objetos remotos y reemplazos

**Pendiente de aprobación del PO y revisión de SecOps; no acredita la Pi.**
SecOps señala además que estas defensas no resuelven por sí mismas la
contradicción con la garantía «Root no ejecuta Git en un checkout mutable»:
queda pendiente decidir una excepción expresa o una arquitectura que cumpla
esa garantía. Esta sección es incompleta hasta resolver esa decisión.
Una alternativa para estudiar es ejecutar Git con una identidad sin
privilegios, en un proceso aislado y sin descriptores privilegiados heredados,
y comprobar desde el proceso privilegiado los objetos y el manifiesto firmado.
El diseño debe fijar cómo se selecciona y valida la identidad, el acceso al
repositorio, el control de recursos y las carreras; aún no se autoriza esa
alternativa ni se presume que resuelva todas las vías de configuración Git.
SecOps pide además que root trate la respuesta como adversaria y compruebe la
cadena completa commit → árboles → ruta → blob contra el SHA anclado, o que se
defina una garantía equivalente del manifiesto firmado. Un OID comunicado por
el propio hijo no acredita pertenencia al commit. Es preciso especificar cómo
verifica el PO el manifiesto que firma, y cubrir también `--seco` y reentrada.
La identidad, grupos, capacidades, descriptores, red, escritura, límites de
IPC y terminación del grupo requieren contrato y pruebas. Si se adopta esta
alternativa, deben revisarse §§2, 2.1, 2.2 y H3B-9, que hoy prescriben Git
como root.
En todas las invocaciones Git del migrador se añaden al entorno cerrado
`GIT_NO_LAZY_FETCH=1`, `GIT_ALLOW_PROTOCOL=` (lista permitida vacía) y
`GIT_NO_REPLACE_OBJECTS=1`. Un objeto ausente se rechaza; no se recupera mediante
un remoto ni se ejecuta un transporte. El commit y sus árboles y blobs se leen
sin aplicar `refs/replace`.

Git antiguo puede ignorar `GIT_NO_LAZY_FETCH`. La lista de protocolos vacía es
una defensa adicional, no se presupone que baste para versiones arbitrarias:
antes de cualquier Git contra el checkout, incluidos `--seco`, `--si`,
`--manifiesto` y reentrada, deberá rechazarse sin efectos si el binario y
empaquetado del host no están acreditados. **Pendiente de diseño:** mecanismo
que verifica esa acreditación sin confiar únicamente en el número de versión ni
en una lectura de configuración mutable; código y motivo del rechazo. No se
autoriza activar, instalar ni desplegar por añadir estas variables.

En Git 2.53.0, una prueba aislada con un blob ausente, un remoto promisor,
`protocol.ssh.allow=always` y un transporte SSH que crea un testigo observó el
testigo sin defensas; por separado,
`GIT_NO_LAZY_FETCH=1` y `GIT_ALLOW_PROTOCOL=` impidieron su creación y el
comando rechazó el objeto. Esta evidencia no cubre Git de la Pi.

### 2.1 Snapshot del commit — `_extraer_snapshot(repo, sha) -> str`

1. `git ls-tree -z --full-tree <sha> -- <origen…>` con los 14 orígenes de
   `identidad_ops4.ARTEFACTOS`, y nada más.
2. Cada origen debe aparecer **exactamente una vez**, con tipo `blob` y modo
   `100644` o `100755`. Un enlace simbólico (`120000`), un submódulo, un árbol,
   un origen ausente o repetido → `ValueError`; no se escribe nada.
3. Para cada origen, `git cat-file blob <oid>`; los bytes deben cumplir el
   identificador del objeto (SHA-1 para `oid` de 40 hex, SHA-256 para 64) y el
   tope `ficheros_ops4.MAX_FICHERO`. Si no → `ValueError`.
4. Se escriben en un directorio temporal nuevo (`mkdtemp`, root `0700`), en la
   misma ruta relativa, con `O_EXCL|O_NOFOLLOW` y modo `0600`. Solo existen los
   14 ficheros del catálogo.
5. Cualquier fallo borra el directorio y eleva. Devuelve la ruta del directorio.

### 2.2 Árbol limpio — `_arbol_limpio(repo) -> bool`

Sustituye `git status`. Solo mira los 14 artefactos, que son lo único que el
plan usa:

1. `git ls-tree -z --full-tree HEAD -- <origen…>` como en 2.1 (mismas reglas).
2. Para cada origen, lee el fichero del árbol de trabajo (regular, sin seguir
   enlaces, tope `MAX_FICHERO`) y calcula en Python su identificador de objeto
   Git (`blob <len>\0<bytes>`).
3. `True` solo si los 14 coinciden con su `oid`. Cualquier diferencia, error,
   fichero ausente o tipo distinto → `False`.

No se comprueba el resto del árbol: los bytes que se instalan salen del commit
(2.1), no del árbol de trabajo. La guarda se conserva para que el operador no
crea instalar lo que ve en disco cuando no es así (P5).

### 2.3 Qué modos usan el snapshot

`--seco`, `--si` y `--manifiesto` planifican **desde el snapshot**, también en
la reentrada con registro `migrada`. Hasta ahora `--seco` planificaba sobre el
checkout.

### 2.4 Salidas

Sin cambios de códigos: un fallo del snapshot sigue siendo `69 snapshot`; un
artefacto distinto del commit, `64 arbol` (`--manifiesto`: `64 sha`, como hoy).

## 3. Pruebas (una por criterio)

| ID | Criterio | Prueba |
|---|---|---|
| H3B-1 | El snapshot no ejecuta `smudge` | `test_snapshot_no_ejecuta_filtros_del_repo` |
| H3B-2 | `_arbol_limpio` no ejecuta `clean` | `test_arbol_limpio_no_ejecuta_filtros_del_repo` |
| H3B-3 | El snapshot da los bytes del commit, no los del árbol | `test_snapshot_usa_los_bytes_del_commit` |
| H3B-4 | El snapshot solo contiene los 14 artefactos | `test_snapshot_solo_contiene_el_catalogo` |
| H3B-5 | Enlace simbólico en el commit → rechazo | `test_snapshot_rechaza_enlace_simbolico` |
| H3B-6 | Artefacto ausente en el commit → rechazo y sin restos | `test_snapshot_rechaza_artefacto_ausente` |
| H3B-7 | Árbol con un artefacto modificado → `False` | `test_arbol_limpio_detecta_artefacto_modificado` |
| H3B-8 | Árbol igual al commit → `True` | `test_arbol_limpio_acepta_arbol_igual_al_commit` |
| H3B-9 | Root solo invoca `rev-parse`, `ls-tree` y `cat-file blob` | `test_root_solo_usa_fontaneria_git` |
| H3B-10 | `--seco` planifica desde el snapshot | `test_seco_planifica_desde_el_snapshot` |
| H3B-11 | Objeto o árbol ausente y remoto promisor, con protocolo permitido localmente: rechazo sin transporte; control sin defensa sí lo invoca | Git real con testigo, cada barrera por separado y transportes/ayudantes pertinentes |
| H3B-12 | Reemplazos de commit y árbol no cambian los bytes originales del snapshot | Git real con `git replace` |
| H3B-13 | Todas las invocaciones reciben las tres variables; host no acreditado rechaza antes de Git | Entorno exacto en todas las rutas; `--seco` y `--si` completos |

Las pruebas H3B-1/2 usan un repositorio Git real en un temporal con
`filter.x.smudge`/`clean` que crean un fichero testigo; pasan si el testigo no
existe. No necesitan root.

## 3.1 Propuesta transitoria: bloquear el acceso al checkout

**Aprobado por el PO; pendiente de dictamen de SecOps sobre el SHA final.**
Mientras no exista una arquitectura
acreditada de lectura, `--seco`, `--si`, `--manifiesto` y `--recuperar`
responden `70 rechazado / git_no_acreditado`, antes de llamar a Git, al lector
de origen auditado, al planificador o a cualquier función que modifique el host.
No crean snapshots, cerrojos ni marcadores. Las validaciones de sintaxis, root,
rutas, identificador y variables retiradas pueden rechazar antes; la ruta válida
no debe consultar ni el SHA ni el estado de limpieza. `--origen` sigue siendo de
solo lectura y no consulta Git; `--archivar` conserva su bloqueo existente.
Tras esas validaciones previas, el rechazo usa exactamente el esquema JSON v1
habitual, con `codigo=70`, `resultado=rechazado`, `motivo=git_no_acreditado` y
`fase`, `id` e `identidad` nulos. Se aplica también con SHA ausente o ID de
recuperación mal formado: no son comprobaciones previas al bloqueo. `--help`
sigue sin consultar el repositorio.

Comprobaciones exigidas: los cuatro modos válidos rechazan con ese código y
motivo sin invocar `sha_fn`, `limpio_fn`, `snapshot_fn`, `admitir_fn`,
`preparar_fn` ni `ejecutar_fn`; una prueba con repositorio promisor y transporte
testigo acredita que la entrada completa no invoca el transporte. No introducir
una opción de CLI, variable de entorno o parámetro de producción que desactive
el bloqueo. Actualizar los escenarios de diagnóstico afectados. Este bloqueo
transitorio no resuelve la futura lectura segura ni autoriza la migración.
Cubrir reentrada `migrada`, variables retiradas y ausencia de snapshots,
cerrojos, D3 y D5, además de `--origen`, `--archivar` y `--help` sin Git.
Conservar pruebas de componentes aislados; no presentar el bloqueo de esta CLI
como eliminación de otros usos de Git en el proyecto ni de las funciones
internas importables. Las demás rutas de actualización requieren su propia
evaluación antes de habilitarse.

## 4. Fuera de alcance

- La fuente de los orígenes admitidos (hallazgo B) y la comparación del origen
  del manifiesto (C): dependen de una decisión del PO.
- La matriz P1–P12 (D) se ajusta aparte en `ops4-pruebas-vm.md`.
