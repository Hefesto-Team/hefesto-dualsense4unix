"""Remover a extensão desfaz o preparo.

Sprint REMOVER-A-EXTENSAO-DESFAZ-O-PREPARO-01. Decisão D-2911-REMOVER-A-EXTENSAO-DESFAZ-O-PREPARO.

Medido em 06/11/2026: o ``conferir_remocao`` olhava só o código, os dados e o registro, e uma
extensão com ``preparar`` deixava o que o preparo pôs fora deles (a Pareado, 48 MB em
``~/.local/share/hefesto-mod-servidor``): o ``mod remover`` fechava verde. A cura: o campo
``desfazer`` do manifesto, a contraparte do ``preparar`` (as mesmas regras de comando dentro da
pasta), que o ``remover`` roda com o processo já parado e antes de apagar o código. Só roda se o
preparo foi aceito: o que nunca rodou fora da caixa não se desfaz. Se falha, nada se apaga: a
extensão fica instalada e desligada, a frase diz por quê, e remover de novo tenta outra vez.
Tudo num lar de mentira, com extensão de mentira.

MORDIDAS (29/11/2026, executadas sobre a cura e devolvidas):

- o ``_o_desfazer_da_remocao`` não chamado no ``remover`` reprova
  ``test_remover_roda_o_desfazer_e_o_que_o_preparo_pos_fora_some``;
- o ``if motivo`` que devolve a frase sem apagar tirado reprova
  ``test_o_desfazer_que_falha_vira_frase_e_nada_se_apaga``;
- o ``not entrada.preparo_aceito`` tirado do ``_o_desfazer_da_remocao`` reprova
  ``test_sem_o_sim_do_preparo_o_desfazer_nao_roda``;
- o desfazer rodado antes do ``esperar_parar`` reprova
  ``test_o_desfazer_roda_com_o_processo_ja_parado``;
- o ``@field_validator("desfazer")`` tirado reprova ``test_o_desfazer_fora_da_pasta_e_recusado``.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.cli.cmd_mod import app
from hefesto_dualsense4unix.mods import instalador
from hefesto_dualsense4unix.mods.instalador import (
    DIARIO_DO_DESFAZER,
    Lugares,
    conferir_remocao,
    instalar,
    ler_registro,
    remover,
)
from hefesto_dualsense4unix.mods.manifesto import ManifestoRecusadoError, ler_manifesto
from tests.unit.test_a_extensao_instalada_roda_o_preparo import (
    _fonte as _fonte_do_preparo,
)
from tests.unit.test_a_extensao_instalada_roda_o_preparo import (  # noqa: F401
    _ligar,
    lar,
)

_PREPARO = """#!/bin/sh
mkdir -p "$HOME/.local/share/fora-do-mod"
echo 48MB > "$HOME/.local/share/fora-do-mod/baixado"
mkdir -p "$HOME/.local/bin"
echo '#!/bin/sh' > "$HOME/.local/bin/atalho-do-mod"
"""

_DESFAZ = """#!/bin/sh
echo "desfazendo"
[ -f "$HOME/.parou" ] && echo ok > "$HOME/.ordem-ok"
rm -rf "$HOME/.local/share/fora-do-mod" "$HOME/.local/bin/atalho-do-mod"
"""

_DESFAZ_QUE_FALHA = """#!/bin/sh
echo "o disco não respondeu"
exit 4
"""


def _casa() -> Path:
    import os

    return Path(os.environ["HOME"])


def _fonte(base: Path, desfaz: str = _DESFAZ, **mais: Any) -> Path:
    pasta = _fonte_do_preparo(base, desfazer=["sh", "desfaz.sh"], **mais)
    (pasta / "prepara.sh").write_text(_PREPARO, encoding="utf-8")
    (pasta / "desfaz.sh").write_text(desfaz, encoding="utf-8")
    return pasta


def _o_que_ficou_fora() -> list[Path]:
    return [p for p in (_casa() / ".local/share/fora-do-mod", _casa() / ".local/bin/atalho-do-mod")
            if p.exists()]


def test_remover_roda_o_desfazer_e_o_que_o_preparo_pos_fora_some(
        lar: Lugares, tmp_path: Path) -> None:  # noqa: F811
    """D-2911-REMOVER-A-EXTENSAO-DESFAZ-O-PREPARO."""
    instalar(str(_fonte(tmp_path)), lugares=lar)
    _ligar(lar)
    assert len(_o_que_ficou_fora()) == 2, "o preparo de mentira não pôs o que devia"
    assert remover("exemplo", lugares=lar) == []
    assert _o_que_ficou_fora() == [], "o remover fechou verde e o preparo ficou no disco"
    assert conferir_remocao("exemplo", lugares=lar) == []
    assert "exemplo" not in ler_registro(lar.registro)


def test_o_desfazer_que_falha_vira_frase_e_nada_se_apaga(
        lar: Lugares, tmp_path: Path) -> None:  # noqa: F811
    instalar(str(_fonte(tmp_path, _DESFAZ_QUE_FALHA)), lugares=lar)
    _ligar(lar)
    restos = remover("exemplo", lugares=lar)
    assert len(restos) == 1
    assert restos[0].startswith("O desfazer de «Exemplo» falhou (código 4): o disco não respondeu")
    assert restos[0].endswith("A extensão ficou instalada e desligada")
    assert (lar.codigo / "exemplo" / "hefesto-mod.json").is_file(), "apagou o código"
    assert len(_o_que_ficou_fora()) == 2, "apagou o que o preparo pôs"
    entrada = ler_registro(lar.registro)["exemplo"]
    assert not entrada.ligada
    assert "o disco não respondeu" in (
        lar.pasta_do_diario("exemplo") / DIARIO_DO_DESFAZER).read_text(encoding="utf-8")


def test_remover_de_novo_tenta_outra_vez_e_fecha(lar: Lugares, tmp_path: Path) -> None:  # noqa: F811
    instalar(str(_fonte(tmp_path, _DESFAZ_QUE_FALHA)), lugares=lar)
    _ligar(lar)
    assert remover("exemplo", lugares=lar)
    (lar.codigo / "exemplo" / "desfaz.sh").write_text(_DESFAZ, encoding="utf-8")
    assert remover("exemplo", lugares=lar) == []
    assert _o_que_ficou_fora() == []


def test_sem_o_sim_do_preparo_o_desfazer_nao_roda(lar: Lugares, tmp_path: Path) -> None:  # noqa: F811
    """Instalada e nunca ligada: o preparo não rodou, e nada fora da caixa foi aceito."""
    instalar(str(_fonte(tmp_path, "#!/bin/sh\ntouch \"$HOME/rodou-sem-sim\"\n")), lugares=lar)
    assert ler_registro(lar.registro)["exemplo"].preparo_aceito == []
    assert remover("exemplo", lugares=lar) == []
    assert not (_casa() / "rodou-sem-sim").exists(), "rodou comando fora da caixa sem o «sim»"


def test_o_desfazer_roda_com_o_processo_ja_parado(
        lar: Lugares, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    """Remover com a mesa cheia: a porta solta o que a extensão segurava quando o processo para,
    e só depois o desfazer mexe no disco."""
    instalar(str(_fonte(tmp_path)), lugares=lar)
    _ligar(lar)
    original = instalador.esperar_parar

    def _parou(*args: Any, **kwargs: Any) -> bool:
        feito = original(*args, **kwargs)
        (_casa() / ".parou").write_text("1", encoding="utf-8")
        return feito

    monkeypatch.setattr(instalador, "esperar_parar", _parou)
    assert remover("exemplo", lugares=lar) == []
    assert (_casa() / ".ordem-ok").is_file(), "o desfazer rodou antes de o processo parar"


def test_a_extensao_sem_desfazer_remove_como_antes(lar: Lugares, tmp_path: Path) -> None:  # noqa: F811
    instalar(str(_fonte_do_preparo(tmp_path)), lugares=lar)
    _ligar(lar)
    assert remover("exemplo", lugares=lar) == []
    assert not (lar.pasta_do_diario("exemplo") / DIARIO_DO_DESFAZER).exists()


@pytest.mark.parametrize(("desfazer", "pedaco"), [
    ([], "lista vazia"),
    (["/bin/sh", "x"], "fora da pasta"),
    (["../fora.sh"], "fora da pasta"),
    (["  "], "começa vazio"),
])
def test_o_desfazer_fora_da_pasta_e_recusado(
        tmp_path: Path, desfazer: list[str], pedaco: str) -> None:
    with pytest.raises(ManifestoRecusadoError, match=pedaco):
        ler_manifesto(_fonte_do_preparo(tmp_path, desfazer=desfazer))


def test_desfazer_sem_preparar_e_recusado(tmp_path: Path) -> None:
    with pytest.raises(ManifestoRecusadoError, match="desfazer pede o preparar"):
        ler_manifesto(_fonte_do_preparo(tmp_path, preparar=None, desfazer=["sh", "x.sh"]))


def test_a_linha_de_comando_diz_a_frase_do_desfazer(
        lar: Lugares, tmp_path: Path) -> None:  # noqa: F811
    """O mesmo ``remover`` serve a linha de comando e a tela."""
    from typer.testing import CliRunner

    instalar(str(_fonte(tmp_path, _DESFAZ_QUE_FALHA)), lugares=lar)
    _ligar(lar)
    saida = CliRunner().invoke(app, ["remover", "exemplo"])
    assert saida.exit_code == 1
    assert "O desfazer de «Exemplo» falhou (código 4)" in saida.output


def test_a_porta_documenta_o_desfazer() -> None:
    texto = (Path(__file__).resolve().parents[2] / "docs/protocol/porta-das-modificacoes.md"
             ).read_text(encoding="utf-8")
    secao = texto.split("## O preparo da extensão", 1)[1].split("\n## ", 1)[0]
    assert "`desfazer`" in secao and "`remover`" in secao and "desfazer.log" in secao
