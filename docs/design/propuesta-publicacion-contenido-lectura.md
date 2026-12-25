# Qué se publicó, qué guardo y en qué orden lo leo

**Propuesta para el ADR de contenido parcial · 14 de diciembre de 2026 · base `65d2471d`.**
Diseño para debatir con el coleccionista. La validación humana 0B sigue abierta. Los ejemplos son sintéticos.
Las relaciones y nombres técnicos son candidatos. **Solo la etapa 1A de §8 es candidata a comprometerse**; `Ciclo`, `Segmento` y la composición de versiones son opciones futuras que el diagrama muestra para dar contexto. Quedan fuera la aprobación del ADR, las migraciones y la implementación.

## 1. La decisión que importa

Una persona guarda el episodio 2, que se publicó en el nº 17 de una revista. Su archivo procede de una
reedición en un álbum. Quiere leerlo en el puesto 51, después del nº 34 de otra serie. En su ficha debería ver:

> **El faro · Episodio 2**<br>
> Disponible en español · 2 versiones<br>
> Apareció en *Aventuras Semanales* nº 17. Esta versión procede de *Historias del puerto* nº 1.<br>
> En mi lista *El invierno del faro* ocupa el puesto 51.<br>
> **Continuar en la página 4** · Elegir versión

La revista puede seguir faltando. Mover el episodio al puesto 12 solo modifica la lista.
Si mañana se descubre otra procedencia del escaneo, se corrige esa versión. La historia conserva
su identidad, sus listas y su estado de lectura.

**Recomendación provisional (hipótesis de trabajo, no decisión).** La preferencia por C-bis-1 sobre C-bis-2 no está medida: el coste de adaptar el lector, las listas y el progreso sigue sin cuantificar y se compara en §8 con datos sintéticos antes del ADR. Hipótesis: usar una entidad de contenido independiente (C-bis-1) y compartir la lectura
mediante un destino que acepta un número o un contenido. Conservar el vínculo habitual para la gran mayoría
de los archivos. Dar de alta un contenido únicamente cuando la persona quiera identificarlo, agrupar sus
versiones o leerlo por separado. Una publicación ordinaria sigue requiriendo un único vínculo.

## 2. Tres preguntas y un archivo físico

| Pregunta | Dónde se responde | Qué puede cambiar sin afectar a las demás |
|---|---|---|
| ¿Qué se publicó? | Edición catalogada (`Series`), publicación (`Issue`) y referencias bibliográficas | Editorial, fecha, numeración publicada y dónde apareció una historia |
| ¿Qué contenido conservo? | Contenido, versión y archivos que la componen | Traducciones, escaneos, entregas partidas y disponibilidad |
| ¿Cómo lo organizo? | Listas personales con entradas ordenadas | Posición, etiqueta local y versión preferida en esa lista |

`File` sigue representando el archivo físico. Su ruta, nombre, formato y hash son observaciones.
Los números impresos, los identificadores de catálogo y las posiciones personales tienen ámbitos diferentes.

```mermaid
erDiagram
    SERIES ||--o{ ISSUE : publica
    ISSUE o|--o{ FILE : "vínculo de colección existente"
    ISSUE o|--o| REFERENCIA : "correspondencia opcional"
    REFERENCIA ||--o{ APARICION : incluye
    CONTENIDO ||--o{ APARICION : "aparece en"
    CICLO o|--o{ CONTENIDO : "agrupa episodios"
    CONTENIDO ||--o{ VERSION : tiene
    VERSION ||--|{ SEGMENTO : comprende
    FILE ||--o{ SEGMENTO : aporta
    REFERENCIA o|--o{ SEGMENTO : "origen acreditado"
    LISTA ||--o{ ENTRADA : ordena
    ISSUE o|--o{ ENTRADA : "destino A"
    CONTENIDO o|--o{ ENTRADA : "destino B"
```

**Qué existe y qué se propone** (el diagrama mezcla las tres cosas para dar contexto):

