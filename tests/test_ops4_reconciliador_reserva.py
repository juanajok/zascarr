"""Prototipo N3: reconciliador manual de reservas activas huérfanas.

No se ejecuta systemctl real: los dobles devuelven la salida de las consultas
y el estado, las marcas y los cerrojos viven en `tmp_path`. Se comprueba que
ante cualquier duda no se escribe, que el cerrojo de operaciones se mantiene
hasta publicar, que la autorización se consume antes del terminal y que la
clasificación solo puede ser `fallida` o `incierta`, nunca `hecha`.
"""
from __future__ import annotations

import fcntl
import json
import os
import stat

import pytest

from deploy.ops import reconciliador_reserva_ops4 as reconciliador
from deploy.ops.admision_ops4 import liberar_admision, tomar_admision
from deploy.ops.escritor_estado_actualizar_ops4 import (
    CODIGO_RECONCILIADA,
    ResultadoEscritura,
    escribir_estado,
    estado_inicial,
    publicar_terminal_condicional,
)
from deploy.ops.reconciliador_reserva_ops4 import (
    PATH_FIJO,
    CodigoSalida,
    Motivo,
    Quiescencia,
    Resultado,
    SalidaSystemctl,
    ejecutar_systemctl,
    reconciliar,
    tomar_cerrojo_operaciones,
    tomar_foto,
    verificar_quiescencia,
)

ID = "a" * 32
OTRO_ID = "b" * 32
INVOCACION = "c" * 32
AHORA = 1_700_000_000
UID = os.geteuid()


@pytest.fixture(autouse=True)
def _uid_de_pruebas(monkeypatch):
    """En producción las marcas son de root; en pruebas, del usuario actual."""
    monkeypatch.setattr(reconciliador, "UID_ESPERADO", UID)


class SystemctlDoble:
    """Doble de systemctl con secuencias para simular la doble foto."""

    def __init__(
        self, *, unidades: str = "", trabajos: str = "", codigo: int = 0,
        error: Exception | None = None,
        unidades_secuencia: list[str] | None = None,
        trabajos_secuencia: list[str] | None = None,
    ) -> None:
        self.unidades = unidades
        self.trabajos = trabajos
        self.codigo = codigo
        self.error = error
        self.unidades_secuencia = unidades_secuencia or []
        self.trabajos_secuencia = trabajos_secuencia or []
        self.llamadas: list[list[str]] = []
        self._unidades_vistas = 0
        self._trabajos_vistos = 0

    def __call__(self, argumentos: list[str]) -> SalidaSystemctl:
        self.llamadas.append(list(argumentos))
        if self.error is not None:
            raise self.error
        if "list-units" in argumentos:
            salida = self._siguiente(
                self.unidades_secuencia, self._unidades_vistas, self.unidades,
            )
            self._unidades_vistas += 1
            return SalidaSystemctl(self.codigo, salida)
        if "list-jobs" in argumentos:
            salida = self._siguiente(
                self.trabajos_secuencia, self._trabajos_vistos, self.trabajos,
            )
            self._trabajos_vistos += 1
            return SalidaSystemctl(self.codigo, salida)
        return SalidaSystemctl(self.codigo, "")

    @staticmethod
    def _siguiente(secuencia: list[str], indice: int, por_defecto: str) -> str:
        if not secuencia:
            return por_defecto
        return secuencia[min(indice, len(secuencia) - 1)]


