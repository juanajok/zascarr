# ADR 0028: Segundo lector de RAR con libarchive (`bsdtar`) cuando `unar` no puede

- Estado: **Aprobado por el PO** · 2026-12-02 (D1–D4, § «Decisiones del PO»). **Revisión 2** el mismo día tras el
  dictamen **NO APTO** de SecOps sobre `338b7d21`: interruptor **apagado** por defecto (D4 cambia), solo formato RAR
  (punto 7) y permisos antes de borrar (punto 8). **Pendiente del dictamen de SecOps** sobre el SHA nuevo
  (CLAUDE.md §5): no se fusiona código de BL-LEC6 sin él.
- **Revisado por el ADR 0029** (propuesto el 2026-12-03, BL-LEC7): libarchive de forky y D4 cambia a «encendido por
  defecto». Mientras el 0029 no esté aprobado y fusionado, rige lo que dice este ADR.
- **Revisa** el ADR 0015 (lector de RAR con `unar`): lo amplía, no lo deroga. Todo lo que el 0015 exige a `unar`
  se exige igual al segundo lector.
- Relacionado: `docs/design/especificacion-BL-LEC6.md` (contrato y pruebas), `especificacion-BL-PORT3.md`,
  `tests/fixtures/rar/LEEME.md`, ADR 0021 (lector propio).

## Contexto

### El caso real (2026-12-02)

Los números 18, 19, 20 y 21 de *AIDP* no se abren en el lector de ZascArr y sí en Perfect Viewer. Diagnóstico
hecho en la Pi (`6f6f82d7`, solo lectura) y en un contenedor `python:3.11-slim-trixie` con copias de los
números 18 y 23:

| Hecho | Medida |
|---|---|
| Formato | RAR 5.0, `-m5`, diccionario de 2–8 MiB, **no sólido**, sin cifrar, un solo volumen, solo JPG |
| `unar`/`lsar` 1.10.8 (los de la imagen) | `lsar -t`: 9 de 158 entradas fallan (n.º 18) y 8 de 128 (n.º 23) con «Attempted to read more data than was available». `unar` sale con código 1 |
| `unrar` 7.2.4 de RARLAB | `unrar t`: los dos archivos, **sin errores** |
| `bsdtar` 3.7.4 (libarchive, Debian trixie) | extrae 158/158 y 128/128, código 0; **SHA-256 idéntico** al de `unrar` en las 286 páginas |
| Efecto en ZascArr | el lector extrae el tebeo entero (`extraer_completo`); un código ≠ 0 da `ilegible` → «El archivo está dañado o no se puede leer.», recordado en memoria hasta reiniciar |
| Alcance | los n.º 18–21 seguro; casi con certeza los RAR 5 del 23 al 35 de la serie y otros RAR 5 de la biblioteca (no inventariado) |

Es **el mismo fallo** que el ADR 0015 ya aceptó como «limitación funcional» para el RAR 5 **sólido**
(`tests/test_lector_rar_real.py::test_rar_real_un_rar5_solido_no_se_lee_limitacion_conocida_de_unar`, mismo
mensaje). Ahora sabemos que **no se limita a los sólidos**: afecta a RAR 5 corrientes y deja tebeos enteros sin
lectura, portada ni conversión a CBZ.

### Lo que se probó de `bsdtar` (contenedor trixie, amd64; **no medido en la Pi**)

| Prueba | Resultado |
|---|---|
| Fixtures del repo | `minimo_rar4` ✔, `minimo_rar5` ✔, **`solido_rar5` ✔** (`unar` no puede), **`solido_rar4` ✘** (`unar` sí puede) |
| Los 7 RAR hostiles de SecOps (`tests/_rar_hostiles.py`) | **nada se escribe fuera del destino**. `traversal` → rechazado («Path contains '..'»); `absoluta` → se quita la `/`; `enlace` → deja un **enlace simbólico** dentro del destino; `comodines`/`salto` → nombre literal; `tamano_falso`/`tamano_mentira` → **código 0** (no avisa: hay que verificar tamaño y CRC fuera) |
| Una sola entrada por nombre | funciona escapando `\ * ? [ ]` con barra invertida; sin escapar, `[a]*?.jpg` da «Not found» |
| Memoria y tiempo (AIDP 18 y 23, tebeo entero) | RSS máx. **≈ 8 MiB**; 3,5 s y 5,4 s |
| Paquetes nuevos en la imagen | `libarchive-tools` 3.7.4-4+deb13u1 (239 KB) + `libarchive13t64` (881 KB) + `libxml2` (ya está) |

