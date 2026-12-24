# Especificación BL-BIB7: redescubrir tu tebeoteca

> **Estado:** pendiente de aprobación del PO (D-1 a D-5). El 2026-12-24 el PO aceptó las recomendaciones y pidió seguir de forma autónoma: se
> programa con lo recomendado, **sin fusionar**; las decisiones siguen siendo suyas.
> **Referencia:** `main` en `bfcf79be`. Revisa el bloque «Redescubre tu estantería» de #1101. Sin IA, sin red, sin migración y sin JavaScript.

## 1. Historia

Como coleccionista con más tebeos de los que recuerdo, quiero que ZascArr me proponga cada día unos pocos que ya tengo, para volver a leer de mi
estantería en vez de buscar otros nuevos.

## 2. Problema, medido

El Escaparate ya tiene el bloque. En la Pi (2026-12-24, solo lectura, `6fbc820a`):

| Hecho | Dato |
|---|---|
| Series con archivos / sin tocar | 283 / 246 |
| Lo que propone hoy | Action Comics Annual, Batgirl Annual, Booster Gold Vol. 2 y Green Lantern Annual |
| Por qué | «Casi completa»: 11 series, 8 de ellas anuales. Es un motivo para coleccionar, no para leer |
| ¿Cambia? | No: orden alfabético fijo, las mismas cuatro cada día |
| «Antigua sin abrir» | 0 posibles: mira cuándo se **registró** el archivo, y el primero es de octubre de 2026 |
| Series empezadas / visibles en «Continuar leyendo» | 37 / 6. Las demás no se ven en ningún sitio |

Señales que **no** sirven hoy: autores (4 series), género (2), puntuaciones (0), favoritas (1) y páginas conocidas (11 de 2.934 números sin tocar).
Por eso no se propone nada «parecido a lo que te gusta» ni se dice cuánto se tarda en leer.

## 3. Referencias (§13)

| Referencia | Qué hace | Decisión |
|---|---|---|
| Kavita (GPL-3.0), `40032ff0`, `SeriesRepository.cs::GetOnDeckAsync` | «On Deck» **quita** lo que no se lee desde hace N días y permite retirar una serie a mano | **Adaptar**: lo que se cae de «Continuar leyendo» es lo que aquí se rescata. Retirar a mano, fuera (§6) |
| Komga (MIT), `83356fe9`, `DashboardView.vue` | Filas de seguir leyendo, siguientes y recientes | **Descartar** para esto: ya las tenemos |
| ZascArr, `services/actividad.py` | `continuar_leyendo` ya sabe qué toca leer en cada serie empezada | **Construir sobre lo propio** |

Solo se han leído esos ficheros: no se afirma que esos programas no tengan otra función parecida. No se copia código.

## 4. Contrato

### R1. Tres motivos para leer

Una serie entra en un grupo como mucho. Solo cuentan los números con un CBZ o CBR disponible.

| Grupo | Condición | Motivo que se lee |
|---|---|---|
| **Retomar** | Empezada, con algo por leer según `continuar_leyendo`, sin leer desde hace **30 días o más** y fuera de las 6 de «Continuar leyendo» | «La dejaste hace 5 semanas» (`primeros_pasos.hace_cuanto`) |
| **Un solo tebeo** | Sin empezar y con un único número, que es el 0, el 1 o no lleva número | «Un solo tebeo» |
| **Desde el principio** | Sin empezar, con varios números, y tienes el 0 o el 1 (o ninguno lleva número) | «Sin empezar · 12 números» |

- Quedan fuera los **anuales** y las series sin empezar **de las que te falta el principio**.
- «Sin empezar» quiere decir en ZascArr: lo leído en papel o en otra aplicación no se conoce. Lo dice la frase del bloque.
- Una favorita lo dice delante: «Favorita · Un solo tebeo». No tiene preferencia: saldría la misma cada día.
- Desaparecen «Casi completa», «Antigua sin abrir» y «Por empezar».

### R2. Cuatro al día

- Reparto: 1 de «Retomar», 1 «Un solo tebeo» y 2 «Desde el principio». Si un grupo se agota, su hueco lo ocupan los demás.
- Dentro de cada grupo, el orden sale de una huella de la fecha y la serie: **cambia cada día y no cambia al recargar**. No hay azar ni se guarda qué
  se ha enseñado.
- «Cambiar sugerencias» enseña las cuatro siguientes y, al acabar, vuelve a empezar. Con cuatro o menos, el botón no sale.

### R3. Textos y destino

- Bajo el título: «Cambian cada día, según lo que has leído en ZascArr.»
- La tarjeta lleva a la **ficha de la serie**, como hoy.
- Sin sugerencias, el bloque no se pinta, como hoy.

### R4. Privacidad

Todo sale de la base de datos propia, al abrir la página. Sin red, sin IA, sin perfil guardado y **sin escribir nada**.

## 5. Pruebas

| P | Comprueba | Prueba |
|---|---|---|
| P-1 | Los tres grupos y sus motivos | `test_cada_grupo_con_su_motivo` |
| P-2 | Fuera: anual, sin principio, sin archivo, PDF, terminada, leída hace poco y la de «Continuar leyendo» | `test_lo_que_no_se_propone`, `test_lo_que_ya_esta_en_continuar_leyendo_no_se_repite` |
| P-3 | «Casi completa» deja de ser un motivo | `test_casi_completa_no_es_un_motivo_para_leer` |
| P-4 | Igual en el día, distinto al siguiente | `test_cambia_cada_dia_y_no_al_recargar` |
| P-5 | Reparto 1-1-2 y relleno | `test_reparto_y_relleno` |
| P-6 | Da la vuelta sin repetir antes de tiempo | `test_cambiar_sugerencias_da_la_vuelta` |
| P-7 | Botón solo con más de cuatro; frase del bloque | `test_boton_solo_si_hay_mas` |
| P-8 | Solo lectura | `test_sugerencias_offset_vacio_y_solo_select` (existente) |

## 6. Fuera de alcance

- «No me la propongas más»: exige guardar una decisión y una migración. Se valora cuando haya uso.
- Parecidos por autor, género o puntuación: faltan datos (§2).
- Llevarlo al Inicio (D-5) y cualquier uso de IA.

## 7. Decisiones del PO

- **D-1.** Quitar «Casi completa» de este bloque. *Recomendación: sí*; los números que faltan ya están en la ficha y en el Inicio.
- **D-2.** Dejar fuera los anuales (20 sin empezar). *Recomendación: sí*; acompañan a su serie.
- **D-3.** «Retomar» a partir de 30 días. *Recomendación: sí*: 11 series; con 14 días serían 26 y competiría con lo que aún estás leyendo.
- **D-4.** La tarjeta lleva a la ficha, no al lector. *Recomendación: sí*; quien no recuerda la serie quiere verla antes.
- **D-5.** Solo en el Escaparate por ahora. *Recomendación: sí*; el Inicio ya va cargado.

## 8. Comprobado con el código (2026-12-24)

Con el código de la rama y los datos de la Pi, en solo lectura y sin desplegar: **223 series** que proponer (11 por retomar, 50 de un solo tebeo y 162 desde
el principio). En 60 días salen **135 distintas**, frente a las 4 de hoy; la que más se repite sale 9 veces y es de «Retomar», que solo tiene 11.
Buscar las propuestas tarda unos 30 ms, y las lecturas empezadas, entre 40 y 140 ms (antes 22, al mirar solo 6 series). «Continuar leyendo» enseña las
mismas seis.