def _preparar(
    tmp_path,
    *,
    estado: str = "aceptada",
    id_: str = ID,
    inicio: int = AHORA - 301,
    actualizado: int | None = None,
    intento: bool = True,
    intento_contenido: bytes = b"",
    intento_modo: int = 0o600,
    invocacion: bool = False,
    invocacion_contenido: bytes | None = None,
    consumido: bool = False,
    consumido_contenido: bytes = b"",
    consumidos: bool = True,
    intentos: bool = True,
):
    ops = tmp_path / "ops"
    ops.mkdir(parents=True)
    ops4 = tmp_path / "ops4"
    ops4.mkdir(parents=True, mode=0o700)
    directorio_intentos = ops4 / "intentos"
    if intentos:
        directorio_intentos.mkdir(mode=0o700)
    if consumidos:
        (ops4 / "consumidos").mkdir(mode=0o700)
    datos = estado_inicial(id_, inicio)
    datos["actualizado_epoch"] = inicio if actualizado is None else actualizado
    if estado == "en_curso":
        datos.update({"estado": "en_curso", "fase": "reservada"})
    elif estado in ("hecha", "fallida", "incierta"):
        datos.update({
            "estado": estado, "fase": "fin",
            "resultado": estado, "codigo": "otro",
        })
    ruta_estado = ops / "actualizar-status.json"
    assert escribir_estado(ruta_estado, datos) is ResultadoEscritura.OK
    if intento and intentos:
        marca = directorio_intentos / id_
        marca.write_bytes(intento_contenido)
        marca.chmod(intento_modo)
    if invocacion and intentos:
        marca = directorio_intentos / f"inv-{INVOCACION}"
        marca.write_bytes(
            invocacion_contenido
            if invocacion_contenido is not None
            else (id_ + "\n").encode("ascii")
        )
        marca.chmod(0o600)
    if consumido and consumidos:
        marca = ops4 / "consumidos" / f"autorizacion-{id_}"
        marca.write_bytes(consumido_contenido)
        marca.chmod(0o600)
    return (
        ruta_estado,
        ops4 / "admision.lock",
        str(ops4),
        tmp_path / "ops.lock",
    )


def _reconciliar(tmp_path, *, dobles=None, seco: bool = False, **kwargs):
    rutas = _preparar(tmp_path)
    return _reconciliar_en(rutas, dobles=dobles, seco=seco, **kwargs)


def _reconciliar_en(rutas, *, dobles=None, seco: bool = False, **kwargs):
    ruta_estado, ruta_admision, dir_ops4, cerrojo = rutas
    dobles = dobles or SystemctlDoble()
    kwargs.setdefault("ejecutar", dobles)
    kwargs.setdefault("uid_esperado", UID)
    return reconciliar(
        id_=kwargs.pop("id_", ID), ahora=kwargs.pop("ahora", AHORA),
        ruta_estado=str(ruta_estado), ruta_admision=str(ruta_admision),
        dir_ops4=dir_ops4, ruta_del_cerrojo=str(cerrojo),
        seco=seco, **kwargs,
    )


def _bytes(ruta) -> bytes:
    return ruta.read_bytes()


def _consumo(tmp_path, id_: str = ID):
    return tmp_path / "ops4" / "consumidos" / f"autorizacion-{id_}"


# ── Foto de systemd ─────────────────────────────────────────────────────────


def test_foto_libre_y_dos_consultas() -> None:
    dobles = SystemctlDoble()
    quiescencia, foto = tomar_foto(ejecutar=dobles)
    assert quiescencia is Quiescencia.LIBRE
    assert foto is not None and foto.unidades == () and foto.trabajos == ()
    assert [llamada[0] for llamada in dobles.llamadas] == ["list-units", "list-jobs"]
    assert "zascarr-actualizar*" in dobles.llamadas[0]
    assert "--plain" in dobles.llamadas[0]


def test_socket_activo_no_bloquea() -> None:
    dobles = SystemctlDoble(
        unidades="zascarr-actualizar.socket loaded active listening",
        trabajos="123 zascarr-actualizar.socket start running",
    )
    assert verificar_quiescencia(ejecutar=dobles) is Quiescencia.LIBRE


def test_marcador_de_systemctl_como_token_no_rompe_la_fila() -> None:
    dobles = SystemctlDoble(
        unidades="● zascarr-actualizar.service loaded active running",
    )
    assert verificar_quiescencia(ejecutar=dobles) is Quiescencia.UNIDAD


def test_unidad_activa_y_plantilla_bloquean() -> None:
    servicio = SystemctlDoble(
        unidades="zascarr-actualizar.service loaded active running",
    )
    assert verificar_quiescencia(ejecutar=servicio) is Quiescencia.UNIDAD
    plantilla = SystemctlDoble(
        unidades="zascarr-actualizar-trabajo@abc.service loaded activating start",
    )
    assert verificar_quiescencia(ejecutar=plantilla) is Quiescencia.PLANTILLA


