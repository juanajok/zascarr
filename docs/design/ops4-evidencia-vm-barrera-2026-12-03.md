# Evidencia de VM — barrera M4 efectiva (2026-12-03)

> VM desechable, **no la Pi**. QEMU con KVM, imagen oficial
> `debian-13-genericcloud-amd64.qcow2` (SHA-512 comprobado contra la lista
> `SHA512SUMS` de cloud.debian.org; la firma GPG de esa lista no se comprobó),
> disco de capa desechable, 2 vCPU y 2 GiB. **systemd 257 (257.13-1~deb13u1).**
> No se instaló ZascArr ni OPS4: se probó la guarda sobre unidades de prueba con
> el mismo drop-in (`[Unit]` + `ConditionPathExists=!<marcador>`).

## Método

Unidades `ops4-prueba.service` y la plantilla `ops4-tmpl@.service`
(`Type=oneshot`, escriben una marca). Con el marcador presente, para cada caso:
`daemon-reload`, `systemctl start`, y se anota si la marca aparece y la
propiedad D-Bus `Conditions` (con `busctl --json=short`). Script:
`matriz.sh` (reproducido abajo en lo esencial).

## Resultados

`rc` es el código de `systemctl start`: **0 en todos los casos**, también
cuando la condición impide ejecutar.

```
systemd: systemd 257 (257.13-1~deb13u1)
C0   | ops4-prueba.service                | rc=0 | se ejecutó=SI | control positivo: sin guarda
       condiciones: []
C1   | ops4-prueba.service                | rc=0 | se ejecutó=no | guarda en /etc, marcador presente
       condiciones: [['ConditionPathExists', False, True, '/var/lib/ops4-prueba/marcador', 0]]
C1b  | ops4-prueba.service                | rc=0 | se ejecutó=SI | guarda en /etc, SIN marcador (debe ejecutarse)
       condiciones: [['ConditionPathExists', False, True, '/var/lib/ops4-prueba/marcador', 0]]
C2   | ops4-prueba.service                | rc=0 | se ejecutó=SI | reset vacío en /etc, nombre posterior (zzz)
       condiciones: []
C3   | ops4-prueba.service                | rc=0 | se ejecutó=no | reset vacío en /etc, nombre anterior (aa)
       condiciones: [['ConditionPathExists', False, True, '/var/lib/ops4-prueba/marcador', 0]]
C4   | ops4-prueba.service                | rc=0 | se ejecutó=SI | reset vacío en /run (runtime), zzz
       condiciones: []
C5   | ops4-prueba.service                | rc=0 | se ejecutó=no | mismo nombre en /run tapa la guarda de /etc
       condiciones: [['ConditionPathExists', False, True, '/var/lib/ops4-prueba/marcador', 0]]
C6   | ops4-prueba.service                | rc=0 | se ejecutó=SI | reset en drop-in de tipo service.d/
       condiciones: []
C7   | ops4-prueba.service                | rc=0 | se ejecutó=SI | reset en drop-in de prefijo ops4-.service.d/
       condiciones: []
C8   | ops4-prueba.service                | rc=0 | se ejecutó=no | condición adicional (no reset), zzz
       condiciones: [['ConditionPathExists', False, False, '/', 0], ['ConditionPathExists', False, True, '/var/lib/ops4-prueba/marcador', 0]]
C9   | ops4-prueba.service                | rc=0 | se ejecutó=no | fragmento en /run tapa al de /etc (drop-in de /etc sigue)
       condiciones: [['ConditionPathExists', False, True, '/var/lib/ops4-prueba/marcador', 0]]
C10  | ops4-tmpl@x.service                | rc=0 | se ejecutó=no | guarda en la plantilla, instancia x
       condiciones: [['ConditionPathExists', False, True, '/var/lib/ops4-prueba/marcador', 0]]
C11  | ops4-tmpl@x.service                | rc=0 | se ejecutó=SI | reset en drop-in de la instancia
       condiciones: []
C12  | ops4-prueba.service                | rc=0 | se ejecutó=SI | reset y nueva condición inocua
       condiciones: [['ConditionPathExists', False, False, '/', 0]]
C13  | systemd-run (unidad transitoria propia) | se ejecutó=no | fuera del modelo: no usa nuestras unidades
C14  | ops4-prueba.service                | rc=0 | se ejecutó=SI | mismo nombre en /etc/systemd/system.control (más prioridad)
       condiciones: []
       set-property creó: 50-CPUWeight.conf
C15  | ops4-prueba.service                | rc=0 | se ejecutó=no | systemctl set-property --runtime (drop-in 50-*.conf)
       condiciones: [['ConditionPathExists', False, True, '/var/lib/ops4-prueba/marcador', 0]]
C16  | ops4-tmpl@sonda.service            | rc=0 | se ejecutó=SI | reset en la plantilla, visto en una instancia sonda
       condiciones: []
```

## Lectura

- La guarda funciona sola (C1), con un reinicio de condiciones que se ordena
  **antes** (C3), con otra condición añadida (C8), en la plantilla (C10) y con
  drop-ins de `set-property` (C15).
- La anula un `ConditionPathExists=` vacío ordenado **después**, esté en `/etc`
  (C2), `/run` (C4), `service.d/` (C6), un prefijo (C7), la plantilla vista desde
  una instancia (C16), una instancia concreta (C11) o con el mismo nombre en
  `/etc/systemd/system.control` (C14).
- **Oráculo:** en los 16 casos, la unidad no se ejecutó si y solo si `Conditions`
  contenía `("ConditionPathExists", false, true, <marcador>)`. Base de
  [la especificación](especificacion-ops4-barrera-efectiva.md).
- C11 (drop-in de una instancia concreta) no lo ve una sonda de otra instancia:
  se cubre buscando esos directorios.
- C5 y C9 confirman la precedencia de `/etc` sobre `/run` para el mismo nombre.

## Implementación real (`guarda_ops4.verificar_efectiva`)

Mismo equipo, con unidades llamadas como las de ZascArr (`zascarr-actualizar.service`,
`.socket`, `zascarr-actualizar@.service`, `zascarr-actualizar-trabajo@.service`), la
guarda instalada con `guarda_ops4.instalar()` y el marcador D3 presente. Código de la
rama `ops4-git-sin-filtros` antes de su commit de implementación.

```
instalar: ok
G1 guardas instaladas        : True ok
G2 reset en plantilla trabajo: False guarda_anulada
G4 system.control del socket : False guarda_anulada
G5 drop-in de instancia      : False dropin_de_instancia
G6 limpio otra vez           : True ok
G7 start socket con guarda: activo=inactive
G3 reset en service.d (tipo) : False guarda_anulada
G6b limpio otra vez          : True ok
```
