# BL-CONV2 — Convertir a CBZ los CBR de más de 150 MB

Historia: #1408. Estado: **aprobada por el PO el 2026-12-04** (D1–D4). Revisa la decisión del PO de #477 (conversión acotada a 150 MiB).

## 1. Problema

AIDP 19, 20 y 21 (241–275 MiB) se leen, pero «Convertir a CBZ» los rechaza por superar 150 MB.

## 2. Por qué existe el tope y qué se ha medido ahora (2026-12-04)

BL-CNV0 (`benchmark-BL-CNV-datos.md`) puso el tope porque dos CBR de 215 y 296 MiB alcanzaban un pico de cgroup de
512 MiB, el límite del contenedor. Ese pico **incluye la caché de páginas**, que el núcleo libera cuando hace falta;
en la misma medición la memoria de los procesos no pasaba de 117 MiB. Además el método cambió (#564: se extrae
entrada a entrada).

Medido en local (PC x86_64, imagen de BL-LEC7, `construir_cbz` sin el tope, copias de AIDP 19–21, salida en disco,
sin swap):

| Límite del contenedor | AIDP 19 (265 MiB, 178 pág.) | AIDP 20 (241 MiB, 155) | AIDP 21 (275 MiB, 126) |
|---|---|---|---|
| 512 MiB | 19,2 s; memoria de procesos ≤ 73 MiB | 16,8 s; ≤ 70 | 16,6 s; ≤ 75 |
| 256 MiB | 19,5 s, sin OOM | 18,1 s, sin OOM | 19,0 s, sin OOM |
| 160 MiB | 22,0 s, sin OOM | 18,7 s, sin OOM | 17,7 s, sin OOM |

**No medido:** la Pi (M1), archivos entre 300 y 500 MiB y RAR **sólidos** grandes (no hay copia local). Cuántos CBR
de la biblioteca caen entre 150 y 500 MiB tampoco se sabe: el censo solo dice que 126 pasan de 300 MB.

## 3. Riesgos que abre subir el tope

1. **RAR sólidos** (127 de 4.531 en el censo): extraer entrada a entrada obliga a descomprimir todo lo anterior en
   cada página. En BL-CNV0, un sólido de 216 MiB pasó de 13,7 s a 633 s extrayendo por índice. Cada entrada tiene un
   tope de 10 s, así que un sólido grande acabaría tarde y con un «dañado» que no es verdad.
2. **La aplicación se detiene mientras calcula huellas:** `services/conversion.py` calcula el SHA-256 del CBR varias
   veces **dentro del bucle async**. Con 150 MB ya es mala práctica (CLAUDE.md §4); con 500 MB son varios segundos
   sin atender a nadie cada vez.
3. **Importación automática:** el importador convierte solo los CBR que importa, con el mismo tope. Subirlo alarga
   un ciclo desatendido que retiene el cerrojo.
4. **Disco:** el original se aparta, así que cada conversión ocupa el doble hasta vaciar los originales. La
   comprobación de espacio libre ya existe.

## 4. Decisiones que se piden al PO

- **D1. Tope manual de 500 MiB.** Es el máximo de contenido declarado que el lector y el conversor ya admiten
  (`MAX_DECLARADOS`, `RAR_MAX_BYTES_DECLARADOS`), que no cambian. Los CBR mayores siguen bloqueados.
- **D2. Los RAR sólidos se quedan en 150 MiB**, con un mensaje que dice la verdad. Se detectan leyendo la cabecera.
  Convertir sólidos grandes (extracción en una pasada) sería otra historia.
- **D3. Las huellas se calculan fuera del bucle async** (`asyncio.to_thread`), en todo `services/conversion.py`.
- **D4. La importación automática se queda en 150 MiB.** El tope nuevo vale para lo que lanza la persona: ficha,
  serie entera y Duplicados.

## 5. Contrato

- `conversion_cbr`: `MAX_CBR_BYTES = 500 MiB` (manual) y `MAX_CBR_AUTOMATICO = 150 MiB` (también para sólidos).
  El ZIP con extensión `.cbr` (renombrado) sigue el mismo tope que el resto.
- `es_rar_solido(ruta) -> bool`: lee solo la cabecera principal. RAR 4: bandera `0x0008` de la cabecera de archivo.
  RAR 5: bandera `0x0004` de la cabecera principal. Cabecera que no se entiende en un fichero de más de 150 MiB:
  se trata como sólido (se bloquea).
- La importación automática usa el tope de 150 MiB; al superarlo registra `importer.conversion_omitida` como hoy.
- Sin cambios en tokens, cerrojos, cuarentena, verificación, deshacer, esquema ni dependencias.

### Textos visibles (motivo `demasiado_grande`, no se toca el archivo)

| Caso | Texto |
|---|---|
| Más de 500 MiB | «Este CBR ocupa N MB y el máximo es 500 MB: no se ha tocado.» |
| Sólido de más de 150 MiB | «Este CBR está comprimido en un solo bloque («sólido») y ocupa N MB; así solo se convierten hasta 150 MB. No se ha tocado: puedes seguir leyéndolo.» |

## 6. Pruebas

| # | Criterio | Prueba |
|---|---|---|
| 1 | Un CBR de 151–500 MiB no sólido se puede convertir; uno de 500 MiB + 1 byte no | `test_tope_manual_500_mib` |
| 2 | Sólido RAR 4 y RAR 5 de más de 150 MiB: bloqueados con su texto; de 150 MiB o menos, como hoy | `test_solido_grande_bloqueado` |
| 3 | `es_rar_solido` con cabeceras RAR 4 y RAR 5, sólidas y no; cabecera ilegible | `test_es_rar_solido_por_cabecera` |
| 4 | La importación automática no convierte un CBR de más de 150 MiB | `test_importacion_automatica_conserva_150_mib` |
| 5 | Ninguna huella se calcula en el hilo del bucle async (vista previa, convertir, deshacer) | `test_huellas_fuera_del_bucle` |
| 6 | Los textos visibles dicen el tope correcto | `test_textos_del_tope` |

Las pruebas usan ficheros dispersos (`truncate`) y cabeceras sintéticas.

### Manuales, en la Pi tras desplegar

- **M1:** convertir AIDP 19 (265 MiB) desde la ficha, con copia de seguridad vigente y lanzado por el PO. Se anota
  tiempo, que la web sigue respondiendo y, en solo lectura, el CBZ y el original apartado.

**Resultado (2026-12-04):** M1 PASS en la Pi; detalle en `docs/BACKLOG.md` (BL-CONV2).