def test_list_jobs_solo_bloquea_ops4() -> None:
    ajeno = SystemctlDoble(trabajos="9 otro.service start running")
    assert verificar_quiescencia(ejecutar=ajeno) is Quiescencia.LIBRE
    ops4 = SystemctlDoble(
        trabajos="123 zascarr-actualizar-trabajo@abc.service start running",
    )
    assert verificar_quiescencia(ejecutar=ops4) is Quiescencia.TRABAJOS


@pytest.mark.parametrize("trabajos", [
    "123 zascarr-actualizar.service start",  # faltan columnas
    "sin-formato",
    "123 zascarr-actualizar.service start running extra",
])
def test_list_jobs_malformado_es_error(trabajos: str) -> None:
    dobles = SystemctlDoble(trabajos=trabajos)
    assert verificar_quiescencia(ejecutar=dobles) is Quiescencia.ERROR


def test_pies_conocidos_y_lineas_malformadas_de_unidades() -> None:
    pies = SystemctlDoble(
        unidades="0 loaded units listed.\n",
        trabajos="No jobs running.\n",
    )
    assert verificar_quiescencia(ejecutar=pies) is Quiescencia.LIBRE
    basura = SystemctlDoble(unidades="algo inesperado\n")
    assert verificar_quiescencia(ejecutar=basura) is Quiescencia.ERROR


@pytest.mark.parametrize("dobles", [
    SystemctlDoble(codigo=1),
    SystemctlDoble(error=OSError("sin systemd")),
])
def test_systemctl_dudoso_no_es_quiescente(dobles) -> None:
    assert verificar_quiescencia(ejecutar=dobles) is Quiescencia.ERROR


def test_ejecutar_systemctl_usa_argv_fijo_sin_shell(monkeypatch) -> None:
    capturado: dict[str, object] = {}

    class Proceso:
        returncode = 0
        stdout = ""

    def fake_run(argv, **kwargs):
        capturado["argv"] = argv
        capturado["kwargs"] = kwargs
        return Proceso()

    monkeypatch.setattr(reconciliador.subprocess, "run", fake_run)
    salida = ejecutar_systemctl(["list-jobs", "--no-legend"])
    assert salida.codigo == 0
    assert capturado["argv"] == ["systemctl", "list-jobs", "--no-legend"]
    kwargs = capturado["kwargs"]
    assert kwargs["env"]["PATH"] == PATH_FIJO
    assert kwargs.get("shell") is not True
    assert kwargs["check"] is False
    assert kwargs["close_fds"] is True


# ── Cerrojos ────────────────────────────────────────────────────────────────


def test_cerrojo_operaciones_ocupado_no_escribe(tmp_path) -> None:
    rutas = _preparar(tmp_path)
    antes = _bytes(rutas[0])
    fd = os.open(rutas[3], os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        dobles = SystemctlDoble()
        informe = _reconciliar_en(rutas, dobles=dobles)
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)
    assert (informe.codigo, informe.motivo) == (CodigoSalida.OCUPADO, Motivo.CERROJO)
    assert _bytes(rutas[0]) == antes
    assert dobles.llamadas == []


def test_admision_ocupada_no_escribe(tmp_path) -> None:
    rutas = _preparar(tmp_path)
    antes = _bytes(rutas[0])
    fd = tomar_admision(rutas[1])
    assert fd is not None
    try:
        dobles = SystemctlDoble()
        informe = _reconciliar_en(rutas, dobles=dobles)
    finally:
        liberar_admision(fd)
    assert (informe.codigo, informe.motivo) == (CodigoSalida.OCUPADO, Motivo.ADMISION)
    assert _bytes(rutas[0]) == antes
    assert dobles.llamadas == []


