"""O registro das extensões tem trava e cópia.

Sprint O-REGISTRO-DAS-EXTENSOES-TEM-TRAVA-E-COPIA-01.

O ``mods.json`` é escrito pela linha de comando, pela janela e pelo serviço. Cada gesto relê o
registro sob um ``flock``, muda só a entrada dele e grava com ``fsync``, guardando o anterior em
``mods.json.antes``; o preparo, que demora, roda fora da trava. Tudo num lar de mentira, com
extensões de mentira: nenhuma prova fala com o serviço, com a rede nem com extensão real.

MORDIDAS (29/11/2026, executadas sobre a cura e devolvidas):

- o ``ligar`` que volta a gravar o registro lido antes do preparo reprova
  ``test_desligar_no_meio_do_preparo_de_outra_continua_desligado``;
- o ``mudar_o_registro`` sem o ``flock`` reprova
  ``test_duas_gravacoes_em_threads_preservam_as_duas_mudancas``;
- o ``ler_registro`` sem a queda para o ``.antes`` reprova
  ``test_registro_truncado_com_a_copia_boa_carrega_a_copia``;
- o ``_separar`` que descarta a linha estranha reprova
  ``test_a_entrada_que_este_hefesto_nao_valida_sobrevive_a_um_gravar``;
- o ``_gravar_firme`` sem o ``fsync`` do arquivo novo reprova
  ``test_o_registro_gravado_vai_para_o_disco_com_fsync`` (a versão que só contava as chamadas
  passava com o ``fsync`` da pasta sozinho);
- o ``_gravar_o_ligar`` sem a conferência do ``commit`` e do ``instalada_em`` reprova
  ``test_a_atualizacao_entre_o_ler_e_o_gravar_do_ligar_recusa_o_sim_velho`` (o «sim» dado ao código
  lido ligava o código novo, com a permissão nova sem «sim»).
"""
from __future__ import annotations

import json
import os
import stat
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.mods import instalador
from hefesto_dualsense4unix.mods.instalador import (
    SUFIXO_DA_COPIA,
    InstalacaoRecusadaError,
    Lugares,
    desligar,
    gravar_registro,
    instalar,
    ler_registro,
    ligar,
    manifesto_instalado,
    mudar_o_registro,
)

_PREPARO_QUE_ESPERA = """#!/bin/sh
: > "$HEFESTO_MOD_DADOS/comecou"
while [ ! -e "$HEFESTO_MOD_DADOS/solta" ]; do sleep 0.05; done
"""


@pytest.fixture
def lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Lugares:
    casa, execucao = tmp_path / "casa", tmp_path / "run"
    for pasta in (casa, execucao):
        pasta.mkdir(mode=0o700)
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(execucao))
    for chave, pasta in (("XDG_CONFIG_HOME", ".config"), ("XDG_DATA_HOME", ".local/share"),
                         ("XDG_STATE_HOME", ".local/state"), ("XDG_CACHE_HOME", ".cache")):
        monkeypatch.setenv(chave, str(casa / pasta))
    lugares = Lugares.do_xdg()
    for caminho in (lugares.codigo, lugares.dados, lugares.registro, lugares.estado):
        assert str(caminho).startswith(str(tmp_path)), caminho
    return lugares


def _fonte(base: Path, mod_id: str, preparar: list[str] | None = None) -> Path:
    pasta = base / f"fonte-{mod_id}"
    pasta.mkdir(parents=True, exist_ok=True)
    corpo: dict[str, Any] = {
        "id": mod_id, "nome": mod_id.capitalize(), "versao": "0.1.0",  # (noqa-acento)
        "api": ">=1,<3", "licenca": "MIT", "tipos": ["processo"],
        "processo": {"executar": ["python3", "mod.py"]},
        "permissoes": [],  # (noqa-acento)
    }
    if preparar:
        corpo["preparar"] = preparar
    (pasta / "hefesto-mod.json").write_text(json.dumps(corpo), encoding="utf-8")
    (pasta / "mod.py").write_text("import time\nwhile True:\n    time.sleep(1)\n", encoding="utf-8")
    (pasta / "prepara.sh").write_text(_PREPARO_QUE_ESPERA, encoding="utf-8")
    return pasta


def _ligar(lar: Lugares, mod_id: str) -> None:
    ligar(mod_id, permissoes_vistas=manifesto_instalado(mod_id, lugares=lar).permissoes,
          lugares=lar)


def _duas_ligadas(lar: Lugares, tmp_path: Path) -> None:
    instalar(str(_fonte(tmp_path, "alfa")), lugares=lar)
    instalar(str(_fonte(tmp_path, "beta")), lugares=lar)
    _ligar(lar, "alfa")
    _ligar(lar, "beta")
    assert ler_registro(lar.registro)["beta"].ligada


