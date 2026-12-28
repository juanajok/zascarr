# ADR 0034: al importar, la ficha se guarda antes de que el archivo aparezca

- Estado: **Aceptado** por el PO · 2026-12-28 (D-1 de [BL-REC1](../design/especificacion-BL-REC1.md)).
- Relacionado: [ADR 0006](0006-asignacion-recuperable.md) (asignación recuperable). No lo cambia.
- Precisa `CLAUDE.md` §3.1.2, que pedía «mueve primero, haz commit corto después».

## Contexto

El importador movía los archivos y guardaba todas las fichas al final del ciclo. Un fallo o un corte dejaba tebeos en su carpeta sin ficha: el siguiente ciclo no los
veía, al actualizar la biblioteca se registraban sin número y el deseo seguía abierto. Los ensayos están en el
[benchmark](../design/benchmark-BL-REC1-importaciones-interrumpidas.md).

No hay forma de guardar en la base de datos y mover un archivo a la vez. Hay que elegir qué puede quedar a medias.

## Opciones

**A. La ficha antes que el archivo** (elegida). Lo que puede quedar a medias es una ficha sin archivo, con el original aún en descargas. El importador ya sabe
recuperarla: reconoce el contenido y completa la misma ficha.

**B. Un diario de importaciones**, como el de la asignación. Una tabla, una migración y otro camino de recuperación para el mismo resultado.

**C. Guardar archivo a archivo y mover antes**, como Sonarr y Kapowarr. Deja el mismo problema, de uno en uno.

## Decisión

1. Cada archivo tiene su propia transacción.
2. El orden es: copia oculta y comprobada, si hace falta copiar → ficha y número → `commit` → colocar sin pisar a nadie → asegurar la carpeta en disco → borrar el original.
3. Si el `commit` falla o no se sabe si llegó, no se coloca ni se borra nada.
4. La biblioteca se comprueba al empezar el ciclo, para completar en él lo que quedó a medias.
5. Quien importe lo hace con el cerrojo de ciclo `(326, 2)`, también los paquetes.

## Por qué no se usa aquí el diario del ADR 0006

La asignación mueve un archivo que **ya tiene ficha** y cuyo original no está en descargas: ningún ciclo volvería a verlo. Al importar, el original sigue en la carpeta que se
revisa cada 15 minutos, y el propio archivo hace de recordatorio.

## Consecuencias

- Durante unos milisegundos, o hasta el siguiente ciclo tras un corte, una ficha apunta a un archivo que no está. Se ve como «no disponible».
- Si el corte llega entre colocar y borrar, el original se queda en descargas como repetido.
- `scan_and_import` guarda por su cuenta: quien lo llame no puede contar con deshacer lo importado.
- Si un día hubiera que importar algo que no se queda en su sitio hasta el final, esta decisión no sirve y habría que volver al diario.