def test_cerrojo_de_operaciones_se_mantiene_hasta_publicar(tmp_path) -> None:
    rutas = _preparar(tmp_path)
    visto: list[int | None] = []

    def publicar_captura(*args, **kwargs):
        fd = tomar_cerrojo_operaciones(str(rutas[3]))
        visto.append(fd)
        if fd is not None:
            reconciliador.liberar_cerrojo(fd)
        return publicar_terminal_condicional(*args, **kwargs)

    informe = _reconciliar_en(rutas, publicar=publicar_captura)
    assert informe.codigo is CodigoSalida.OK
    assert visto == [None]
    # Al terminar, otro proceso puede tomarlo.
    fd = tomar_cerrojo_operaciones(str(rutas[3]))
    assert fd is not None
    reconciliador.liberar_cerrojo(fd)


def test_admision_se_mantiene_hasta_publicar(tmp_path) -> None:
    rutas = _preparar(tmp_path)
    visto: list[int | None] = []

    def publicar_captura(*args, **kwargs):
        fd = tomar_admision(rutas[1])
        visto.append(fd)
        if fd is not None:
            liberar_admision(fd)
        return publicar_terminal_condicional(*args, **kwargs)

    informe = _reconciliar_en(rutas, publicar=publicar_captura)
    assert informe.codigo is CodigoSalida.OK
    assert visto == [None]
    fd = tomar_admision(rutas[1])
    assert fd is not None
    liberar_admision(fd)


# ── Estado y marcas ─────────────────────────────────────────────────────────


def test_aceptada_vieja_publica_fallida_reconciliada(tmp_path) -> None:
    rutas = _preparar(tmp_path, estado="aceptada", inicio=AHORA - 301)
    dobles = SystemctlDoble()
    informe = _reconciliar_en(rutas, dobles=dobles)
    assert (informe.codigo, informe.motivo, informe.resultado) == (
        CodigoSalida.OK, Motivo.OK, Resultado.HECHO,
    )
    assert informe.estado == "fallida"
    datos = json.loads(rutas[0].read_text(encoding="utf-8"))
    assert (datos["estado"], datos["fase"], datos["resultado"], datos["codigo"]) == (
        "fallida", "fin", "fallida", "reconciliada",
    )
    consumo = _consumo(tmp_path)
    assert consumo.is_file()
    assert consumo.read_bytes() == b""
    assert stat.S_IMODE(consumo.stat().st_mode) == 0o600
    assert len(dobles.llamadas) == 4  # dos list-units y dos list-jobs


def test_aceptada_de_300_s_no_es_elegible(tmp_path) -> None:
    rutas = _preparar(tmp_path, estado="aceptada", inicio=AHORA - 300)
    antes = _bytes(rutas[0])
    informe = _reconciliar_en(rutas)
    assert (informe.codigo, informe.motivo) == (CodigoSalida.DATOS, Motivo.EDAD)
    assert _bytes(rutas[0]) == antes
    assert not _consumo(tmp_path).exists()


def test_aceptada_v1_se_eleva_a_v2(tmp_path) -> None:
    rutas = _preparar(tmp_path, estado="aceptada", inicio=AHORA - 301)
    v1 = {
        "schema": 1, "id": ID, "estado": "aceptada",
        "inicio_epoch": AHORA - 301, "actualizado_epoch": AHORA - 301,
    }
    assert escribir_estado(rutas[0], v1) is ResultadoEscritura.OK
    informe = _reconciliar_en(rutas)
    assert informe.estado == "fallida"
    datos = json.loads(rutas[0].read_text(encoding="utf-8"))
    assert datos["schema"] == 2
    assert datos["codigo"] == "reconciliada"


def test_en_curso_publica_incierta_reconciliada(tmp_path) -> None:
    rutas = _preparar(
        tmp_path, estado="en_curso", inicio=AHORA - 10,
        invocacion=True,
    )
    informe = _reconciliar_en(rutas)
    assert (informe.codigo, informe.estado) == (CodigoSalida.OK, "incierta")
    datos = json.loads(rutas[0].read_text(encoding="utf-8"))
    assert (datos["estado"], datos["fase"], datos["resultado"], datos["codigo"]) == (
        "incierta", "fin", "incierta", "reconciliada",
    )