def test_desligar_no_meio_do_preparo_de_outra_continua_desligado(
        lar: Lugares, tmp_path: Path) -> None:
    """D-2911-O-REGISTRO-DAS-EXTENSOES-SO-MUDA-COM-TRAVA-E-COPIA."""
    instalar(str(_fonte(tmp_path, "alfa", ["sh", "prepara.sh"])), lugares=lar)
    instalar(str(_fonte(tmp_path, "beta")), lugares=lar)
    _ligar(lar, "beta")
    dados = lar.dados / "alfa"
    erros: list[BaseException] = []

    def _liga_a_que_prepara() -> None:
        try:
            _ligar(lar, "alfa")
        except BaseException as exc:
            erros.append(exc)

    linha = threading.Thread(target=_liga_a_que_prepara)
    linha.start()
    limite = time.monotonic() + 20
    while not (dados / "comecou").exists() and time.monotonic() < limite:
        time.sleep(0.02)
    assert (dados / "comecou").exists(), "o preparo de alfa não começou"

    desligar("beta", lugares=lar)
    (dados / "solta").write_text("", encoding="utf-8")
    linha.join(30)
    assert not linha.is_alive() and not erros, erros

    registro = ler_registro(lar.registro)
    assert registro["alfa"].ligada, "o ligar de alfa se perdeu"
    assert not registro["beta"].ligada, "o preparo de alfa religou a beta que ficou desligada"


def test_registro_truncado_com_a_copia_boa_carrega_a_copia(
        lar: Lugares, tmp_path: Path) -> None:
    _duas_ligadas(lar, tmp_path)
    desligar("beta", lugares=lar)
    copia = lar.registro.with_name(lar.registro.name + SUFIXO_DA_COPIA)
    assert copia.is_file(), "o gravar não guardou o anterior"
    assert {k: v.ligada for k, v in ler_registro(copia).items()} == {"alfa": True, "beta": True}

    lar.registro.write_text('{"forma": 1, "mods": [{"id": "al', encoding="utf-8")
    lido = ler_registro(lar.registro)
    assert set(lido) == {"alfa", "beta"}, "o registro truncado recusou tudo em vez de cair na cópia"

    desligar("alfa", lugares=lar)
    cura = ler_registro(lar.registro)
    assert set(cura) == {"alfa", "beta"} and not cura["alfa"].ligada
    json.loads(lar.registro.read_text(encoding="utf-8"))


def test_registro_e_copia_quebrados_recusam_com_a_frase_de_sempre(lar: Lugares) -> None:
    lar.registro.parent.mkdir(parents=True, exist_ok=True)
    lar.registro.write_text("{quebrado", encoding="utf-8")
    with pytest.raises(InstalacaoRecusadaError, match="não pôde ser lido"):
        ler_registro(lar.registro)


def test_a_copia_quebrada_nunca_substitui_a_boa(lar: Lugares, tmp_path: Path) -> None:
    _duas_ligadas(lar, tmp_path)
    desligar("beta", lugares=lar)
    copia = lar.registro.with_name(lar.registro.name + SUFIXO_DA_COPIA)
    boa = copia.read_text(encoding="utf-8")
    lar.registro.write_text("{quebrado", encoding="utf-8")
    desligar("alfa", lugares=lar)
    assert copia.read_text(encoding="utf-8") == boa, "o registro quebrado virou a cópia"


def test_duas_gravacoes_em_threads_preservam_as_duas_mudancas(
        lar: Lugares, tmp_path: Path) -> None:
    _duas_ligadas(lar, tmp_path)
    barreira = threading.Barrier(2)

    def _lenta(mod_id: str, campo: str, valor: Any) -> None:
        def _muda(registro: dict[str, instalador.Entrada]) -> None:
            time.sleep(0.2)
            setattr(registro[mod_id], campo, valor)

        barreira.wait(10)
        mudar_o_registro(lar, _muda)

    a = threading.Thread(target=_lenta, args=("alfa", "ligada", False))
    b = threading.Thread(target=_lenta, args=("beta", "sem_caixa", True))
    a.start()
    b.start()
    a.join(30)
    b.join(30)
    registro = ler_registro(lar.registro)
    assert not registro["alfa"].ligada, "a mudança de alfa se perdeu"
    assert registro["beta"].sem_caixa, "a mudança de beta se perdeu"
    assert registro["beta"].ligada


