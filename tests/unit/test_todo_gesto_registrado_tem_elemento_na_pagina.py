"""Todo `@gesto` das abas 08 e 09 tem elemento na página, ou está na lista nomeada com o motivo.

OS-GESTOS-SEM-ELEMENTO-DAS-ABAS-SISTEMA-E-CONEXOES-SAEM-01 (17/10/2026): cinco gestos viveram meses
registrados, com pergunta, recibo e testes, sem nenhum botão na página (`aplicar-aos-jogos`,
`refazer-consertos`, `fixar-proton`, `corrigir-vulkan`, `teto-da-vibracao`). Cada um era um segundo
escritor em potencial e código morto sustentado por régua. Esta régua impede a volta: o gesto
novo sem `data-gesto` na página (publicada e desenho) reprova, a menos que entre em
`SEM_ELEMENTO_ESTATICO` com o motivo escrito. O silêncio não é motivo.

MORDIDA: recoloque `@gesto("09-sistema.html", "fixar-proton")` (ou `todos` ou `mic-existe` na 08) em
qualquer pacote e `test_o_registro_real_nao_tem_gesto_sem_elemento` reprova com o nome dele;
`test_a_regua_acusa_o_gesto_sem_elemento` morde sozinho, sem tocar no produto.
Escopo destas três: as duas abas. As outras oito têm a régua das dez abas, no fim do arquivo
(A-INTERFACE-SO-GUARDA-GESTO-QUE-A-TELA-MANDA-01, 29/11/2026): cada gesto se procura na SUA
página (a publicada e o desenho), no montador da página (`abaNN*.py`) e nos montadores comuns
fora de `pacotes/`; a página de outra aba, o montador de outra aba e os pilotos não contam. Conta o
atributo inteiro (`data-gesto="nome"`, com a aspa que fecha: `modo` não se acha em
`modo-dos-gatilhos`) ou o nome entre aspas num montador. O que o pacote monta em tempo de
execução, ou ainda não tem elemento achado, fica declarado em `MONTADOS_PELO_PACOTE` e
`SEM_ELEMENTO_ACHADO`, com a razão, e a lista só encolhe. Limite: um nome entre aspas no montador
da própria página conta como elemento (o `'data-gesto="modo"' not in corpo` da `aba03.py` é um);
por isso os gestos que a sprint tirou têm a prova nominal em
`test_os_tres_gestos_da_sprint_nao_voltam`.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import hefesto_dualsense4unix
from hefesto_dualsense4unix.interface import onde

PAGINAS = ("08-conexoes.html", "09-sistema.html")

SEM_ELEMENTO_ESTATICO: dict[tuple[str, str], str] = {
    ("08-conexoes.html", "apoio-de"):
        "02/12/2026: a caixa «Apoia» saiu do cartão da Gestão; o gesto segue no pacote e o daemon "
        "obedece o par já declarado, à espera do lugar novo na tela",
    ("08-conexoes.html", "esquecer-aparelho"):
        "02/12/2026: o botão saiu do desenho; o gesto segue no pacote enquanto a página publicada "
        "de antes o tiver, e sai com a publicação da nova",
    ("08-conexoes.html", "examinar-portas"):
        "02/12/2026: o botão saiu do desenho; o gesto segue no pacote enquanto a página publicada "
        "de antes o tiver, e sai com a publicação da nova",
    ("08-conexoes.html", "externo-modo"):
        "pintado em execução pela lista do controle externo (`_lista_do_externo`)",
    ("08-conexoes.html", "externo-botoes"):
        "pintado em execução pela lista do controle externo (`_lista_do_externo`)",
}


def _pacotes() -> Any:
    interface = str(Path(hefesto_dualsense4unix.__file__).parent / "interface")
    if interface not in sys.path:
        sys.path.insert(0, interface)
    import pacotes

    pacotes._carregar_tudo()
    return pacotes


def _tem_o_elemento(texto: str, nome: str) -> bool:
    return bool(re.search(rf'\bdata-(?:hef-)?gesto="{re.escape(nome)}"', texto))


def sem_elemento(registro: Any, textos: dict[str, str]) -> list[tuple[str, str]]:
    """Os `(página, gesto)` do registro, nas páginas dadas, sem `data-gesto` no texto da página."""
    return sorted(
        (pagina, nome) for pagina, nome in registro
        if pagina in textos and not _tem_o_elemento(textos[pagina], nome))


def _textos(*, publicado: bool) -> dict[str, str]:
    return {p: onde.pagina(p, publicado=publicado).read_text(encoding="utf-8") for p in PAGINAS}


def test_a_regua_acusa_o_gesto_sem_elemento() -> None:
    """Mordida sem tocar no produto: um registro com os gestos que saíram é reprovado."""
    textos = {"09-sistema.html": '<button data-gesto="correcoes-automaticas">',
              "08-conexoes.html": '<button data-gesto="forca">'}
    registro = [("09-sistema.html", "correcoes-automaticas"), ("09-sistema.html", "fixar-proton"),
                ("08-conexoes.html", "teto-da-vibracao"), ("08-conexoes.html", "forca"),
                ("07-lancadores.html", "qualquer")]
    assert sem_elemento(registro, textos) == [
        ("08-conexoes.html", "teto-da-vibracao"), ("09-sistema.html", "fixar-proton")]
    assert sem_elemento([("09-sistema.html", "doctor")], {"09-sistema.html": ""}) == [
        ("09-sistema.html", "doctor")]


def test_o_registro_real_nao_tem_gesto_sem_elemento() -> None:
    """Nas duas abas, todo gesto registrado tem `data-gesto` na publicada e no desenho.

    A prova da D-2010-A-PONTE-DO-MICROFONE-FICA-SEM-BOTAO.
    """
    pac = _pacotes()
    for publicado in (True, False):
        faltam = [chave for chave in sem_elemento(pac.GESTOS, _textos(publicado=publicado))
                  if chave not in SEM_ELEMENTO_ESTATICO]
        assert not faltam, (
            f"gesto sem elemento na página {'publicada' if publicado else 'do desenho'}: "
            f"{faltam}. Ou o elemento existe, ou o gesto sai do pacote, ou entra em "
            "`SEM_ELEMENTO_ESTATICO` com o motivo.")


def test_a_lista_de_excecoes_nao_apodrece() -> None:
    """Cada exceção segue registrada e sem elemento: quem ganhou botão ou saiu, sai da lista."""
    pac = _pacotes()
    for chave, motivo in SEM_ELEMENTO_ESTATICO.items():
        assert motivo.strip(), f"{chave}: exceção sem motivo"
        assert chave in pac.GESTOS, f"{chave} saiu do registro: tire-o da lista"
        for publicado in (True, False):
            assert chave in sem_elemento(pac.GESTOS, _textos(publicado=publicado)), (
                f"{chave} ganhou elemento na página: tire-o da lista")


INTERFACE_DA_TELA = Path(hefesto_dualsense4unix.__file__).parent / "interface"
RAIZ = INTERFACE_DA_TELA.parents[2]

MONTADOS_PELO_PACOTE: dict[tuple[str, str], str] = {
    ("08-conexoes.html", "externo-modo"):
        "o cartão do aparelho de fora nasce em `GESTOS_DO_EXTERNO`, no pacote da 08",
    ("08-conexoes.html", "externo-botoes"):
        "o cartão do aparelho de fora nasce em `GESTOS_DO_EXTERNO`, no pacote da 08",
}

SEM_ELEMENTO_ACHADO: dict[tuple[str, str], str] = {
    ("08-conexoes.html", "esquecer-aparelho"):
        "02/12/2026: o botão saiu do desenho; o gesto segue no pacote enquanto a página publicada "
        "de antes o tiver, e sai com a publicação da nova",
    ("08-conexoes.html", "examinar-portas"):
        "02/12/2026: o botão saiu do desenho; o gesto segue no pacote enquanto a página publicada "
        "de antes o tiver, e sai com a publicação da nova",
    ("08-conexoes.html", "apoio-de"):
        "02/12/2026: a caixa «Apoia» saiu do cartão da Gestão e nenhum montador a escreve",
    ("*", "pecas-do-grupo"):
        "o registro existe e nenhum montador de HTML o nomeia; a sprint de retirar fecha a conta",
}


PILOTOS = frozenset({"hefesto_vivo.py", "mesa_viva.py"})


def _arquivos_da_tela() -> list[tuple[Path, str]]:
    arquivos = [a for a in sorted(INTERFACE_DA_TELA.rglob("*"))
                if a.is_file() and a.suffix in (".py", ".html", ".js", ".css")
                and "pacotes" not in a.relative_to(INTERFACE_DA_TELA).parts]
    arquivos += sorted((RAIZ / "mockup").glob("*.html"))
    return [(a, a.read_text(encoding="utf-8", errors="ignore")) for a in arquivos]


def _e_da_pagina(arquivo: Path, pagina: str) -> bool:
    """Se o arquivo conta para a página: a própria, o montador da página ou um montador comum."""
    numero = re.match(r"(\d\d)-", pagina)
    if pagina == "*" or numero is None:
        return True
    if arquivo.name in PILOTOS:
        return False
    if arquivo.suffix == ".html":
        return arquivo.name == pagina
    de_aba = re.match(r"aba(\d\d)", arquivo.name)
    return de_aba is None or de_aba.group(1) == numero.group(1)


def _tem_elemento(nome: str, texto: str) -> bool:
    alvo = re.escape(nome)
    return re.search(
        rf"""["']{alvo}["']|data-(?:hef-)?gesto=\\?["']{alvo}\\?["']"""
        rf"""|data-papel=\\?["']{alvo}\\?["']""",
        texto) is not None