def test_validar_fichero_exige_uid_y_contenido(tmp_path) -> None:
    ruta = tmp_path / "marca"
    ruta.write_bytes(b"")
    ruta.chmod(0o600)
    fd = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        assert reconciliador._validar_fichero(fd, "marca", UID, None) is True
        assert reconciliador._validar_fichero(fd, "marca", UID + 1, None) is False
        ruta.write_bytes(b"x")
        ruta.chmod(0o600)
        assert reconciliador._validar_fichero(fd, "marca", UID, None) is False
    finally:
        os.close(fd)


def test_directorio_de_intentos_ausente_es_no_disponible(tmp_path) -> None:
    rutas = _preparar(tmp_path, intentos=False)
    antes = _bytes(rutas[0])
    informe = _reconciliar_en(rutas)
    assert (informe.codigo, informe.motivo) == (
        CodigoSalida.NO_DISPONIBLE, Motivo.INTENTO,
    )
    assert _bytes(rutas[0]) == antes


def test_primera_foto_con_unidad_activa_no_consume(tmp_path) -> None:
    dobles = SystemctlDoble(
        unidades="zascarr-actualizar.service loaded active running",
    )
    rutas = _preparar(tmp_path)
    antes = _bytes(rutas[0])
    informe = _reconciliar_en(rutas, dobles=dobles)
    assert (informe.codigo, informe.motivo) == (
        CodigoSalida.OCUPADO, Motivo.UNIDAD,
    )
    assert _bytes(rutas[0]) == antes
    assert not _consumo(tmp_path).exists()


def test_en_curso_sin_invocacion_no_es_elegible(tmp_path) -> None:
    rutas = _preparar(tmp_path, estado="en_curso", inicio=AHORA - 10)
    antes = _bytes(rutas[0])
    informe = _reconciliar_en(rutas)
    assert (informe.codigo, informe.motivo) == (CodigoSalida.DATOS, Motivo.INVOCACION)
    assert _bytes(rutas[0]) == antes


def test_invocacion_de_otro_id_no_es_elegible(tmp_path) -> None:
    rutas = _preparar(
        tmp_path, estado="en_curso", inicio=AHORA - 10,
        invocacion=True, invocacion_contenido=(OTRO_ID + "\n").encode("ascii"),
    )
    informe = _reconciliar_en(rutas)
    assert (informe.codigo, informe.motivo) == (CodigoSalida.DATOS, Motivo.INVOCACION)


def test_intento_ausente_o_invalido_no_es_elegible(tmp_path) -> None:
    ausente = _preparar(tmp_path / "ausente", intento=False)
    assert _reconciliar_en(ausente).motivo is Motivo.INTENTO
    no_vacio = _preparar(tmp_path / "no-vacio", intento_contenido=b"x")
    assert _reconciliar_en(no_vacio).motivo is Motivo.INTENTO
    modo = _preparar(tmp_path / "modo", intento_modo=0o644)
    assert _reconciliar_en(modo).motivo is Motivo.INTENTO


def test_en_curso_exige_intento_y_invocacion(tmp_path) -> None:
    sin_intento = _preparar(
        tmp_path / "sin-intento", estado="en_curso", inicio=AHORA - 10,
        intento=False, invocacion=True,
    )
    assert _reconciliar_en(sin_intento).motivo is Motivo.INTENTO
    sin_invocacion = _preparar(
        tmp_path / "sin-invocacion", estado="en_curso", inicio=AHORA - 10,
    )
    assert _reconciliar_en(sin_invocacion).motivo is Motivo.INVOCACION


@pytest.mark.parametrize("estado", ["hecha", "fallida", "incierta"])
def test_terminal_no_se_pisa(tmp_path, estado) -> None:
    rutas = _preparar(tmp_path, estado=estado, inicio=AHORA - 301)
    antes = _bytes(rutas[0])
    informe = _reconciliar_en(rutas)
    assert (informe.codigo, informe.motivo) == (
        CodigoSalida.DATOS, Motivo.ESTADO_TERMINAL,
    )
    assert _bytes(rutas[0]) == antes


