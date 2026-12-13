# Etapa 0 — Diseño de la medición para «contenido parcial»

> **Estado:** **diseño para aprobación del PO** (2026-12-13). **No se ejecuta aquí**: sin medición de la
> biblioteca, sin tocar la Pi, sin código. Si el PO lo aprueba, la herramienta se especifica y se hace con
> SDD + TDD en su propia historia (CLAUDE.md §9), con el patrón de BL-VINC1.
> **Propuesta madre:** [propuesta-contenido-parcial.md](propuesta-contenido-parcial.md) · **Benchmark:**
> [benchmark-contenido-parcial.md](benchmark-contenido-parcial.md) · **Código contrastado:** `origin/main` = `d9546cb7`.

## 1. Pregunta que debe responder

Decidir entre B (declaración sobre el archivo), C (contenido bajo un `Issue`) y C-bis (episodio con
publicación de procedencia **opcional**) con datos, no con intuición («medir antes de automatizar»). En
concreto:

- Q-a. ¿Cuántos archivos son **complementarias candidatas** (sufijo de letra con un hermano principal)?
- Q-b. ¿Cuántos son **candidatas sin principal** (la «b» sola)?
- Q-c. ¿Cuántos pertenecen a **carpetas de episodios** (numeración corrida sin total editorial, sin revista)?
- Q-d. ¿Cuántos son **versiones** del mismo contenido (mismo número y sufijo, bytes distintos)?
- Q-e. ¿Cuántos sufijos de letra son otra cosa (entrega partida `a`/`b`, variantes) y por tanto **no** son partes?
- Q-f. ¿Cuántas **decisiones colectivas** harían falta (carpetas con ≥ N candidatas)?

## 2. Reglas duras

1. **Solo lectura.** Una transacción `READ ONLY` (como `vinculos_dudosos`, cabecera del servicio); ninguna
   escritura salvo, si se aprueba, su informe en `ImportRun` con un `details.kind` propio. No cambia vínculos.
2. **No abre ningún archivo de la biblioteca** (BL-INT1 C15): solo nombre y carpetas de la ruta guardada,
   `sha256_hash` y tamaño que ya están en `files`. El **número de páginas** exigiría abrirlos: **fuera de la
   etapa 0** (pregunta Q6 de la propuesta).
3. **Sin datos reales en el repo.** El informe que se guarde fuera del repo (carpeta de notas) va
   **anonimizado**: cuentas y formas (`N`, `Nb`, `NN-MM`), nunca nombres ni rutas. Los tests usan solo el
   corpus sintético de §7.
4. **Sin inferir significado.** La herramienta *clasifica por forma* (patrón del nombre) y lo llama
   **candidata**; no afirma que una «b» sea complementaria.
5. **Una sola ejecución acotada y autorizada** por el PO; **no toca la Pi sin autorización por tanda.**

## 3. Datos de entrada (verificado en `d9546cb7`)

| Dato | Dónde | Uso |
|---|---|---|
| Ruta y nombre | `File.file_path`, `File.file_name` (`models/__init__.py`) | forma del nombre y carpeta |
| Vínculo | `File.issue_id` | distinguir vinculados de pendientes |
| Hash y tamaño | `File.sha256_hash`, `File.file_size_bytes` | versiones: mismo número, bytes distintos |
| Número y serie | `Issue.issue_number`, `Issue.number_key`, `Issue.series_id` | hermano principal |
| Función de letra | parser `utils/naming.py:42-49` (acepta sufijo), BL-INT7 pendiente | clasificar sufijos |

No hace falta un campo nuevo para medir. Si BL-INT7 aún no existe, la etapa 0 usa la **expresión regular
actual** y lo declara, para no mezclar dos cambios.

## 4. Clasificación por forma (provisional)

Cada archivo **no ignorado** recibe una etiqueta de forma, nunca de significado:

| Forma | Criterio | Candidata a |
|---|---|---|
| `N` | número sin sufijo | publicación / historia principal |
| `Nx` con hermano `N` en la misma carpeta | sufijo de letra y existe el principal | **complementaria** (Q-a) |
| `Nx` sin hermano `N` | sufijo y no hay principal | **sin principal** (Q-b) |
| `Na` + `Nb` donde `a` y `b` son consecutivos | par de letras consecutivas sin `N` | **parte dividida** (Q-e) |
| Serie corrida sin total | `1..K` contiguos, sin total editorial conocido, carpeta homogénea | **episodios** (Q-c) |
| `N-M` | rango | recopilación (ya existe) |
| otra | resto | sin clasificar |