| Estado | Entidades |
|---|---|
| **Existe hoy** | `SERIES`, `ISSUE`, `FILE`, `LISTA` (`ReadingList`), `ENTRADA` (`ReadingListItem`, con destino solo `ISSUE`) |
| **Candidata a la etapa 1A** | Etiqueta local opcional en `ENTRADA`; nada más |
| **Posibilidad arquitectónica, sin comprometer** | `REFERENCIA`, `APARICION`, `CONTENIDO`, `CICLO`, `VERSION`, `SEGMENTO`, destino de contenido en `ENTRADA` |

Cada entrada tiene **exactamente un destino**. La correspondencia entre referencia e `Issue` se establece
solo para la misma publicación concreta. Una aparición bibliográfica jamás crea un vínculo de colección.

### Identidad editorial

- **Series e Issue.** Se mantiene [ADR 0020](../adr/0020-edicion-y-colecciones-ccm.md). Una edición publicada
  con numeración propia tiene su serie. Se respeta `issue_number` textual, incluido un sufijo oficial,
  y el contrato de [publicaciones sin número](../adr/0016-publicacion-sin-numero.md). Un anual real puede
  ser una publicación independiente aunque el nombre local lo inserte entre dos grapas.
- **Varias numeraciones editoriales.** Estudio aparte, sin comprometer entidades: [numeraciones alternativas](propuesta-numeraciones-alternativas.md).
- **Referencia bibliográfica.** UUID estable, título de publicación, número textual opcional, volumen,
  fecha, editorial e identificadores por fuente si constan. Puede existir fuera del catálogo. La conexión
  opcional y única a un `Issue` se elimina si este desaparece, preservando la referencia. Coincidir en
  título y año solo permite proponer una correspondencia. `parent_series_id` conserva su función de presentación.
- **Aparición.** Une contenido y referencia. Guarda el papel en esa publicación (principal, complementaria,
  avance, otro o desconocido), la clase de aparición (original, reedición, recopilación o desconocida)
  y, si consta, posición o páginas impresas. Una historia puede ser complementaria en una revista y
  principal en un álbum. Si se desconoce dónde apareció, se admite el contenido sin apariciones.

### Contenido conservado

- **Contenido.** UUID, título opcional y clase (historia, episodio, avance, otro o desconocido).
  La identidad la confirma la persona. Dos títulos iguales o dos archivos con el mismo número no bastan.
  Una historia complementaria puede ser además un episodio. El primer término describe su aparición.
- **Ciclo de episodios.** Agrupación opcional con título y, si se acredita, secuencia editorial esperada.
  El episodio admite número textual y orden dentro del ciclo. El total por sí solo no genera un intervalo.
  Si el orden procede de la persona, se guarda en una lista. Un ciclo puede tener episodios sin revista
  identificada. Una historia suelta no necesita ciclo.
- **Versión.** Pertenece a un contenido. Puede registrar idioma, traducción o digitalización declarada y nota.
  Dos versiones se agrupan por identidad de contenido confirmada. Una traducción publicada conserva
  su edición propia. Una traducción de aficionados no crea editorial ni cambia el idioma de la serie
  original. Ningún sello o idioma basta para atribuir traductor, autorización o edición.
- **Segmento.** Une versión y archivo con orden, intervalo de imágenes opcional y referencia de la copia
  digitalizada si se conoce. Permite varios archivos por versión y varios contenidos por archivo.
  El caso sencillo es una versión con un segmento de archivo entero. Los intervalos son índices de lectura
  del archivo, distintos de las páginas impresas. Una portada y un interior de fuentes distintas se pueden
  describir por segmentos. Si se sabe que hay mezcla pero se desconoce el corte, registrar la incertidumbre
  y dejar la procedencia concreta vacía. No asignar una fuente a todo el archivo.
