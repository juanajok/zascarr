# Especificación propuesta — identidad de artefactos OPS4 (D2)

> **Estado: borrador, pendiente de SecOps y aprobación humana. No instala, no
> sustituye y no despliega.** Es la decisión D2 de
> [la ficha de decisiones](ops4-migracion-decisiones.md): la tupla de identidad
> que M4/M6 necesitan para comparar el shim y los archivos instalados.

## 1. Problema

M4 y M6 reciben un `hash_esperado`, pero hasta ahora no hay una fuente
reproducible de hashes ni una lista cerrada de artefactos. Sin ella, el hash
podría salir de una petición o de un cálculo ad hoc, y la verificación no
tendría contrato.

## 2. Contrato

`identidad_ops4.ARTEFACTOS` es una tupla ordenada de `Artefacto(origen,
destino, modo)` con:

- `origen`: ruta relativa al árbol del repositorio (solo lectura).
- `destino`: ruta absoluta donde el instalador copia el archivo.
- `modo`: modo previsto (0644 o 0755).

`calcular(raiz, *, render=None) -> dict[destino, sha256_hex]` recorre
`ARTEFACTOS` en orden, exige que cada `origen` exista como fichero regular sin
enlaces, con tope de 1 MiB, y calcula su SHA-256. Si se pasan `render` con los
cuatro marcadores del instalador (`@REPO@`, `@ZASCARR_DATA_DIR@`,
`@BACKUP_DIR@`, `@GRUPO@`), las unidades (`.service`/`.socket`) se renderizan
antes de hashear; el hash es el del **contenido instalado**, no el de la
plantilla. Devuelve un diccionario con los destinos; la raíz
debe ser absoluta y no puede contener `..`. Un artefacto ausente, un enlace o un
fichero demasiado grande es error: no se devuelve un diccionario parcial.

`comparar(esperado, calculado) -> tuple[str, ...]` devuelve los destinos que
faltan, sobran o tienen hash distinto, ordenados. Dos diccionarios vacíos son
iguales; un diccionario esperado vacío no se usa como identidad válida en el
ejecutor (M6 ya rechaza `hashes` vacío).

La lista incluye, como mínimo, las cuatro unidades, el auxiliar, la entrada, el
finalizador, el reconciliador, la reapertura y los módulos que importan, con
las rutas del instalador (`DEST_AUX`, `DEST_LIB`, `DEST_UNITS`). Los módulos
nuevos de la migración se añadirán cuando el ejecutor se instale; no se
declaran aquí como si ya estuvieran desplegados.

## 3. Pruebas propuestas

| ID | Escenario | Resultado |
|---|---|---|
| D2-1 | Árbol temporal con todos los orígenes | Hashes correctos por destino, en orden |
| D2-2 | Un origen ausente | Error; sin diccionario parcial |
| D2-3 | Un origen es enlace | Error |
| D2-4 | `raiz` relativa o con `..` | `ValueError` |
| D2-5 | `comparar` con faltante, sobrante o distinto | Lista ordenada de destinos |
| D2-6 | Fichero mayor de 1 MiB | Error |

## 4. Criterios de aceptación

- **AC-1.** Las seis pruebas pasan con un árbol temporal; no se lee el repo
  real, no se ejecuta systemd, Docker ni red.
- **AC-2.** Un artefacto ausente o inválido no produce una identidad parcial.
- **AC-3.** El módulo es de solo lectura y no conoce peticiones web.
- **AC-4.** El cambio se limita al módulo y sus pruebas; no cablea el ejecutor
  ni modifica el instalador.

## 5. Límites

La identidad es de contenido renderizado, no de autoría: un SHA prueba bytes
instalables, no que el origen sea confiable. Sin `render`, la identidad es la
de la plantilla cruda y no sirve para comparar con una unidad instalada. El Git del repositorio y la protección de `main` siguen
siendo responsabilidad operativa. La lista no incluye datos, base de datos,
`.env`, copias ni el estado del host; esos quedan fuera de esta tupla y se
tratan en el contrato de migración.