Los umbrales («serie corrida», «carpeta homogénea») se fijan **antes** de medir (§6) y no se tocan después de
ver el resultado.

## 5. Salida (esquema, anonimizado)

```json
{
  "kind": "contenido_parcial_etapa0",
  "version": 1,
  "totales": {"archivos": 0, "vinculados": 0, "pendientes": 0},
  "formas": {"N": 0, "Nx_con_principal": 0, "Nx_sin_principal": 0,
             "Na_Nb": 0, "serie_corrida": 0, "rango": 0, "otra": 0},
  "versiones": {"grupos_mismo_numero_bytes_distintos": 0, "max_versiones": 0},
  "carpetas": {"con_candidatas": 0, "histograma_candidatas_por_carpeta": {"1": 0, "2-5": 0, "6-20": 0, ">20": 0}},
  "ya_vinculadas_con_sufijo": 0,
  "sin_clasificar": 0
}
```

Sin identificadores, sin rutas, sin títulos. `ya_vinculadas_con_sufijo` mide cuántos archivos con forma `Nx`
**ya están vinculados** a un número (riesgo de falso «poseído», caso B y enmienda A).

## 6. Reglas de decisión (a aprobar **antes** de medir)

Propuestas; el PO las ajusta ahora, no después:

| Resultado de la medición | Modelo que apoya |
|---|---|
| Casi todo es `Nx_con_principal` o `Nx_sin_principal`, sin series corridas ni versiones | **B** (declaración sobre el archivo) |
| Hay `serie_corrida` sin revista conocida (≥ 1 carpeta) | **C-bis** (C no sirve: obligaría a crear la revista) |
| Hay versiones (`grupos_mismo_numero_bytes_distintos` > 0) | Exige agrupar versiones: **C o C-bis**, no B |
| `ya_vinculadas_con_sufijo` > 0 | Necesaria compatibilidad (enmienda A): cualquiera, con migración de lo vinculado explícita |
| La mayoría son `Na_Nb` | El problema es otro (entrega partida): **no** este modelo |
| < 10 casos en total | No compensa un modelo nuevo: dejar en «Por revisar» y revisar en 6 meses |

Con casos mixtos prevalece el modelo que cubre **todos** los observados. Un empate lo decide el PO.

## 7. Pruebas de la futura herramienta (puras, corpus sintético)

Corpus con series sintéticas («Halcones», «Capitán Brava», «Aventuras Semanales»), sin ningún nombre real:

| Criterio | Prueba |
|---|---|
| Un `Nx` con hermano `N` en la misma carpeta se etiqueta `Nx_con_principal` | `test_sufijo_con_principal_es_candidata_complementaria` |
| Un `Nx` sin `N` se etiqueta `Nx_sin_principal` | `test_sufijo_sin_principal` |
| `Na` + `Nb` se etiqueta parte dividida, no complementaria | `test_letras_consecutivas_son_parte_dividida` |
| Una serie corrida sin total se etiqueta episodios | `test_serie_corrida_sin_total_es_episodios` |
| Mismo número, bytes distintos, se cuenta como versión | `test_versiones_mismo_contenido_bytes_distintos` |
| El informe no contiene rutas ni nombres | `test_informe_anonimizado` |
| La consulta corre en `READ ONLY` y no escribe | `test_etapa0_solo_lectura` |
| No abre ningún archivo | `test_etapa0_no_abre_archivos` |
| Contar vinculados con sufijo | `test_vinculadas_con_sufijo_se_cuentan` |

## 8. Plan y salida de la etapa

1. **PO aprueba** preguntas §1, reglas §2 y decisión §6.
2. Historia de la herramienta (SDD + TDD), sin ejecutar sobre datos reales.
3. **Ejecución autorizada** por el PO (el PO decide dónde y cuándo); informe anonimizado fuera del repo.
4. **ADR** con el modelo elegido según §6, tras la ficha del [benchmark](benchmark-contenido-parcial.md).

## 9. Fuera de alcance

Ejecutar la medición; abrir archivos o contar páginas; vincular, mover o renombrar; decidir qué es cada «b»;
cambiar el parser.
