"""A seção de abertura da Jogar lê os Primeiros passos, e a mesa espera vazia até eles acabarem.

O pacote da 01 escreve o campo ``primeiros-passos`` (``FALTA`` ou ``PRONTO``) e a frase do que
falta a partir da marca que o «Fazer depois» grava; enquanto falta, a carga da Jogar sai sem
controle nenhum (o CSS da página apaga e trava o resto). O «Já medi todas» conclui, o reinício
pendente só entra na frase, e o «Continuar» leva à página dos Primeiros passos. Os gestos da
Jogar recusam durante a espera (o teclado atravessa o ``pointer-events:none``). O lar é o
``tmp_path`` com os ``XDG_*`` desviados.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import registro_da_instalacao as rdi
from hefesto_dualsense4unix.interface import mesa_viva, onde, pacotes
from hefesto_dualsense4unix.interface import primeiros_passos as tela
from hefesto_dualsense4unix.interface.pacotes import a01_jogar as jogar
from hefesto_dualsense4unix.interface.pacotes import primeiros_passos as pp

PAGINA = jogar.PAGINA
GRUPO = "o grupo hefesto (o acesso ao controle virtual)"
UNIQ = "aa:bb:cc:00:00:01"


@pytest.fixture(autouse=True)
def lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    casa = tmp_path / "casa"
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_STATE_HOME", ".local/state"),
                     ("XDG_CACHE_HOME", ".cache"), ("XDG_DATA_HOME", ".local/share")):
        (casa / sub).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(var, str(casa / sub))
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setattr(pp, "TELA", {**pp.TELA, "aberta": False, "decidido": False, "passo": 1,
                                     "calada": False, "entradas": False, "mapeando": False,
                                     "enviado": "", "aba": "", "lido_em": 0.0, "vez": 0,
                                     "calculado": None, "calculando": False})
    monkeypatch.setattr(rdi, "boot_de_agora", lambda raiz=None: "boot-a")
    for nome in ("mapear-comecar", "mapear-parar"):
        monkeypatch.setitem(pacotes.GESTOS, ("08-conexoes.html", nome),
                            lambda ctx, o, p: None)
    return casa


def _instalar(reinicio: list[str], tmp_path: Path) -> None:
    raiz = tmp_path / "raiz"
    (raiz / "etc/udev/rules.d").mkdir(parents=True, exist_ok=True)
    (raiz / rdi.REGRA_DO_CABO).write_text("x")
    (raiz / rdi.REGRA_DO_VIRTUAL).write_text("x")
    registro = rdi.montar([], reinicio, [], "reiniciar" if reinicio else "pronto", raiz=raiz)
    registro.boot = "boot-a"
    rdi.gravar(registro)


def _gesto(nome: str) -> None:
    fn = pacotes.gesto_da_pagina(PAGINA, nome)
    assert fn is not None, nome
    fn(pacotes.Contexto(state={}), {}, None)


def _com_um_controle() -> pacotes.Contexto:
    controle = {"index": 0, "connected": True, "transport": "usb", "is_primary": True,
                "uniq": UNIQ, "player": 1, "player_slot": 1, "battery_pct": 80}
    state = {"active_profile": "Padrão", "controllers": [controle]}
    mesa = mesa_viva.mesa_do_estado(state, {})
    return pacotes.Contexto(state=state, mesa=mesa, conectados=[controle], estados={},
                            externos=[{"nome": "externo"}], escolhido=mesa[0]["pref"])


def _secao() -> tuple[str, str]:
    fora = jogar.pacote(pacotes.Contexto(state={}))
    return (fora[jogar.CAMPO_DOS_PRIMEIROS_PASSOS],
            fora[jogar.CAMPO_DO_TEXTO_DOS_PRIMEIROS_PASSOS])


def _depois_do_fazer_depois(reinicio: list[str], tmp_path: Path) -> None:
    _instalar(reinicio, tmp_path)
    pp.conteudo(PAGINA)
    _gesto("bv-depois")


def test_sem_os_primeiros_passos_a_jogar_le_os_controles() -> None:
    assert _secao()[0] == jogar.PRIMEIROS_PASSOS_PRONTOS
    ctx = _com_um_controle()
    assert pacotes.contexto_da_aba(PAGINA, ctx) is ctx


def test_o_fazer_depois_poe_a_secao_e_a_mesa_fica_vazia(tmp_path: Path) -> None:
    _depois_do_fazer_depois([], tmp_path)
    assert _secao() == (jogar.PRIMEIROS_PASSOS_FALTANDO, pp.FALTA_MEDIR)
    vazio = pacotes.contexto_da_aba(PAGINA, _com_um_controle())
    assert vazio.state["controllers"] == [] and vazio.state["active_profile"] == "Padrão"
    assert (vazio.mesa, vazio.conectados, vazio.externos, vazio.escolhido) == ([], [], [], "")
    carga = pacotes.pacote_da_pagina(PAGINA, vazio) or {}
    assert not carga.get("cartoes") and UNIQ not in repr(carga)


def test_o_ja_medi_todas_conclui_e_a_mesa_volta(tmp_path: Path) -> None:
    _depois_do_fazer_depois([], tmp_path)
    _gesto("bv-medi-todas")
    assert _secao()[0] == jogar.PRIMEIROS_PASSOS_PRONTOS
    ctx = _com_um_controle()
    assert pacotes.contexto_da_aba(PAGINA, ctx) is ctx


def test_o_reinicio_entra_na_frase_e_nao_segura_a_secao(tmp_path: Path) -> None:
    _depois_do_fazer_depois([GRUPO], tmp_path)
    assert _secao() == (jogar.PRIMEIROS_PASSOS_FALTANDO, pp.FALTA_MEDIR_E_REINICIAR)
    pp.marcar(entradas=True)
    assert _secao()[0] == jogar.PRIMEIROS_PASSOS_PRONTOS


class PonteDeMentira:
    def __init__(self) -> None:
        self.chamadas: list[str] = []

    def chamar(self, metodo: str, **params: object) -> bool:
        self.chamadas.append(metodo)
        return True


def test_o_resto_da_jogar_espera_tambem_pelo_teclado(tmp_path: Path) -> None:
    _depois_do_fazer_depois([], tmp_path)
    ponte = PonteDeMentira()
    for nome in ("modo-xbox", "hefesto"):
        fn = pacotes.gesto_da_pagina(PAGINA, nome)
        assert fn is not None, nome
        with pytest.raises(RuntimeError, match=pacotes.FRASE_DA_ESPERA):
            fn(pacotes.Contexto(state={}), {}, ponte)
    assert ponte.chamadas == []
    _gesto("bv-medi-todas")
    xbox = pacotes.gesto_da_pagina(PAGINA, "modo-xbox")
    assert xbox is not None
    xbox(pacotes.Contexto(state={}), {}, ponte)
    assert "gamepad.emulation.set" in ponte.chamadas


def test_so_a_jogar_espera(tmp_path: Path) -> None:
    _depois_do_fazer_depois([], tmp_path)
    ctx = _com_um_controle()
    for pagina in ("02-controles.html", "05-vibracao.html", "08-conexoes.html"):
        assert pacotes.contexto_da_aba(pagina, ctx) is ctx, pagina


def test_o_disco_que_nao_se_le_nao_prende_a_jogar(monkeypatch: pytest.MonkeyPatch) -> None:
    def quebrado() -> str:
        raise OSError("disco")

    monkeypatch.setattr(pp, "falta_na_jogar", quebrado)
    assert _secao()[0] == jogar.PRIMEIROS_PASSOS_PRONTOS
    ctx = _com_um_controle()
    assert pacotes.contexto_da_aba(PAGINA, ctx) is ctx


def test_a_secao_do_desenho_pousa_os_dois_campos_e_continua_na_pagina_dos_passos() -> None:
    corpo = onde.pagina(PAGINA).read_text(encoding="utf-8")
    secao = re.findall(r'<a class="pp-intro"[^>]*>.*?</a>', corpo, re.S)
    assert len(secao) == 1
    abre = secao[0].split(">", 1)[0]
    assert f'href="{tela.PAGINA}"' in abre
    assert f'data-campo="{jogar.CAMPO_DOS_PRIMEIROS_PASSOS}"' in abre
    assert f'data-hef-quando="{jogar.PRIMEIROS_PASSOS_PRONTOS}"' in abre
    assert f'data-campo="{jogar.CAMPO_DO_TEXTO_DOS_PRIMEIROS_PASSOS}"' in secao[0]
