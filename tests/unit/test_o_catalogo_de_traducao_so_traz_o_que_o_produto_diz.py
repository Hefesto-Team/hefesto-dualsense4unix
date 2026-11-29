"""O catálogo só traz o que o produto diz (D-2911-O-CATALOGO-SO-TRAZ-O-QUE-O-PRODUTO-DIZ).

Toda referência `#:` aponta para arquivo que existe, nenhum `po/*.po` guarda frase obsoleta
(`#~`) ou aproximada (`fuzzy`), o `.mo` de cada língua é o que o `.po` compila, as duas cópias
do `.mo` são a mesma, a versão do cabeçalho é a do `pyproject.toml`, e a bandeja é traduzida
inteira ou nenhuma frase (tudo ou nada por superfície).
"""
from __future__ import annotations

import ast
import gettext
import re
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
DOMINIO = "hefesto-dualsense4unix"
POT = RAIZ / "po" / f"{DOMINIO}.pot"
POS = sorted((RAIZ / "po").glob("*.po"))
LINGUAS = [po.stem for po in POS]
TRAY = RAIZ / "src" / "hefesto_dualsense4unix" / "app" / "tray.py"
REFERENCIA = re.compile(r"^#: (.+)$", re.M)
LUGAR = re.compile(r"^(?P<arquivo>.+?)(?::\d+)?$")

sem_gettext = pytest.mark.skipif(
    shutil.which("msgfmt") is None, reason="gettext ausente nesta máquina")


def referencias_mortas(texto: str, raiz: Path = RAIZ) -> list[str]:
    """Os arquivos citados por `#:` que não existem em `raiz`."""
    mortas: set[str] = set()
    for linha in REFERENCIA.findall(texto):
        for lugar in linha.split():
            arquivo = LUGAR.match(lugar)
            assert arquivo is not None
            if not (raiz / arquivo["arquivo"]).exists():
                mortas.add(arquivo["arquivo"])
    return sorted(mortas)


def frases_de_reserva(texto: str, *, com_aproximadas: bool = True) -> list[str]:
    """As linhas `#~` (obsoleta) e `#, fuzzy` (aproximada; o `.pot` traz uma no cabeçalho)."""
    return [
        linha for linha in texto.splitlines()
        if linha.startswith("#~")
        or (com_aproximadas and re.match(r"^#,.*\bfuzzy\b", linha))]


def catalogo_do_po(po: Path, destino: Path) -> dict[str, str]:
    mo = destino / f"{po.stem}.mo"
    subprocess.run(["msgfmt", "--output-file", str(mo), str(po)], check=True)
    with mo.open("rb") as arquivo:
        return dict(gettext.GNUTranslations(arquivo)._catalog)  # type: ignore[attr-defined]


def catalogo_do_mo(mo: Path) -> dict[str, str]:
    with mo.open("rb") as arquivo:
        return dict(gettext.GNUTranslations(arquivo)._catalog)  # type: ignore[attr-defined]


def mo_de(lingua: str, onde: str) -> Path:
    base = RAIZ / "locale"
    if onde == "pacote":
        base = RAIZ / "src" / "hefesto_dualsense4unix" / "locale"
    return base / lingua / "LC_MESSAGES" / f"{DOMINIO}.mo"


def frases_da_bandeja() -> list[str]:
    arvore = ast.parse(TRAY.read_text(encoding="utf-8"))
    achadas = [
        no.args[0].value for no in ast.walk(arvore)
        if isinstance(no, ast.Call) and isinstance(no.func, ast.Name) and no.func.id == "_"
        and no.args and isinstance(no.args[0], ast.Constant) and isinstance(no.args[0].value, str)]
    return sorted(set(achadas))


def test_ha_catalogo_para_conferir() -> None:
    assert POT.is_file() and {"en", "pt_BR"} <= set(LINGUAS)


