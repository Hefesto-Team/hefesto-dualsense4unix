"""O quadro e o cartório que falham se dizem no diário (O-QUADRO-E-O-CARTORIO-QUE-FALHAM-01).

O quadro: o ``prepareReport`` do handle não chama mais o do upstream quando a montagem levanta
(o upstream ignora as políticas do ``_build_common``). A exceção sai em ``error`` uma vez por tipo
e a volta não escreve naquele tique, sem consumir a parada pendente da vibração.

O cartório: a gravação do ``controllers.json`` que falha sai em ``warning`` uma vez (motivo, sem
endereço), as iguais se calam, a volta sai em ``info``, e o ``_dirty`` segue aceso até gravar.
O temporário do ``mkstemp`` não sobra na pasta. Vale para os dois registros (DualSense e externos).
"""

from __future__ import annotations

import contextlib
import errno
import json
import os
import stat
from pathlib import Path
from typing import Any

import pytest
from pydualsense.enums import ConnectionType
from pydualsense.pydualsense import DSAudio, DSLight, DSTrigger

from hefesto_dualsense4unix.core import backend_pydualsense as bp
from hefesto_dualsense4unix.daemon.subsystems import external_identity as ext_mod
from hefesto_dualsense4unix.daemon.subsystems import identity as id_mod
from hefesto_dualsense4unix.utils import escrita_inteira as ei

CABO_1 = "aa:bb:cc:00:00:01"
RADIO_2 = "AA:BB:CC:00:00:02"
CABO_3 = "aa:bb:cc:00:00:03"
EXTERNO_4 = "aa:bb:cc:00:00:44"


class _Dispositivo:
    def write(self, data: bytes) -> int:
        return len(data)


def _handle() -> bp._PinnedPyDualSense:
    inst = bp._PinnedPyDualSense.__new__(bp._PinnedPyDualSense)
    inst.leftMotor = 0
    inst.rightMotor = 0
    inst.light = DSLight()
    inst.audio = DSAudio()
    inst.triggerL = DSTrigger()
    inst.triggerR = DSTrigger()
    inst.conType = ConnectionType.USB
    inst._suppress_leds = False
    inst._rumble_active = False
    inst._rumble_stop_pending = False
    inst._bt_seq = 0
    inst.device = _Dispositivo()
    return inst


class _DoUpstream:
    chamadas = 0


@pytest.fixture
def upstream(monkeypatch: pytest.MonkeyPatch) -> type[_DoUpstream]:
    pai = bp._PinnedPyDualSense.__mro__[1]
    _DoUpstream.chamadas = 0

    def chamado(self: Any) -> list[int]:
        _DoUpstream.chamadas += 1
        return [0x02] + [0xFF] * 63

    monkeypatch.setattr(pai, "prepareReport", chamado)
    return _DoUpstream


def _o_que_o_log_diz(
    monkeypatch: pytest.MonkeyPatch, modulo: Any
) -> list[tuple[str, str, dict[str, Any]]]:
    ditos: list[tuple[str, str, dict[str, Any]]] = []
    for nivel in ("debug", "info", "warning", "error"):
        monkeypatch.setattr(
            modulo.logger,
            nivel,
            lambda evento, _n=nivel, **kw: ditos.append((_n, evento, kw)),
        )
    return ditos


def _preparar_a_volta(
    monkeypatch: pytest.MonkeyPatch, inst: bp._PinnedPyDualSense, voltas: int
) -> list[list[int]]:
    escritos: list[list[int]] = []
    restam = {"n": voltas}
    inst.ds_thread = True
    inst.connected = True
    inst._acordar = None
    inst._throttle_sec = 0.0
    inst._last_out_report = None
    inst._last_write_at = 0.0
    inst._last_change_at = float("-inf")
    inst._output_muted = False
    inst._geracao_da_saida = 0
    inst._saida_adiada_pelo_silencio = False
    inst._no_c = lambda: contextlib.nullcontext()  # type: ignore[method-assign]
    inst._esvaziar_a_fila = lambda: []  # type: ignore[method-assign]
    inst._registrar_leitura_vazia = lambda: None  # type: ignore[method-assign]

    def dormir(_acordar: Any, *, lidos: bool) -> None:
        restam["n"] -= 1
        if restam["n"] <= 0:
            inst.ds_thread = False

    inst._dormir_a_volta = dormir  # type: ignore[method-assign]
    inst.writeReport = lambda out, geracao=None: escritos.append(list(out)) or len(out)  # type: ignore[method-assign,assignment]
    monkeypatch.setattr(bp, "_ler_sem_espera", lambda _dispositivo: None)
    monkeypatch.setattr(bp, "_o_buraco_da_volta", lambda _h, _lidos: False)
    monkeypatch.setattr(bp, "_o_quadro_saiu", lambda *_a, **_k: None)
    return escritos


