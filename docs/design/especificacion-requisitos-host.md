# Especificación — `bootstrap.sh` instala lo que exigen los scripts de operación

> **Estado: propuesta para aprobación del PO.** Arreglo de instalador; no cambia la app ni OPS4.

## 0. Problema

Reproducido en una VM Debian 13 limpia el 2026-12-04, con una instalación hecha por `bootstrap.sh`: la primera
`update.sh` se para en `comprobar_requisitos` (`scripts/_comun.sh:92`) con «No encuentro jq». Lanzada desde la
interfaz (OPS4), el trabajo sale con código 1 y el estado queda «incierta». En la Pi de producción `jq` ya estaba
instalado a mano, por eso no se vio antes.

`comprobar_requisitos` lo usan `update.sh`, `rollback.sh`, `backup.sh`, `probar_restauracion.sh` y
`medir-pbkdf2.sh`: todos fallan igual en una instalación nueva.

### Inventario (origin/main `271b95ec`)

| Requisito de `comprobar_requisitos` | ¿Lo garantiza hoy una instalación con `bootstrap.sh`? |
|---|---|
| `docker`, `docker compose` | Sí: `instalar_docker_si_falta`. |
| `git` | Sí: `instalar_git_si_falta` (modo suelto); en modo clon, el clon ya lo implica. |
| `curl` | **No siempre.** Prioridad `optional` en Debian. Existe si se usó `curl \| sudo bash`, pero no si se clonó el repo y se ejecutó `sudo bash bootstrap.sh`. Además `instalar_docker_si_falta` usa `curl` para instalar Docker: sin `curl` y sin Docker, el instalador falla ahí. |
| `gzip` | Sí: paquete esencial de Debian (`Essential: yes`). |
| `jq` | **No.** Prioridad `optional`; nada lo instala. |
| `df` | Sí: `coreutils`, esencial. |

## 1. Reglas

| ID | Regla |
|---|---|
| RH-1 | `bootstrap.sh` tiene `instalar_requisitos_si_faltan`, que instala con `apt-get` los paquetes de la lista `PAQUETES_REQUERIDOS` (`curl`, `jq`) **cuyo comando falte**. Si no falta ninguno, no llama a `apt-get`. Si faltan varios, un solo `apt-get update` y un solo `apt-get install -y -qq` con todos. |
| RH-2 | Se llama en los **dos modos** (suelto y desde el clon), **antes** de `instalar_docker_si_falta` (que necesita `curl`). Así, volver a ejecutar `bootstrap.sh` arregla una instalación existente a la que le falte `jq`. |
| RH-3 | Si `apt-get` falla, para con un mensaje en español llano que nombra los paquetes y da el comando para instalarlos a mano (`sudo apt-get install -y curl jq`), sin «exit code». |
| RH-4 | **Coherencia:** cada comando que exige `comprobar_requisitos` es de un paquete esencial de Debian (`gzip`, `df`), lo instala `instalar_docker_si_falta` (`docker`), `instalar_git_si_falta` (`git`) o está en `PAQUETES_REQUERIDOS`. Un requisito nuevo en `comprobar_requisitos` sin su instalación hace fallar una prueba. |
| RH-5 | `update.sh` **no** instala paquetes: sigue diciendo qué falta y cómo instalarlo. Una instalación ya hecha sin `jq` se arregla con `sudo apt-get install jq` o volviendo a ejecutar `bootstrap.sh`. |

## 2. Fuera de alcance

- Que `update.sh` o el trabajo de OPS4 instalen paquetes por su cuenta (RH-5): daría a la actualización desde la
  interfaz la capacidad de instalar software del sistema, que no está en su acción fija (ADR 0026).
- Otros instaladores (`instalar_ops.sh`, `instalar_actualizacion_ops4.sh`) y sus requisitos propios.

## 3. Pruebas

| ID | Prueba (`tests/test_bootstrap_requisitos.py`) |
|---|---|
| RH-1 | `test_instala_solo_los_paquetes_que_faltan`, `test_instala_todos_en_una_sola_llamada`, `test_no_llama_a_apt_si_no_falta_nada` — ejecutan la función con un `apt-get` falso en el `PATH` que registra sus argumentos. |
| RH-2 | `test_requisitos_antes_de_docker_en_los_dos_modos` (estática). |
| RH-3 | `test_fallo_de_apt_explica_que_instalar` — `apt-get` falso que sale con 100. |
| RH-4 | `test_cada_requisito_de_update_se_instala_o_es_esencial` (estática: lee los `command -v` de `comprobar_requisitos`). |
