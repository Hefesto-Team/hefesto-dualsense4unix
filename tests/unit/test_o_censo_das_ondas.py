from __future__ import annotations

import datetime
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import censo_das_ondas as censo
from hefesto_dualsense4unix.integrations import faixas_do_ar
from hefesto_dualsense4unix.integrations.ar_do_adaptador import EnlaceLido
from hefesto_dualsense4unix.integrations.bluez_dbus import AparelhoDoBluez
from hefesto_dualsense4unix.integrations.diario_do_radio import PONTE_DESCEU
from hefesto_dualsense4unix.integrations.exame_da_mesa import storm_por_porta
from hefesto_dualsense4unix.integrations.faixa_do_wifi import RedeSemFio

ADAPTADOR_A = "aa:bb:cc:00:00:a1"
ADAPTADOR_B = "aa:bb:cc:00:00:b1"
CONTROLES_A = ("aa:bb:cc:00:00:11", "aa:bb:cc:00:00:12")
CONTROLES_B = ("aa:bb:cc:00:00:21", "aa:bb:cc:00:00:22")
CLASSE_DO_GAMEPAD = 0x002508
APARENCIA_DO_RELOGIO = 0x03 << 6
CLASSE_DO_CELULAR = 0x5A020C
AGORA = 1_000_000.0
HOJE = datetime.date(2026, 12, 3)


class _BluezQueConta:

    def __init__(self, aparelhos: tuple[AparelhoDoBluez, ...]) -> None:
        self._aparelhos = aparelhos
        self.chamadas: list[str] = []

    def aparelhos(self, *, adaptador: str | None = None) -> tuple[AparelhoDoBluez, ...]:
        self.chamadas.append("aparelhos")
        return self._aparelhos

    def __getattr__(self, nome: str) -> Any:
        self.chamadas.append(nome)
        raise AssertionError(f"o censo pediu {nome} ao BlueZ")


def _controle(endereco: str, adaptador: str) -> AparelhoDoBluez:
    return AparelhoDoBluez(caminho="/x", adaptador=adaptador, endereco=endereco,
                           nome="Wireless Controller", conectado=True, classe=CLASSE_DO_GAMEPAD)


def _por_tipo(ondas: tuple[censo.OndaNoAr, ...], ligacao: str) -> list[censo.OndaNoAr]:
    return [o for o in ondas if o.ligacao == ligacao]


@pytest.mark.parametrize(("mhz", "banda"), [
    (2437, censo.BANDA_2_4_GHZ), (5180, censo.BANDA_5_GHZ), (5955, censo.BANDA_6_GHZ)])
def test_o_wifi_entra_em_qualquer_banda_e_nunca_com_nome_ou_endereco(mhz: int, banda: str) -> None:
    ondas = censo.censo_das_ondas(
        redes=[RedeSemFio(no="", frequencia_mhz=mhz, largura_mhz=20, chave="pci:0000:00:00.0")],
        agora=AGORA)
    (wifi,) = _por_tipo(ondas, censo.LIGACAO_EM_USO)
    assert wifi.banda == banda and wifi.tipo == "wifi"
    if banda == censo.BANDA_2_4_GHZ:
        assert wifi.canais == faixas_do_ar.faixa_do_canal_do_wifi(6)
        assert wifi.como == censo.COMO_ESTIMADO
    else:
        assert wifi.canais == frozenset() and wifi.como == censo.COMO_ANUNCIADO
    campos = set(censo.OndaNoAr.__dataclass_fields__)
    assert not campos & {"ssid", "nome_da_rede", "endereco", "bssid"}
    assert "pci:" not in repr(wifi) and "pci:" not in str(wifi.como_dicionario())


def test_com_o_mapa_lido_a_faixa_do_wifi_sai_medida_e_estreita() -> None:
    rede = RedeSemFio(no="", frequencia_mhz=2437, largura_mhz=20, chave="wifi")
    lido = {ADAPTADOR_A: {CONTROLES_A[0]: EnlaceLido(le=False, canais_evitados=(30, 31, 32))}}
    medida = censo.censo_das_ondas(redes=[rede], enlaces=lido, agora=AGORA)[0]
    assert medida.como == censo.COMO_MEDIDO and medida.canais == frozenset({30, 31, 32})
    sem_mapa = {ADAPTADOR_A: {CONTROLES_A[0]: EnlaceLido(le=False)}}
    estimada = censo.censo_das_ondas(redes=[rede], enlaces=sem_mapa, agora=AGORA)[0]
    assert estimada.como == censo.COMO_ESTIMADO and len(estimada.canais or ()) > 3