def gestos_sem_elemento(registrados: Any) -> list[tuple[str, str]]:
    arquivos = _arquivos_da_tela()
    textos: dict[str, str] = {}
    sem: list[tuple[str, str]] = []
    for pagina, nome in registrados:
        if pagina not in textos:
            textos[pagina] = "\n".join(t for a, t in arquivos if _e_da_pagina(a, pagina))
        if not _tem_elemento(nome, textos[pagina]):
            sem.append((pagina, nome))
    return sorted(sem)


def test_nas_dez_abas_todo_gesto_tem_elemento_ou_esta_declarado() -> None:
    """Prova da D-2911-GESTO-SEM-ELEMENTO-NA-PAGINA-NAO-SE-GUARDA."""
    sem = set(gestos_sem_elemento(_pacotes().GESTOS))
    declarados = set(MONTADOS_PELO_PACOTE) | set(SEM_ELEMENTO_ACHADO)
    novos = sorted(sem - declarados)
    assert not novos, (
        f"gesto registrado sem elemento em página, desenho ou montador: {novos}. "
        f"Tire o gesto, a linha da camada e a prova, ou declare-o com a razão.")


def test_a_declaracao_das_dez_abas_so_encolhe() -> None:
    sem = set(gestos_sem_elemento(_pacotes().GESTOS))
    velhos = sorted((set(MONTADOS_PELO_PACOTE) | set(SEM_ELEMENTO_ACHADO)) - sem)
    assert not velhos, (
        f"declarado sem elemento, mas a régua o achou (ou o gesto saiu): {velhos}. "
        f"Tire-o da declaração.")


