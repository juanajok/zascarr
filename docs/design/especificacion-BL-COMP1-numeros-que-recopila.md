# Especificación BL-COMP1 (primera entrega): números que recopila un tomo

> **Estado:** 2027-01-01. El PO pidió la historia el 2026-12-28 ([ADR 0036](../adr/0036-funciones-de-ia-sin-esperar-a-la-primera.md)) y delegó los
> detalles; las decisiones de §2 son de quien implementa y las valida en la PR. **Sin IA:** que proponga la relación es otra entrega, con
> permiso propio y dictamen de SecOps.

## 1. Historia

Como coleccionista que tiene tomos, quiero decir qué números recopila cada uno, y corregirlo, para que «Te faltan» no me pida lo que ya puedo leer.

**Hoy:** solo se puede decir al guardar el archivo como especial desde Por revisar. Después no se ve ni se corrige. Además, si el archivo del tomo
desaparece, la ficha de la serie sigue contando esos números como tuyos; las sagas no (`lecturas_por_numero`).

## 2. Decisiones

| D | Decisión | Por qué |
|---|---|---|
| D-1 | Se conserva que un número recopilado cuenta como tuyo | Decisión del PO del 2026-11-16 |
| D-2 | Lo dicho se guarda donde ya estaba: `numeros_cubiertos` en el archivo. Sin migración | El modelo de ediciones de `identidad-editorial-cobertura.md` es un cambio de catálogo aparte; esto no lo impide |
| D-3 | La lista del archivo es lo único que se guarda. Qué tomo recopila cada número se calcula al leer; la marca `cubierto_por_tomo` ya no se escribe ni se mira | Revisado el 2027-01-01 (#1729): la marca solo nombraba un tomo. Si su archivo desaparecía, las sagas daban el número por perdido aunque otro tomo lo recopilara; y no seguía a un tomo que cambiaba de serie |
| D-4 | Solo números de la misma serie | Cruzar series exige identificar ediciones |
| D-5 | Un número creado al declararlo se retira al corregir la lista solo si nadie lo ha usado: lo creó un tomo, ya no lo recopila ninguno, sigue sin datos y ninguna tabla lo nombra (archivo, lectura, nota, saga, deseado…). Si no, se queda, sin contar como tuyo | Revisado el 2027-01-01 (#1729): antes no se borraba nunca y un «1-60» escrito por error dejaba 54 fichas vacías. Lo que tenga algo tuyo no se toca |
| D-6 | Un «Tomo 1» que recopila el #1 cuenta ese número aunque no tenga ficha propia | El tomo ocupa el #1 del catálogo (`UNIQUE(series_id, issue_number, volume)`) y crear otro exigiría las ediciones |
| D-7 | La lista sigue en el JSON del archivo; no se crea una tabla | Decidido el 2027-01-02 (#1729). Una tabla pediría migración y hoy no resuelve ningún problema: la consulta ignora lo que no es un número y P-11 vigila su coste. Se revisa si llega el modelo de ediciones |

## 3. Contrato

### R1. Decirlo y corregirlo
- En la ficha de una publicación que no es una grapa (un tomo o especial, con o sin número) y que tiene archivo: bloque «Números que recopila», con lo guardado
  («1-3, 7») y un formulario de texto. Vacío y guardar: no recopila ninguno.
- Mismo formato y límites que al darlo de alta («1-12», «1,3,5-7»; 300 como mucho). Si no se entiende, no cambia nada y lo dice.
- No mueve ni renombra, no busca y no toca la lectura.
- En una grapa, una publicación de otra serie o una sin archivo, el servidor no lo acepta.

### R2. Qué cuenta
Un número recopilado cuenta como tuyo solo si el archivo del tomo está disponible y sigue vinculado a una publicación de la misma serie: la regla de
las sagas, ahora también en la ficha, la Biblioteca y el Inicio. Si el archivo vuelve, vuelve a contar. Todas las pantallas leen la lista
del tomo. Si varios tomos recopilan un número, se lee en el primero que se pueda abrir, y está leído si lo está en cualquiera.

El filtro de la Biblioteca cuenta todas las series de una pasada. Contando serie a serie, con 300 series y 5.100 números, el coste estimado activaba el
JIT de PostgreSQL y tardaba 7,5 s; así, 0,06 s (antes de esta historia, 0,24 s).

### R3. Verlo
«Tomos y especiales» y las publicaciones sin número dicen «recopila 1-3, 7».

## 4. Pruebas (`tests/test_numeros_que_recopila_pg.py`)

| P | Comprueba |
|---|---|
| P-1 | Guardar, ampliar, reducir y vaciar; las marcas siguen a la lista |
| P-2 | Dos tomos que se solapan: al corregir uno, el otro sigue cubriendo |
| P-3 | Archivo desaparecido o desvinculado: no cuenta en ningún recuento; si vuelve, cuenta. Una marca rota no rompe la consulta |
| P-4 | Texto no válido: no cambia nada y se explica |
| P-5 | Grapa, otra serie o sin archivo: no se acepta |
| P-6 | «Tomo 1» que recopila el #1: cuenta, y el tomo sigue en «Tomos y especiales» |
| P-7 | La ficha del tomo y la de la serie lo enseñan; «Te faltan» cambia |
| P-9 | Al acortar la lista se retiran las fichas vacías que creó el tomo; las usadas, las de otro tomo y las que no creó un tomo se quedan |
| P-10 | Dos tomos recopilan un número y desaparece uno: las sagas y el porcentaje leído usan el otro. Un tomo que cambia de serie lleva su lista. Una marca antigua no cuenta |
| P-11 | `tests/test_coste_de_tomos_pg.py`: con 300 series, ninguna pantalla llega al coste que activa el JIT ni abre las listas una vez por serie. Mira el plan, no el reloj |

## 5. Fuera

Propuestas de IA, coberturas entre series, ediciones como entidad, y deducir lo que recopila un tomo a partir de su nombre.
