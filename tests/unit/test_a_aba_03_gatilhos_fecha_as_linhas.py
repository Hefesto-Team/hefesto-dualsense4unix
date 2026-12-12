from __future__ import annotations

import pathlib
import sys

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
INTERFACE = RAIZ / "src" / "hefesto_dualsense4unix" / "interface"
sys.path.insert(0, str(INTERFACE))

PAGINA = "03-gatilhos.html"


def _publicada() -> str:
    from hefesto_dualsense4unix.interface import onde

    return onde.pagina(PAGINA, publicado=True).read_text(encoding="utf-8")

UNIQ = "aa:bb:cc:00:00:01"
FALSO = {"uniq": UNIQ, "player": 1, "transport": "usb", "is_primary": True,
         "inputs": {"l2_raw": 0, "r2_raw": 0}}
MESA = [{"pref": "p1", "jogador": 1, "uniq": UNIQ, "nome": "Régua",
         "via": "USB", "cor": "starlight-blue", "mascara": "DualSense"}]

APLICOU = {"status": "ok", "aplicado_em": [UNIQ], "guardado_em": []}


@pytest.fixture
def a03():
    import pacotes  # noqa: F401
    from pacotes import a03_gatilhos

    a03_gatilhos.esquecer_o_rascunho()
    yield a03_gatilhos
    a03_gatilhos.esquecer_o_rascunho()


class _Ponte:
    def __init__(self, corpo: dict | None = None,
                 recusa: tuple[str, ...] = ()) -> None:
        self.chamadas: list[tuple[str, tuple, dict]] = []
        self.avulsas: list[str] = []
        self.corpo = APLICOU if corpo is None else corpo
        self.recusa = recusa

    def _responder(self, nome, *a, **k):
        self.chamadas.append((nome, a, k))
        if a and a[0] in self.recusa:
            return (False, "end (3) deve ser > start (5)", None)
        return (True, str(self.corpo.get("motivo") or ""), self.corpo)

    def trigger_set_detalhado(self, *a, **k):
        return self._responder("trigger_set_detalhado", *a, **k)

    def trigger_reset_detalhado(self, *a, **k):
        return self._responder("trigger_reset_detalhado", *a, **k)

    def chamar(self, metodo: str, **_):
        self.avulsas.append(metodo)
        return True


@pytest.fixture
def ctx(monkeypatch):
    from pacotes import Contexto, perfil

    def _fabricar(esquerdo: str = "Rigid", direito: str = "Bow"):
        monkeypatch.setattr(perfil, "ativo", lambda _n: {
            "triggers": {"left": {"mode": esquerdo, "params": []},
                         "right": {"mode": direito, "params": []}},
            "controllers": {},
        })
        return Contexto(state={"active_profile": "régua"}, mesa=MESA,
                        conectados=[FALSO], estados={})

    return _fabricar


@pytest.fixture
def disco_que_guarda(monkeypatch):
    from hefesto_dualsense4unix.profiles import loader
    from hefesto_dualsense4unix.profiles.schema import Profile

    gravados: list[object] = []
    monkeypatch.setattr(loader, "load_profile",
                        lambda nome: Profile(name=nome, match={"type": "any"}),
                        raising=False)
    monkeypatch.setattr(loader, "save_profile",
                        lambda prof, **_: gravados.append(prof), raising=False)
    return gravados


@pytest.fixture
def disco_que_nao_abre(monkeypatch):
    from hefesto_dualsense4unix.profiles import loader

    def _sem_perfil(nome: str):
        raise FileNotFoundError(f"perfil não encontrado: {nome}")

    monkeypatch.setattr(loader, "load_profile", _sem_perfil, raising=False)


def _clicar(a03, gesto_: str, ctx_, o: dict, p):
    from pacotes import gesto_da_pagina

    acao = gesto_da_pagina(PAGINA, gesto_)
    assert acao is not None, f"o gesto {gesto_!r} não tem dono nesta página"
    return acao(ctx_, {"controle": "p1", "uniq": UNIQ, **o}, p)


def test_a_dica_do_efeito_e_a_do_efeito_que_esta_escolhido(a03, ctx):
    col = a03.pacote(ctx("Rigid", "Vibration"))["colunas"][UNIQ]

    for sigla in ("e", "d"):
        escolhido = col[f"imersao-{sigla}"]
        assert col[f"dica-imersao-{sigla}"] == a03.dica_da_imersao(escolhido), (
            f"a dica do lado {sigla!r} não é a do efeito {escolhido!r} que a MESMA "
            f"carga pinta no campo — a tela explicaria um efeito e mostraria outro")
        assert col[f"dica-imersao-{sigla}"].strip(), (
            f"a dica do lado {sigla!r} saiu vazia — o `escrever()` do piloto "
            f"troca vazio por travessão, e o `title` viraria um `—` solto")

    assert col["dica-imersao-e"] != col["dica-imersao-d"], (
        "os dois gatilhos estão em acionamentos diferentes e a dica é a mesma — é a "
        "frase FIXA de antes, com outro endereço")


