"""Os textos de quem contribui dizem o produto de hoje.

O SECURITY.md cita toda porta e todo socket que o código abre, e o glossário só põe em negrito
ou itálico, na coluna «na tela» das seções 1 a 3, o que as páginas publicadas escrevem.
"""
from __future__ import annotations

import html
import re
from pathlib import Path

import pytest

from hefesto_dualsense4unix.daemon import servidor_dsu

RAIZ = Path(__file__).resolve().parents[2]
SEGURANCA = RAIZ / ".github" / "SECURITY.md"
GLOSSARIO = RAIZ / "docs" / "A-LINGUA-DESTA-CASA-o-glossario-que-a-tela-e-o-codigo-falam.md"
PAGINAS = RAIZ / "src/hefesto_dualsense4unix/interface/paginas"  # (noqa-acento)
XDG = RAIZ / "src" / "hefesto_dualsense4unix" / "utils" / "xdg_paths.py"
CMD_MOD = RAIZ / "src" / "hefesto_dualsense4unix" / "cli" / "cmd_mod.py"

SOCKET_DE_DESENVOLVIMENTO = "hefesto-dualsense4unix-fake.sock"
SEGMENTO = re.compile(r"\*\*(.+?)\*\*|(?<!\*)\*([^*]+)\*(?!\*)")
SEPARADOR = re.compile(r"\s*[·/:]\s*")
TERMOS_NOVOS = ("Modo automático", "Modo imersão", "Experimental")


def sockets_do_produto() -> list[str]:
    nomes = re.findall(r'"([\w.-]+\.sock)"', XDG.read_text(encoding="utf-8"))
    return sorted(set(nomes) - {SOCKET_DE_DESENVOLVIMENTO})


def superficies_que_faltam(texto: str) -> list[str]:
    faltam = [f"{servidor_dsu.ENDERECO}:{servidor_dsu.PORTA_PADRAO}"]
    faltam += sockets_do_produto()
    return [item for item in faltam if item not in texto]


def rotulos_da_tela(glossario: str) -> list[str]:
    """Os rótulos em negrito ou itálico da primeira coluna das seções 1 a 3."""
    achados: list[str] = []
    for secao in re.split(r"^## ", glossario, flags=re.MULTILINE):
        if secao[:2] not in ("1.", "2.", "3."):
            continue
        for linha in secao.splitlines():
            if not linha.startswith("|") or linha.startswith(("| ---", "| na tela")):
                continue
            celula = linha.split("|")[1]
            for negrito, italico in SEGMENTO.findall(celula):
                for rotulo in SEPARADOR.split(negrito or italico):
                    rotulo = re.sub(r"\s*\(.*?\)", "", rotulo).strip()
                    if rotulo:
                        achados.append(rotulo)
    return achados


def rotulos_que_a_tela_nao_escreve(glossario: str, paginas: str) -> list[str]:
    return [r for r in rotulos_da_tela(glossario) if r.lower() not in paginas]


def texto_visivel(pagina: str) -> str:
    """O que a página escreve para quem usa: o texto e as dicas (`title`), sem CSS nem classe."""
    sem_codigo = re.sub(r"<style.*?</style>|<script.*?</script>|<!--.*?-->", " ", pagina,
                        flags=re.DOTALL)
    dicas = " ".join(re.findall(r'title="([^"]*)"', sem_codigo))
    texto = re.sub(r"<[^>]+>", " ", sem_codigo) + " " + dicas
    return re.sub(r"\s+", " ", html.unescape(texto))


def _paginas() -> str:
    arquivos = sorted(PAGINAS.glob("*.html"))
    assert len(arquivos) >= 10, "as páginas publicadas sumiram"
    return " ".join(texto_visivel(a.read_text(encoding="utf-8")) for a in arquivos).lower()


def test_o_security_cita_toda_porta_e_todo_socket_do_produto() -> None:
    faltam = superficies_que_faltam(SEGURANCA.read_text(encoding="utf-8"))
    assert not faltam, f"o SECURITY.md não cita o que o código abre: {faltam}"


