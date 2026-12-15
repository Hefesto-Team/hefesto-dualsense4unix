import re
from pathlib import Path

from hefesto_dualsense4unix.utils import o_que_se_baixa as tabela

RAIZ = Path(__file__).resolve().parents[2]
MARCA = re.compile(r'urlopen\(|urlretrieve\(|(?<![\w-])curl +-|(?<![\w-])wget +-|"wheel", "--wheel-dir"'
                   r'|source --download-only')
ONDE = ("src", "scripts", "assets", "install.sh", "uninstall.sh")
PROPRIO = "src/hefesto_dualsense4unix/utils/o_que_se_baixa.py"


def _arquivos() -> list[Path]:
    achados: list[Path] = []
    for nome in ONDE:
        alvo = RAIZ / nome
        if alvo.is_file():
            achados.append(alvo)
        else:
            achados += [p for p in sorted(alvo.rglob("*"))
                        if p.is_file() and p.suffix in (".py", ".sh")]
    return achados


def _que_baixam() -> set[str]:
    return {str(p.relative_to(RAIZ)) for p in _arquivos()
            if str(p.relative_to(RAIZ)) != PROPRIO
            and MARCA.search(p.read_text(encoding="utf-8", errors="replace"))}


def test_todo_arquivo_que_baixa_esta_na_tabela() -> None:
    na_tabela = {b.baixa[0] for b in tabela.BAIXADOS}
    assert sorted(_que_baixam() - na_tabela) == []


def test_cada_entrada_aponta_para_codigo_que_existe() -> None:
    for b in tabela.BAIXADOS:
        for arquivo, trecho in (b.baixa, *([b.apaga] if b.apaga else [])):
            texto = (RAIZ / arquivo).read_text(encoding="utf-8", errors="replace")
            assert trecho and trecho in texto, f"{b.nome}: «{trecho}» não está em {arquivo}"


def test_nada_baixado_fica_sem_dono_e_sem_prazo() -> None:
    for b in tabela.BAIXADOS:
        assert b.raiz in tabela.RAIZES, b.nome
        assert b.prazo.strip(), f"{b.nome}: sem prazo"
        assert b.apaga or b.fica_porque.strip(), f"{b.nome}: ninguém apaga e não diz por que fica"
        assert not (b.sobra and b.apaga is None), f"{b.nome}: sobra sem quem apague"


def test_os_nomes_nao_se_repetem() -> None:
    nomes = [b.nome for b in tabela.BAIXADOS]
    assert len(nomes) == len(set(nomes))


def test_o_baixado_no_estado_sai_pelo_nome_e_nao_cai_no_backup() -> None:
    from hefesto_dualsense4unix.mods.vitrine import PASTA_DA_VITRINE

    desinstalar = (RAIZ / "uninstall.sh").read_text(encoding="utf-8")
    no_estado = [b for b in tabela.BAIXADOS if b.raiz == "estado"]
    assert PASTA_DA_VITRINE in {b.caminho for b in no_estado}
    for b in tabela.BAIXADOS:
        assert not b.apaga or "nenhum passo o nomeia" not in b.apaga[1], b.nome
    for b in no_estado:
        assert f"\n                {b.caminho})\n" in desinstalar, f"{b.nome}: a limpeza não o nomeia"
