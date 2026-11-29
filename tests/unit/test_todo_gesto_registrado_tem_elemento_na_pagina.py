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
(A-INTERFACE-SO-GUARDA-GESTO-QUE-A-TELA-MANDA-01, 29/11/2026): cruza os gestos de todas as
páginas com os atributos e os nomes entre aspas das páginas, do desenho e dos montadores fora de
`pacotes/`. O que o pacote monta em tempo de execução, ou ainda não tem elemento achado, fica
declarado em `MONTADOS_PELO_PACOTE` e `SEM_ELEMENTO_ACHADO`, com a razão, e a lista só encolhe.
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
    ("mapa-do-controle.html", "mapa-usar-em"):
        "o chip «mais» do jogo é montado pelo pacote do mapa do controle",
}

SEM_ELEMENTO_ACHADO: dict[tuple[str, str], str] = {
    ("*", "pecas-do-grupo"):
        "o registro existe e nenhum montador de HTML o nomeia; a sprint de retirar fecha a conta",
}


def _texto_da_tela() -> str:
    partes: list[str] = []
    for arquivo in INTERFACE_DA_TELA.rglob("*"):
        if not arquivo.is_file() or arquivo.suffix not in (".py", ".html", ".js", ".css"):
            continue
        if "pacotes" in arquivo.relative_to(INTERFACE_DA_TELA).parts:
            continue
        partes.append(arquivo.read_text(encoding="utf-8", errors="ignore"))
    for arquivo in (RAIZ / "mockup").glob("*.html"):
        partes.append(arquivo.read_text(encoding="utf-8"))
    return "\n".join(partes)


def _tem_elemento(nome: str, texto: str) -> bool:
    alvo = re.escape(nome)
    return re.search(
        rf"""["']{alvo}["']|data-(?:hef-)?gesto=\\?["']{alvo}|data-papel=\\?["']{alvo}""",
        texto) is not None


def gestos_sem_elemento(registrados: Any) -> list[tuple[str, str]]:
    texto = _texto_da_tela()
    return sorted(chave for chave in registrados if not _tem_elemento(chave[1], texto))


def test_nas_dez_abas_todo_gesto_tem_elemento_ou_esta_declarado() -> None:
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


def test_sem_o_piloto_o_lancador_diz_a_falha_e_nao_abre_outra_tela(monkeypatch: Any) -> None:
    from hefesto_dualsense4unix.interface import abrir

    assert abrir.CANDIDATOS_DO_PILOTO == ("hefesto_dualsense4unix.interface.hefesto_vivo",)
    assert abrir.achar_o_piloto() == abrir.CANDIDATOS_DO_PILOTO[0]
    monkeypatch.setattr(abrir.importlib.util, "find_spec", lambda nome: None)
    assert abrir.achar_o_piloto() is None
