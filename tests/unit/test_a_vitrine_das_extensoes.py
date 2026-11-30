"""A-VITRINE-DAS-EXTENSOES-01 — a aba mostra as extensões que existem, e um clique instala.

D-2911-A-VITRINE-SO-LISTA-O-QUE-O-CATALOGO-ASSINADO-CONFERE: o catálogo da vitrine é assinado
com o motor das receitas (minisign, Ed25519 sobre o BLAKE2b-512), e o produto o confere com a
chave que carrega antes de listar uma só entrada; sem assinatura que feche, com a de outra
chave, com o corpo trocado ou mais velho que o guardado, a vitrine fica como estava e, sem
catálogo conferido, o botão some. D-2911-O-ICONE-E-A-COR-DA-EXTENSAO-SAEM-DO-MANIFESTO: o
manifesto e o catálogo escolhem o glifo e a cor numa lista fechada.

MORDIDAS (com a cura arrancada e o md5 conferido): a conferência que aceita tudo, a aritmética
do Ed25519 trocada (só a assinatura feita fora do produto a vê), a lista que não tira a já
instalada, o texto do catálogo sem escapar, o botão da vitrine que não some vazio, a busca sem a
trava de uma por vez.
"""
from __future__ import annotations

import base64
import hashlib
import json
import pathlib
import sys
from typing import Any

import pytest

from hefesto_dualsense4unix.mods import minisign, vitrine
from hefesto_dualsense4unix.mods.manifesto import ManifestoRecusadoError, ler_manifesto
from hefesto_dualsense4unix.mods.minisign import AssinaturaRecusadaError

BAIXAR_DE_VERDADE = vitrine.baixar_da_internet
RAIZ = pathlib.Path(__file__).resolve().parents[2]
INTERFACE = RAIZ / "src" / "hefesto_dualsense4unix" / "interface"
IDENT = b"\x01\x02\x03\x04\x05\x06\x07\x08"
DATA = "vitrine 2026-11-29T12:00:00Z"
DEPOIS = "vitrine 2026-11-30T12:00:00Z"
ANTES = "vitrine 2026-11-28T12:00:00Z"


def comprimir(ponto: minisign.Ponto) -> bytes:
    p = minisign._P
    inverso = pow(ponto[2], p - 2, p)
    x, y = ponto[0] * inverso % p, ponto[1] * inverso % p
    return int.to_bytes(y | ((x & 1) << 255), 32, "little")


