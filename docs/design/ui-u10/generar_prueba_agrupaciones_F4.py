import pathlib
import sys
OUT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "salida-f4")
OUT.mkdir(parents=True, exist_ok=True)
PERSONAS = {
 "P1": ("Tienes 61 años. Coleccionas tebeo español (Bruguera, Ibáñez, Mortadelo) en papel y desde hace poco en digital: unos 900. Lees en una tablet, despacio, y lo lees todo antes de pulsar. No eres técnico.", ["A","B","C"]),
 "P2": ("Tienes 29 años. Lees manga y webcomics, y algo de grapa americana, unos 400 números, sobre todo en el móvil. Eres impaciente: pulsas lo primero que te suena y vuelves atrás si no era. No eres técnico.", ["B","C","A"]),
 "P3": ("Tienes 45 años. Coleccionas grapa americana y sigues crossovers y sagas (Secret Wars, Civil War…), unos 2.000 números, en portátil. Eres metódico y te gusta tener las cosas ordenadas. No eres técnico.", ["C","A","B"]),
 "P4": ("Tienes 53 años. Coleccionas álbumes franco-belgas (Astérix, Blake y Mortimer, Tintín) y los has ido escaneando, unos 600, en un ordenador de sobremesa. Desconfías de los programas y te da miedo perder o desordenar lo que ya tienes. No eres técnico.", ["B","A","C"]),
 "P5": ("Tienes 37 años. Coleccionas cómics de superhéroes y los infantiles de tus hijos, unos 700 números, y lo usas en el móvil en ratos sueltos. Tienes poco tiempo y no quieres aprender nada nuevo. No eres técnico.", ["C","B","A"]),
}
CARDS = [
 "Reunir mis series de grapa en curso en un grupo",
 "Decidir que las series de un grupo se busquen solas",
 "Ver juntas todas las series de una editorial que yo elijo",
 "Preparar el orden para leer Secret Wars, número a número",
 "Pasar a otro programa mi orden de lectura",
 "Ver los números de una historia en el orden en que ocurre",
 "Seguir una historia que cruza varias series",
 "Guardar mi búsqueda de manga sin leer para repetirla",
 "Volver a una búsqueda que hago cada semana",
 "Ver qué tebeos tengo repetidos",
 "Ver si existe una copia mejor de un número",
 "Apuntar un número que me falta para buscarlo",
]
F = {
 "col": "Grupos de series que tú armas; ZascArr busca solo lo que les falta.",
 "lis": "Números concretos en el orden en que quieres leerlos; pueden mezclar series.",
 "sag": "Los números de una historia que cruza series, en el orden en que ocurre.",
 "bus": "Filtros de la Biblioteca guardados con un nombre; se recalculan cada vez que los abres.",
}
MENU = {
"A": """Barra lateral: Inicio · Por revisar · Biblioteca · Mejoras · Colecciones · Listas · Duplicados.
- «Colecciones» abre una lista de colecciones con un botón «Nueva colección».
- «Listas» abre una lista de listas con los botones «Nueva lista» e «Importar una lista».
- «Biblioteca» abre las series, y arriba hay tres botones: «Series» · «Sagas en orden» · «Búsquedas guardadas».
No hay ninguna frase explicativa.""",
"B": f"""Barra lateral: Inicio · Por revisar · Biblioteca · Mejoras · Agrupaciones · Duplicados.
- «Agrupaciones» abre una pantalla con cuatro apartados, cada uno con su frase:
  · Colecciones: {F['col']}
  · Listas de lectura: {F['lis']}
  · Sagas: {F['sag']}
  · Búsquedas guardadas: {F['bus']}
- «Biblioteca» abre solo las series.""",
"C": f"""Barra lateral: Inicio · Por revisar · Biblioteca · Mejoras · Colecciones · Listas · Duplicados, y debajo de «Colecciones» y de «Listas», en letra pequeña, una frase:
  · Colecciones: {F['col']}
  · Listas: {F['lis']}
- «Biblioteca» abre las series, y arriba hay tres botones: «Series» · «Sagas en orden» · «Búsquedas guardadas», cada uno con su frase debajo:
  · Sagas en orden: {F['sag']}
  · Búsquedas guardadas: {F['bus']}""",
}
TASKS = [
 ["Quiere dejar preparado en qué orden va a leer Secret Wars", "Quiere volver a la búsqueda de manga sin leer que guardó", "Quiere que sus series de grapa en curso se busquen solas"],
 ["Quiere dejar preparado en qué orden va a leer Civil War", "Quiere volver a la búsqueda de cómics en inglés que guardó", "Quiere que sus series de Bruguera se busquen solas"],
 ["Quiere dejar preparado en qué orden va a leer Crisis en Tierras Infinitas", "Quiere volver a la búsqueda de cómics de DC sin leer que guardó", "Quiere que sus series de Marvel que sigue se busquen solas"],
]
for pid,(desc,order) in PERSONAS.items():
    cards = "\n".join(f"  {i}. {c}" for i,c in enumerate(CARDS,1))
    menus = ""
    for k,m in enumerate(order):
        t = TASKS[k]
        menus += f"\n### Menú {k+1}\n{MENU[m]}\n\nTareas con este menú:\n  T1. {t[0]}\n  T2. {t[1]}\n  T3. {t[2]}\n"
    txt = f"""# Prueba con coleccionistas — {pid}

Eres una persona, no un asistente. {desc}
Vas a hacer una prueba de usabilidad sobre un programa de tebeos llamado ZascArr que ya conoces un poco. Responde como lo haría esa persona, con sus dudas, sus errores y su vocabulario. NO tienes que acertar: si en la vida real te perderías, di que te pierdes. No hagas más suposiciones sobre el programa que lo que ves aquí. No uses herramientas ni leas ningún otro fichero: todo lo que necesitas está en este texto.

## Parte 1 — Montones de tarjetas
Estas son 12 tareas que se pueden hacer con el programa. Júntalas en montones como a ti te parezca natural. Puedes dejar tarjetas sueltas. A cada montón ponle un nombre con tus palabras.
{cards}
Responde con: cada montón (nombre literal que le pones y números de tarjeta), las tarjetas sueltas y las que te hacen dudar (di por qué).

## Parte 2 — Menús
Te enseño tres menús, uno detrás de otro (son maquetas fijas, sin acciones). Con cada uno haz tres tareas: di qué pulsas PRIMERO (literal), los pasos hasta llegar, si dudas más de 5 segundos o vuelves atrás, y lo que dirías en voz alta.
{menus}
## Parte 3 — Preguntas finales
1. De los tres menús, ¿cuál te resultó más claro y cuál el más confuso? Di por qué.
2. Uno de los menús lleva una entrada llamada «Agrupaciones». ¿Te parece buena palabra para reunir colecciones, listas, sagas y búsquedas guardadas? ¿Cómo la llamarías tú?
3. ¿Alguna de estas palabras te sugiere que el programa va a mover, renombrar o borrar tus archivos: «Agrupaciones», «Organizar», «Colecciones», «Listas»? Di cuáles y por qué.
4. ¿Ves lo mismo una «lista de lectura» y una «saga», o son cosas distintas para ti?

## Formato de respuesta
Markdown con las secciones «Parte 1», «Parte 2» (una tabla por menú con T1–T3: primer clic, pasos, duda sí/no, frase) y «Parte 3». Al principio de la Parte 2 indica el orden en que viste los menús. Máximo 700 palabras.
"""
    (OUT/f"{pid}.md").write_text(txt)
    print(pid, order, len(txt.split()))
