# ADR 0029: libarchive de Debian forky en la imagen y segundo lector de RAR encendido por defecto

- Estado: **Aprobado por el PO** · 2026-12-03 (D1–D3). Pendiente del dictamen de SecOps sobre el SHA final
  (CLAUDE.md §5): no se fusiona sin él.
- **Revisa** el ADR 0028: cambia su D4 (interruptor apagado por defecto) y su apartado «Riesgo aceptado». El resto
  del 0028 sigue: cuándo entra el segundo lector, encierro, verificación contra `lsar`, punto 7 (solo RAR) y punto 8
  (permisos antes de borrar).
- Relacionado: `docs/design/especificacion-BL-LEC7.md` (contrato y pruebas), ADR 0015, ADR 0028.

## Contexto

El objetivo de BL-LEC6 era leer los RAR 5 que `unar` 1.10.8 no sabe extraer (AIDP 18–21 y otros de la biblioteca).
Se fusionó (#1367) con el segundo lector **apagado por defecto**: la libarchive de trixie (`3.7.4-4+deb13u1`) tiene
abierta CVE-2026-14164, una doble liberación en el lector de RAR 5, y el PO no la aceptó. Con el valor por defecto,
la biblioteca sigue igual que antes: AIDP 18 no se abre (comprobado en la Pi el 2026-12-03).

**Debian no va a corregirla en trixie a corto plazo** (*tracker* consultado el 2026-12-03): `vulnerable (no DSA)`,
nota «Minor issue», sin versión corregida ni subida en `trixie-security` o `trixie-proposed-updates`. Está corregida
en bookworm (`3.6.2-1+deb12u5`, DLA-4762-1), en libarchive 3.8.8 y en forky/sid (`3.8.11-1`).

### Alternativas medidas (2026-12-03, AIDP 18–21 copiados de la Pi, contenedor sin red, uid 1000)

| Alternativa | AIDP 18–21 | CVE abiertas en la versión disponible | Coste |
|---|---|---|---|
| **A. libarchive `3.8.11-1` de forky** | 158/178/155/126 páginas, código 0; **SHA-256 idéntico al de `unrar`**; 2,3–5,3 s; pico ≈ 9,6 MB | ninguna de las del 0028 (14164, 15028, 16517, 17591, 25724, 60753, 5745: todas `fixed` en forky). Queda CVE-2023-30571 (directorios con escritura para todos), «unimportant» | mismo código de BL-LEC6; cambia el origen de 3 paquetes (`libarchive13t64`, `libarchive-tools`, `libxml2-16`) |
| B. `unrar` 7.1.8 de RARLAB (`non-free`) | iguales (referencia); 1,1–2,3 s; ≈ 15 MB | CVE-2026-14191 (`.rev`, volúmenes de recuperación; no se usaría) | licencia no libre (revisión de `LEGAL.md`), un tercer lector con su propio contrato y pruebas |
| C. 7-Zip con `7zip-rar` | no probado | 15 CVE abiertas en `7zip` de trixie | descartada |
| D. `unar` más nuevo | no existe: los commits de XADMaster posteriores a 1.10.8 no tocan RAR 5 | — | descartada |
| E. Esperar a trixie | — | — | sin fecha; `no-dsa` puede no llegar nunca |

En A, `bsdtar -vvv` sigue imprimiendo `Archive Format: RAR5,  Compression: none`, así que el punto 7 del 0028 vale
sin cambios, y los directorios extraídos salen `drwxr-xr-x` (CVE-2023-30571 no se manifiesta con
`--no-same-permissions`).

## Decisión

1. **D1. La imagen instala libarchive de forky** (A). Solo `libarchive13t64`, `libarchive-tools` y su dependencia
   `libxml2-16` vienen de forky; todo lo demás, de trixie. Se fija con preferencias de APT: forky con prioridad 1
   para todo y prioridad 990 solo para esos tres paquetes. Si una versión futura de forky necesitara otra
   dependencia de forky (por ejemplo, una libc más nueva), la construcción **falla** en vez de arrastrarla.
2. **D2. Versión mínima, no exacta:** la construcción falla si `libarchive13t64` es menor que `3.8.11-1` (la medida),
   y `scripts/comprobar_imagen_rar.py` exige lo mismo y que ningún otro paquete venga de forky. Fijar la versión
   exacta rompería las construcciones en la Pi en cuanto forky publique otra (Debian retira la anterior) y dejaría
   fuera sus correcciones.
3. **D3. El segundo lector viene encendido por defecto** (`LECTOR_RAR_LIBARCHIVE_ENABLED`, `true`). El interruptor se
   queda para apagarlo; una instalación con `false` explícito en su `.env` lo conserva.

## Riesgo aceptado (D1–D3, aprobadas por el PO)

- **Superficie por defecto:** cualquier archivo que `unar` rechace por `ilegible` llega a libarchive. Un archivo
  hostil puede forzar ese camino. Mitigación: el encierro del 0015/0028 (subproceso sin shell, entorno mínimo,
  topes de tiempo, RSS y escritura, turno único), solo RAR (punto 7) y verificación contra `lsar`.
- **Forky es la versión de pruebas de Debian:** sus correcciones de seguridad llegan por migración desde sid (mínimo
  ~2 días, a veces más por transiciones) y no hay `forky-security`. Las actualizaciones de la imagen recogen la
  versión vigente de forky al construir.
- **Una construcción puede fallar** si forky cambia de forma incompatible (D1). `update.sh` lo trata como cualquier
  fallo de construcción: el contenedor anterior sigue en marcha y se indica el `rollback.sh`. El arreglo es una PR.
- **NOT RUN hasta la PR:** arm64 (lo cubre el job «Build de la imagen Docker ARM64») y la Pi (M1–M5).

## Consecuencias

- AIDP 18–21 y los demás RAR 5 que hoy salen «dañados» se leen, dan portada y se pueden convertir **sin que el
  coleccionista toque nada**.
- La prueba de la versión de libarchive del 0028 (`REVISION_LIBARCHIVE` exacta) pasa a mínima (D2).
- Cuando trixie (o la siguiente estable) traiga una libarchive corregida, una PR quita el origen forky y vuelve a
  trixie, con dictamen de SecOps.

## Nota N1 (2026-12-04): avisos abiertos de `libxml2-16`

`libxml2-16`, que llega de forky junto con libarchive, tiene **8 CVE abiertas** (CVE-2026-137067 a CVE-2026-137082)
sin corregir en forky, trixie ni sid. SecOps las da por **inalcanzables** en ZascArr: libarchive solo usa libxml2
para el formato xar, y el lector rechaza todo lo que `bsdtar -vvv` no identifique como RAR o RAR5 (punto 7 de la
decisión). No cambia D1–D3. Se revisa cuando Debian publique la corrección o si el lector admite otro formato.

**Medido en la Pi (2026-12-03/04):** M1–M4 de BL-LEC6 PASS con esta imagen y el interruptor por defecto; M5
(conversión a CBZ de AIDP 18) PASS el 2026-12-04, tras arreglar la conversión de la ficha (BL-CONV1).
Detalle en `docs/BACKLOG.md` (BL-LEC6, BL-LEC7, BL-LEC8 y BL-CONV1).