def test_a_regua_do_security_morde_na_porta_e_no_socket() -> None:
    sem_dsu_nem_mods = SEGURANCA.read_text(encoding="utf-8").replace(
        str(servidor_dsu.PORTA_PADRAO), "0000").replace("mods.sock", "x.sock")
    assert set(superficies_que_faltam(sem_dsu_nem_mods)) == {
        f"{servidor_dsu.ENDERECO}:{servidor_dsu.PORTA_PADRAO}", "mods.sock"}


def test_o_security_diz_a_caixa_a_assinatura_e_o_que_nao_conta() -> None:
    """D-2911-A-EXTENSAO-SEM-CAIXA-POR-ESCOLHA-NAO-E-FALHA-DE-SEGURANCA: a escolha de quem usa."""
    texto = SEGURANCA.read_text(encoding="utf-8")
    comando = re.search(r'@app\.command\("(sem-caixa)"\)', CMD_MOD.read_text(encoding="utf-8"))
    assert comando, "o comando que tira a caixa mudou de nome em cmd_mod.py"
    secao_nao_conta = texto.split("## O que não conta")[1].split("## ")[0]
    assert comando.group(1) in secao_nao_conta, (
        "a extensão sem caixa, por escolha, não está em «O que não conta»")
    assert "bwrap" in texto and "assinatura" in texto and "49-hefesto" in texto


def test_todo_rotulo_do_glossario_existe_nas_paginas_publicadas() -> None:
    ausentes = rotulos_que_a_tela_nao_escreve(GLOSSARIO.read_text(encoding="utf-8"), _paginas())
    assert not ausentes, (
        f"o glossário põe na coluna da tela o que as páginas não escrevem: {ausentes}")


def test_a_regua_do_glossario_morde_no_rotulo_que_a_tela_perdeu() -> None:
    plantado = GLOSSARIO.read_text(encoding="utf-8").replace(
        "| **Experimental** |", "| **Jogar pelo Hefesto** · **Experimental** |")
    assert rotulos_que_a_tela_nao_escreve(plantado, _paginas()) == ["Jogar pelo Hefesto"]


def test_a_regua_do_glossario_nao_le_a_classe_nem_o_css() -> None:
    """Nome de classe e de CSS não é o que a tela escreve: `apagado` é classe, não rótulo."""
    pagina = (
        '<style>.apagado{}</style><b class="apagado chip">Ligado</b><span title="A dica">x</span>')
    assert "apagado" not in texto_visivel(pagina).lower()
    assert "chip" not in texto_visivel(pagina).lower()
    assert "Ligado" in texto_visivel(pagina) and "A dica" in texto_visivel(pagina)
    plantado = GLOSSARIO.read_text(encoding="utf-8").replace(
        "| apagado (botão cinza", "| **apagado** (botão cinza")
    assert rotulos_que_a_tela_nao_escreve(plantado, _paginas()) == ["apagado"]


@pytest.mark.parametrize("termo", TERMOS_NOVOS)
def test_o_glossario_tem_os_termos_que_a_tela_ganhou(termo: str) -> None:
    assert termo in GLOSSARIO.read_text(encoding="utf-8")


def test_o_glossario_nao_escreve_numero_de_portao_nem_o_ramo_antigo() -> None:
    texto = GLOSSARIO.read_text(encoding="utf-8")
    assert not re.search(r"portoes\.sh`? \(\d+\)", texto), "o número de portões sai de comando"
    assert "onda/atual" not in texto


def test_a_regua_do_glossario_le_a_secao_do_aparelho() -> None:
    texto = GLOSSARIO.read_text(encoding="utf-8")
    assert "controle" in rotulos_da_tela(texto)
    assert "ainda não é\nconferida" not in texto and "ainda não é conferida" not in texto
    plantado = texto.replace("| **controle** ·", "| **Jogar pelo Hefesto** · **controle** ·")
    assert rotulos_que_a_tela_nao_escreve(plantado, _paginas()) == ["Jogar pelo Hefesto"]