- **Entrega partida.** Si solo se dispone de una parte física y se ignora su identidad narrativa,
  registrar una parte sin título con relación opcional a la publicación y posición de parte declarada.
  Si se confirma que varias forman una unidad, agruparlas en una versión ordenada. No inventar historias,
  ni convertir la unión en publicación íntegra de forma automática.

### Organización personal

Las listas admiten números y contenidos intercalados. Cada entrada tiene posición, etiqueta local opcional
(por ejemplo, «34B»), destino y, para contenido, versión preferida opcional que debe pertenecer al destino.
La misma historia puede ocupar posiciones distintas en listas distintas. Las sagas y `StoryArcIssue.reading_order`
conservan su orden editorial. `Issue.sort_order` sigue siendo el orden del catálogo. Ninguno se reescribe al
reordenar una lista. Una carpeta puede sugerir una lista. Solo se crea previa confirmación.

**Ejemplo de decisión.** En `51 Patrulla del Puerto #34B - Anual 2` hay cuatro pistas. 51 puede ser la
posición, 34 el punto de inserción, B la etiqueta local y 2 el número del anual. Si se confirma el anual,
el destino es el `Issue` del anual 2. La entrada personal conserva 51 y «34B». Si el catálogo acredita un
34B oficial incompatible con esa lectura, se muestran ambas alternativas y queda pendiente la elección.

## 3. Posesión, disponibilidad e integridad

La pregunta «¿tengo el número?» conserva la regla vigente de [series.py](../../src/zascarr/services/series.py)
para las grapas computables, incluidos los números cubiertos por tomo. El resto de formatos conserva sus
reglas actuales. Ni aparición, ni segmento, ni lista otorgan posesión. «Colección completa» mantiene el
sentido de cobertura de números. La integridad de una publicación se declara para una copia o conjunto
concreto, con estado desconocida, parcial o íntegra. Solo una declaración explícita permite mostrar
«Publicación íntegra disponible» y deben estar presentes todos los archivos de esa declaración.

| Situación para el nº 38 | Cuenta como poseído | Contenido utilizable | Integridad disponible |
|---|---|---|---|
| Solo complementaria suelta | No | Complementaria | Sin acreditar |
| Principal y complementaria sueltas, sin vínculo de colección | No | Ambas | Sin acreditar |
| Vínculo histórico al 38 y complementaria aparte | Sí | Copia vinculada y complementaria | Sin acreditar |
| Copia vinculada con integridad confirmada | Sí | Publicación | Íntegra |
| Desaparece esa copia, queda la complementaria y no hay tomo | No | Complementaria | Sin copia íntegra disponible |
| Tomo con cobertura explícita del 38 | Sí | Según el tomo | Sin acreditar salvo declaración |

Un archivo vinculado a una revista puede además aportar segmentos. **Describir lo que contiene** preserva
la posesión. **Reclasificar como parte suelta** retira el vínculo elegido tras mostrar el efecto sobre huecos,
listas y búsquedas. Si reaparece un hueco, la operación requiere confirmación separada antes de permitir que
genere actividad automática. Si la primera versión no puede garantizarlo, bloquear esa reclasificación.

Una versión puede estar disponible, disponible en parte o ausente según sus segmentos y las partes esperadas
conocidas. Mostrar «extensión desconocida» cuando falte esa información. Ante una raíz desconectada se respeta
[el contrato de disponibilidad](disponibilidad-231.md). Una marca de integridad asociada a bytes sustituidos
queda pendiente de revisión. Recuperar una ruta nunca demuestra que el contenido sea el mismo.

### Restricciones para el diseño físico

- Una declaración de integridad identifica la publicación, el conjunto exacto de archivos y sus revisiones
  verificadas. Solo se ofrece sobre una copia reconocida por el mecanismo de colección. Confirmar que
  varias partes reconstruyen el ejemplar exige una acción adicional de vínculo con previsualización.
  Mientras esa acción compuesta no exista, la unión queda descrita como contenidos disponibles.