def test_a_entrada_que_este_hefesto_nao_valida_sobrevive_a_um_gravar(
        lar: Lugares, tmp_path: Path) -> None:
    _duas_ligadas(lar, tmp_path)
    nova = {"id": "futura", "nome": "Futura", "versao": "9",  # (noqa-acento)
            "origem": "do-futuro",
            "endereco": "x", "campo_que_so_a_versao_nova_tem": [1, 2]}
    bruto = json.loads(lar.registro.read_text(encoding="utf-8"))
    bruto["mods"].append(nova)
    lar.registro.write_text(json.dumps(bruto), encoding="utf-8")
    assert set(ler_registro(lar.registro)) == {"alfa", "beta"}

    desligar("beta", lugares=lar)
    depois = json.loads(lar.registro.read_text(encoding="utf-8"))["mods"]
    assert nova in depois, "a entrada que este Hefesto não valida sumiu do arquivo"
    assert {e["id"] for e in depois} == {"alfa", "beta", "futura"}

    gravar_registro(lar.registro, ler_registro(lar.registro))
    assert nova in json.loads(lar.registro.read_text(encoding="utf-8"))["mods"]


def test_o_registro_gravado_vai_para_o_disco_com_fsync(
        lar: Lugares, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    instalar(str(_fonte(tmp_path, "alfa")), lugares=lar)
    chamados: list[str] = []
    real = instalador.os.fsync

    def _anota(fd: int) -> None:
        modo = os.fstat(fd).st_mode
        chamados.append("pasta" if stat.S_ISDIR(modo) else "arquivo" if stat.S_ISREG(modo) else "?")
        real(fd)

    monkeypatch.setattr(instalador.os, "fsync", _anota)
    _ligar(lar, "alfa")
    assert "arquivo" in chamados, "o gravar não sincronizou o arquivo novo antes do rename"
    assert "pasta" in chamados, "o gravar não sincronizou a pasta depois do rename"
    assert (lar.registro.stat().st_mode & 0o777) == 0o600


def test_a_mudanca_que_nada_muda_nao_regrava(lar: Lugares, tmp_path: Path) -> None:
    _duas_ligadas(lar, tmp_path)
    antes = lar.registro.stat().st_mtime_ns
    mudar_o_registro(lar, lambda registro: None)
    assert lar.registro.stat().st_mtime_ns == antes


def test_a_mudanca_que_levanta_nao_grava_nada(lar: Lugares, tmp_path: Path) -> None:
    _duas_ligadas(lar, tmp_path)
    antes = lar.registro.read_bytes()

    def _quebra(registro: dict[str, instalador.Entrada]) -> None:
        registro["alfa"].ligada = False
        raise RuntimeError("no meio")

    with pytest.raises(RuntimeError):
        mudar_o_registro(lar, _quebra)
    assert lar.registro.read_bytes() == antes


def test_uma_mudanca_nao_abre_outra_dentro_da_trava(lar: Lugares, tmp_path: Path) -> None:
    _duas_ligadas(lar, tmp_path)
    with pytest.raises(RuntimeError, match="outra mudança"):
        mudar_o_registro(lar, lambda registro: mudar_o_registro(lar, lambda r: None))


def test_a_atualizacao_entre_o_ler_e_o_gravar_do_ligar_recusa_o_sim_velho(
        lar: Lugares, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fonte = _fonte(tmp_path, "alfa")
    instalar(str(fonte), lugares=lar)
    vista = manifesto_instalado("alfa", lugares=lar).permissoes
    arquivo = fonte / "hefesto-mod.json"
    nova = {**json.loads(arquivo.read_text(encoding="utf-8")), "versao": "0.2.0",  # (noqa-acento)
            "permissoes": ["rede:local"]}  # (noqa-acento)
    real = instalador._conferir_o_tema
    feitas: list[str] = []

    def _atualiza_no_meio(manifesto: Any, pasta: Path) -> None:
        real(manifesto, pasta)
        if not feitas:
            arquivo.write_text(json.dumps(nova), encoding="utf-8")
            feitas.append(instalar(str(fonte), lugares=lar).entrada.versao)

    monkeypatch.setattr(instalador, "_conferir_o_tema", _atualiza_no_meio)
    with pytest.raises(InstalacaoRecusadaError, match="mudou enquanto ligava"):
        ligar("alfa", permissoes_vistas=vista, lugares=lar)
    assert feitas == ["0.2.0"]
    entrada = ler_registro(lar.registro)["alfa"]
    assert entrada.versao == "0.2.0"
    assert not entrada.ligada, "o «sim» do código lido ligou o código novo"
    assert entrada.permissoes_aceitas == [] and not entrada.ligada_em