def test_estado_ausente_invalido_ajeno_y_reloj(tmp_path) -> None:
    ausente = _preparar(tmp_path / "ausente")
    ausente[0].unlink()
    assert _reconciliar_en(ausente).motivo is Motivo.ESTADO_AUSENTE
    invalido = _preparar(tmp_path / "invalido")
    invalido[0].write_text('{"schema":2,"id":\n', encoding="utf-8")
    assert _reconciliar_en(invalido).motivo is Motivo.ESTADO_INVALIDO
    ajeno = _preparar(tmp_path / "ajeno", id_=OTRO_ID)
    assert _reconciliar_en(ajeno).motivo is Motivo.ID_AJENO
    reloj = _preparar(tmp_path / "reloj", actualizado=AHORA + 100)
    assert _reconciliar_en(reloj).motivo is Motivo.RELOJ


def test_nunca_emite_hecha(tmp_path) -> None:
    vistos: list[str] = []

    def publicar_captura(*args, **kwargs):
        vistos.append(kwargs["estado"])
        return publicar_terminal_condicional(*args, **kwargs)

    aceptada = _preparar(tmp_path / "aceptada", estado="aceptada")
    assert _reconciliar_en(aceptada, publicar=publicar_captura).estado == "fallida"
    en_curso = _preparar(
        tmp_path / "en-curso", estado="en_curso", inicio=AHORA - 10,
        invocacion=True,
    )
    assert _reconciliar_en(en_curso, publicar=publicar_captura).estado == "incierta"
    assert vistos == ["fallida", "incierta"]


# ── Consumo y doble foto ────────────────────────────────────────────────────


def test_consumo_existente_valido_es_idempotente(tmp_path) -> None:
    rutas = _preparar(tmp_path, consumido=True)
    informe = _reconciliar_en(rutas)
    assert informe.codigo is CodigoSalida.OK
    assert _consumo(tmp_path).read_bytes() == b""


def test_consumo_existente_invalido_no_escribe(tmp_path) -> None:
    rutas = _preparar(tmp_path, consumido=True, consumido_contenido=b"x")
    antes = _bytes(rutas[0])
    informe = _reconciliar_en(rutas)
    assert (informe.codigo, informe.motivo) == (
        CodigoSalida.NO_DISPONIBLE, Motivo.CONSUMO,
    )
    assert _bytes(rutas[0]) == antes


def test_consumidos_ausente_no_escribe(tmp_path) -> None:
    rutas = _preparar(tmp_path, consumidos=False)
    antes = _bytes(rutas[0])
    informe = _reconciliar_en(rutas)
    assert (informe.codigo, informe.motivo) == (
        CodigoSalida.NO_DISPONIBLE, Motivo.CONSUMO,
    )
    assert _bytes(rutas[0]) == antes


def test_consumo_se_crea_antes_del_terminal(tmp_path) -> None:
    rutas = _preparar(tmp_path)
    visto: list[bool] = []

    def publicar_captura(*args, **kwargs):
        visto.append(_consumo(tmp_path).is_file())
        return publicar_terminal_condicional(*args, **kwargs)

    informe = _reconciliar_en(rutas, publicar=publicar_captura)
    assert informe.codigo is CodigoSalida.OK
    assert visto == [True]


def test_consumo_fallido_no_escribe(tmp_path) -> None:
    rutas = _preparar(tmp_path)
    antes = _bytes(rutas[0])
    informe = _reconciliar_en(rutas, consumir=lambda *_args: False)
    assert (informe.codigo, informe.motivo) == (
        CodigoSalida.NO_DISPONIBLE, Motivo.CONSUMO,
    )
    assert _bytes(rutas[0]) == antes


def test_segunda_foto_activa_no_escribe_pero_consume(tmp_path) -> None:
    dobles = SystemctlDoble(
        unidades_secuencia=["", "zascarr-actualizar.service loaded active running"],
    )
    rutas = _preparar(tmp_path)
    antes = _bytes(rutas[0])
    informe = _reconciliar_en(rutas, dobles=dobles)
    assert (informe.codigo, informe.motivo) == (
        CodigoSalida.OCUPADO, Motivo.UNIDAD,
    )
    assert _bytes(rutas[0]) == antes
    assert _consumo(tmp_path).is_file()