- Una aparición exige contenido y referencia. El origen de un segmento es opcional, incluso con una
  aparición original conocida. El origen puede diferir entre segmentos de una misma versión.
- El orden de segmento es único por versión. Ambos límites de imágenes están ausentes o cumplen
  `1 ≤ inicio ≤ fin`, incluidos ambos extremos. Validar el extremo superior al disponer del índice del
  lector. Si falla, bloquear la lectura del intervalo y conservar el resto del catálogo. Dos contenidos
  pueden compartir una portada. Ninguna suma de páginas acredita integridad.
- Una versión publicada en la biblioteca tiene al menos un segmento. Eliminar el último requiere decidir
  si se conserva el contenido como referencia. Las listas nunca apuntan a versiones o archivos huérfanos.
- El estado de lectura lógico se comparte entre versiones de un contenido. Cada marcador pertenece a
  un segmento de esa versión. Conservar «leído» al cambiar de escaneo y permitir reiniciar la lectura.

## 4. Integración con ZascArr

### 4.1 Un contrato común de lectura

El lector necesita un destino, un archivo disponible y, en ocasiones, límites de lectura. El catálogo necesita
saber si se posee una publicación. Separar esas operaciones permite conservar el lector existente.

| Operación propuesta | Destino número | Destino contenido |
|---|---|---|
| Resolver lectura | Selección de archivo habitual | Versión elegida y segmentos ordenados disponibles |
| Guardar avance | `ReadingProgress` actual | Estado de lectura del contenido y marcador por versión, segmento e imagen |
| Siguiente | Orden actual o posición en lista | Siguiente segmento, después posición en lista o ciclo |
| Cambiar de versión | Política actual | Reanudar su marcador. Si falta, ofrecer empezar, sin trasladar la página de otra versión |
| Marcar leído | Afecta al número | Afecta al contenido. No completa la revista ni otros contenidos |

Si falta un segmento intermedio, avisar antes de saltarlo. Si se desconoce dónde empieza una historia dentro
de un archivo compartido, ofrecer abrir el archivo sin atribuirle progreso de esa historia. Respetar
[el contrato de formatos](contrato-307-formato-por-contenido.md). La estructura de segmentos no presupone
OCR, extracción, apertura en el inventario ni modificación de archivos.

**Coste real de integrar listas.** Hoy [ReadingListItem](../../src/zascarr/models/__init__.py) usa
`(reading_list_id, issue_id)` como clave primaria y el progreso exige un `issue_id` único. Se propone dar
identidad propia a la entrada de lista y exigir exactamente una de las dos referencias mediante restricción
de base de datos. Conservar la unicidad actual por lista y número y aplicar el equivalente por contenido.
Mantener `ReadingProgress` intacto para números. El progreso de contenido se guarda aparte. Probar la
navegación mixta, incluidos los enlaces «siguiente», antes de habilitar listas mixtas.

### 4.2 Estado del archivo y consumidores

Un archivo presente con segmentos aceptados y sin vínculo de colección está **organizado como contenido**.
Debe aparecer en Biblioteca → Partes sueltas y, si hay correspondencia confirmada, en la ficha de publicación.
Conservarlo accesible al margen de que se conozca la revista. Al retirar su última declaración vuelve al
estado anterior. No usar `review_dismissed` para ocultarlo.

El predicado compartido de pendientes debe excluir los archivos ya organizados. Aplicarlo en consultas SQL,
contadores, sugerencias de vinculación, acciones por carpeta, importador y [reescaneo](especificacion-BL-R9-rescan-biblioteca.md).
Si se ignora o se vincula un archivo, comprobar compatibilidad bajo bloqueo. Un archivo usado por varios
contenidos cuenta una vez en el total físico. Distinguir las cifras de archivos, números y contenidos.