def test_a_regua_acha_a_referencia_morta_e_a_frase_de_reserva(tmp_path: Path) -> None:
    """MORDE a régua: um `msgid` de arquivo inexistente, um `#~` e um `fuzzy` reprovam."""
    morto = '#: src/nao/existe_mais.py:3\nmsgid "x"\nmsgstr ""\n'
    assert referencias_mortas(morto) == ["src/nao/existe_mais.py"]
    assert frases_de_reserva('#~ msgid "x"\n#~ msgstr "y"\n') == ['#~ msgid "x"', '#~ msgstr "y"']
    assert frases_de_reserva('#, python-format, fuzzy\nmsgid "x"\n') != []
    assert referencias_mortas(f"#: {Path(__file__).relative_to(RAIZ)}:1\n") == []


def test_toda_referencia_do_catalogo_aponta_para_arquivo_que_existe() -> None:
    for arquivo in [POT, *POS]:
        mortas = referencias_mortas(arquivo.read_text(encoding="utf-8"))
        assert not mortas, f"{arquivo.name} cita arquivo que não existe mais: {mortas}"


def test_nenhum_po_guarda_frase_obsoleta_nem_aproximada() -> None:
    for arquivo in [POT, *POS]:
        achadas = frases_de_reserva(
            arquivo.read_text(encoding="utf-8"), com_aproximadas=arquivo.suffix == ".po")
        assert not achadas, f"{arquivo.name} guarda {len(achadas)} de reserva: {achadas[:3]}"


def test_a_versao_do_cabecalho_e_a_do_pyproject() -> None:
    projeto = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    versao = projeto["version"]
    for arquivo in [POT, *POS]:
        texto = arquivo.read_text(encoding="utf-8")
        cabecalho = re.search(r'"Project-Id-Version: (.+?)\\n"', texto)
        assert cabecalho is not None, arquivo.name
        assert cabecalho.group(1) == f"{DOMINIO} {versao}", (
            f"{arquivo.name} diz «{cabecalho.group(1)}», e o pyproject diz {versao}")


@sem_gettext
@pytest.mark.parametrize("lingua", LINGUAS)
def test_o_mo_compilado_traz_as_mesmas_frases_do_po(lingua: str, tmp_path: Path) -> None:
    esperado = catalogo_do_po(RAIZ / "po" / f"{lingua}.po", tmp_path)
    for onde in ("locale", "pacote"):
        assert catalogo_do_mo(mo_de(lingua, onde)) == esperado, (
            f"o .mo de {lingua} ({onde}) não é o que po/{lingua}.po compila: rode "
            "scripts/i18n_compile.sh")


@pytest.mark.parametrize("lingua", LINGUAS)
def test_as_duas_copias_do_mo_sao_a_mesma(lingua: str) -> None:
    assert mo_de(lingua, "locale").read_bytes() == mo_de(lingua, "pacote").read_bytes()


def test_a_bandeja_em_ingles_sai_inteira_e_nao_pela_metade() -> None:
    """D-2911-O-CATALOGO-SO-TRAZ-O-QUE-O-PRODUTO-DIZ:
    tudo ou nada por superfície: cada frase `_()` da bandeja está traduzida no catálogo `en`."""
    frases = frases_da_bandeja()
    assert len(frases) >= 10, frases
    traducao = gettext.translation(
        DOMINIO, str(RAIZ / "src" / "hefesto_dualsense4unix" / "locale"), languages=["en"])
    sem_tradutor = [f for f in frases if f not in traducao._catalog]  # type: ignore[attr-defined]
    assert not sem_tradutor, (
        "a bandeja sai metade em cada língua numa sessão em inglês; sem tradução: "
        f"{sem_tradutor}")
    traduzidas = [traducao.gettext(f) for f in frases]
    ficaram_em_portugues = [
        f for f, t in zip(frases, traduzidas, strict=True)
        if f == t and f != "Hefesto - DualSense4Unix"]
    assert not ficaram_em_portugues, ficaram_em_portugues


def test_o_arquivo_da_janela_gtk_fica_fora_do_dominio() -> None:
    """As traduções da janela aposentada moram à parte (D-2309): nenhum script nem `.mo` as lê."""
    arquivo = RAIZ / "po" / "arquivo" / "janela-gtk.po"
    assert arquivo.is_file()
    assert arquivo not in POS
    assert "D-2309-AS-TRADUCOES-DA-GTK-SE-ARQUIVAM" in arquivo.read_text(encoding="utf-8")
