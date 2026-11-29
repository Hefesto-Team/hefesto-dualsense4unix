"""O ADR 021 e a porta das modificações dizem o que existe (29/11/2026).

A sprint O-ADR-021-E-A-PORTA-DIZEM-O-QUE-EXISTE-01. Cada lista que os dois documentos escrevem
sai do código que a confere, e a régua reprova o documento que fica para trás:

1. toda permissão do manifesto (``_O_QUE_DEIXA``) tem a linha nos dois documentos;
2. todo tópico de leitura, todo campo do manifesto, todo tipo de opção e toda chave do bloco
   ``tema`` aparecem onde o contrato os declara;
3. os termos do ``abrir`` que a porta diz são os que ``_TERMO_DO_ABRIR`` aceita;
4. o filtro do BlueZ que a porta descreve é o ``FILTRO_DO_BLUEZ`` do código;
5. as frases que caducaram não voltam.

Cada régua tem a mordida: o documento sem a linha, ou a permissão de mentira no manifesto,
reprova a conferência.
"""

from __future__ import annotations

import re
import typing
from pathlib import Path

from hefesto_dualsense4unix.integrations.bluez_dbus import FILTRO_DO_BLUEZ
from hefesto_dualsense4unix.mods import manifesto, porta, tema

RAIZ = Path(__file__).resolve().parents[2]
ADR = (RAIZ / "docs/adr/021-modificacoes-por-processo.md").read_text(encoding="utf-8")
PORTA = (RAIZ / "docs/protocol/porta-das-modificacoes.md").read_text(encoding="utf-8")


def sem_linha(texto: str, palavras: typing.Iterable[str]) -> list[str]:
    """As ``palavras`` que o ``texto`` não escreve entre crases."""
    return sorted(p for p in palavras if f"`{p}`" not in texto)


def trecho(texto: str, de: str, ate: str) -> str:
    """O pedaço do ``texto`` que começa em ``de`` e para antes de ``ate``: a lista mora ali."""
    inicio = texto.index(de)
    return texto[inicio:texto.index(ate, inicio + len(de))]


def campos_do_adr(texto: str) -> str:
    return trecho(texto, "- Campos:", "- `tipos` é")


def tipos_de_opcao_do_adr(texto: str) -> str:
    return trecho(texto, "com os tipos", "2. **As permissões**")


def permissoes_do_adr(texto: str) -> str:
    return trecho(texto, "2. **As permissões**", "Toda escrita leva")


def permissoes_da_porta(texto: str) -> str:
    return trecho(texto, "## As permissões", "\n## ")


def tipos_de_opcao_da_porta(texto: str) -> str:
    return trecho(texto, "- **`tipo`**:", "\n- **`")


def chaves_do_tema_da_porta(texto: str) -> str:
    return trecho(texto, "aceita só estas chaves:", "A cor e o lado se escolhem à parte")


def os_termos_do_abrir(texto: str) -> set[str]:
    """Os caracteres que o documento diz aceitar nos termos do ``abrir`` depois do comando."""
    achou = re.search(r"letras, dígitos e `([^`]+)`", texto)
    assert achou, "a porta não diz os termos do abrir"
    return set(achou.group(1).split())


def os_termos_do_codigo() -> set[str]:
    classe = re.search(r"\[\\w([^\]]+)\]", porta._TERMO_DO_ABRIR.pattern)
    assert classe is not None
    return {"_", *classe.group(1)}


def test_toda_permissao_do_manifesto_tem_a_linha_nos_dois_documentos() -> None:
    permissoes = list(manifesto._O_QUE_DEIXA)
    assert len(permissoes) > 30
    assert sem_linha(permissoes_do_adr(ADR), permissoes) == [], (
        "a lista de permissões do ADR 021 não escreve a permissão")
    assert sem_linha(permissoes_da_porta(PORTA), permissoes) == [], (
        "«As permissões» da porta não escreve a permissão")