| Consumidor | Conducta propuesta para una parte suelta |
|---|---|
| Colección, huecos, Inicio | Nunca cubre una publicación. Mostrar aparte el total de contenidos disponibles |
| Búsqueda automática, seguimiento, mejoras | Sin alta automática, aunque la revista esté seguida. Nunca comparar con una copia completa |
| Duplicados y limpieza | Conservar detección por bytes. Comprobar todos los usos antes de retirar una copia |
| Exportación, OPDS, Kavita, ComicInfo | Conservar las salidas existentes de números. Omitir partes en destinos sin representación fiel y avisar en la exportación |
| Borrado de revista, ciclo o lista | Desconectar la relación correspondiente. Conservar historias, versiones, archivos y progreso independiente |
| Movimiento o sustitución | Seguir un reenlace de identidad acreditada. Ante sustitución, suspender segmentos afectados y ofrecer revisión |

Evitar una consulta por archivo. Para la Pi, resolver en bloque por página de biblioteca y usar índices
por archivo, versión, contenido, referencia y destino de lista. Medir filas, consultas, tiempo y memoria
con biblioteca sintética representativa, incluida una carpeta grande. Evitar cualquier escritura masiva
al desplegar y mantener la ruta habitual de lectura de números.

### 4.3 Flujo de decisión y reversión

1. En «Por revisar» o en una ficha, mostrar por separado el nombre observado, la publicación sugerida,
   el contenido y la posición local. Permitir «Todavía no lo sé». Una pista no modifica el catálogo.
2. Elegir entre vincular una publicación, describir contenido, reclasificar una parte u ordenar una lista.
   Para una propuesta colectiva mostrar archivos exactos, excepciones, vínculos anteriores y cambios de recuentos.
   Permitir excluir filas. Una decisión en una carpeta no crea una regla para otras.
3. En una transacción, verificar que vínculos, disponibilidad y huellas relevantes siguen coincidiendo con
   la previsualización. Si cambió una fila, cancelar el conjunto y presentar la diferencia. Repetir la misma
   confirmación no duplica datos. No mover, copiar, borrar ni renombrar archivos.
4. Guardar identificador de operación, autor de la confirmación, origen de la propuesta, evidencia mínima,
   instante, estado anterior y posterior. Las propuestas pendientes o rechazadas no intervienen en los cálculos.
   Evitar duplicar rutas, respuestas de fuentes y mensajes del modelo en el historial.
5. Deshacer restaura relaciones y estado previos si siguen vigentes. Si hubo cambios posteriores, mostrar
   conflicto y conservarlos hasta que la persona decida. Nunca borrar a ciegas una historia compartida.
   Mantener notas y progreso históricos del número aunque pierda su último archivo.

## 5. Qué proponen el parser, el matcher y el agente

El parser conserva cada fragmento, su origen y sus lecturas posibles. El matcher contrasta candidatos con
datos equivalentes del catálogo. La aplicación mantiene una propuesta local por aspecto y presenta las dudas
por separado. Aceptar una posición de lectura no acepta automáticamente una edición.

| Aspecto | Señal que justifica plantear la pregunta | Comprobación decisiva |
|---|---|---|
| Publicación | Número con letra, año, volumen, especial | Existencia y correspondencia en esa edición. Una lista parcial no permite descartar |
| Contenido | Palabras de avance, historia o episodio | Identificación del contenido. Una letra o un archivo corto no bastan |
| Versión | Igual base numérica y hashes distintos | Confirmación de que representan el mismo contenido. El hash solo compara bytes |
| Orden local | Prefijo secuencial, letras intercaladas, posiciones de evento | Orden que confirma el coleccionista en esa lista |
| Procedencia | Crédito, fuente o ficha coincidente | Evidencia propia para la aparición y para la copia digitalizada |

Distinguir observación, hipótesis y declaración. Una interpretación del parser y el fragmento que la originó
cuentan como una sola pista. El agente actual solo puede proponer edición y número según
[ADR 0032](../adr/0032-agente-investigar-pendiente.md). Todas las demás preguntas permanecen locales.
Ninguna relación nueva autoriza enviar nombres de carpeta, listas, notas ni contexto adicional al proveedor.
Si hay contradicción entre señales, conservar lo demostrable y dejar pendiente el aspecto conflictivo.