def test_a_dica_do_efeito_muda_quando_o_acionamento_muda(a03, ctx):
    antes = a03.pacote(ctx("Rigid", "Rigid"))["colunas"][UNIQ]
    depois = a03.pacote(ctx("Machine", "Rigid"))["colunas"][UNIQ]

    assert antes["dica-imersao-e"] != depois["dica-imersao-e"], (
        "o perfil trocou de `Rigid` para `Machine` e a dica do L2 não mudou — "
        "a escolha está congelada em algum lugar entre o perfil e a tela")
    assert depois["dica-imersao-e"] == a03.dica_da_imersao(depois["imersao-e"])


def test_o_lugar_vazio_nao_explica_modo_nenhum(a03, ctx):
    fora = a03.pacote(ctx())["colunas"]
    vazias = [pref for pref in fora if pref != UNIQ]
    assert vazias, "o pacote deixou de escrever os lugares vazios"

    for pref in vazias:
        for sigla in ("e", "d"):
            assert fora[pref][f"dica-imersao-{sigla}"] == a03.SEM_APARELHO_AQUI


def test_o_reenvio_sai_do_pacote_quando_sair_do_produto(a03):
    from pacotes import gesto_da_pagina

    publicado = _publicada()
    no_produto = 'data-gesto="reenviar"' in publicado
    tem_dono = gesto_da_pagina(PAGINA, "reenviar") is not None

    assert no_produto == tem_dono, (
        "o botão de reenvio e o dono dele saíram de sincronia: a página "
        f"publicada {'TEM' if no_produto else 'NÃO tem'} o botão e o pacote "
        f"{'TEM' if tem_dono else 'NÃO tem'} o gesto. Com botão e sem dono, o "
        "clique de quem usa morre calado; com dono e sem botão, sobrou código que "
        "ninguém alcança — e o `PISO_DA_ABA` continua cobrando 5 gestos. "
        "Ver a docstring desta régua para o que apagar.")


_OS_QUE_APLICAM = [
    ("imersao", {"lado": "e", "valor": "rajada-que-sobe-sozinha"}),
]


@pytest.mark.parametrize(("gesto_", "clique"), _OS_QUE_APLICAM)
def test_o_sucesso_pleno_nao_manda_recado(
        a03, ctx, disco_que_guarda, gesto_, clique):
    p = _Ponte()
    fora = _clicar(a03, gesto_, ctx(), clique, p)

    assert p.chamadas, (
        f"o gesto {gesto_!r} não chegou ao aparelho — sem envio esta régua "
        f"mediria o silêncio de um clique que não fez nada")
    assert not (fora or {}).get("recado"), (
        f"o gesto {gesto_!r} devolveu recado {(fora or {}).get('recado')!r} "
        f"num sucesso PLENO. A escolha foi a piscada em 05/09 (`03-Q4`) e "
        f"recusou a palavra no cartão: *'nenhuma palavra nova entra na tela'*")


@pytest.mark.parametrize(("gesto_", "clique"), _OS_QUE_APLICAM)
def test_a_falha_de_disco_continua_falando(
        a03, ctx, disco_que_nao_abre, gesto_, clique):
    fora = _clicar(a03, gesto_, ctx(), clique, _Ponte())

    recado = (fora or {}).get("recado") or ""
    assert recado, (
        f"o gesto {gesto_!r} calou sobre um perfil que não abriu. O aparelho "
        f"recebeu e o disco não guardou — quem usa descobriria a perda no dia "
        f"seguinte, longe do clique")
    assert a03._E_TAMBEM in recado, (
        f"a frase não tem as duas metades: {recado!r}")


@pytest.mark.parametrize(("gesto_", "clique"), _OS_QUE_APLICAM)
def test_o_recibo_ainda_nomeia_o_gatilho_quando_prefixa_a_noticia(
        a03, ctx, disco_que_nao_abre, gesto_, clique):
    recado = (_clicar(a03, gesto_, ctx(), clique, _Ponte()) or {}).get("recado") or ""

    assert recado.startswith(a03.NOME_DO_LADO["left"]) or (
        recado.startswith(a03.NOME_DO_LADO["right"])), (
        f"a frase não abre pelo gatilho: {recado!r}. A segunda metade vem "
        f"DEPOIS do recibo — a frase tem de abrir pelo que quem usa fez")


def test_o_recibo_nao_afirma_o_que_o_daemon_nao_disse(a03, ctx):
    from hefesto_dualsense4unix.app.textos_de_aplicacao import NADA_ACONTECEU

    for corpo in ({}, None):
        recibo = a03._recibo("left", "Rigid", corpo, ctx(), UNIQ)
        assert recibo, "o recibo ficou vazio — ele é a frase, e some se calar"
        assert NADA_ACONTECEU not in recibo, (
            f"o recibo de SUCESSO diz {recibo!r} sobre um corpo que não fala "
            f"de destino nenhum")


def test_o_recibo_conta_quando_o_daemon_diz_dois_destinos(a03, ctx):
    outro = "aa:bb:cc:00:00:02"
    corpo = {"status": "ok", "aplicado_em": [UNIQ, outro], "guardado_em": []}
    recibo = a03._recibo("left", "Rigid", corpo, ctx(), UNIQ)
    assert "2" in recibo, (
        f"o daemon disse DOIS destinos e o recibo diz {recibo!r}")