`bsdtar` y `unar` **se complementan**: cada uno lee un sólido que el otro no lee. Ninguno sustituye al otro sin
pérdida.

### Opciones

| Opción | Qué es | Valoración |
|---|---|---|
| **A. Segundo intento con `bsdtar`** | `lsar` lista como hoy y `unar` extrae primero; **solo si la extracción de `unar` falla con `ilegible`**, se repite con `bsdtar` en una carpeta nueva y se verifica tamaño y CRC contra el listado de `lsar` | **Recomendada.** No cambia nada de lo que hoy funciona (87 % de los CBR son RAR 4); arregla AIDP y el RAR 5 sólido; RAM despreciable |
| B. Sustituir `unar` por `bsdtar` | Todo con libarchive (listado incluido) | Descartada: pierde el RAR 4 sólido que hoy se lee; `bsdtar -t` no da CRC ni índice, así que se perdería la verificación; rehace un camino auditado |
| C. Saltarse las páginas que fallan | Abrir el tebeo con huecos | Descartada: un tebeo incompleto sin decirlo; el problema no es del archivo |
| D. `unrar` o el códec RAR de 7-Zip | Herramientas de RARLAB | Descartada: licencia no libre (`non-free`); la imagen se redistribuye con licencia GPL-3.0. El `7zip` de Debian main **no** trae RAR (comprobado: «Unsupported Method» en todas las entradas) |
| E. `libarchive` enlazada en Python (`libarchive-c`) | Biblioteca dentro del proceso | Descartada: un fallo de memoria del analizador tumbaría o comprometería la app sin la barrera del subproceso (el 0015 exige subproceso); además es una dependencia Python nueva |
| F. No hacer nada | Documentar la limitación | Descartada: la persona ve «dañado» en archivos sanos |

## Decisión

**Opción A.** `utils/lector_rar.py` gana un **segundo lector, `bsdtar`**, que solo entra cuando la extracción de
`unar` ha fallado por `ilegible` **después** de pasar todas las comprobaciones previas (listado, enlaces,
nombres, topes). Contrato completo en la especificación BL-LEC6. Puntos que fija este ADR:

1. **Mismo encierro que `unar`** (ADR 0015 §1): `_ejecutar` sin shell, ruta absoluta, entorno mínimo, grupo de
   procesos propio, tiempo, RSS (128 MiB), salida y bytes escritos acotados, **el mismo turno único** (no hay dos
   descompresores a la vez), carpeta temporal nueva y vacía. Además, opciones fijas: `-vvv --no-same-owner
   --no-same-permissions --no-xattrs --no-acls --no-fflags`; **nunca** `-P`, `--insecure` ni `-s`.
2. **El listado sigue siendo de `lsar`.** `bsdtar` no decide qué hay en el archivo: lo que extrae se compara
   **entrada a entrada** con el listado (nombre, tamaño y CRC32 cuando lo haya). Lo que no cuadre es `ilegible`.
   Un código 0 de `bsdtar` no prueba nada (con `tamano_mentira` sale 0).
3. **Solo para `ilegible`.** `cifrado`, `multivolumen`, `tiempo`, `ocupado`, `demasiado_grande`, `sin_imagenes`,
   `paquete` y los rechazos de las comprobaciones previas (enlace, nombre inseguro) **no** dan segundo intento.