def test_o_ouvido_no_ar_sai_com_o_tipo_do_dono_e_os_canais_de_anuncio() -> None:
    relogio = AparelhoDoBluez(caminho="/r", adaptador="/a", endereco="aa:bb:cc:00:00:31",
                              nome="Band 8", rssi=-70, aparencia=APARENCIA_DO_RELOGIO)
    celular = AparelhoDoBluez(caminho="/c", adaptador="/a", endereco="aa:bb:cc:00:00:32",
                              nome="", rssi=-60, classe=CLASSE_DO_CELULAR)
    bluez = _BluezQueConta((relogio, celular))
    ouvidos = censo.OuvidosNoAr()
    ondas = censo.censo_das_ondas(redes=None, bluez=bluez, ouvidos=ouvidos, agora=AGORA)
    no_ar = {o.tipo: o for o in _por_tipo(ondas, censo.LIGACAO_OUVIDA)}
    assert no_ar["relogio"].canais == censo.CANAIS_DO_ANUNCIO_NA_REGUA
    assert no_ar["relogio"].tipo == censo.tipo_do_aparelho("", None, APARENCIA_DO_RELOGIO)
    assert no_ar["relogio"].desenho == "pulseira"
    assert {faixas_do_ar.canal_le_da_celula(c) for c in no_ar["relogio"].canais or ()} == set(
        faixas_do_ar.CANAIS_DE_ANUNCIO_LE)
    assert no_ar["celular"].canais is None
    assert bluez.chamadas == ["aparelhos"]
    vazio = _BluezQueConta(())
    depois = censo.censo_das_ondas(redes=None, bluez=vazio, ouvidos=ouvidos,
                                   agora=AGORA + censo.PRAZO_DOS_OUVIDOS_S + 1)
    assert not _por_tipo(depois, censo.LIGACAO_OUVIDA)
    assert vazio.chamadas == ["aparelhos"]


def _o_storm(tmp_path: Path, porta: str, instante: str) -> Any:
    linha = f"{instante} [USB-71] usb {porta}: device descriptor read/64, error -71"
    return storm_por_porta(linhas=[linha], hoje=HOJE, raiz_usb=tmp_path / "sys",
                           nomear=lambda _p: None)


def test_o_71_na_porta_do_adaptador_e_a_ponte_que_desceu_logo_depois_coincidem(
    tmp_path: Path,
) -> None:
    instante = "2026-12-02T21:00:00-03:00"
    quando = datetime.datetime.fromisoformat(instante).timestamp()
    storm = _o_storm(tmp_path, "3-4.2", instante)
    assert storm.portas[0].instantes == (instante,)
    diario = [
        {"o_que": PONTE_DESCEU, "carimbo": quando + 3, "adaptador": ADAPTADOR_A},
        {"o_que": PONTE_DESCEU, "carimbo": quando + 600, "adaptador": ADAPTADOR_A},
    ]
    ondas = censo.censo_das_ondas(
        redes=[RedeSemFio(no="", frequencia_mhz=5180, largura_mhz=80, chave="interna")],
        enlaces={ADAPTADOR_A: {CONTROLES_A[0]: EnlaceLido(le=False)}},
        porta_do_adaptador={ADAPTADOR_A: "3-4.2"}, no_cabo={"cabo-1": "3-4.2"},
        storm=storm, diario=diario, agora=AGORA)
    (adaptador,) = [o for o in ondas if o.tipo == "adaptador"]
    assert adaptador.quedas == censo.QuedasDaPorta(
        na_porta=1, ultima=instante, pontes_desceram=2, logo_depois_do_71=1)
    (wifi,) = _por_tipo(ondas, censo.LIGACAO_EM_USO)
    assert wifi.quedas is None
    (cabo,) = [o for o in ondas if o.nome == "Controle no cabo"]
    assert cabo.canais is None and not cabo.tira_de and cabo.no_adaptador is None
    assert cabo.quedas is not None and cabo.quedas.na_porta == 1


def _dois_adaptadores(ordem: tuple[str, ...]) -> dict[str, dict[str, EnlaceLido]]:
    mapa = {
        CONTROLES_A[0]: (ADAPTADOR_A, (30, 31, 32, 33)),
        CONTROLES_A[1]: (ADAPTADOR_A, (30, 31)),
        CONTROLES_B[0]: (ADAPTADOR_B, (31,)),
        CONTROLES_B[1]: (ADAPTADOR_B, ()),
    }
    enlaces: dict[str, dict[str, EnlaceLido]] = {}
    for uniq in ordem:
        ad, evitados = mapa[uniq]
        enlaces.setdefault(ad, {})[uniq] = EnlaceLido(le=False, canais_evitados=evitados)
    return enlaces


@pytest.mark.parametrize("ordem", [
    (*CONTROLES_A, *CONTROLES_B), (CONTROLES_B[1], CONTROLES_A[1], CONTROLES_B[0], CONTROLES_A[0])])