def test_segunda_foto_malformada_es_no_disponible(tmp_path) -> None:
    dobles = SystemctlDoble(unidades_secuencia=["", "basura"])
    rutas = _preparar(tmp_path)
    informe = _reconciliar_en(rutas, dobles=dobles)
    assert (informe.codigo, informe.motivo) == (
        CodigoSalida.NO_DISPONIBLE, Motivo.SYSTEMCTL,
    )


# ── CAS y publicación ───────────────────────────────────────────────────────


def test_cas_fallido_si_el_estado_cambia(tmp_path) -> None:
    rutas = _preparar(tmp_path)

    def publicar_con_carrera(*args, **kwargs):
        escribir_estado(rutas[0], estado_inicial(OTRO_ID, AHORA))
        return publicar_terminal_condicional(*args, **kwargs)

    informe = _reconciliar_en(rutas, publicar=publicar_con_carrera)
    assert (informe.codigo, informe.motivo) == (CodigoSalida.DATOS, Motivo.CAS)
    datos = json.loads(rutas[0].read_text(encoding="utf-8"))
    assert datos["id"] == OTRO_ID
    assert datos["estado"] == "aceptada"
    assert _consumo(tmp_path).is_file()


def test_publicacion_incierta_o_excepcion(tmp_path) -> None:
    incierta = _preparar(tmp_path / "incierta")
    antes = _bytes(incierta[0])
    informe = _reconciliar_en(
        incierta, publicar=lambda *_args, **_kwargs: ResultadoEscritura.INCIERTO,
    )
    assert (informe.codigo, informe.resultado, informe.estado) == (
        CodigoSalida.ERROR, Resultado.INCIERTO, None,
    )
    assert _bytes(incierta[0]) == antes

    def publicar_roto(*_args, **_kwargs):
        raise OSError("fallo raro")

    rota = _preparar(tmp_path / "rota")
    informe = _reconciliar_en(rota, publicar=publicar_roto)
    assert (informe.codigo, informe.resultado, informe.estado) == (
        CodigoSalida.ERROR, Resultado.INCIERTO, None,
    )


def test_publicar_terminal_condicional_solo_reconciliacion(tmp_path) -> None:
    rutas = _preparar(tmp_path)
    esperado = json.loads(rutas[0].read_text(encoding="utf-8"))
    assert publicar_terminal_condicional(
        rutas[0], esperado, ahora=AHORA, id_=ID, inicio_epoch=esperado["inicio_epoch"],
        estado="hecha", codigo=CODIGO_RECONCILIADA,
    ) is ResultadoEscritura.INVALIDO
    assert publicar_terminal_condicional(
        rutas[0], esperado, ahora=AHORA, id_=ID, inicio_epoch=esperado["inicio_epoch"],
        estado="fallida", codigo="otro",
    ) is ResultadoEscritura.INVALIDO


# ── Modo seco ───────────────────────────────────────────────────────────────


def test_seco_no_escribe_ni_consume(tmp_path) -> None:
    rutas = _preparar(tmp_path)
    antes = _bytes(rutas[0])
    dobles = SystemctlDoble()
    informe = _reconciliar_en(rutas, dobles=dobles, seco=True)
    assert (informe.codigo, informe.resultado, informe.estado) == (
        CodigoSalida.OK, Resultado.SECO, "fallida",
    )
    assert _bytes(rutas[0]) == antes
    assert not _consumo(tmp_path).exists()
    assert len(dobles.llamadas) == 4


def test_seco_comprueba_consumidos_sin_crear(tmp_path) -> None:
    rutas = _preparar(tmp_path, consumidos=False)
    informe = _reconciliar_en(rutas, seco=True)
    assert (informe.codigo, informe.motivo) == (
        CodigoSalida.NO_DISPONIBLE, Motivo.CONSUMO,
    )
    assert not _consumo(tmp_path).exists()


# ── Entrada y JSON ──────────────────────────────────────────────────────────