class TestOQuadro:
    def test_a_montagem_que_levanta_nao_cai_no_quadro_do_upstream(
        self, upstream: type[_DoUpstream], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        inst = _handle()
        monkeypatch.setattr(inst, "_build_common", _quebra)
        with pytest.raises(bp._QuadroNaoMontadoError):
            inst.prepareReport()
        assert upstream.chamadas == 0, "o quadro do upstream, sem as políticas, foi montado"

    def test_a_volta_nao_escreve_nem_atualiza_o_ultimo_quadro_enquanto_nao_monta(
        self, upstream: type[_DoUpstream], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        inst = _handle()
        inst.setLeftMotor(200)
        escritos = _preparar_a_volta(monkeypatch, inst, voltas=3)
        monkeypatch.setattr(inst, "_build_common", _quebra)
        inst._last_out_report = [0x02, 9, 9]
        inst._last_write_at = -1e9
        inst._girar_a_volta()
        assert escritos == [], "a volta escreveu um quadro que não montou"
        assert upstream.chamadas == 0
        assert inst._last_out_report == [0x02, 9, 9]
        assert inst._last_write_at == -1e9

    def test_a_parada_pendente_sai_no_primeiro_tique_bom_e_so_uma_vez(
        self, upstream: type[_DoUpstream], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        inst = _handle()
        inst.setLeftMotor(200)
        inst.prepareReport()
        inst.setLeftMotor(0)
        assert inst._rumble_stop_pending is True
        escritos = _preparar_a_volta(monkeypatch, inst, voltas=3)
        montar = inst._build_common
        estado = {"n": 0}

        def a_terceira_monta(**kw: Any) -> bytearray:
            estado["n"] += 1
            if estado["n"] <= 2:
                raise RuntimeError("campo ilegível")
            return montar(**kw)

        monkeypatch.setattr(inst, "_build_common", a_terceira_monta)
        inst._girar_a_volta()
        assert inst._rumble_stop_pending is False
        assert len(escritos) == 1, "a parada saiu mais de uma vez, ou não saiu"
        assert escritos[0][3] == 0 and escritos[0][4] == 0
        assert escritos[0][1] & 0x03, "o quadro da parada perdeu os bits de vibração"

    def test_o_erro_sai_uma_vez_por_tipo_com_a_contagem_na_volta(
        self, upstream: type[_DoUpstream], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        inst = _handle()
        ditos = _o_que_o_log_diz(monkeypatch, bp)
        montar = inst._build_common
        estado = {"n": 0}

        def a_quarta_monta(**kw: Any) -> bytearray:
            estado["n"] += 1
            if estado["n"] <= 3:
                raise ValueError("cor fora da faixa")
            return montar(**kw)

        monkeypatch.setattr(inst, "_build_common", a_quarta_monta)
        for _ in range(3):
            with pytest.raises(bp._QuadroNaoMontadoError):
                inst.prepareReport()
        erros = [d for d in ditos if d[0] == "error" and d[1] == "quadro_nao_montado"]
        assert len(erros) == 1
        assert erros[0][2]["tipo"] == "ValueError"
        assert "cor fora da faixa" in erros[0][2]["err"]
        inst.prepareReport()
        voltou = [d for d in ditos if d[1] == "quadro_voltou_a_montar"]
        assert len(voltou) == 1
        assert voltou[0][2]["quadros_perdidos"] == {"ValueError": 3}
        inst.prepareReport()
        assert len([d for d in ditos if d[1] == "quadro_voltou_a_montar"]) == 1

    def test_os_dois_transportes_sobem_o_mesmo_erro(
        self, upstream: type[_DoUpstream], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        for transporte in (ConnectionType.USB, ConnectionType.BT):
            inst = _handle()
            inst.conType = transporte
            monkeypatch.setattr(inst, "_build_common", _quebra)
            with pytest.raises(bp._QuadroNaoMontadoError):
                inst.prepareReport()
        assert upstream.chamadas == 0


def _quebra(**_kw: Any) -> bytearray:
    raise RuntimeError("campo ilegível")


@pytest.fixture
def config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from hefesto_dualsense4unix.utils import xdg_paths

    pasta = tmp_path / "casa"
    pasta.mkdir()

    def fake_config_dir(ensure: bool = False) -> Path:
        return pasta

    monkeypatch.setattr(xdg_paths, "config_dir", fake_config_dir)
    monkeypatch.setattr(id_mod, "_read_boot_id", lambda: "boot-teste")
    monkeypatch.setattr(id_mod, "_session_anchor", lambda: "boot-teste")
    monkeypatch.setattr(ext_mod, "_session_anchor", lambda: "boot-teste")
    return pasta


class _Disco:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.cheio = False
        real = os.write

        def escreve(fd: int, dados: Any) -> int:
            if self.cheio:
                alvo = ""
                with contextlib.suppress(OSError):
                    alvo = os.readlink(f"/proc/self/fd/{fd}")
                if os.path.basename(alvo).startswith(".controllers.json."):
                    raise OSError(errno.ENOSPC, "No space left on device")
            return real(fd, dados)

        monkeypatch.setattr(ei.os, "write", escreve)


@pytest.fixture
def disco(monkeypatch: pytest.MonkeyPatch) -> _Disco:
    return _Disco(monkeypatch)


def _temporarios(pasta: Path) -> list[str]:
    return [p.name for p in pasta.iterdir() if p.name.startswith(".controllers")]


def _fila(pasta: Path) -> dict[str, int]:
    dados = json.loads((pasta / "controllers.json").read_text(encoding="utf-8"))
    return {e["addr"]: e["rank"] for e in dados[id_mod.ORDER_FIELD]}


class TestOCartorio:
    def test_a_primeira_falha_sai_em_warning_sem_endereco_e_as_iguais_se_calam(
        self, config: Path, disco: _Disco, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        registro = id_mod.ControllerIdentityRegistry()
        registro.load()
        registro.sync_connected([CABO_1])
        antes = (config / "controllers.json").read_bytes()
        ditos = _o_que_o_log_diz(monkeypatch, id_mod)
        disco.cheio = True
        registro.sync_connected([CABO_1, RADIO_2])
        registro.sync_connected([CABO_1, RADIO_2, CABO_3])
        avisos = [d for d in ditos if d[0] == "warning" and d[1] == "identity_save_falhou"]
        assert len(avisos) == 1, ditos
        assert "ENOSPC" in avisos[0][2]["motivo"]
        assert str(config) not in avisos[0][2]["motivo"]
        assert registro.fila_nao_gravada is True
        assert (config / "controllers.json").read_bytes() == antes
        assert _temporarios(config) == []

    def test_a_gravacao_que_volta_diz_a_recuperacao_e_grava_o_que_ficou_para_tras(
        self, config: Path, disco: _Disco, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        registro = id_mod.ControllerIdentityRegistry()
        registro.load()
        registro.sync_connected([CABO_1])
        ditos = _o_que_o_log_diz(monkeypatch, id_mod)
        disco.cheio = True
        registro.sync_connected([CABO_1, RADIO_2])
        assert sorted(_fila(config).values()) == [1]
        disco.cheio = False
        registro.sync_connected([CABO_1, RADIO_2])
        assert sorted(_fila(config).values()) == [1, 2], "o _dirty não segurou a nova tentativa"
        assert registro.fila_nao_gravada is False
        assert [d[1] for d in ditos if d[0] == "info" and d[1] == "identity_save_voltou"] == [
            "identity_save_voltou"
        ]
        disco.cheio = True
        registro.sync_connected([CABO_1, RADIO_2, CABO_3])
        disco.cheio = False
        registro.sync_connected([CABO_1, RADIO_2, CABO_3])
        avisos = [d for d in ditos if d[0] == "warning" and d[1] == "identity_save_falhou"]
        assert len(avisos) == 2, "a falha seguinte à recuperação voltou a se calar"

    def test_pasta_so_de_leitura_diz_uma_vez_e_nao_deixa_temporario(
        self, config: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        if os.geteuid() == 0:
            pytest.skip("root escreve em pasta só de leitura")
        registro = id_mod.ControllerIdentityRegistry()
        registro.load()
        registro.sync_connected([CABO_1])
        ditos = _o_que_o_log_diz(monkeypatch, id_mod)
        config.chmod(stat.S_IRUSR | stat.S_IXUSR)
        try:
            registro.sync_connected([CABO_1, RADIO_2])
            registro.sync_connected([CABO_1, RADIO_2, CABO_3])
        finally:
            config.chmod(stat.S_IRWXU)
        avisos = [d for d in ditos if d[0] == "warning" and d[1] == "identity_save_falhou"]
        assert len(avisos) == 1
        assert "PermissionError" in avisos[0][2]["motivo"] or "EACCES" in avisos[0][2]["motivo"]
        assert _temporarios(config) == []
        registro.sync_connected([CABO_1, RADIO_2, CABO_3])
        assert sorted(_fila(config).values()) == [1, 2, 3]

    def test_o_registro_dos_externos_diz_e_nao_zera_o_dirty_sem_gravar(
        self, config: Path, disco: _Disco, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        externos = ext_mod.ExternalIdentityRegistry()
        externos.load()
        ditos = _o_que_o_log_diz(monkeypatch, id_mod)
        disco.cheio = True
        externos.slot_for(EXTERNO_4, reserve=3)
        externos.sync_connected([EXTERNO_4])
        externos.sync_connected([EXTERNO_4])
        avisos = [d for d in ditos if d[0] == "warning" and d[1] == "external_identity_save_falhou"]
        assert len(avisos) == 1, ditos
        assert externos.fila_nao_gravada is True
        assert externos._dirty is True, "o _dirty zerou sem a gravação feita"
        assert _temporarios(config) == []
        disco.cheio = False
        externos.sync_connected([EXTERNO_4])
        assert externos.fila_nao_gravada is False
        assert externos._dirty is False
        assert (config / "controllers.json").is_file()
        assert [d for d in ditos if d[1] == "external_identity_save_voltou"]

    def test_o_motivo_nao_leva_endereco(self) -> None:
        erro = OSError(
            errno.ENOSPC, "No space left on device", "/home/alguem/.config/x/controllers.json"
        )
        motivo = id_mod.motivo_da_falha_de_gravacao(erro)
        assert "/home" not in motivo
        assert "ENOSPC" in motivo
        assert id_mod.motivo_da_falha_de_gravacao(ValueError("x")) == "ValueError"
