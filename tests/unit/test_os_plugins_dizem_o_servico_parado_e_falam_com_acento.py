"""O verbo dos plugins fala com acento e responde ao serviço parado com a frase da casa.

Sprint O-PLUGIN-DE-ANTES-SAI-EM-FAVOR-DAS-EXTENSOES-01, a parte que não espera decisão.
Decisão D-2911-O-PLUGIN-DE-ANTES-FALA-COM-ACENTO-E-DIZ-O-SERVICO-PARADO.

Medido em 29/11/2026, antes da cura: com o serviço parado (socket ausente), ``plugin list`` e
``plugin reload`` terminavam em exceção do asyncio, rc 1, porque só capturavam o ``IpcError`` e o
``IpcClient.connect`` deixa subir o ``FileNotFoundError``; as duas frases saíam sem acento (a do
«não acessível» e a do «Reload concluído») e o ``validar-acentuacao.py`` não tinha as palavras.
A cura: os dois verbos passam pelo invólucro ``cli/chamada_ao_servico.chamar`` (a frase e o rc 3
do serviço parado, o rc 2 da recusa, ficam num só lugar) e as palavras entram na lista do portão.

MORDIDAS (29/11/2026, executadas sobre a cura e devolvidas):

- o ``chamar`` trocado de volta pelo ``except IpcError`` sozinho reprova
  ``test_o_servico_parado_nao_levanta_e_sai_com_3``;
- a frase de recarga sem acento reprova
  ``test_a_recarga_e_a_lista_dizem_o_que_o_servico_respondeu``;
- as quatro palavras tiradas da lista do portão reprovam
  ``test_o_portao_pega_as_duas_palavras_que_nao_pegava``.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from structlog.testing import capture_logs
from typer.testing import CliRunner

from hefesto_dualsense4unix.app import ipc_bridge
from hefesto_dualsense4unix.cli import chamada_ao_servico as cas
from hefesto_dualsense4unix.cli.cmd_plugin import app

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "validar-acentuacao.py"
CODIGO = RAIZ / "src" / "hefesto_dualsense4unix" / "cli" / "cmd_plugin.py"


def _portao():
    spec = importlib.util.spec_from_file_location("validar_acentuacao_plugin", SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("verbo", ["list", "reload"])
def test_o_servico_parado_nao_levanta_e_sai_com_3(verbo: str) -> None:
    """D-2911-O-PLUGIN-DE-ANTES-FALA-COM-ACENTO-E-DIZ-O-SERVICO-PARADO: o runtime de cada caso
    é um de mentira, sem socket."""
    with capture_logs():
        saida = CliRunner().invoke(app, [verbo])
    assert saida.exit_code == 3, (saida.output, saida.exception)
    assert isinstance(saida.exception, SystemExit)
    assert "Traceback" not in saida.output
    assert " ".join(saida.output.split()).count(" ".join(cas.FRASE_DO_SERVICO_PARADO.split())) == 1


@pytest.mark.parametrize("verbo", ["list", "reload"])
def test_a_recusa_do_servico_sai_com_a_frase_e_2(
        verbo: str, monkeypatch: pytest.MonkeyPatch) -> None:
    motivo = "plugins não habilitados neste daemon"
    monkeypatch.setattr(
        ipc_bridge, "pedir_ao_servico",
        lambda *_a, **_k: ipc_bridge.Desfecho(ipc_bridge.RECUSOU, motivo=motivo))
    saida = CliRunner().invoke(app, [verbo])
    assert saida.exit_code == 2, saida.output
    assert motivo in " ".join(saida.output.split())


def test_a_recarga_e_a_lista_dizem_o_que_o_servico_respondeu(
        monkeypatch: pytest.MonkeyPatch) -> None:
    respostas = {
        "plugin.list": [{"name": "brilho", "profile_match": [], "disabled": False,
                         "classe": "Brilho"}],
        "plugin.reload": {"status": "ok", "total": 3},
    }
    monkeypatch.setattr(
        ipc_bridge, "pedir_ao_servico",
        lambda metodo, *_a, **_k: ipc_bridge.Desfecho(ipc_bridge.ATENDEU, respostas[metodo]))
    lista = CliRunner().invoke(app, ["list"])
    assert lista.exit_code == 0 and "brilho" in lista.output
    recarga = CliRunner().invoke(app, ["reload"])
    assert recarga.exit_code == 0, recarga.output
    assert "Recarga concluída: 3 plugin(s) carregado(s)." in recarga.output


def test_o_portao_pega_as_duas_palavras_que_nao_pegava(tmp_path: Path) -> None:
    portao = _portao()
    sujo = tmp_path / "frases.py"
    errada = ["acess" + "ivel", "conclu" + "ido", "conclu" + "ida", "acess" + "iveis"]
    sujo.write_text("\n".join(f'FRASE_{i} = "ficou {palavra}"' for i, palavra
                              in enumerate(errada)) + "\n", encoding="utf-8")
    achados = portao.checar_arquivo(sujo, tmp_path)
    assert sorted(a[1] for a in achados) == sorted(errada)
    assert sorted(a[2] for a in achados) == sorted(
        ["acess" + "ível", "conclu" + "ído", "conclu" + "ída", "acess" + "íveis"])


def test_o_verbo_dos_plugins_de_hoje_passa_no_portao() -> None:
    assert _portao().checar_arquivo(CODIGO, RAIZ) == []