4. **Opcional en tiempo de ejecución, obligatorio en la imagen.** Si `bsdtar` no está, todo se comporta como
   hoy (un aviso único en el registro, sin rutas). La CI exige `bsdtar` 3.7.4 en la imagen final.
5. **Interruptor propio:** `LECTOR_RAR_LIBARCHIVE_ENABLED` (solo en `config.py`; **`false` por defecto** desde la
   revisión 2, ver «Riesgo aceptado»). Apagado = comportamiento del ADR 0015, sin reconstruir la imagen.
   `LECTOR_RAR_ENABLED=false` sigue apagándolo todo.
6. **Marcas de portada:** se sube `CONTRATO_PORTADA_RAR` a 2 para que las portadas marcadas como fallidas se
   reintenten una vez con el segundo lector (`portada_rar.py` ya prevé subirlo «si cambia la herramienta»).
7. **Solo formato RAR** (revisión 2, H3 de SecOps). `bsdtar` 3.7.4 no deja fijar el formato de lectura y lo
   decide él: un RAR con un ZIP pegado lo lee como ZIP. Con `-vvv` imprime por la salida estándar
   `Archive Format: …`; se exige exactamente `RAR` o `RAR5` (y `Compression: none`) o el resultado es `ilegible`.
   Es una defensa de lógica: el analizador del otro formato ya ha corrido.
8. **Permisos antes de borrar** (revisión 2, H1 de SecOps). libarchive aplica el modo de los directorios del archivo
   al terminar aunque se pida `--no-same-permissions`; un directorio en modo 000 hacía que `rmtree` fallara en
   silencio y dejara residuos fuera de la cuota. Tras cada `bsdtar` se devuelve `u+rwx` a los directorios, y todos
   los borrados de temporales del lector y sus barridos al arrancar usan `borrar_arbol`.

## Qué NO cubre (riesgo residual que se pide aceptar)

- **Superficie nueva:** libarchive es otro analizador en C de archivos llegados por P2P, con el **mismo usuario y
  contenedor** que la app (igual que `unar`, ADR 0015).
- **CVE abiertas en `3.7.4-4+deb13u1`** (*tracker* de Debian consultado por SecOps el 2026-12-02):

  | CVE | Qué es | Trixie | ¿Se alcanza desde el lector? |
  |---|---|---|---|
  | CVE-2026-14164 | lector RAR 5, doble liberación | **vulnerable** (`no-dsa`, menor); corregida en 3.8.8-1 (sid) | **sí**, a voluntad con un archivo hostil |
  | CVE-2026-15028 | tar PAX, desbordamiento de montón | **vulnerable** (`no-dsa`, menor) | posible con un políglota; el punto 7 rechaza el resultado, no evita el análisis |
  | CVE-2025-25724 | `list_item_verbose`, retorno de `strftime` sin comprobar | vulnerable | `-vvv` (punto 7) pasa por esa función; requiere una configuración regional con fechas largas y el subproceso usa `LANG=C.UTF-8` fijo. Pendiente del dictamen de SecOps |
  | CVE-2025-60753 | opción `-s` | vulnerable | no (no se usa `-s`) |
  | CVE-2026-5745 | NULL al leer ACL en texto | vulnerable, «unimportant» | solo caída del subproceso |
  | CVE-2026-17591, CVE-2026-16517 | API `mac_metadata`, escritor ZIP | vulnerable | no (hipótesis razonada de SecOps) |
  | CVE-2024-20696, -26256, -48957, -48958; CVE-2025-5914 a -5918; CVE-2026-4111, -4424, -4426, -5121 | — | corregidas | — |

- **Riesgo aceptado (decisión del PO, revisión 2):** **no** se acepta CVE-2026-14164 por defecto. El interruptor
  viene **apagado** hasta que trixie publique la corrección; mientras tanto, encenderlo en una instalación es
  aceptar a sabiendas ese riesgo **y el de todos los formatos que libarchive analiza** (no solo RAR), con el mismo
  usuario que la app. Efecto esperable de la doble liberación: el subproceso aborta y el tebeo sale «ilegible»; no se
  descarta ejecución de código como `zascarr` dentro del contenedor.