def test_a_permissao_de_mentira_no_manifesto_reprova_a_conferencia() -> None:
    mentira = [*manifesto._O_QUE_DEIXA, "ler:permissao-de-mentira"]
    assert sem_linha(permissoes_do_adr(ADR), mentira) == ["ler:permissao-de-mentira"]
    assert sem_linha(permissoes_da_porta(PORTA), mentira) == ["ler:permissao-de-mentira"]
    sem_a_luz = permissoes_do_adr(ADR).replace("`escrever:luz`", "escrever:luz")
    assert sem_linha(sem_a_luz, manifesto._O_QUE_DEIXA) == ["escrever:luz"]
    sem_o_estado = permissoes_da_porta(PORTA).replace("`ler:estado`", "ler:estado")
    assert sem_linha(sem_o_estado, manifesto._O_QUE_DEIXA) == ["ler:estado"]


def test_todo_topico_de_leitura_esta_na_porta() -> None:
    assert sem_linha(PORTA, manifesto.TOPICOS_DE_LEITURA) == []
    assert sem_linha(PORTA, [*manifesto.TOPICOS_DE_LEITURA, "topico.de.mentira"]) == [
        "topico.de.mentira"]


def test_todo_campo_do_manifesto_esta_no_adr() -> None:
    campos = list(manifesto.Manifesto.model_fields)
    assert sem_linha(campos_do_adr(ADR), campos) == []
    sem_o_tema = campos_do_adr(ADR).replace("`tema`", "tema")
    assert sem_linha(sem_o_tema, campos) == ["tema"], (
        "a régua dos campos acharia o `tema` fora da lista")


def test_todo_tipo_de_opcao_esta_no_adr_e_na_porta() -> None:
    tipos = list(typing.get_args(manifesto.Opcao.model_fields["tipo"].annotation))
    assert "importar" in tipos
    assert sem_linha(tipos_de_opcao_do_adr(ADR), tipos) == []
    assert sem_linha(tipos_de_opcao_da_porta(PORTA), tipos) == []
    sem_a_cor = tipos_de_opcao_da_porta(PORTA).replace("`cor`", "cor")
    assert sem_linha(sem_a_cor, tipos) == ["cor"], "a régua dos tipos acharia a `cor` fora da lista"


def test_toda_chave_do_bloco_tema_esta_na_porta() -> None:
    assert sem_linha(chaves_do_tema_da_porta(PORTA), tema.CHAVES_DO_BLOCO) == []
    sem_o_logo = chaves_do_tema_da_porta(PORTA).replace("`logo_pela_opcao`", "logo_pela_opcao")
    assert sem_linha(sem_o_logo, tema.CHAVES_DO_BLOCO) == ["logo_pela_opcao"]


def test_os_termos_do_abrir_da_porta_sao_os_do_codigo() -> None:
    assert os_termos_do_abrir(PORTA) == os_termos_do_codigo()
    com_a_barra = PORTA.replace("`_ . + , ( ) -`", "`_ . + , ( ) - /`")
    assert os_termos_do_abrir(com_a_barra) != os_termos_do_codigo()
    assert not porta.termos_do_abrir(["a/b"]) and not porta.termos_do_abrir(["a b"])


def test_o_filtro_do_bluez_que_a_porta_descreve_e_o_do_codigo() -> None:
    chamadas = {c.split("=", 2)[2].rsplit(".", 1)[1] for c in FILTRO_DO_BLUEZ
                if c.startswith("--call=")}
    for passa in ("GetManagedObjects", "Connect", "Disconnect", "StartDiscovery"):
        assert passa in chamadas, f"o filtro não deixa passar o {passa}"
        assert f"`{passa}`" in PORTA, f"a porta não diz o {passa}"
    for barrado in ("RemoveDevice", "Set", "Pair"):
        assert barrado not in chamadas, f"o filtro deixa passar o {barrado}"
        assert f"`{barrado}`" in PORTA, f"a porta não diz que barra o {barrado}"
    for nome in ("xdg-dbus-proxy", "FILTRO_DO_BLUEZ", "DBUS_SYSTEM_BUS_ADDRESS"):
        assert nome in PORTA and nome in ADR


def test_as_frases_que_caducaram_nao_voltam() -> None:
    assert "O `uninstall.sh` ainda não conhece" not in ADR
    assert "`escrever:luz|vibracao|gatilho`" not in ADR
    assert "volta só o que a permissão pede: com `bluetooth`, o\n       `/run/dbus`" not in ADR
    assert "A escrita também\n   nunca entra num canal que o jogo está escrevendo" not in ADR
    assert "Nota de 29/11/2026" in ADR and "pedido mais forte" in ADR
