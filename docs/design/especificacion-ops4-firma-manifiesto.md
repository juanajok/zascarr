# Especificación — manifiesto OPS4 firmado por el PO (#443)

> **Estado: propuesta para aprobación del PO y revisión de SecOps.** Decisión del
> PO del 2026-12-03: el canal independiente que aprueba el manifiesto es **una
> firma SSH del PO** con una clave que no está en la Pi. No habilita ni despliega
> OPS4: la migración nueva sigue bloqueada con `70 barrera_no_acreditada`.

## 1. Problema

En `3e838008` el manifiesto se acepta si su SHA-256 coincide con
`ZASCARR_MANIFIESTO_SHA256`. Ese valor lo pone quien ejecuta el migrador en el
mismo equipo, y `--manifiesto` lo calcula desde el mismo checkout: no hay un
tercero que apruebe nada. La propuesta lo dejaba como pendiente («canal
independiente»).

## 2. Contrato

### 2.1 Claves — `deploy/ops/firma_ops4.py`

```python
CLAVES_PO: tuple[str, ...]               # claves públicas OpenSSH del PO
ESPACIO = "zascarr-ops4-manifiesto"       # namespace de ssh-keygen -Y
IDENTIDAD = "zascarr-po"                  # principal en allowed_signers
```

- El PO ha facilitado la clave `zascarr-po` con huella
  `SHA256:LMPROxaJ6a+YjxBm4RwjnRuzhqEG1U7vwBVeAKiqL0`. Es la única
  clave publicada inicialmente. Sin claves, ningún manifiesto se acepta.
- Solo `ssh-ed25519` (una línea `ssh-ed25519 <base64> [comentario]`).
  `validar_claves` rechaza con `ValueError` otro tipo, base64 inválido, saltos de
  línea o claves repetidas. La CLI la invoca y, si falla, responde `70 firmas`.
- Añadir o cambiar una clave es un cambio de código revisado, ligado al dictamen
  de SecOps del SHA que lo introduce. La clave privada nunca entra en el repo ni
  en la Pi.

### 2.2 Verificación — `verificar(datos, firma, *, claves=CLAVES_PO) -> bool`

1. Sin claves → `False`, sin ejecutar nada.
2. Escribe en un directorio temporal nuevo (`0700`) un `allowed_signers` con una
   línea por clave: `zascarr-po namespaces="zascarr-ops4-manifiesto" <clave>`, y
   la firma (`0600`).
3. Ejecuta, sin shell, con `PATH` fijo, `LC_ALL=C`, `HOME=/nonexistent` y plazo de
   10 s: `ssh-keygen -Y verify -f <allowed_signers> -I zascarr-po
   -n zascarr-ops4-manifiesto -s <firma>`, con `datos` por la entrada estándar.
4. `True` solo con código 0. Cualquier otro código, error o plazo → `False`.
   Borra siempre el directorio temporal.

Una firma hecha con otra clave, con otro *namespace* o sobre otros bytes da
`False`.

### 2.3 CLI

- `--si` exige `ZASCARR_MANIFIESTO` (ruta del manifiesto) y
  `ZASCARR_MANIFIESTO_FIRMA` (ruta de la firma). Ambos ficheros: regulares, de
  root, `nlink == 1`, sin seguir enlaces; manifiesto ≤ 64 KiB, firma ≤ 4 KiB.
  Falta alguno o no cumple → `64 manifiesto`.
- Firma no válida → `65 manifiesto`. Después se cotejan, como hasta ahora, SHA,
  origen, render y artefactos.
- El digest que se publica en D5 (`sha256_manifiesto`) se calcula de los bytes
  del manifiesto aceptado.
- `ZASCARR_MANIFIESTO_SHA256` se retira: si está definida, `64 entorno` antes de
  hacer nada.
- `--manifiesto` no cambia: escribe el manifiesto por la salida estándar y su
  digest por la de errores (solo informativo).

### 2.4 Procedimiento del PO (runbook)

```bash
ssh-keygen -Y sign -f ~/.ssh/zascarr_po -n zascarr-ops4-manifiesto manifiesto.json
# produce manifiesto.json.sig; se copian ambos al equipo como root 0600
```

El PO firma solo tras comprobar que el `sha` del manifiesto es el SHA revisado.

## 3. Pruebas (una por criterio)

| ID | Criterio | Prueba |
|---|---|---|
| FIR-1 | La lista publicada contiene exactamente la clave facilitada por el PO y es válida | `test_clave_publicada_del_po` |
| FIR-2 | `validar_claves` rechaza tipo, base64, salto de línea y repetidas | `test_validar_claves_rechaza_invalidas` |
| FIR-3 | Firma de una clave de la lista sobre esos bytes → `True` | `test_acepta_firma_de_clave_del_po` |
| FIR-4 | Firma de otra clave → `False` | `test_rechaza_firma_de_otra_clave` |
| FIR-5 | Firma con otro *namespace* → `False` | `test_rechaza_otro_namespace` |
| FIR-6 | Bytes alterados tras firmar → `False` | `test_rechaza_manifiesto_alterado` |
| FIR-7 | Lista vacía → `False` sin ejecutar `ssh-keygen` | `test_sin_claves_no_ejecuta_nada` |
| FIR-8 | `_manifiesto_aprobado`: firma válida → digest; sin firma → `None`; firma inválida → `False` | `test_manifiesto_aprobado_exige_firma` |
| FIR-9 | `ZASCARR_MANIFIESTO_SHA256` definida → `64 entorno` | `test_cli_rechaza_digest_por_entorno` |
| FIR-10 | Lista de claves inválida → `70 firmas` | `test_cli_claves_invalidas` |
| FIR-11 | El instalador copia `firma_ops4.py` | `test_instalador_incluye_firma` |

FIR-3 a FIR-6 y FIR-8 usan `ssh-keygen` real con claves generadas en un temporal.

## 4. Límites

- Requiere OpenSSH ≥ 8.1 en el equipo (`ssh-keygen -Y`). Raspberry Pi OS y
  Debian estables lo traen.
- Una clave comprometida del PO autoriza manifiestos hasta que un cambio de
  código la retire; no hay revocación en línea.
- La firma aprueba el manifiesto, no el código: el dictamen de SecOps sobre el
  SHA sigue siendo necesario.