## 6. Casos que debe resolver el diseño

| Ejemplo sintético | Operación correcta si se confirma | Error que hay que impedir |
|---|---|---|
| Solo «Halcones 49b» | Guardar historia y aparición en el 49, incluso sin revista local | Crear automáticamente el 49b o cerrar el hueco 49 |
| «Halcones 38» y «38b» | Describir por separado el principal y la complementaria | Certificar integridad al sumar dos historias |
| «Norte 43A» oficial | Conservar el número textual editorial y su vínculo | Recortar la A o convertirla en parte |
| «Puerto 20b Avance» | Guardar avance suelto, destino promocionado opcional | Dar por adquirido el nº 20 o atribuirle una aparición sin pruebas |
| «51 Puerto 34B Anual 2» | Anual 2 en posición 51 si se confirma, con etiqueta 34B | Crear una grapa 34B por orden de lectura |
| «Costa 07a» y «07b» | Dos segmentos ordenados si son partes físicas | Tratarlos como dos episodios por tener letras consecutivas |
| «Faro 01–24» | Ciclo si son episodios. Referencias solo donde haya evidencia | Crear 24 revistas o inferir un total editorial de 24 |
| Antología preparada por aficionados | Un archivo con segmentos de varios contenidos, orden local | Atribuir una nueva edición publicada o cobertura automática de grapas |
| Dos idiomas y distinta paginación | Versiones confirmadas con marcadores propios | Arrastrar la página, editorial o idioma de una versión a otra |

## 7. Elección frente a las alternativas y evidencia disponible

La [propuesta inicial](propuesta-contenido-parcial.md) y el [análisis de impacto](analisis-impacto-cbis2.md)
favorecían estudiar C-bis-2 por el coste de reutilizar las funciones actuales. El borrador local de BL-PARC1
(`be73637c`, §§4 y 7) estima unos 14 módulos para centralizar capacidades y plantea una referencia ligera.
Se adopta aquí esa referencia. La revisión de costes sigue abierta.

| Alternativa | Ventaja | Coste o límite |
|---|---|---|
| B, marca sobre archivo | Describir partes aisladas con poco cambio | Agrupar versiones, varias historias por archivo y listas de contenidos acaba exigiendo identidad propia |
| C-bis-2, episodio como Issue | Reutiliza ficha, progreso y listas para episodios | Requiere política por tipo y además resolver historias sueltas, múltiples apariciones y segmentos |
| C-bis-1 con lectura común | Una historia puede aparecer en varias publicaciones y existir sin ninguna. Evita que una consulta ordinaria de números la cuente como grapa | Exige cambiar pendientes, lector, listas, disponibilidad y progreso. No evita tocar consumidores existentes |

**Por qué cambia la preferencia.** Un anual intercalado se resuelve con un número y una entrada de lista.
Una historia publicada varias veces necesita identidad fuera de cualquiera de sus apariciones. Introducir
una serie de episodios para ambos problemas añade una decisión de clasificación que el lector no necesita.
El contrato común reutiliza resolución de formatos, presentación de páginas y navegación. Falta medir
cuánto de esa reutilización permite el código actual. La política central para tipos de serie sigue siendo
una mejora independiente que conviene dimensionar por separado.

### Referencias contrastadas

Síntesis de los benchmarks del repositorio, sin nueva exploración externa ni reutilización de código.
Las lecturas son parciales. La ausencia de una función en los módulos estudiados deja su soporte sin verificar.