- Solo entra en archivos que `unar` ya rechazó, pero **un archivo hostil puede forzar ese camino** a propósito:
  la superficie expuesta es la de libarchive completa, no «solo los RAR raros».
- Sin *fuzzing* ni análisis de código; las pruebas hostiles son las siete sondas RAR 4 del 0015 más las nuevas de
  la especificación.
- **NOT RUN:** arm64 y la Pi (RSS, tiempo con el USB en frío), multivolumen y cifrado reales con `bsdtar`.
- Una entrada RAR 5 que trae BLAKE2 y no CRC32 solo se verifica por tamaño (I2 de SecOps).

## Consecuencias

- **Con el valor por defecto nada cambia:** los RAR 5 que hoy salen «dañados» (AIDP 18–21 y siguientes) siguen así.
  Con el interruptor encendido se leen, dan portada y se pueden convertir a CBZ.
- **Cuando trixie corrija CVE-2026-14164** (y se revise de nuevo la tabla), una PR propia cambia el valor por
  defecto a `true`, con dictamen de SecOps; `scripts/comprobar_imagen_rar.py` exige la revisión exacta del paquete,
  así que una actualización de la imagen base obliga a pasar por ahí.
- **Cambia una limitación aceptada (AC-07 del 0015):** el RAR 5 sólido pasa a leerse. La prueba `xfail(strict)`
  de `test_lector_rar_real.py` y la expectativa de `scripts/comprobar_imagen_rar.py` se sustituyen por pruebas
  que exigen que se lea **por el segundo lector**.
- Imagen: `libarchive-tools` añade ≈ 1,1 MB; de sus ejecutables solo queda `bsdtar` (`bsdcat`, `bsdcpio` y
  `bsdunzip` se borran y `scripts/comprobar_imagen_rar.py` lo exige). El paquete se instala aunque el interruptor
  venga apagado: así encenderlo no exige reconstruir la imagen. Imagen final medida en amd64 el 2026-12-02:
  697.948.853 B (≈ 665,6 MiB), dentro del presupuesto de 750 MiB. RAM: ≈ 8 MiB de pico en el caso medido.
- **Comprobado en la imagen de producción (amd64, usuario `zascarr`, 2026-12-02):** AIDP 18 y 23 por
  `extraer_completo` dan 158 y 128 páginas (7–9 s en total; el segundo lector, 2–3 s), con las mismas huellas
  SHA-256 que `unrar` de RARLAB; `solido_rar5.cbr` da portada y los siete hostiles, el resultado esperado.
- En el peor caso, un archivo que falla con los dos lectores tarda el doble en dar el error; el tope de tiempo de
  cada lector no cambia.
- **Si aparece una CVE de libarchive aplicable**, se apaga el interruptor del punto 5 o se quita el paquete; el
  sistema vuelve exactamente al comportamiento del ADR 0015.
- Mismo deber de revisión que el 0015 en cada cambio de imagen base: repasar el *tracker* de libarchive y volver
  a correr `scripts/comprobar_imagen_rar.py`.

## Decisiones del PO (2026-12-02)

- **D1. Opción A**, segundo intento con `bsdtar` (B–F descartadas).
- **D2. En los tres caminos de extracción:** lector, portada y conversión/paquetes (comparten las funciones y el
  fallo es el mismo).
- **D3. Se retira la limitación AC-07** del ADR 0015: el RAR 5 sólido pasa a leerse por el segundo lector.
- **D4. Interruptor propio** `LECTOR_RAR_LIBARCHIVE_ENABLED`: permite retirar solo libarchive ante una CVE sin
  perder los RAR 4. ~~`true` por defecto~~ → **`false` por defecto** (revisión 2, C2 del dictamen de SecOps: el PO
  elige no aceptar CVE-2026-14164 por defecto hasta que Debian lo corrija).