def _segredo(semente: bytes) -> tuple[int, bytes]:
    resumo = hashlib.sha512(semente).digest()
    a = int.from_bytes(resumo[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return a, resumo[32:]


def _publica(semente: bytes) -> bytes:
    a, _ = _segredo(semente)
    return comprimir(minisign.vezes(a, minisign.BASE))


def _assinar_ed25519(semente: bytes, mensagem: bytes) -> bytes:
    a, prefixo = _segredo(semente)
    publica = comprimir(minisign.vezes(a, minisign.BASE))
    r = minisign.resumo(prefixo, mensagem) % minisign.ORDEM
    rr = comprimir(minisign.vezes(r, minisign.BASE))
    s = (r + minisign.resumo(rr, publica, mensagem) * a) % minisign.ORDEM
    return rr + int.to_bytes(s, 32, "little")


def chave_publica(semente: bytes) -> str:
    return base64.b64encode(b"Ed" + IDENT + _publica(semente)).decode("ascii")


def assinar(semente: bytes, mensagem: bytes, confianca: str = DATA) -> bytes:
    assinatura = _assinar_ed25519(semente, hashlib.blake2b(mensagem, digest_size=64).digest())
    global_ = _assinar_ed25519(semente, assinatura + confianca.encode())
    return (f"untrusted comment: catalogo de mentira\n"
            f"{base64.b64encode(b'ED' + IDENT + assinatura).decode('ascii')}\n"
            f"trusted comment: {confianca}\n"
            f"{base64.b64encode(global_).decode('ascii')}\n").encode()


SEMENTE = bytes(range(32))
OUTRA = bytes(range(1, 33))
CHAVE = chave_publica(SEMENTE)


def _entrada(mod_id: str = "imersao", **mais: Any) -> dict[str, Any]:
    return {"id": mod_id, "nome": "Modo imersão", "versao": "0.5.6",  # (noqa-acento)
            "endereco": f"https://github.com/Hefesto-Team/hefesto-mod-{mod_id}",
            "toca": "vibração, gatilhos e luz", "icone": "pulso", "cor": "pink",
            "origem": "oficial", **mais}


def _catalogo(*entradas: dict[str, Any]) -> bytes:
    corpo = {"formato": 1,
             "extensoes": list(entradas or [_entrada()])}  # (noqa-acento)
    return json.dumps(corpo).encode()


class Rede:
    """Os dois arquivos do repositório da vitrine, de mentira, e o que se pediu."""

    def __init__(self, bruto: bytes, minisig: bytes) -> None:
        self.arquivos = {vitrine.ENDERECO + vitrine.ARQUIVO_DO_CATALOGO: bruto,
                         vitrine.ENDERECO + vitrine.ARQUIVO_DA_ASSINATURA: minisig}
        self.pedidos: list[str] = []
        self.cai = False

    def __call__(self, endereco: str, teto: int) -> bytes:
        self.pedidos.append(endereco)
        if self.cai:
            raise OSError("sem rede")
        return self.arquivos[endereco]


def _rede(*entradas: dict[str, Any], semente: bytes = SEMENTE, confianca: str = DATA) -> Rede:
    bruto = _catalogo(*entradas)
    return Rede(bruto, assinar(semente, bruto, confianca))


def test_a_assinatura_que_fecha_devolve_a_confianca_e_a_que_nao_fecha_recusa() -> None:
    bruto = _catalogo()
    minisig = assinar(SEMENTE, bruto)
    assert minisign.conferir_minisign(bruto, minisig, CHAVE) == DATA
    with pytest.raises(AssinaturaRecusadaError, match="não fecha com o arquivo"):
        minisign.conferir_minisign(bruto, assinar(OUTRA, bruto), CHAVE)
    de_outra_identidade = base64.b64encode(b"Ed" + b"\x09" * 8 + _publica(SEMENTE)).decode()
    with pytest.raises(AssinaturaRecusadaError, match="outra chave"):
        minisign.conferir_minisign(bruto, minisig, de_outra_identidade)
    with pytest.raises(AssinaturaRecusadaError, match="não fecha com o arquivo"):
        minisign.conferir_minisign(bruto + b" ", minisig, CHAVE)
    trocada = minisig.replace(DATA.encode(), DEPOIS.encode())
    with pytest.raises(AssinaturaRecusadaError, match="comentário de confiança"):
        minisign.conferir_minisign(bruto, trocada, CHAVE)
    with pytest.raises(AssinaturaRecusadaError, match="formato"):
        minisign.conferir_minisign(bruto, b"lixo", CHAVE)


RFC_8032 = (
    ("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a", "",
     "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e3970"
     "1cf9b46bd25bf5f0595bbe24655141438e7a100b"),
    ("3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c", "72",
     "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613"
     "d0f11d8c387b2eaeb4302aeeb00d291612bb0c00"),
)

CHAVE_DE_FORA = "RWQRIjNEVWZ3iNdamAGCsQq31Uv+08lkBzoO4XLz2qYjJa8CGmj3B1Ea"
CORPO_DE_FORA = (
    '{"formato": 1, "extensoes": [{"id": "imersao", "nome": "Modo imersão", "versao": '
    '"0.5.6", "endereco": "https://github.com/Hefesto-Team/hefesto-mod-imersao", "toca": '
    '"vibração, gatilhos e luz", "icone": "pulso", "cor": "pink", "origem": '
    '"oficial"}]}').encode()
ASSINATURA_DE_FORA = (
    b"untrusted comment: assinatura feita fora do produto\n"
    b"RUQRIjNEVWZ3iFTNIH0PKRx32xCkOqiHbCbEqtC6RiaL99MuCHY09Xx+tET0KqhodzpjV6Uv209XA4Qa49wqUDs36PRx"
    b"PON2SA4=\n"
    b"trusted comment: vitrine 2026-11-29T12:00:00Z\n"
    b"0U+V9ENeZyAwV1kStvLdJmMFJHpwX8UD6iWjScqh7oeyVTI0nt+Ud3Vb1FWeezCxoX2JfVEa+XCP09tBtGknDA==\n"
)


def test_a_conferencia_fecha_com_assinatura_feita_fora_do_produto() -> None:
    """Os vetores da RFC 8032 e um catálogo assinado por outra implementação do Ed25519 (a da
    biblioteca ``cryptography``, com a semente do primeiro vetor, gravado aqui como bytes): o
    assinador do próprio teste usa a aritmética do módulo e fecharia mesmo com a aritmética
    errada."""
    for publica, mensagem, assinatura in RFC_8032:
        assert minisign.conferir_ed25519(bytes.fromhex(publica), bytes.fromhex(mensagem),
                                         bytes.fromhex(assinatura))
        torta = bytearray(bytes.fromhex(assinatura))
        torta[5] ^= 1
        assert not minisign.conferir_ed25519(bytes.fromhex(publica), bytes.fromhex(mensagem),
                                             bytes(torta))
    catalogo = vitrine.ler_o_catalogo(CORPO_DE_FORA, ASSINATURA_DE_FORA, CHAVE_DE_FORA)
    assert [e.id for e in catalogo.entradas] == ["imersao"]
    with pytest.raises(AssinaturaRecusadaError, match="não fecha com o arquivo"):
        vitrine.ler_o_catalogo(CORPO_DE_FORA.replace(b"0.5.6", b"0.5.7"), ASSINATURA_DE_FORA,
                               CHAVE_DE_FORA)


def test_o_catalogo_assinado_lista_so_as_entradas_inteiras() -> None:
    bruto = _catalogo(
        _entrada("imersao"),
        _entrada("tema", nome="Tema", icone="paleta", cor="purple", origem="comunidade"),
        _entrada("imersao", nome="Repetida"),
        _entrada("torta", endereco="http://github.com/x/y"),
        _entrada("estranha", icone="<script>"),
        _entrada("Maiuscula"),
        {"id": "sem-o-resto"},
    )
    catalogo = vitrine.ler_o_catalogo(bruto, assinar(SEMENTE, bruto), CHAVE)
    assert [e.id for e in catalogo.entradas] == ["imersao", "tema"]
    assert catalogo.entradas[0].nome == "Modo imersão"
    assert catalogo.data.isoformat() == "2026-11-29T12:00:00+00:00"


def test_o_catalogo_sem_a_data_assinada_ou_fora_da_forma_recusa() -> None:
    bruto = _catalogo()
    with pytest.raises(AssinaturaRecusadaError, match="data da assinatura"):
        vitrine.ler_o_catalogo(bruto, assinar(SEMENTE, bruto, "indice 2026-11-29T12:00:00Z"), CHAVE)
    torto = json.dumps({"formato": 2, "extensoes": []}).encode()  # (noqa-acento)
    with pytest.raises(AssinaturaRecusadaError, match="formato"):
        vitrine.ler_o_catalogo(torto, assinar(SEMENTE, torto), CHAVE)


def test_atualizar_guarda_o_que_fecha_e_a_vitrine_lista(tmp_path: pathlib.Path) -> None:
    rede = _rede()
    v = vitrine.Vitrine(tmp_path / "vitrine", baixar=rede, chave_publica=CHAVE)
    assert v.entradas() == ()
    v.atualizar()
    assert [e.id for e in v.entradas()] == ["imersao"]
    assert v.entrada("imersao") is not None and v.entrada("outra") is None
    assert (tmp_path / "vitrine" / vitrine.ARQUIVO_DA_ASSINATURA).is_file()


def test_a_assinatura_errada_recusa_e_nada_se_guarda(tmp_path: pathlib.Path) -> None:
    v = vitrine.Vitrine(tmp_path / "vitrine", baixar=_rede(semente=OUTRA), chave_publica=CHAVE)
    with pytest.raises(AssinaturaRecusadaError):
        v.atualizar()
    assert v.entradas() == ()
    assert not (tmp_path / "vitrine").exists() or not any((tmp_path / "vitrine").iterdir())


def test_a_assinatura_errada_nao_tira_o_que_estava_guardado(tmp_path: pathlib.Path) -> None:
    pasta = tmp_path / "vitrine"
    vitrine.Vitrine(pasta, baixar=_rede(), chave_publica=CHAVE).atualizar()
    v = vitrine.Vitrine(pasta, baixar=_rede(_entrada("falso"), semente=OUTRA),
                        chave_publica=CHAVE)
    with pytest.raises(AssinaturaRecusadaError):
        v.atualizar()
    assert [e.id for e in v.entradas()] == ["imersao"]


def test_o_catalogo_mais_velho_que_o_guardado_recusa(tmp_path: pathlib.Path) -> None:
    pasta = tmp_path / "vitrine"
    vitrine.Vitrine(pasta, baixar=_rede(confianca=DATA), chave_publica=CHAVE).atualizar()
    v = vitrine.Vitrine(pasta, baixar=_rede(_entrada("velho"), confianca=ANTES),
                        chave_publica=CHAVE)
    with pytest.raises(AssinaturaRecusadaError, match="mais velho"):
        v.atualizar()
    assert [e.id for e in v.entradas()] == ["imersao"]
    vitrine.Vitrine(pasta, baixar=_rede(_entrada("novo"), confianca=DEPOIS),
                    chave_publica=CHAVE).atualizar()
    assert [e.id for e in v.entradas()] == ["novo"]


def test_o_arquivo_guardado_trocado_a_mao_deixa_de_listar(tmp_path: pathlib.Path) -> None:
    pasta = tmp_path / "vitrine"
    v = vitrine.Vitrine(pasta, baixar=_rede(), chave_publica=CHAVE)
    v.atualizar()
    assert v.entradas()
    (pasta / vitrine.ARQUIVO_DO_CATALOGO).write_bytes(_catalogo(_entrada("plantada")))
    assert v.entradas() == ()


def test_a_lista_tira_o_que_ja_esta_instalado(tmp_path: pathlib.Path) -> None:
    v = vitrine.Vitrine(tmp_path / "v", baixar=_rede(_entrada("a"), _entrada("b")),
                        chave_publica=CHAVE)
    v.atualizar()
    assert [e.id for e in v.para_instalar({"a"})] == ["b"]
    assert v.para_instalar({"a", "b"}) == ()


def test_a_busca_e_uma_por_vez_e_o_prazo_segue_o_resultado(tmp_path: pathlib.Path) -> None:
    relogio = [1000.0]
    rede = _rede()
    v = vitrine.Vitrine(tmp_path / "v", baixar=rede, chave_publica=CHAVE, agora=lambda: relogio[0])
    assert v.pedir_a_busca() is True
    v.esperar_a_busca()
    assert len(rede.pedidos) == 2 and v.entradas()
    assert v.pedir_a_busca() is False
    relogio[0] += vitrine.UM_DIA_S - 1
    assert v.pedir_a_busca() is False
    relogio[0] += 2
    rede.cai = True
    assert v.pedir_a_busca() is True
    v.esperar_a_busca()
    assert [e.id for e in v.entradas()] == ["imersao"], "a rede que caiu apagou o guardado"
    relogio[0] += vitrine.UMA_HORA_S - 1
    assert v.pedir_a_busca() is False
    relogio[0] += 2
    assert v.pedir_a_busca() is True
    v.esperar_a_busca()


def test_com_a_busca_em_curso_o_tique_seguinte_nao_abre_outra(tmp_path: pathlib.Path) -> None:
    """A rede lenta (até o prazo de cada arquivo) atravessa vários tiques da aba: cada um pede a
    busca, e só a primeira sai até a resposta voltar."""
    import threading

    rede = _rede()
    solta = threading.Event()

    def lenta(endereco: str, teto: int) -> bytes:
        solta.wait(10)
        return rede(endereco, teto)

    v = vitrine.Vitrine(tmp_path / "v", baixar=lenta, chave_publica=CHAVE, agora=lambda: 1000.0)
    try:
        assert v.pedir_a_busca() is True
        assert [v.pedir_a_busca() for _ in range(3)] == [False] * 3
    finally:
        solta.set()
        v.esperar_a_busca()
    assert len(rede.pedidos) == 2


def test_a_busca_de_verdade_so_vai_ao_repositorio_da_vitrine() -> None:
    with pytest.raises(ValueError, match="repositório da vitrine"):
        BAIXAR_DE_VERDADE("https://example.org/vitrine.json", 10)


def test_o_cartao_diz_o_que_e_e_escapa_o_que_o_catalogo_escreveu() -> None:
    sys.path.insert(0, str(INTERFACE))
    import desenho_da_experimental as exp

    v = exp.Vitrinado("a-b", 'Tema <b>"x"</b>', "0.1", "as cores & a luz", "paleta", "purple",
                      "Comunidade")
    html = exp.vitrinado_html(v)
    assert "<b>" not in html and "&lt;b&gt;" in html and "&amp;" in html
    assert f'data-gesto="{exp.GESTO_DA_VITRINE}" data-v="a-b"' in html
    assert "Assinada pela equipe do Hefesto" not in html, "o selo de comunidade herdou o da casa"
    assert exp.DICA_DO_SELO_DA_VITRINE in exp.vitrinado_html(exp.VITRINE[0])
    assert exp.vitrine_html(()) == ""
    assert exp.conta_da_vitrine(1) == "1 para instalar"


def test_a_vitrine_abre_numa_janela_do_topo_das_extensoes_e_o_botao_some_vazio() -> None:
    """Prova da D-3011-A-VITRINE-VIRA-JANELA: o quadro «Vitrine» sai da página; o botão
    «Vitrine · N para instalar» mora no topo de Extensões, abre a janela ``#vitrine`` com os
    cartões e some quando a lista está vazia; o nome de cada cartão leva a dica inteira."""
    sys.path.insert(0, str(INTERFACE))
    import desenho_da_experimental as exp

    miolo = exp.miolo()
    a, c = (miolo.index(f">{x}</label>") for x in ("Extensões", "Lançadores"))
    assert f">{exp.ROTULO_DA_VITRINE}</label>" not in miolo, "o quadro Vitrine voltou à página"
    botao = miolo.index('<a class="btn vit-abre" href="#vitrine"')
    corpo_das_extensoes = miolo.index('<div class="quadro-corpo">', a)
    assert a < botao < corpo_das_extensoes < c
    conta = f'data-campo="{exp.CAMPO_DA_CONTA_DA_VITRINE}"'
    assert miolo.count(conta) == 1 and botao < miolo.index(conta) < corpo_das_extensoes
    janela = miolo.index('<div class="tela-nova" id="vitrine">')
    lista = miolo.index(f'id="{exp.ID_DA_LISTA_DA_VITRINE}"')
    assert janela < miolo.index('class="tn-x" href="#"', janela) < lista
    assert exp.vitrine_html() in miolo[lista:]
    assert ".vit-abre[hidden]{display:none}" in exp.CSS
    assert "aVitrineNoLugar" in exp.SCRIPT
    assert ".quadro:has(#vitrine-lista:empty)" not in exp.CSS
    v = exp.VITRINE[0]
    assert f'<span class="ext-nome" data-dica="{v.nome}">' in exp.vitrinado_html(v)


def _manifesto(tmp_path: pathlib.Path, **mais: Any) -> pathlib.Path:
    pasta = tmp_path / "ext"
    pasta.mkdir(exist_ok=True)
    base = {"id": "toque", "nome": "Toque", "api": ">=1,<3", "licenca": "MIT",
            "versao": "0.1",  # (noqa-acento)
            "tipos": ["tema"], "tema": {}, **mais}
    (pasta / "hefesto-mod.json").write_text(json.dumps(base), encoding="utf-8")
    return pasta


def test_o_manifesto_escolhe_o_icone_e_a_cor_numa_lista_fechada(tmp_path: pathlib.Path) -> None:
    """Prova da D-2911-O-ICONE-E-A-COR-DA-EXTENSAO-SAEM-DO-MANIFESTO."""
    m = ler_manifesto(_manifesto(tmp_path, icone="paleta", cor="cyan"))
    assert (m.icone, m.cor) == ("paleta", "cyan")
    m = ler_manifesto(_manifesto(tmp_path))
    assert (m.icone, m.cor) == (None, None)
    for torto in ({"icone": "<svg onload=x>"}, {"cor": "red"}, {"cor": "#ff0000"}):
        with pytest.raises(ManifestoRecusadoError):
            ler_manifesto(_manifesto(tmp_path, **torto))


def test_a_lista_do_catalogo_e_a_do_manifesto_sao_uma_so() -> None:
    sys.path.insert(0, str(INTERFACE))
    import desenho_da_experimental as exp
    from hefesto_dualsense4unix.mods.manifesto import CORES_DA_EXTENSAO, ICONES_DA_EXTENSAO

    assert set(ICONES_DA_EXTENSAO) - {"tomada"} == set(exp.GLIFOS_DA_EXTENSAO)
    campos = vitrine.EntradaDaVitrine.model_fields
    assert set(campos["icone"].annotation.__args__) == set(ICONES_DA_EXTENSAO)  # type: ignore[union-attr]
    assert set(campos["cor"].annotation.__args__) == set(CORES_DA_EXTENSAO)  # type: ignore[union-attr]


def _a07():
    sys.path.insert(0, str(INTERFACE))
    from hefesto_dualsense4unix.interface.pacotes import a07_lancadores

    return a07_lancadores


@pytest.fixture
def lar(tmp_path, monkeypatch):
    from hefesto_dualsense4unix.mods.instalador import Lugares

    lg = Lugares(codigo=tmp_path / "codigo", dados=tmp_path / "estado" / "mods",  # (noqa-acento)
                 registro=tmp_path / "config" / "mods.json",
                 estado=tmp_path / "run" / "mods-estado.json")
    monkeypatch.setattr(Lugares, "do_xdg", classmethod(lambda cls: lg))
    monkeypatch.setattr(vitrine, "CHAVE_PUBLICA", CHAVE)
    a07 = _a07()
    monkeypatch.setattr(a07.VIGIA, "_disparar", lambda: None)
    a07._VITRINES.clear()
    a07.REGISTRO.esquecer()
    a07._MEXIDA.limpar()
    a07._ESCOLHA.limpar()
    yield lg
    a07._VITRINES.clear()
    a07.REGISTRO.esquecer()
    a07._MEXIDA.limpar()
    a07._ESCOLHA.limpar()


def _guardar_na_casa(lar, *entradas: dict[str, Any]) -> None:
    v = vitrine.Vitrine(lar.dados.parent / vitrine.PASTA_DA_VITRINE, baixar=_rede(*entradas),
                        chave_publica=CHAVE)
    v.atualizar()


def _carga() -> dict[str, Any]:
    return _a07()._com_as_extensoes({"mesa": {}, "blocos": {}}, [])


def test_a_aba_pinta_a_vitrine_do_catalogo_guardado(lar) -> None:
    _guardar_na_casa(lar, _entrada("imersao"), _entrada("tema", nome="Tema"))
    carga = _carga()
    html = carga["blocos"]["#vitrine-lista"]
    assert html.count('data-vitrine="') == 2 and 'data-vitrine="tema"' in html
    assert carga["mesa"]["vit-conta"] == "2 para instalar"


def test_sem_catalogo_a_vitrine_vem_vazia_e_o_quadro_some(lar) -> None:
    carga = _carga()
    assert carga["blocos"]["#vitrine-lista"] == ""
    assert carga["mesa"]["vit-conta"] == "0 para instalar"


def test_o_catalogo_de_outra_chave_na_pasta_nao_lista(lar) -> None:
    """Prova da D-2911-A-VITRINE-SO-LISTA-O-QUE-O-CATALOGO-ASSINADO-CONFERE."""
    pasta = lar.dados.parent / vitrine.PASTA_DA_VITRINE
    pasta.mkdir(parents=True)
    bruto = _catalogo()
    (pasta / vitrine.ARQUIVO_DO_CATALOGO).write_bytes(bruto)
    (pasta / vitrine.ARQUIVO_DA_ASSINATURA).write_bytes(assinar(OUTRA, bruto))
    assert _carga()["blocos"]["#vitrine-lista"] == ""


def test_a_instalada_sai_da_vitrine(lar, tmp_path, monkeypatch) -> None:
    a07 = _a07()
    _guardar_na_casa(lar, _entrada("toque"), _entrada("outra"))
    pasta = _manifesto(tmp_path)
    ctx = _ctx()
    a07.instalar_modificacao(ctx, {"forma": {"mod-endereco": str(pasta)}}, _Ponte())
    carga = _carga()
    assert 'data-vitrine="toque"' not in carga["blocos"]["#vitrine-lista"]
    assert 'data-vitrine="outra"' in carga["blocos"]["#vitrine-lista"]
    assert carga["mesa"]["vit-conta"] == "1 para instalar"


class _Ponte:
    def escolher_arquivo(self, *a: Any, **k: Any) -> None:
        return None


def _ctx():
    sys.path.insert(0, str(INTERFACE))
    import pacotes

    return pacotes.Contexto(state={}, mesa=[], conectados=[], estados={})


def test_o_clique_instala_do_endereco_da_entrada_e_nao_liga(lar, monkeypatch) -> None:
    a07 = _a07()
    _guardar_na_casa(lar, _entrada("imersao"))
    vistos: list[str] = []

    def instalar(origem: str) -> str:
        vistos.append(origem)
        return "Modo imersão instalada. Ligue-a na chave quando quiser."

    monkeypatch.setattr(a07, "_instalar_a_modificacao", instalar)
    carga = a07.instalar_da_vitrine(_ctx(), {"v": "imersao"}, _Ponte())
    assert vistos == ["https://github.com/Hefesto-Team/hefesto-mod-imersao"]
    assert "instalada" in carga["recado"]


def test_o_clique_na_entrada_que_o_catalogo_nao_tem_recusa_sem_instalar(lar, monkeypatch) -> None:
    a07 = _a07()
    _guardar_na_casa(lar, _entrada("imersao"))
    monkeypatch.setattr(a07, "_instalar_a_modificacao",
                        lambda origem: pytest.fail("instalou o que não está no catálogo"))
    for v in ("fantasma", "https://github.com/x/y", ""):
        with pytest.raises((RuntimeError, ValueError)):
            a07.instalar_da_vitrine(_ctx(), {"v": v}, _Ponte())


def test_instalar_pela_vitrine_nao_fala_com_o_servico_nem_com_o_controle(lar, monkeypatch) -> None:
    """Os quatro juntos (P1 a P4, cabo e rádio, em todo modo): o gesto só escreve o registro de
    extensões. Nenhuma chamada ao serviço (IPC) nem ao aparelho sai dele, de modo que nenhum
    controle ligado cai, qualquer que seja o número deles."""
    a07 = _a07()
    _guardar_na_casa(lar, _entrada("imersao"))
    chamadas: list[str] = []
    monkeypatch.setattr(a07, "_instalar_a_modificacao",
                        lambda origem: (chamadas.append(origem), "ok")[1])
    import socket

    def sem_socket(*a: Any, **k: Any) -> None:
        raise AssertionError("o gesto abriu um socket")

    monkeypatch.setattr(socket.socket, "connect", sem_socket)
    a07.instalar_da_vitrine(_ctx(), {"v": "imersao"}, _Ponte())
    assert len(chamadas) == 1


LER_O_BOTAO_DA_VITRINE = (
    "(function(){const b=document.querySelector('a.vit-abre');"
    "const j=document.getElementById('vitrine');"
    "return JSON.stringify({botao: b ? getComputedStyle(b).display : null,"
    " janela: j ? getComputedStyle(j).display : null, ancora: location.hash});})()")


def test_no_webkit_a_vitrine_que_esvazia_tira_o_botao_e_fecha_a_janela() -> None:
    """O pacote pinta a lista da vitrine por ``innerHTML``; no WebKitGTK, o
    ``:has(#vitrine-lista:empty)`` casa e o estilo não se refaz (medido em 30/11 no piloto: o
    botão seguia «Vitrine · 0 para instalar»). Com a lista vazia, o botão some e a janela
    aberta fecha; com a lista de volta, o botão volta."""
    from tests.conftest import exigir_gi_real
    from tests.unit.test_a_conexoes_cabe_na_tela import _no_webkit

    from hefesto_dualsense4unix.interface import onde

    exigir_gi_real("abre a 07 num WebKit")
    cheia = "(function(){location.hash='#vitrine';return 'aberta';})()"
    esvaziar = ("(function(){const l=document.getElementById('vitrine-lista');"
                "window.__cheia=l.innerHTML;l.innerHTML='';return 'vazia';})()")
    encher = ("(function(){document.getElementById('vitrine-lista').innerHTML=window.__cheia;"
              "return 'cheia';})()")
    lido = _no_webkit(onde.ENSAIO / "07-lancadores.html", (1212, 809),
                      [cheia, LER_O_BOTAO_DA_VITRINE, esvaziar, LER_O_BOTAO_DA_VITRINE,
                       encher, LER_O_BOTAO_DA_VITRINE])
    leituras = [x for x in lido if isinstance(x, dict)]
    assert len(leituras) == 3, lido
    antes, vazia, de_volta = leituras
    assert antes == {"botao": "flex", "janela": "flex", "ancora": "#vitrine"}, antes
    assert vazia["botao"] == "none", f"a vitrine vazia deixou o botão à vista: {vazia}"
    assert vazia["janela"] == "none" and vazia["ancora"] != "#vitrine", (
        f"a vitrine vazia deixou a janela aberta: {vazia}")
    assert de_volta["botao"] == "flex", f"a vitrine de volta não trouxe o botão: {de_volta}"