| Referencia y versión del estudio | Decisión aplicada | Prueba del patrón adaptado |
|---|---|---|
| [GCD, gcd-django 3219098](benchmark-modelo-cv-gcd.md), historias y créditos diferenciados | Adaptar la distinción entre publicación e historia, con identidad local compartida entre apariciones | Una historia en dos revistas y un álbum conserva un progreso |
| [Kapowarr c191dda6](benchmark-contenido-parcial.md), relación entre archivos y números | Adaptar la relación múltiple a segmentos con orden y límites | Tres historias dentro de un archivo y una historia en dos archivos |
| [Mylar3 cdc94a44](benchmark-contenido-parcial.md), tratamiento separado de anuales | Adoptar el aislamiento de las reglas de búsqueda. Conservar el anual editorial de ZascArr | Intercalar un anual nunca genera una búsqueda de la etiqueta local |
| [Suwayomi 4081b05f](benchmark-contenido-parcial.md), separación de capítulo y progreso | Adaptar la separación con marcador físico por versión | Cambiar de escaneo no desplaza la página del anterior |
| [ZascArr 65d2471d](../../src/zascarr/services/listas_lectura.py), listas y lector | Construir sobre la navegación existente | Dos listas con órdenes distintos dejan intactas la serie y la saga |

## 8. Cómo decidir después de 0B

Separar los veredictos de 0B en cuatro columnas independientes: qué contiene el archivo, qué significa
el sufijo, qué publicación se puede acreditar y si hay orden personal. Registrar «desconocido» por columna.
En patrones de grupo revisar todos los miembros efectivos, aunque el archivo sorteado sea el principal.
Contar selecciones, archivos y contextos por separado. Sin adjudicación humana, no derivar prevalencias.

1. **Primero, resolver orden local (etapa 1), en dos partes.** Si un caso se resuelve con una publicación ya existente y una posición
   en lista, probar ese recorrido sin crear entidades de contenido. Incluir etiquetas locales y anual intercalado.
   - **1A, orden personal sobre publicaciones identificadas.** Hoy `services/listas_lectura.py` ya permite añadir números
     existentes a una lista y cambiar su posición sin el parser. Lo único previsible es una etiqueta local opcional en la entrada.
     Dependencia: el modelo actual de listas.
   - **1B, reconocimiento y propuesta automática del orden a partir de nombres.** Depende de BL-INT7 (separar número escrito,
     base, sufijo y tipo de publicación) y de vincular el archivo a su `Issue` real. Puede llegar después de 1A.
2. **Probar el mínimo independiente.** Con datos sintéticos, comparar C-bis-1 y C-bis-2 en tres recorridos:
   historia sin revista, dos versiones con marcadores independientes y lista mixta. Medir componentes modificados,
   excepciones independientes, consultas y regresiones. Sin escribir en una biblioteca real.
3. **Decidir el alcance.** Si solo se acredita orden local, aplazar el almacenamiento de contenidos. Si se
   acreditan partes con identidad propia, empezar por contenido, una versión, archivo entero y referencia
   opcional. Aplazar cortes internos y composición hasta que haya casos que los exijan. Reconsiderar C-bis-2
   si demuestra menor coste para los mismos recorridos, sin más de tres excepciones independientes, sin
   contaminar la posesión y con valores predeterminados seguros para consumidores futuros.
4. **Despliegue reversible.** Migraciones aditivas, cero reclasificaciones automáticas y comparación de cifras
   antes y después con catálogo intacto. Primero lectura y simulación de efectos. Habilitar confirmación y
   deshacer solo después de comprobar pendientes, reescaneo, huecos y búsquedas. Antes de retirar la función,
   conservar las declaraciones y permitir restaurar vínculos. No degradar datos silenciosamente.

**Puerta para el ADR.** Exigir pruebas de los nueve ejemplos, del último vínculo retirado, del borrado de la
revista, del archivo sustituido, del conflicto al deshacer, de la operación repetida y de la equivalencia
de los tipos de serie actuales. El ADR decidirá el modelo con la muestra adjudicada y el coste comparado.
Esta propuesta no establece una migración ni autoriza acciones sobre el catálogo.
