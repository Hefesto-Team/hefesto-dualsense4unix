"""O mapa das entradas diz qual controle está em cada entrada, pela cor do plástico.

Dois DualSense iguais no cabo saíam como dois «Controle» idênticos. O arranjo passa a casar cada
controle da mesa do serviço com o nó em que ele está (a posse do nó, nunca o rótulo nem a ordem) e
a dar a ele o nome e a tinta do plástico; o adaptador de rádio lista os controles que carrega.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import mapa_das_portas
from hefesto_dualsense4unix.integrations.censo_do_barramento import Aparelho, Censo
from hefesto_dualsense4unix.interface import arranjo_desta_maquina, dados_do_mapa
from hefesto_dualsense4unix.interface.pacotes import a12_mapa_das_portas
from hefesto_dualsense4unix.utils.maquina import (
    FaceDeclarada,
    MapaDaMesa,
    MaquinaConfig,
    PortaDeclarada,
)

RAIZ = Path(__file__).resolve().parents[2]

_SONY = "054c"
_DUALSENSE = "0ce6"
_TRIPLA_CONTROLE = ("03", "00", "00")
_TRIPLA_BT = ("e0", "01", "01")

UNIQ_VERMELHO = "aa:bb:cc:00:00:01"
UNIQ_AZUL = "aa:bb:cc:00:00:02"
UNIQ_BRANCO = "aa:bb:cc:00:00:03"
UNIQ_ROXO = "aa:bb:cc:00:00:04"

ENDERECO_DO_RADIO_A = "aa:bb:cc:00:00:a1"
ENDERECO_DO_RADIO_B = "aa:bb:cc:00:00:a2"

NO_VERMELHO = "9-1"
NO_AZUL = "9-2"
NO_RADIO_A = "9-3"
NO_RADIO_B = "9-4"


def _no(no: str, especie: str, produto: str, tripla: tuple[str, str, str], *,
        vid: str = "", pid: str = "") -> Aparelho:
    return Aparelho(
        no=no, nome_do_kernel=no, produto=produto, especie=especie, vid=vid, pid=pid,
        classe=tripla[0], subclasse=tripla[1], protocolo=tripla[2], velocidade_mbps=480.0,
    )


def _controle(no: str) -> Aparelho:
    return _no(no, "Controle", "DualSense Wireless Controller", _TRIPLA_CONTROLE,
               vid=_SONY, pid=_DUALSENSE)


def _radio(no: str) -> Aparelho:
    return _no(no, "Bluetooth", "Adaptador de prova", _TRIPLA_BT)


def _documento(nos: list[str]) -> MaquinaConfig:
    mapa = MapaDaMesa(
        faces=[FaceDeclarada(nome="Traseira", portas=[str(i + 1) for i in range(len(nos))],
                             perto=True)],
        portas={str(i + 1): PortaDeclarada(caminho=no) for i, no in enumerate(nos)},
    )
    return MaquinaConfig(mapa=mapa)


def _item(uniq: str, slug: str, nome: str, transporte: str) -> dict[str, Any]:
    return {"uniq": uniq, "cor": slug, "nome": nome, "transporte": transporte}


VERMELHO = _item(UNIQ_VERMELHO, "cosmic-red", "Cosmic Red", "usb")
AZUL = _item(UNIQ_AZUL, "starlight-blue", "Starlight Blue", "usb")
BRANCO = _item(UNIQ_BRANCO, "white", "White", "bluetooth")
ROXO = _item(UNIQ_ROXO, "galactic-purple", "Galactic Purple", "bluetooth")

LUGARES = {UNIQ_VERMELHO: NO_VERMELHO, UNIQ_AZUL: NO_AZUL,
           UNIQ_BRANCO: NO_RADIO_A, UNIQ_ROXO: NO_RADIO_A}


def _ler(nos: list[Aparelho], mesa: list[dict[str, Any]],
         lugares: dict[str, str] | None = None) -> dict[str, dict[str, Any]]:
    """O arranjo com a mesa dada, e os aparelhos por nó."""
    onde = LUGARES if lugares is None else lugares
    veio = arranjo_desta_maquina.arranjo(
        carregar=lambda: _documento([a.nome_do_kernel for a in nos]),
        ler_o_barramento=lambda: Censo(aparelhos=tuple(nos)),
        ler_o_serial=lambda _no: "",
        os_controles=lambda: mesa,
        lugar_dos_controles=lambda uniqs: {u: onde[u] for u in uniqs if u in onde},
    )
    assert veio is not None
    por_caminho = veio["leituras"]["agora"]["caminho"]
    return {por_caminho[a["id"]]: a for a in veio["aparelhos"]}


class TestOControleNoCaboLevaACorDoPlastico:
    def test_dois_iguais_no_cabo_saem_com_dois_nomes_e_duas_cores(self) -> None:
        achados = _ler([_controle(NO_VERMELHO), _controle(NO_AZUL)], [VERMELHO, AZUL])
        vermelho, azul = achados[NO_VERMELHO], achados[NO_AZUL]
        assert vermelho["tipo"] == "Cosmic Red"
        assert azul["tipo"] == "Starlight Blue"
        assert vermelho["cor"] != azul["cor"]
        assert vermelho["cor"] == "#ae335a"
        assert vermelho["nome"] == azul["nome"] == "DualSense"
        assert vermelho["controle"] is True

    def test_o_casamento_e_pela_posse_do_no_e_nao_pela_ordem(self) -> None:
        nos = [_controle(NO_VERMELHO), _controle(NO_AZUL)]
        direto = _ler(nos, [VERMELHO, AZUL])
        invertido = _ler(list(reversed(nos)), [AZUL, VERMELHO])
        assert {n: a["tipo"] for n, a in direto.items()} == {
            n: a["tipo"] for n, a in invertido.items()}
        trocados = {UNIQ_VERMELHO: NO_AZUL, UNIQ_AZUL: NO_VERMELHO}
        achados = _ler(nos, [VERMELHO, AZUL], trocados)
        assert achados[NO_AZUL]["tipo"] == "Cosmic Red"
        assert achados[NO_VERMELHO]["tipo"] == "Starlight Blue"

    @pytest.mark.parametrize("quantos", [1, 2, 3, 4])
    def test_de_um_a_quatro_no_cabo_cada_um_tem_o_seu(self, quantos: int) -> None:
        slugs = [("cosmic-red", "Cosmic Red"), ("starlight-blue", "Starlight Blue"),
                 ("nova-pink", "Nova Pink"), ("galactic-purple", "Galactic Purple")]
        nos = [f"9-{i + 1}" for i in range(quantos)]
        mesa = [_item(f"aa:bb:cc:00:00:{i + 10:02x}", slug, nome, "usb")
                for i, (slug, nome) in enumerate(slugs[:quantos])]
        lugares = {c["uniq"]: no for c, no in zip(mesa, nos, strict=True)}
        achados = _ler([_controle(no) for no in nos], mesa, lugares)
        assert [achados[no]["tipo"] for no in nos] == [n for _s, n in slugs[:quantos]]

    def test_sem_o_servico_dizer_quem_esta_no_no_o_censo_fica_como_leu(self) -> None:
        achados = _ler([_controle(NO_VERMELHO)], [], {})
        assert achados[NO_VERMELHO]["tipo"] == "Controle"
        assert "controle" not in achados[NO_VERMELHO]

    def test_controle_da_mesa_que_nao_esta_no_no_nao_empresta_o_nome(self) -> None:
        achados = _ler([_controle(NO_VERMELHO)], [AZUL], {UNIQ_AZUL: NO_AZUL})
        assert achados[NO_VERMELHO]["tipo"] == "Controle"

    def test_aparelho_de_outra_marca_no_no_do_controle_nao_e_renomeado(self) -> None:
        estranho = _no(NO_VERMELHO, "Teclado", "Teclado de prova", ("03", "01", "01"),
                       vid="1234", pid="5678")
        achados = _ler([estranho], [VERMELHO])
        assert achados[NO_VERMELHO]["tipo"] == "Teclado"
        assert "controle" not in achados[NO_VERMELHO]

    def test_cor_sem_leitura_diz_o_modelo_e_nao_inventa_a_tinta(self) -> None:
        sem_cor = _item(UNIQ_VERMELHO, "", "DualSense", "usb")
        achados = _ler([_controle(NO_VERMELHO)], [sem_cor], {UNIQ_VERMELHO: NO_VERMELHO})
        assert achados[NO_VERMELHO]["tipo"] == "DualSense"
        assert achados[NO_VERMELHO]["cor"] == dados_do_mapa.COR_SEM_CLASSE

    def test_a_mesa_que_levanta_nao_derruba_a_leitura(self) -> None:
        def estoura() -> list[dict[str, Any]]:
            raise RuntimeError("a mesa não respondeu")

        veio = arranjo_desta_maquina.arranjo(
            carregar=lambda: _documento([NO_VERMELHO]),
            ler_o_barramento=lambda: Censo(aparelhos=(_controle(NO_VERMELHO),)),
            ler_o_serial=lambda _no: "", os_controles=estoura)
        assert veio is not None
        assert veio["aparelhos"][0]["tipo"] == "Controle"


class TestOAdaptadorDeRadioListaOsControles:
    def test_o_adaptador_lista_so_os_que_carrega_pela_cor(self) -> None:
        nos = [_radio(NO_RADIO_A), _radio(NO_RADIO_B)]
        lugares = {UNIQ_BRANCO: NO_RADIO_A, UNIQ_ROXO: NO_RADIO_A}
        achados = _ler(nos, [BRANCO, ROXO], lugares)
        assert achados[NO_RADIO_A]["nome"] == "White · Galactic Purple"
        assert achados[NO_RADIO_A]["tipo"] == "Bluetooth"
        assert achados[NO_RADIO_B]["nome"] == "Adaptador de prova"

    def test_dois_adaptadores_dois_controles_cada_um_no_seu(self) -> None:
        nos = [_radio(NO_RADIO_A), _radio(NO_RADIO_B)]
        lugares = {UNIQ_BRANCO: NO_RADIO_A, UNIQ_ROXO: NO_RADIO_B}
        achados = _ler(nos, [BRANCO, ROXO], lugares)
        assert achados[NO_RADIO_A]["nome"] == "White"
        assert achados[NO_RADIO_B]["nome"] == "Galactic Purple"

    def test_mesa_mista_cabo_e_radio_ao_mesmo_tempo(self) -> None:
        nos = [_controle(NO_VERMELHO), _controle(NO_AZUL), _radio(NO_RADIO_A)]
        achados = _ler(nos, [VERMELHO, AZUL, BRANCO, ROXO])
        assert achados[NO_VERMELHO]["tipo"] == "Cosmic Red"
        assert achados[NO_AZUL]["tipo"] == "Starlight Blue"
        assert achados[NO_RADIO_A]["nome"] == "White · Galactic Purple"

    def test_adaptador_sem_controle_na_mesa_fica_como_o_censo_leu(self) -> None:
        achados = _ler([_radio(NO_RADIO_A)], [], {})
        assert achados[NO_RADIO_A]["nome"] == "Adaptador de prova"


class TestNenhumEnderecoSai:
    def test_nem_o_uniq_nem_o_endereco_chegam_a_pagina(self) -> None:
        nos = [_controle(NO_VERMELHO), _controle(NO_AZUL), _radio(NO_RADIO_A)]
        veio = arranjo_desta_maquina.arranjo(
            carregar=lambda: _documento([a.nome_do_kernel for a in nos]),
            ler_o_barramento=lambda: Censo(aparelhos=tuple(nos)),
            ler_o_serial=lambda _no: "",
            os_controles=lambda: [VERMELHO, AZUL, BRANCO, ROXO],
            lugar_dos_controles=lambda uniqs: {u: LUGARES[u] for u in uniqs})
        texto = json.dumps(veio, ensure_ascii=False).lower()
        assert "aa:bb:cc" not in texto
        assert not re.search(r"[0-9a-f]{2}(?::[0-9a-f]{2}){5}", texto)
        assert "aa-bb-cc" not in texto


class _Adaptador:
    def __init__(self, interface: str, caminho: str) -> None:
        self.interface = interface
        self.caminho = caminho


class TestOLugarDosControles:
    @staticmethod
    def _lugar(uniqs: list[str], **mudanca: Any) -> dict[str, str]:
        fontes: dict[str, Any] = {
            "usb_pai": lambda us: {UNIQ_VERMELHO: "/sys/devices/pci0000:00/usb9/9-1"}
            if UNIQ_VERMELHO in us else {},
            "adaptador_de": lambda us: {u: ENDERECO_DO_RADIO_A
                                        for u in (UNIQ_BRANCO, UNIQ_ROXO) if u in us},
            "enderecos": lambda: {"hci0": ENDERECO_DO_RADIO_A, "hci1": ENDERECO_DO_RADIO_B},
            "adaptadores": lambda: [_Adaptador("hci0", NO_RADIO_A),
                                    _Adaptador("hci1", NO_RADIO_B)],
        }
        fontes.update(mudanca)
        return mapa_das_portas.lugar_dos_controles(uniqs, **fontes)

    def test_o_cabo_responde_pelo_no_usb_e_o_radio_pelo_no_do_adaptador(self) -> None:
        achados = self._lugar([UNIQ_VERMELHO, UNIQ_BRANCO, UNIQ_ROXO])
        assert achados == {UNIQ_VERMELHO: NO_VERMELHO, UNIQ_BRANCO: NO_RADIO_A,
                           UNIQ_ROXO: NO_RADIO_A}

    def test_o_adaptador_sem_hci_conhecido_nao_chuta_o_primeiro(self) -> None:
        achados = self._lugar([UNIQ_BRANCO], enderecos=lambda: {"hci1": ENDERECO_DO_RADIO_B})
        assert achados == {}

    def test_sem_o_endereco_do_kernel_ninguem_do_radio_e_casado(self) -> None:
        achados = self._lugar([UNIQ_BRANCO], enderecos=lambda: None)
        assert achados == {}

    def test_o_endereco_casa_sem_olhar_caixa_nem_separador(self) -> None:
        achados = self._lugar([UNIQ_BRANCO],
                              enderecos=lambda: {"hci0": "AA-BB-CC-00-00-A1"})
        assert achados == {UNIQ_BRANCO: NO_RADIO_A}

    def test_uniq_vazio_nao_entra(self) -> None:
        assert self._lugar([""]) == {}


class TestAPaginaEOsCaminhosQueLeemAMesa:
    def test_o_painel_do_controle_nao_oferece_o_tipo(self) -> None:
        for pagina in ("mockup/moldes/mapa-das-portas.html", "mockup/mapa-das-portas.html"):
            texto = (RAIZ / pagina).read_text(encoding="utf-8")
            assert "if (!quem.controle) h += '<label class=\"campo\"><span>Tipo</span>" in texto, (
                f"{pagina}: o painel do controle voltou a oferecer o «Tipo»")

    def test_o_gesto_de_reexaminar_e_de_gravar_levam_a_mesa_do_contexto(self) -> None:
        ctx = SimpleNamespace(mesa=[VERMELHO])
        fontes = a12_mapa_das_portas._a_mesa_de(ctx)  # type: ignore[arg-type]
        assert fontes["os_controles"]() == [VERMELHO]
        assert a12_mapa_das_portas._a_mesa_de(None)["os_controles"]() == []

    def test_o_examinar_e_o_gravar_chegam_ao_arranjo_com_a_mesa(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        vistas: list[tuple[str, list[dict[str, Any]]]] = []

        def _guarda(nome: str) -> Any:
            def _fonte(**fontes: Any) -> dict[str, Any]:
                vistas.append((nome, fontes["os_controles"]()))
                return {"quando": "agora"}
            return _fonte

        monkeypatch.setattr(arranjo_desta_maquina, "reexaminar", _guarda("reexaminar"))
        monkeypatch.setattr(arranjo_desta_maquina, "depois_de_gravar", _guarda("gravou"))
        monkeypatch.setattr(a12_mapa_das_portas, "_o_rascunho_da_08_caducou", lambda: None)
        ctx = SimpleNamespace(mesa=[VERMELHO])
        a12_mapa_das_portas.reexaminar(ctx, {}, None)  # type: ignore[arg-type]
        a12_mapa_das_portas._gravou(SimpleNamespace(gravou=True), ctx)  # type: ignore[arg-type]
        assert vistas == [("reexaminar", [VERMELHO]), ("gravou", [VERMELHO])]



class TestOPilotoLevaAMesaAoMapa:
    """O piloto entrega o arranjo com a mesa viva; o mapa aberto antes da primeira mesa (a janela
    que nasce nele, como na volta do install) recebe o arranjo de novo quando a mesa chega, e a
    leitura velha que chega depois da nova não entra.

    MORDIDAS: sem a mesa na entrega os chips saem «Controle»; sem a segunda entrega o mapa que
    nasce aberto fica sem a cor; sem a leva a leitura vazia que chega por último apaga a cor.
    """

    @staticmethod
    def _piloto(monkeypatch: pytest.MonkeyPatch, *, segurar: bool = False) -> Any:
        from hefesto_dualsense4unix.interface import hefesto_vivo

        piloto = hefesto_vivo.Piloto.__new__(hefesto_vivo.Piloto)
        piloto.pagina = arranjo_desta_maquina.PAGINA
        piloto._mesa_de_agora = []
        piloto.lidas = []
        piloto.entregues = []
        piloto.fios = []

        def para_a_pagina(**fontes: Any) -> dict[str, Any]:
            mesa = fontes["os_controles"]()
            piloto.lidas.append(mesa)
            return {"mesa": mesa}

        def soltar(_nome: str, alvo: Any, *args: Any) -> None:
            piloto.fios.append(alvo) if segurar else alvo(*args)

        monkeypatch.setattr(arranjo_desta_maquina, "para_a_pagina", para_a_pagina)
        monkeypatch.setattr(hefesto_vivo.pacotes.fios, "soltar", soltar)
        monkeypatch.setattr(hefesto_vivo.GLib, "idle_add", lambda f, *a: f(*a))
        monkeypatch.setattr(piloto, "_entregar",
                            lambda pagina, dado, **_k: piloto.entregues.append(dado),
                            raising=False)
        return piloto

    def test_a_entrega_leva_a_mesa_de_agora(self, monkeypatch: pytest.MonkeyPatch) -> None:
        piloto = self._piloto(monkeypatch)
        piloto._mesa_de_agora = [VERMELHO, AZUL]
        piloto._entregar_o_arranjo()
        assert piloto.lidas == [[VERMELHO, AZUL]]
        assert piloto.entregues == [{"mesa": [VERMELHO, AZUL]}]

    def test_o_mapa_aberto_antes_da_mesa_recebe_o_arranjo_quando_a_mesa_chega(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        piloto = self._piloto(monkeypatch)
        piloto._entregar_o_arranjo()
        piloto._a_mesa_chegou_ao_mapa()
        assert piloto.lidas == [[]], "sem mesa ainda, nada se entrega de novo"
        piloto._mesa_de_agora = [VERMELHO, BRANCO]
        piloto._a_mesa_chegou_ao_mapa()
        piloto._a_mesa_chegou_ao_mapa()
        assert piloto.lidas == [[], [VERMELHO, BRANCO]]
        assert piloto.entregues[-1] == {"mesa": [VERMELHO, BRANCO]}

    def test_fora_do_mapa_a_mesa_que_chega_nao_entrega_nada(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        piloto = self._piloto(monkeypatch)
        piloto._entregar_o_arranjo()
        piloto.pagina = "08-conexoes.html"
        piloto._mesa_de_agora = [VERMELHO]
        piloto._a_mesa_chegou_ao_mapa()
        assert piloto.lidas == [[]]

    def test_a_leitura_velha_que_chega_depois_nao_entra(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        piloto = self._piloto(monkeypatch, segurar=True)
        piloto._entregar_o_arranjo()
        piloto._mesa_de_agora = [ROXO]
        piloto._a_mesa_chegou_ao_mapa()
        velha, nova = piloto.fios
        nova()
        velha()
        assert piloto.entregues == [{"mesa": [ROXO]}]