def test_os_tres_gestos_da_sprint_nao_voltam() -> None:
    registrados = set(_pacotes().GESTOS)
    assert ("04-iluminacao.html", "apagar") not in registrados
    assert ("03-gatilhos.html", "modo") not in registrados
    assert ("*", "criar-efeito") not in registrados


def test_a_regua_das_dez_abas_morde_gesto_sem_elemento() -> None:
    """MORDIDA: um gesto que nenhuma página nomeia aparece na lista."""
    registrados = dict(_pacotes().GESTOS)
    registrados[("04-iluminacao.html", "gesto-fantasma-sem-botao")] = lambda *a: None
    assert ("04-iluminacao.html", "gesto-fantasma-sem-botao") in gestos_sem_elemento(registrados)


def test_o_elemento_de_outra_aba_nao_vale_e_o_prefixo_nao_casa() -> None:
    """MORDIDA: o `apagar`, o `criar-efeito` e o `modo` registrados na 04 reprovam.

    O `criar-efeito` tem elemento só na 03, e o `modo` só aparece como prefixo de outro gesto
    e no montador de outras abas: a régua de antes, que juntava a tela
    inteira e não fechava a aspa, aprovava os dois.
    """
    registrados = dict(_pacotes().GESTOS)
    fantasmas = [("04-iluminacao.html", "apagar"), ("04-iluminacao.html", "criar-efeito"),
                 ("04-iluminacao.html", "modo")]
    for chave in fantasmas:
        registrados[chave] = lambda *a: None
    sem = gestos_sem_elemento(registrados)
    assert [c for c in fantasmas if c not in sem] == []


def test_sem_o_piloto_o_lancador_diz_a_falha_e_nao_abre_outra_tela(monkeypatch: Any) -> None:
    """Prova da D-2911-O-LANCADOR-NAO-TEM-PILOTO-RESERVA."""
    from hefesto_dualsense4unix.interface import abrir

    assert abrir.CANDIDATOS_DO_PILOTO == ("hefesto_dualsense4unix.interface.hefesto_vivo",)
    assert abrir.achar_o_piloto() == abrir.CANDIDATOS_DO_PILOTO[0]
    monkeypatch.setattr(abrir.importlib.util, "find_spec", lambda nome: None)
    assert abrir.achar_o_piloto() is None
