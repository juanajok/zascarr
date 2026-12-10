# Selector de tema claro y oscuro

**Estado:** contrato aprobado por el PO; implementación en curso.

## Objetivo y alcance

El coleccionista puede cambiar entre claro y oscuro desde cualquier pantalla de la interfaz
principal, también en móvil. El tema afecta a la interfaz completa, no modifica los archivos ni
requiere una cuenta. El lector inmersivo incluye el selector en su barra de controles; las pantallas ajenas al marco principal quedan fuera de este alcance.

## Contrato propuesto

1. Un control accesible y visible en la navegación general permite elegir «Claro», «Oscuro» o
   «Como el dispositivo». El tema se aplica inmediatamente, sin recargar ni abandonar la pantalla.
2. Sin elección previa se respeta la preferencia del dispositivo, como hasta ahora. «Como el
   dispositivo» vuelve a seguirla, incluidos los cambios posteriores del sistema.
3. La elección se conserva en el navegador y se restablece al abrir otra página o volver a entrar.
   No se sincroniza entre dispositivos ni afecta a otros navegadores. No se guarda en el servidor.
4. Si el almacenamiento del navegador no está disponible, la selección funciona durante la página
   actual; al recargar se vuelve a la preferencia del dispositivo. No impide usar la aplicación.
5. El control tiene nombre y estado accesibles, funciona con teclado y mantiene foco visible. En
   móvil cabe a 320 px sin tapar la barra inferior ni el contenido. No depende solo de iconos o color.
6. La selección se aplica al iniciar la página antes de mostrar su contenido siempre que el navegador
   permita leerla. Sin JavaScript se conserva la preferencia del dispositivo y no se ofrece un control
   que aparente funcionar.
7. Se conservan las preferencias de contraste y colores forzados. No se añaden dependencias ni se
   modifican datos de la biblioteca.

## Comprobaciones previstas

| Criterio | Comprobación prevista |
|---|---|
| 1, 5 | Navegador: cambiar ambos temas por teclado y táctil a 320 px y en escritorio; comprobar estado accesible, foco y desbordamiento. |
| 2 | Navegador: primera visita y cambio del tema del sistema con «Como el dispositivo». |
| 3, 6 | Navegador: recargar y navegar entre páginas con cada elección; comprobar aplicación inicial. |
| 4, 6 | Navegador: almacenamiento bloqueado y JavaScript desactivado; comprobar que la interfaz sigue utilizable. |
| 7 | Comprobar contraste y colores forzados, ejecutar pruebas de CSS y navegación existentes. |

## Decisión pendiente

Aprobar este contrato antes de escribir pruebas de implementación o código, conforme a `CLAUDE.md`
§9. La ubicación exacta del control se resolverá durante el diseño respetando el acceso permanente.
