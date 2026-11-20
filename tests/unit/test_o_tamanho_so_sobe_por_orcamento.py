"""D-1911-O-TAMANHO-TEM-ORCAMENTO: o tamanho se mede em tokens e só sobe por orçamento decidido."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

RAIZ = Path(__file__).resolve().parents[2]
PACOTE = "src/hefesto_dualsense4unix"
DECISAO = "D-1911-O-TAMANHO-TEM-ORCAMENTO"


def _carrega(nome: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"_t_{nome}", RAIZ / "scripts" / f"{nome}.py")
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[f"_t_{nome}"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


def _escreve(raiz: Path, rel: str, linhas: int, largura: int = 3) -> None:
    destino = raiz / rel
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(("x" * (largura - 1) + "\n") * linhas, encoding="utf-8")


def _orcamento(raiz: Path, tokens: int, folga: int = 0) -> None:
    caderno = raiz / "docs/data/o-peso.json"
    dados = json.loads(caderno.read_text(encoding="utf-8"))
    dados["orcamento"] = {"id": DECISAO, "tokens_por_leva": tokens, "folga_pct": folga}
    caderno.write_text(json.dumps(dados), encoding="utf-8")


@pytest.fixture
def arvore(tmp_path: Path) -> tuple[Path, ModuleType]:
    """Uma árvore sem git: 1.000 linhas de 3 bytes em src, 100 em tests, o piso gravado."""
    _escreve(tmp_path, f"{PACOTE}/a.py", 1000)
    _escreve(tmp_path, "tests/unit/test_a.py", 100)
    decisoes = tmp_path / "docs/data/decisoes-de-produto.csv"
    decisoes.parent.mkdir(parents=True, exist_ok=True)
    decisoes.write_text(f"id,x\n{DECISAO},1\n", encoding="utf-8")
    peso = _carrega("o-peso")
    assert peso.main(["--raiz", str(tmp_path), "--aceitar", "peso"]) == 0
    _orcamento(tmp_path, 50)
    return tmp_path, peso


def _corre(arvore: tuple[Path, ModuleType], capsys: pytest.CaptureFixture[str],
           *args: str) -> tuple[int, str]:
    raiz, peso = arvore
    rc = peso.main(["--raiz", str(raiz), *args])
    return rc, capsys.readouterr().out


def _piso(raiz: Path) -> int:
    return int(json.loads((raiz / "docs/data/o-peso.json").read_text())["medidas"]["peso"]["piso"])


def test_crescer_acima_do_orcamento_reprova_e_nomeia_a_area(
    arvore: tuple[Path, ModuleType], capsys: pytest.CaptureFixture[str]
) -> None:
    _escreve(arvore[0], f"{PACOTE}/a.py", 1100)
    rc, saida = _corre(arvore, capsys)
    assert rc == 1, saida
    assert "orçamento" in saida and "src" in saida


def test_crescer_dentro_do_orcamento_passa_e_diz_quanto_gastou(
    arvore: tuple[Path, ModuleType], capsys: pytest.CaptureFixture[str]
) -> None:
    antes = _piso(arvore[0])
    _escreve(arvore[0], f"{PACOTE}/a.py", 1020)
    rc, saida = _corre(arvore, capsys)
    assert rc == 0, saida
    assert "orçamento da leva: +15 de 50" in saida
    assert _piso(arvore[0]) == antes, "crescer nunca sobe o piso"


def test_a_folga_alarga_o_orcamento_e_so_ele(
    arvore: tuple[Path, ModuleType], capsys: pytest.CaptureFixture[str]
) -> None:
    _orcamento(arvore[0], 50, folga=50)
    _escreve(arvore[0], f"{PACOTE}/a.py", 1090)
    assert _corre(arvore, capsys)[0] == 0
    _escreve(arvore[0], f"{PACOTE}/a.py", 1110)
    assert _corre(arvore, capsys)[0] == 1


def test_crescer_numa_area_e_encolher_noutra_passa(
    arvore: tuple[Path, ModuleType], capsys: pytest.CaptureFixture[str]
) -> None:
    _orcamento(arvore[0], 0)
    _escreve(arvore[0], f"{PACOTE}/a.py", 1024)
    _escreve(arvore[0], "tests/unit/test_a.py", 76)
    rc, saida = _corre(arvore, capsys)
    assert rc == 0, saida


def test_uma_linha_de_1200_bytes_conta_300_tokens(tmp_path: Path) -> None:
    peso = _carrega("o-peso")
    _escreve(tmp_path, f"{PACOTE}/a.py", 1, largura=1200)
    assert peso.censo_do_peso(tmp_path).numero == 1200 // 4


def test_arquivo_novo_em_mockup_assets_e_na_raiz_entra(tmp_path: Path) -> None:
    peso = _carrega("o-peso")
    _escreve(tmp_path, f"{PACOTE}/a.py", 4, largura=100)
    base = peso.censo_do_peso(tmp_path).numero
    for rel, area in (("mockup/01-jogar.html", "mockup"), ("assets/leia.txt", "assets"),
                      ("LEIAME.md", "raiz")):
        _escreve(tmp_path, rel, 4, largura=100)
        censo = peso.censo_do_peso(tmp_path)
        assert censo.por_item[area] == 100
        assert censo.numero == base + 100
        base = censo.numero


def test_binario_e_o_caderno_do_peso_nao_contam(tmp_path: Path) -> None:
    peso = _carrega("o-peso")
    _escreve(tmp_path, f"{PACOTE}/a.py", 4, largura=100)
    base = peso.censo_do_peso(tmp_path).numero
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets/foto.png").write_bytes(b"\x89PNG" + b"\0" * 4000)
    (tmp_path / "assets/dados.bin").write_bytes(b"ab\0" + b"x" * 4000)
    _escreve(tmp_path, "docs/data/o-peso.json", 40, largura=100)
    assert peso.censo_do_peso(tmp_path).numero == base


def test_o_total_e_o_do_git_dividido_por_quatro(tmp_path: Path) -> None:
    peso = _carrega("o-peso")
    _escreve(tmp_path, f"{PACOTE}/a.py", 37, largura=41)
    _escreve(tmp_path, "docs/guia.md", 11, largura=73)
    _escreve(tmp_path, "LEIAME.md", 5, largura=19)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x",
                    "--no-verify"], cwd=tmp_path, check=True)
    arvore = subprocess.run(["git", "ls-tree", "-r", "-l", "HEAD"], cwd=tmp_path, check=True,
                            capture_output=True, text=True).stdout
    bytes_do_git = sum(int(linha.split()[3]) for linha in arvore.splitlines())
    assert peso.censo_do_peso(tmp_path).numero == bytes_do_git // 4


def test_o_piso_so_sobe_com_o_id_de_uma_decisao_de_orcamento(
    arvore: tuple[Path, ModuleType], capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = arvore[0]
    _escreve(raiz, f"{PACOTE}/a.py", 1100)
    antes = _piso(raiz)
    rc, _ = _corre(arvore, capsys, "--forcar-piso", "peso", "porque sim")
    assert rc == 2 and _piso(raiz) == antes
    rc, _ = _corre(arvore, capsys, "--forcar-piso", "peso", "D-1911-INVENTADA-ORCAMENTO")
    assert rc == 2 and _piso(raiz) == antes
    rc, _ = _corre(arvore, capsys, "--forcar-piso", "peso", f"abertura da leva, {DECISAO}")
    assert rc == 0 and _piso(raiz) > antes


def test_o_aceitar_nao_sobe_o_piso(arvore: tuple[Path, ModuleType],
                                   capsys: pytest.CaptureFixture[str]) -> None:
    _escreve(arvore[0], f"{PACOTE}/a.py", 1100)
    rc, _ = _corre(arvore, capsys, "--aceitar", "peso")
    assert rc == 2


@pytest.mark.parametrize("script", ["o-peso", "check_a_origem", "o-texto-enxuto"])
def test_registrar_subida_e_recusado(script: str, tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as saiu:
        _carrega(script).main(["--raiz", str(tmp_path), "--registrar-subida"])
    assert saiu.value.code == 2


def test_o_peso_desce_sozinho(arvore: tuple[Path, ModuleType],
                              capsys: pytest.CaptureFixture[str]) -> None:
    antes = _piso(arvore[0])
    _escreve(arvore[0], f"{PACOTE}/a.py", 900)
    rc, saida = _corre(arvore, capsys)
    assert rc == 0 and "regravado" in saida, saida
    assert _piso(arvore[0]) == antes - 75
    _escreve(arvore[0], f"{PACOTE}/a.py", 1000)
    assert _corre(arvore, capsys)[0] == 1, "voltar ao tamanho velho, acima do orçamento, já é subir"


def test_conferir_nao_regrava_o_piso(arvore: tuple[Path, ModuleType],
                                     capsys: pytest.CaptureFixture[str]) -> None:
    antes = _piso(arvore[0])
    _escreve(arvore[0], f"{PACOTE}/a.py", 900)
    assert _corre(arvore, capsys, "--conferir")[0] == 0
    assert _piso(arvore[0]) == antes


def test_a_tag_grava_a_serie_e_nao_se_regrava(arvore: tuple[Path, ModuleType],
                                              capsys: pytest.CaptureFixture[str]) -> None:
    raiz = arvore[0]
    rc, saida = _corre(arvore, capsys, "--tag", "v1.0.0")
    assert rc == 0 and "v1.0.0" in saida
    serie = json.loads((raiz / "docs/data/o-peso.json").read_text())["serie"]["v1.0.0"]
    assert serie["tokens"] == _piso(raiz) and set(serie["por_item"]) == {"src", "tests", "docs"}
    _escreve(raiz, f"{PACOTE}/a.py", 1020)
    assert _corre(arvore, capsys, "--tag", "v1.0.0")[0] == 2
    assert _corre(arvore, capsys, "--aceitar", "peso")[0] == 2


def test_a_origem_chama_o_peso(
    arvore: tuple[Path, ModuleType], capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = arvore[0]
    origem = _carrega("check_a_origem")
    eixos = ("transporte", "modo", "mascara", "jogador", "modelo")
    donos = "comportamento,aba,dono,onde_html,veredito,economia_linhas,razao\n" + "".join(
        f"eixo.{e}/dono,,dono.py:Dono,,EIXO,,x\n" for e in eixos)
    (raiz / "docs/data/donos-de-comportamento.csv").write_text(donos, encoding="utf-8")
    (raiz / PACOTE / "dono.py").write_text("class Dono:\n    pass\n", encoding="utf-8")
    assert origem.main(["--raiz", str(raiz), "--aceitar"]) == 0
    abertura = ["--raiz", str(raiz), "--forcar-piso", "peso", f"abertura, {DECISAO}"]
    assert arvore[1].main(abertura) == 0
    capsys.readouterr()
    assert origem.main(["--raiz", str(raiz)]) == 0
    _escreve(raiz, f"{PACOTE}/a.py", 1100)
    assert origem.main(["--raiz", str(raiz)]) == 1
    assert "orçamento da leva" in capsys.readouterr().out


def test_o_piso_da_arvore_de_verdade_esta_gravado() -> None:
    caderno = json.loads((RAIZ / "docs/data/o-peso.json").read_text(encoding="utf-8"))
    assert isinstance(caderno["medidas"]["peso"]["piso"], int)
    assert caderno["orcamento"]["tokens_por_leva"] > 0


def test_o_fecho_so_confere_e_commita_a_descida() -> None:
    fecho = RAIZ / "docs/process/ferramentas-da-leva/fecho.sh"
    if not fecho.is_file():
        pytest.skip("o fecho.sh mora em docs/process, que o git ignora: clone limpo não o tem")
    texto = fecho.read_text(encoding="utf-8")
    assert "registrar-subida" not in texto
    assert "docs/data/o-peso.json" in texto
