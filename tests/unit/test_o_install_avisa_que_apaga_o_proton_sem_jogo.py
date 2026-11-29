"""O install avisa que apaga o Proton sem jogo: a página, o guia da aba e o ensaio dizem a remoção.

O `install.sh` roda `proton_pin.py --apagar-as-sobras` no padrão, e a pasta sai de vez, sem lixeira
e sem volta; só sai a versão que o Hefesto extraiu e nenhum jogo nem lançador usa. A página de
instalação apresentava só a fixação (`sempre com cópia de segurança`), o guia da aba Sistema dizia
«fixa o Proton», e o `--dry-run` descrevia a fixação e calava a remoção. Agora a página traz o que
sai de vez e o `--no-proton-pin` que evita, o guia diz o mesmo em «Permitir correções automáticas»,
e o ensaio lista as pastas que sairiam (o mesmo critério do `--apagar-as-sobras`, só lido).

Prova D-2911-O-INSTALL-AVISA-QUE-APAGA-O-PROTON-SEM-JOGO.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from hefesto_dualsense4unix.integrations import proton_pin as pp
from tests.unit.test_o_ensaio_do_install_nao_escreve import BASH, INSTALL_PATH, _ensaio
from tests.unit.test_o_fixar_proton_desinstala_as_que_sobram import _ferramenta, _vdf

RAIZ = Path(__file__).resolve().parents[2]
PAGINA = RAIZ / "docs" / "usage" / "instalacao.md"
GUIA = RAIZ / "docs" / "usage" / "AS-NOVE-ABAS-o-que-cada-uma-faz.md"
PINO = pp.parse_pin_conf((RAIZ / "assets" / "proton-pin.conf").read_text(encoding="utf-8"))["name"]
SEM_JOGO = ("GE-Proton10-34", "GE-Proton11-1")
DE_FORA = "GE-Proton9-20"
DO_JOGO = "GE-Proton10-1"


def _linha_da_steam(texto: str) -> str:
    return next(linha for linha in texto.splitlines() if linha.startswith("| a Steam |"))


def test_a_pagina_traz_a_remocao_e_o_que_a_evita_na_mesma_linha() -> None:
    """D-2911-O-INSTALL-AVISA-QUE-APAGA-O-PROTON-SEM-JOGO."""
    linha = _linha_da_steam(PAGINA.read_text(encoding="utf-8"))
    assert "saem de vez" in linha and "sem cópia" in linha
    assert "--no-proton-pin" in linha and "--dry-run" in linha


def test_a_opcao_da_pagina_diz_que_nao_apaga() -> None:
    linhas = [ln for ln in PAGINA.read_text(encoding="utf-8").splitlines()
              if ln.startswith("| `--no-proton-pin` |")]
    assert len(linhas) == 1 and "não apaga" in linhas[0]


def test_o_guia_da_aba_sistema_diz_que_a_correcao_apaga() -> None:
    texto = " ".join(GUIA.read_text(encoding="utf-8").split())
    assert "Permitir correções automáticas** (fixa o Proton e apaga de vez" in texto
    assert "sem cópia" in texto


def _casa_com_sobras(lar: Path) -> None:
    raiz = lar / ".steam" / "steam"
    (raiz / "config").mkdir(parents=True)
    (raiz / "steamapps").mkdir()
    compat = raiz / "compatibilitytools.d"
    for pasta in (PINO, *SEM_JOGO, DO_JOGO, DE_FORA):
        _ferramenta(compat, pasta)
    (compat / DE_FORA / pp.MANIFEST_BASENAME).unlink()
    (raiz / "config" / "config.vdf").write_text(
        _vdf({"1": PINO, "2": PINO, "3": DO_JOGO}), encoding="utf-8")


def _ensaiar(tmp_path: Path, *flags: str, pythonpath_extra: str = "") -> tuple[str, Path]:
    lar, _diario, ambiente = _ensaio(tmp_path)
    _casa_com_sobras(lar)
    ambiente["PYTHONPATH"] = ":".join(p for p in (str(RAIZ / "src"), pythonpath_extra) if p)
    ambiente.pop("VIRTUAL_ENV", None)
    resultado = subprocess.run(
        [BASH, str(INSTALL_PATH), "--dry-run", *flags], capture_output=True, text=True,
        check=False, env=ambiente, cwd=str(RAIZ), timeout=120)
    assert resultado.returncode == 0, resultado.stdout[-2000:] + resultado.stderr[-2000:]
    return resultado.stdout, lar / ".steam" / "steam" / "compatibilitytools.d"


def test_o_ensaio_lista_as_duas_pastas_sem_jogo_e_mais_nenhuma(tmp_path: Path) -> None:
    saida, compat = _ensaiar(tmp_path)
    sairiam = [linha for linha in saida.splitlines() if "sairia:" in linha]
    nomes = sorted(Path(ln.split("sairia:")[1].split(" (")[0].strip()).name for ln in sairiam)
    assert nomes == sorted(SEM_JOGO), sairiam
    assert "sem lixeira e sem volta" in saida and "--no-proton-pin evita" in saida
    for pasta in (PINO, *SEM_JOGO, DO_JOGO, DE_FORA):
        assert (compat / pasta).is_dir(), f"o ensaio apagou {pasta}"


def test_com_o_opt_out_o_ensaio_nao_promete_remocao(tmp_path: Path) -> None:
    saida, compat = _ensaiar(tmp_path, "--no-proton-pin")
    assert "sairia:" not in saida and "sem lixeira e sem volta" not in saida
    assert all((compat / pasta).is_dir() for pasta in SEM_JOGO)


def test_a_remocao_de_verdade_segue_uma_so_e_o_ensaio_a_le_do_mesmo_dono() -> None:
    texto = (RAIZ / "install.sh").read_text(encoding="utf-8")
    assert texto.count("--apagar-as-sobras") == 1
    assert "_PY_SOBRAS_DO_PROTON" in texto and "versoes_que_sobram" in texto


def test_a_leitura_que_falha_nao_vira_nenhuma(tmp_path: Path) -> None:
    quebra = tmp_path / "quebra"
    quebra.mkdir()
    (quebra / "sitecustomize.py").write_text(
        "import sys\n"
        "if any('versoes_que_sobram' in a for a in getattr(sys, 'orig_argv', [])):\n"
        "    raise SystemExit(1)\n", encoding="utf-8")
    saida, _compat = _ensaiar(tmp_path, pythonpath_extra=str(quebra))
    assert "sairia:" not in saida
    assert "nenhuma versão do Proton está nessa situação" not in saida
    assert "não consegui ler quais versões sairiam" in saida