@pytest.mark.parametrize("icone", ["input-gaming", "input-keyboard", "input-mouse"])
def test_o_impacto_e_por_controle_pelo_uniq_em_qualquer_ordem_e_modo(
    ordem: tuple[str, ...], icone: str,
) -> None:
    aparelhos = tuple(
        AparelhoDoBluez(caminho="/x", adaptador="/a", endereco=u, nome="", conectado=True,
                        icone=icone)
        for u in ordem)
    ondas = censo.censo_das_ondas(
        redes=[RedeSemFio(no="", frequencia_mhz=2437, largura_mhz=20, chave="wifi")],
        enlaces=_dois_adaptadores(ordem), bluez=_BluezQueConta(aparelhos),
        hz_de_entrada={CONTROLES_A[0]: 120.0}, agora=AGORA)
    (wifi,) = _por_tipo(ondas, censo.LIGACAO_EM_USO)
    assert dict(wifi.tira_de) == {CONTROLES_A[0]: 4, CONTROLES_A[1]: 2, CONTROLES_B[0]: 1}
    assert not {0, 1, 2, 3, "P1", "P2", "P3", "P4"} & set(wifi.tira_de)
    conectados = {o.chave: o for o in _por_tipo(ondas, censo.LIGACAO_CONECTADA)}
    assert conectados[CONTROLES_A[0]].hz_de_entrada == 120.0
    assert conectados[CONTROLES_B[1]].canais == censo.TODOS_OS_CANAIS


def test_o_adaptador_leva_as_pontes_contra_o_teto_que_o_governador_publicou() -> None:
    publicado = {ADAPTADOR_A: {"n_max": 2, "medida": {"custo_por_ponte": 205.2,
                                                      "entrada_livre": 1452.4},
                               "pontes": [{"cedendo": False}, {"cedendo": False},
                                          {"cedendo": True}]}}
    ondas = censo.censo_das_ondas(
        redes=None, enlaces={ADAPTADOR_A: {}}, governador=publicado, agora=AGORA)
    (adaptador,) = [o for o in ondas if o.tipo == "adaptador"]
    assert adaptador.no_adaptador == censo.ImpactoNoAdaptador(
        pontes=2, teto=2, custo_por_ponte=205.2, entrada_livre=1452.4)
    assert adaptador.quedas is None


def test_nenhum_endereco_no_repr_nem_no_que_se_publica(tmp_path: Path) -> None:
    aparelhos = tuple(_controle(u, "/a") for u in CONTROLES_A)
    ondas = censo.censo_das_ondas(
        redes=[RedeSemFio(no="3-4.1", frequencia_mhz=2437, largura_mhz=20, chave="usb:0bda:c811")],
        enlaces=_dois_adaptadores(CONTROLES_A), bluez=_BluezQueConta(aparelhos),
        porta_do_adaptador={ADAPTADOR_A: "3-4.2"}, storm=_o_storm(tmp_path, "3-4.2",
                                                                  "2026-12-02T21:00:00-03:00"),
        agora=AGORA)
    texto = repr(ondas) + str([o.como_dicionario() for o in ondas])
    assert "aa:bb:cc" not in texto.lower() and "3-4.2" not in texto
    assert all(o.chave for o in ondas)


def test_o_tipo_tem_um_dono_que_le_icone_classe_e_aparencia() -> None:
    assert censo.tipo_do_aparelho("audio-headset", None) == "fone"
    assert censo.tipo_do_aparelho("", CLASSE_DO_GAMEPAD) == "gamepad"
    assert censo.tipo_do_aparelho("", None, APARENCIA_DO_RELOGIO) == "relogio"
    assert censo.desenho_do_aparelho("outro", None, None, "Smart Scale") == "balanca"
    assert censo.desenho_do_aparelho("gamepad", None, None, "TV") == "gamepad"


def test_a_copia_do_tipo_no_censo_responde_igual_a_da_janela_de_parear() -> None:
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08

    icones = ["", "desconhecido", *sorted(censo.TIPO_PELO_ICONE)]
    classes: list[int | None] = [None, CLASSE_DO_GAMEPAD, CLASSE_DO_CELULAR]
    classes += [(maior << 8) | (menor << 2)
                for maior in range(0x20) for menor in (0x00, 0x01, 0x03, 0x06, 0x09, 0x10, 0x20)]
    aparencias: list[int | None] = [None, *(c << 6 for c in range(0x40)),
                                    *(0x0F << 6 | s for s in range(6))]
    nomes = ["", "Band 8", "Smart Scale", "TV", "Buds", "Lamp", "Notebook", "Speaker"]
    divergem = []
    for icone in icones:
        for classe in classes:
            for aparencia in aparencias:
                tipo = censo.tipo_do_aparelho(icone, classe, aparencia)
                if tipo != a08._tipo_do_aparelho(icone, classe, aparencia):
                    divergem.append(("tipo", icone, classe, aparencia))
                    continue
                if icone:
                    continue
                for nome in nomes:
                    if (censo.desenho_do_aparelho(tipo, classe, aparencia, nome)
                            != a08.desenho_do_aparelho(tipo, classe, aparencia, nome)):
                        divergem.append(("desenho", classe, aparencia, nome))
    assert not divergem, f"{len(divergem)} combinações divergem: {divergem[:5]}"
