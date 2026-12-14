import re
import subprocess
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import eleicao_de_microfone, porta_do_som, retrato_do_som

RAIZ = Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix"
TETO = 20


def _arquivos_com_pactl() -> list[str]:
    return sorted(
        str(arquivo.relative_to(RAIZ))
        for arquivo in RAIZ.rglob("*.py")
        if '"pactl"' in arquivo.read_text(encoding="utf-8", errors="replace")
    )


def test_o_pactl_nao_ganha_arquivo_novo():
    achados = _arquivos_com_pactl()
    assert len(achados) <= TETO, f"{len(achados)} arquivos chamam pactl: {achados}"


def test_o_teto_acompanha_a_queda():
    achados = _arquivos_com_pactl()
    assert len(achados) == TETO, f"baixe o TETO para o número medido: {len(achados)}"


TETO_DOS_QUE_ABREM_O_PROCESSO = 12
_ABRE_PROCESSO = re.compile(r"\b(?:subprocess|_sp)\.(?:run|Popen|check_output)\(")


def _arquivos_que_abrem_o_pactl() -> list[str]:
    achados = []
    for arquivo in RAIZ.rglob("*.py"):
        texto = arquivo.read_text(encoding="utf-8", errors="replace")
        if '"pactl"' in texto and _ABRE_PROCESSO.search(texto):
            achados.append(str(arquivo.relative_to(RAIZ)))
    return sorted(achados)


def test_ninguem_novo_abre_o_pactl_por_conta_propria():
    achados = _arquivos_que_abrem_o_pactl()
    assert len(achados) <= TETO_DOS_QUE_ABREM_O_PROCESSO, achados


def test_o_teto_dos_que_abrem_acompanha_a_queda():
    assert len(_arquivos_que_abrem_o_pactl()) == TETO_DOS_QUE_ABREM_O_PROCESSO, "baixe o teto"


@pytest.fixture
def som_de_mentira(monkeypatch):
    pedidos: list[tuple[list[str], dict]] = []
    escritas: list[list[str]] = []

    def rodar(argv, **opcoes):
        pedidos.append((list(argv), opcoes))
        return subprocess.CompletedProcess(argv, 0, stdout="fonte_a\n", stderr="")

    monkeypatch.setattr(porta_do_som.shutil, "which", lambda nome: f"/usr/bin/{nome}")
    monkeypatch.setattr(porta_do_som.subprocess, "run", rodar)
    monkeypatch.setattr(retrato_do_som, "escreveu", lambda argv: escritas.append(list(argv)))
    return pedidos, escritas


def test_a_porta_roda_com_o_prazo_de_quem_chama_e_a_lingua_fixa(som_de_mentira):
    pedidos, escritas = som_de_mentira
    feito = porta_do_som.rodar_o_comando_do_som(["pactl", "get-default-source"], prazo=3.5)
    assert feito is not None and feito.stdout == "fonte_a\n"
    argv, opcoes = pedidos[0]
    assert argv == ["pactl", "get-default-source"]
    assert opcoes["timeout"] == 3.5
    assert opcoes["env"]["LC_ALL"] == "C" and opcoes["env"]["LANG"] == "C"
    assert escritas == [["pactl", "get-default-source"]]


def test_sem_o_programa_a_porta_nao_roda_nem_avisa(som_de_mentira, monkeypatch):
    pedidos, escritas = som_de_mentira
    monkeypatch.setattr(porta_do_som.shutil, "which", lambda _nome: None)
    assert porta_do_som.rodar_o_comando_do_som(["pactl", "info"], prazo=1.0) is None
    assert pedidos == [] and escritas == []


def test_o_estouro_sobe_para_quem_chama_e_o_retrato_e_avisado(som_de_mentira, monkeypatch):
    _pedidos, escritas = som_de_mentira

    def estoura(argv, **_opcoes):
        raise subprocess.TimeoutExpired(argv, 1.0)

    monkeypatch.setattr(porta_do_som.subprocess, "run", estoura)
    with pytest.raises(subprocess.TimeoutExpired):
        porta_do_som.rodar_o_comando_do_som(["pactl", "set-default-source", "x"], prazo=1.0)
    assert escritas == [["pactl", "set-default-source", "x"]]


def test_a_eleicao_roda_pela_porta_com_o_prazo_dela(som_de_mentira, monkeypatch):
    pedidos, _escritas = som_de_mentira
    monkeypatch.setattr(retrato_do_som, "responder", lambda _argv: None)
    assert eleicao_de_microfone._rodar(["pactl", "get-default-source"]) == (0, "fonte_a")
    assert pedidos[0][1]["timeout"] == eleicao_de_microfone._TIMEOUT_S


def test_o_estouro_na_eleicao_vira_127(som_de_mentira, monkeypatch):
    monkeypatch.setattr(retrato_do_som, "responder", lambda _argv: None)

    def estoura(argv, **_opcoes):
        raise subprocess.TimeoutExpired(argv, 1.0)

    monkeypatch.setattr(porta_do_som.subprocess, "run", estoura)
    assert eleicao_de_microfone._rodar(["pactl", "info"]) == (127, "")