def _entorno(tmp_path, monkeypatch, *, root: bool = True):
    rutas = _preparar(tmp_path)
    monkeypatch.setenv("ZASCARR_OPS_DIR", str(tmp_path / "ops"))
    monkeypatch.setenv("ZASCARR_OPS4_DIR", str(tmp_path / "ops4"))
    monkeypatch.setenv("ZASCARR_PRUEBAS", "1")
    monkeypatch.setenv("OPS_LOCK_FILE", str(rutas[3]))
    monkeypatch.setattr(reconciliador.os, "geteuid", lambda: 0 if root else 1000)
    monkeypatch.setattr(reconciliador, "propietario_servicio", lambda _ruta: None)
    return rutas


def _json(capsys) -> dict:
    return json.loads(capsys.readouterr().out)


def test_main_si_publica_y_emite_json_cerrado(tmp_path, monkeypatch, capsys) -> None:
    rutas = _entorno(tmp_path, monkeypatch)
    dobles = SystemctlDoble()
    assert reconciliador.main(["--id", ID, "--si"], ejecutar=dobles) == 0
    salida = _json(capsys)
    assert set(salida) == {"version", "codigo", "resultado", "motivo", "id", "estado"}
    assert salida == {
        "version": 1, "codigo": 0, "resultado": "hecho",
        "motivo": "ok", "id": ID, "estado": "fallida",
    }
    assert json.loads(rutas[0].read_text(encoding="utf-8"))["estado"] == "fallida"
    assert _consumo(tmp_path).is_file()


def test_main_seco_no_escribe(tmp_path, monkeypatch, capsys) -> None:
    rutas = _entorno(tmp_path, monkeypatch)
    antes = _bytes(rutas[0])
    assert reconciliador.main(["--id", ID, "--seco"], ejecutar=SystemctlDoble()) == 0
    salida = _json(capsys)
    assert (salida["resultado"], salida["estado"], salida["codigo"]) == (
        "seco", "fallida", 0,
    )
    assert _bytes(rutas[0]) == antes
    assert not _consumo(tmp_path).exists()


def test_main_sin_root(tmp_path, monkeypatch, capsys) -> None:
    rutas = _entorno(tmp_path, monkeypatch, root=False)
    antes = _bytes(rutas[0])
    dobles = SystemctlDoble()
    assert reconciliador.main(["--id", ID, "--si"], ejecutar=dobles) == 77
    salida = _json(capsys)
    assert (salida["codigo"], salida["motivo"], salida["id"]) == (77, "root", ID)
    assert _bytes(rutas[0]) == antes
    assert dobles.llamadas == []


@pytest.mark.parametrize("argumentos,motivo", [
    (["--id", ID], "confirmacion"),
    (["--id", ID, "--seco", "--si"], "confirmacion"),
    (["--id", ID, "--id", ID, "--si"], "uso"),
    (["--id", "no-es-un-id", "--si"], "uso"),
    (["--id", ID, "--si", "--desconocido"], "uso"),
    ([], "uso"),
])
def test_main_uso_invalido(tmp_path, monkeypatch, capsys, argumentos, motivo) -> None:
    rutas = _entorno(tmp_path, monkeypatch)
    antes = _bytes(rutas[0])
    dobles = SystemctlDoble()
    assert reconciliador.main(argumentos, ejecutar=dobles) == 64
    salida = _json(capsys)
    assert (salida["codigo"], salida["motivo"]) == (64, motivo)
    assert _bytes(rutas[0]) == antes
    assert dobles.llamadas == []


def test_main_rutas_relativas(tmp_path, monkeypatch, capsys) -> None:
    _entorno(tmp_path, monkeypatch)
    monkeypatch.setenv("ZASCARR_OPS_DIR", "relativa")
    assert reconciliador.main(["--id", ID, "--si"], ejecutar=SystemctlDoble()) == 64
    assert _json(capsys)["motivo"] == "uso"


def test_main_help_es_texto_y_no_json(tmp_path, monkeypatch, capsys) -> None:
    _entorno(tmp_path, monkeypatch)
    assert reconciliador.main(["--help"]) == 0
    salida = capsys.readouterr().out
    assert "--id" in salida and "--seco" in salida and "--si" in salida
    with pytest.raises(json.JSONDecodeError):
        json.loads(salida)
