from __future__ import annotations

import importlib.util
import fnmatch
import itertools
import os
import re
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import structlog

from hefesto_dualsense4unix.core.formas_do_endereco import formas_do_endereco
from hefesto_dualsense4unix.integrations import alto_falante_bt as af
from hefesto_dualsense4unix.integrations import endpoint_de_haptica as eh
from tests.unit import porta_de_mentira as porta
from tests.unit.apoio_a_haptica_chega_a_quem_entra_depois import (  # noqa: F401
    _P1,
    _P2,
    _P3,
    _P4,
    _chave,
    _Controle,
    _instancias,
    _Mesa,
    _no_cabo,
    mesa,
)

def _rabo_hex(uniq: str) -> str:
    digitos = "".join(ch for ch in uniq.lower() if ch in "0123456789abcdef")
    return digitos[-6:]


RAIZ = Path(__file__).resolve().parents[2]


def _o_no(m: _Mesa, uniq: str) -> dict[str, Any]:
    (no,) = m.servidor.do_nome(eh.nome_do_endpoint(uniq))
    return no


def _identidade(m: _Mesa, uniq: str) -> tuple[str, str, str]:
    no = _o_no(m, uniq)
    return (str(no["nome"]), str(no["mid"]), str(no["props"]["sysfs.path"]))


def test_renumerar_a_mesa_nao_troca_o_endpoint_a_ponte_nem_o_laco(
    mesa: _Mesa,
) -> None:
    p1 = _no_cabo(mesa, _P1, 1, "3-8", 28)
    p2, p3 = _Controle(_P2, "bt", "/dev/hidraw2"), _Controle(_P3, "bt", "/dev/hidraw3")
    mesa.assentos.update({_P2: 2, _P3: 3})
    mesa.servidor.jogo_em.update(eh.nome_do_endpoint(u) for u in (_P1, _P2, _P3))
    mesa.volta(p1, p2, p3)
    antes = _identidade(mesa, _P3)
    ponte_do_p3 = mesa.sub._pontes[_P3]
    assert mesa.sub._endpoint_da_ponte[_P3] == eh.nome_do_endpoint(_P3)
    ligacoes = list(mesa.lacos.ligacoes)
    mesa.assentos[_P3] = 2
    mesa.volta(p1, p3)
    mesa.volta(p1, p3)
    assert _identidade(mesa, _P3) == antes, "o endpoint do P3 mudou com o número"
    assert mesa.sub._pontes[_P3] is ponte_do_p3 and not ponte_do_p3.desceu, (
        "a ponte do P3 desceu porque o número andou"
    )
    assert mesa.sub._endpoint_da_ponte[_P3] == eh.nome_do_endpoint(_P3)
    assert mesa.lacos.ligacoes == ligacoes, "o laço do P1 se religou"
    assert mesa.servidor.quedas == [], "um nó caiu com o jogo aberto"
    assert eh.nome_do_endpoint(_P2) in mesa.servidor.nossos(), (
        "o nó do P2 sumiu debaixo do jogo"
    )


def test_o_aparelho_que_passa_do_cabo_ao_radio_fica_com_o_endpoint(
    mesa: _Mesa,
) -> None:
    mesa.servidor.jogo_em.add(eh.nome_do_endpoint(_P1))
    mesa.volta(_no_cabo(mesa, _P1, 1, "3-8", 28))
    antes = _identidade(mesa, _P1)
    assert _chave(_P1) in mesa.lacos.vivos
    mesa.volta(_Controle(_P1, "bt", "/dev/hidraw7"))
    assert _identidade(mesa, _P1) == antes
    assert _chave(_P1) not in mesa.lacos.vivos, "o laço do cabo ficou de pé no rádio"
    assert (eh.nome_do_endpoint(_P1), "haptica") in mesa.lidos
    assert mesa.servidor.quedas == []


_COM_FORMA = ("aa:bb:cc:12:34:56", "aa:bb:cc:ab:cd:ef", "02:fe:00:5e:a3:c9")


def _o_portao_das_formas() -> ModuleType:
    caminho = RAIZ / "scripts" / "check_endereco_de_radio.py"
    spec = importlib.util.spec_from_file_location("check_endereco_de_radio", caminho)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@pytest.mark.parametrize("uniq", _COM_FORMA)
def test_o_nome_do_endpoint_nao_carrega_pedaco_do_endereco(uniq: str) -> None:
    portao = _o_portao_das_formas()
    nome = eh.nome_do_endpoint(uniq)
    assert nome and all(agulha in nome for agulha in eh.AGULHAS), nome
    baixo = nome.lower()
    pedacos = formas_do_endereco(uniq)
    assert pedacos, "a régua ficou cega: o endereço de teste não tem forma"
    assert not [p for p in pedacos if p.lower() in baixo], nome
    assert _rabo_hex(uniq) not in baixo
    assert portao.acusa_no(nome) == []
    assert portao.acusa_serial(nome) == [] and portao.acusa_mac(nome) == []
    assert eh.nome_do_endpoint(uniq.upper().replace(":", "")) == nome


def test_quatro_aparelhos_quatro_nomes() -> None:
    nomes = {eh.nome_do_endpoint(u) for u in (_P1, _P2, _P3, _P4, *_COM_FORMA)}
    assert len(nomes) == 7 and "" not in nomes


class ServidorQueGuarda:
    def __init__(self) -> None:
        self.nos: dict[str, dict[str, str]] = {}
        self._id = 500

    def __call__(self, argv: list[str]) -> str | None:
        from tests.unit.apoio_a_haptica_chega_a_quem_entra_depois import _props_do_argumento

        a = list(argv)
        if a[:2] != ["pactl", "load-module"]:
            return ""
        nome = next(
            (x.split("=", 1)[1] for x in a if x.startswith(("sink_name=", "source_name="))), ""
        )
        self.nos[nome] = next(
            (
                _props_do_argumento(x)
                for x in a
                if x.startswith(("sink_properties=", "source_properties="))
            ),
            {},
        )
        self._id += 1
        return f"{self._id}\n"

    def lancar(self, argv: list[str]) -> object:
        from tests.unit.pactl_json_de_mentira import FilhoDeMentira, fonte_do_conf

        nome, _fifo, props = fonte_do_conf(argv[2])
        self.nos[nome] = props
        return FilhoDeMentira(argv)


_MESA = tuple(f"aa:bb:cc:00:00:2{i}" for i in range(1, 5))
_ASSENTOS = dict(zip(_MESA, (3, 1, 4, 2), strict=True))


@pytest.mark.parametrize("uniq", _MESA)
def test_os_tres_nos_do_controle_dizem_o_aparelho(
    uniq: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from hefesto_dualsense4unix.integrations import canal_do_microfone as canal
    from hefesto_dualsense4unix.integrations import dualsense_bt_audio as dba

    servidor = ServidorQueGuarda()
    monkeypatch.setattr(dba, "_NUMERADOR_DE_ASSENTO", _ASSENTOS.get)
    monkeypatch.setattr(dba, "_rodar", servidor)
    monkeypatch.setattr(dba, "_lancar_o_filho", servidor.lancar)
    monkeypatch.setattr(dba, "_ESPERA_PELA_FIFO_S", 0.0)
    monkeypatch.setattr(af, "_o_servidor_atende", lambda *_a, **_k: True)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(canal, "_DE_PE", {})

    assert af.SinkVirtualPipeWire(uniq=uniq, runner=servidor).iniciar()
    canal.abrir(uniq, dba.descricao_do_microfone(uniq))
    ancora = eh.ancora_da_interface(porta.dar_porta(uniq, 1))
    assert ancora is not None
    endpoint = eh.EndpointDeHaptica(uniq=uniq, ancora=ancora, runner=servidor)
    assert endpoint.iniciar()

    marca = eh.marca_do_aparelho(uniq)
    nos = {
        "alto-falante": af.nome_do_sink(uniq),
        "microfone": canal.nome_do_canal(uniq),
        "háptica": eh.nome_do_endpoint(uniq),
    }
    for papel, nome in nos.items():
        assert nome in servidor.nos, f"o nó do {papel} não foi publicado"
        props = servidor.nos[nome]
        assert props.get("hefesto.controle") == marca, (
            f"o nó do {papel} não diz o aparelho {marca}: {props}"
        )
        assert "hefesto.lugar" not in props, f"o nó do {papel} ainda diz o lugar"
        assert f" {_ASSENTOS[uniq]}" in props["device.description"], props
    assert servidor.nos[nos["alto-falante"]]["device.description"] == (
        af.descricao_do_alto_falante(uniq)
    )


def test_o_microfone_do_radio_pelo_caminho_de_volta_tambem_diz_o_aparelho(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from hefesto_dualsense4unix.integrations import canal_do_microfone as canal
    from hefesto_dualsense4unix.integrations import dualsense_bt_audio as dba

    servidor = ServidorQueGuarda()
    monkeypatch.setattr(dba, "_NUMERADOR_DE_ASSENTO", _ASSENTOS.get)
    monkeypatch.setattr(dba, "_rodar", servidor)
    monkeypatch.setattr(dba, "_lancar_o_filho", servidor.lancar)
    monkeypatch.setattr(dba, "_ESPERA_PELA_FIFO_S", 0.0)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(canal, "abrir", lambda *_a, **_k: None)

    class _SourceQuePublicaEPara(dba.SourceVirtualPipeWire):
        def iniciar(self) -> bool:
            super().iniciar()
            return False

    monkeypatch.setattr(dba, "SourceVirtualPipeWire", _SourceQuePublicaEPara)
    leitura, escrita = os.pipe()
    os.close(escrita)
    uniq = _MESA[2]
    no = dba.NoDualSenseBT(caminho="/dev/hidraw9", uniq=uniq, produto=0x0CE6)
    ponte = dba.PonteMicBluetooth(no, opener=lambda _c: leitura, decodificador=object())
    assert ponte.iniciar() is False
    nome = ponte._nome_source
    assert nome in servidor.nos, "o nó de reserva do microfone não foi publicado"
    assert servidor.nos[nome].get("hefesto.controle") == eh.marca_do_aparelho(uniq), (
        servidor.nos[nome]
    )


def test_tres_na_mesa_tres_blocos_no_registro(mesa: _Mesa) -> None:
    mesa.volta(
        _no_cabo(mesa, _P1, 1, "3-8", 28),
        _Controle(_P3, "bt", "/dev/hidraw3"),
        _Controle(_P4, "bt", "/dev/hidraw4"),
    )
    assert mesa.servidor.nossos() == sorted(eh.nome_do_endpoint(u) for u in (_P1, _P3, _P4))
    instancias = _instancias(mesa.registro())
    assert len(instancias) == 3, instancias
    ancoras = {_o_no(mesa, u)["props"]["sysfs.path"].split("/")[-2] for u in (_P1, _P3, _P4)}
    devnums = {
        int((mesa.sysfs / "bus" / "usb" / "devices" / a / "devnum").read_text()) for a in ancoras
    }
    assert instancias == {f"HEFESTOKS&003&{d:03d}&0" for d in devnums}


def _sem_registro(registros: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in registros if r["event"] == "haptica_aparelho_sem_registro_no_jogo"]


def test_quem_chega_com_o_jogo_aberto_e_dito_uma_vez(mesa: _Mesa) -> None:
    dois = [_Controle(_P1, "bt", "/dev/hidraw1"), _Controle(_P2, "bt", "/dev/hidraw2")]
    with structlog.testing.capture_logs() as antes_do_jogo:
        mesa.volta(*dois)
    assert _sem_registro(antes_do_jogo) == [], "sem partida, ninguém ficou sem registro"
    mesa.servidor.jogo_em.update(eh.nome_do_endpoint(u) for u in (_P1, _P2))
    mesa.sub._donos_da_volta = frozenset({"42"})
    quatro = _Controle(_P4, "bt", "/dev/hidraw4")
    with structlog.testing.capture_logs() as registros:
        mesa.volta(*dois, quatro)
        mesa.volta(*dois, quatro)
    linhas = _sem_registro(registros)
    assert len(linhas) == 1, linhas
    assert linhas[0]["controle"] == eh.marca_do_aparelho(_P4)
    assert eh.nome_do_endpoint(_P4) in mesa.servidor.nossos()
    mesa.sub._donos_da_volta = frozenset()
    mesa.volta(*dois)
    mesa.servidor.jogo_em.clear()
    mesa.volta(*dois)
    mesa.sub._donos_da_volta = frozenset({"43"})
    with structlog.testing.capture_logs() as de_novo:
        mesa.volta(*dois, quatro)
    assert len(_sem_registro(de_novo)) == 1, de_novo


def test_na_partida_a_haptica_espera_o_gadget_antes_do_no_sem_porta(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.integrations import pad_usb

    def _endpoint(uniq: str) -> Any:
        return mesa.sub._endpoints.get(eh.marca_do_aparelho(uniq))

    monkeypatch.setattr(pad_usb, "_INTERFACE_DO_APARELHO", {})
    relogio = [100.0]
    mesa.sub._relogio = lambda: relogio[0]
    mesa.sub._partida = relogio[0]
    mesa.assentos.update({_P2: 2, _P3: 3})
    p2, p3 = _Controle(_P2, "bt", "/dev/hidraw2"), _Controle(_P3, "usb", "/dev/hidraw3")

    relogio[0] = 100.2
    pad_usb.a_mesa_saiu()
    mesa.volta(p2, p3)
    for uniq in (_P2, _P3):
        assert _endpoint(uniq) is None, (
            f"o nó sem porta de {uniq} nasceu antes de o gadget da partida responder"
        )

    relogio[0] = 102.0
    interface = porta.dar_porta(_P2, 2)
    with structlog.testing.capture_logs() as registros:
        mesa.volta(p2, p3)
    assert _endpoint(_P2) is not None and not eh.e_sem_porta(_endpoint(_P2).ancora)
    assert _endpoint(_P3) is None
    assert not [r for r in registros if r.get("event") == "haptica_endpoint_reancorado"]

    relogio[0] = 100.0 + pad_usb.ESPERA_DA_PARTIDA_S + 0.1
    mesa.volta(p2, p3)
    assert _endpoint(_P3) is not None and eh.e_sem_porta(_endpoint(_P3).ancora), (
        "vencida a espera da partida sem gadget, o nó sem porta não nasceu"
    )
    assert _endpoint(_P2).ancora.declarado == interface


@pytest.mark.asyncio
async def test_a_partida_do_servico_marca_a_hora_da_espera(mesa: _Mesa) -> None:
    class _BastaError(Exception):
        pass

    def _para_aqui() -> None:
        raise _BastaError

    mesa.sub._relogio = lambda: 321.0
    mesa.sub._partida = None
    mesa.sub._thread = None
    mesa.sub._instalar_o_numerador = _para_aqui
    with pytest.raises(_BastaError):
        await mesa.sub.start(object())
    assert mesa.sub._partida == 321.0, "a partida do serviço não marcou a hora de que a espera do gadget parte"


_A_REGRA_DO_WIREPLUMBER = (
    Path(__file__).resolve().parents[2]
    / "assets" / "wireplumber" / "54-hefesto-dualsense-alto-falante-nunca-dorme.conf"
)


def _o_wireplumber_veste_a_placa(nome: str, props: dict[str, str]) -> dict[str, str]:
    texto = _A_REGRA_DO_WIREPLUMBER.read_text(encoding="utf-8")
    vestida = dict(props)
    for casa, poe in re.findall(
        r"matches\s*=\s*\[(.*?)\]\s*actions\s*=\s*\{\s*update-props\s*=\s*\{(.*?)\}",
        texto,
        re.S,
    ):
        padroes = re.findall(r'node\.name\s*=\s*"~([^"]+)"', casa)
        if any(re.search(padrao, nome) for padrao in padroes):
            for chave, valor in re.findall(r'^\s*([\w.-]+)\s*=\s*"?([^"\s]+)"?\s*$', poe, re.M):
                vestida[chave] = valor
    return vestida


def _a_placa_real_nasce(mesa: _Mesa, uniq: str, cartao: str) -> None:
    nome = mesa.placas[uniq]
    velho = mesa.servidor.sinks.pop(mesa.servidor.indice(nome))
    props = {**velho["props"], "alsa.card": cartao, "api.alsa.card": cartao}
    mesa.servidor.sinks[mesa.servidor._proximo()] = {
        **velho, "props": _o_wireplumber_veste_a_placa(nome, props),
    }


def _a_mesa_de_quatro(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch, cartoes: tuple[str, str] = ("0", "1")
) -> dict[str, _Controle]:
    from hefesto_dualsense4unix.integrations import dualsense_bt_audio as dba

    monkeypatch.setattr(dba, "_NUMERADOR_DE_ASSENTO", mesa.assentos.get)
    controles = {
        _P1: _no_cabo(mesa, _P1, 1, "3-8", 28),
        _P2: _Controle(_P2, "bt", "/dev/hidraw2"),
        _P3: _no_cabo(mesa, _P3, 3, "3-7", 29),
        _P4: _Controle(_P4, "bt", "/dev/hidraw4"),
    }
    for uniq, cartao in zip((_P1, _P3), cartoes, strict=True):
        _a_placa_real_nasce(mesa, uniq, cartao)
    mesa.assentos.update({_P2: 2, _P4: 4})
    return controles


def _o_que_caiu_e_nasceu(
    mesa: _Mesa, controles: dict[str, _Controle], presentes: list[str]
) -> tuple[set[str], set[str]]:
    mesa.servidor.cargas.clear()
    with structlog.testing.capture_logs() as registros:
        mesa.volta(*(controles[u] for u in presentes))
        mesa.volta(*(controles[u] for u in presentes))
    caidos = {
        str(r["controle"]) for r in registros if r["event"] == "haptica_endpoint_derrubado"
    }
    nomes = {eh.nome_do_endpoint(u): eh.marca_do_aparelho(u) for u in controles}
    return caidos, {nomes[n] for n in mesa.servidor.cargas if n in nomes}


def _o_primeiro_dualsense_do_ge(mesa: _Mesa) -> str:
    primeiro, vez = "", -1
    for _indice, no in sorted(mesa.servidor.sinks.items()):
        props = no["props"]
        if "Speaker__sink" not in no["nome"] or props.get("device.bus") != "usb":
            continue
        if props.get("device.vendor.id") != eh.VID_SONY:
            continue
        cartao = int(props.get("alsa.card") or props.get("api.alsa.card") or -1)
        if not primeiro or (cartao >= 0 and (vez < 0 or cartao < vez)):
            primeiro, vez = no["nome"], cartao
    return primeiro


def _o_primeiro_e_o_menor_assento(mesa: _Mesa, presentes: list[str]) -> None:
    menor = min(presentes, key=lambda u: mesa.assentos[u])
    assert _o_primeiro_dualsense_do_ge(mesa) == eh.nome_do_endpoint(menor), (
        f"com {presentes} na mesa, o jogo toma outro controle como o primeiro, não o {menor}"
    )


@pytest.mark.parametrize("cartoes", [("0", "1"), ("1", "0")])
@pytest.mark.parametrize("ordem", list(itertools.permutations((_P1, _P2, _P3, _P4))))
def test_quem_fica_no_lugar_nao_perde_o_no_e_o_jogo_ve_os_assentos_em_ordem(
    mesa: _Mesa, ordem: tuple[str, ...], cartoes: tuple[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    controles = _a_mesa_de_quatro(mesa, monkeypatch, cartoes)
    presentes: list[str] = []
    for uniq in ordem:
        ficam = {eh.marca_do_aparelho(u) for u in presentes}
        presentes.append(uniq)
        caidos, nasceram = _o_que_caiu_e_nasceu(mesa, controles, presentes)
        assert not caidos & ficam, f"a entrada de {uniq} derrubou {caidos & ficam}"
        assert nasceram == {eh.marca_do_aparelho(uniq)}, nasceram
        _o_primeiro_e_o_menor_assento(mesa, presentes)
    for uniq in ordem:
        ficam = {eh.marca_do_aparelho(u) for u in ordem if u != uniq}
        sem_ele = [u for u in ordem if u != uniq]
        caidos, nasceram = _o_que_caiu_e_nasceu(mesa, controles, sem_ele)
        assert caidos == {eh.marca_do_aparelho(uniq)} and not nasceram, (caidos, nasceram)
        _o_primeiro_e_o_menor_assento(mesa, sem_ele)
        caidos, nasceram = _o_que_caiu_e_nasceu(mesa, controles, list(ordem))
        assert not caidos & ficam, f"a volta de {uniq} derrubou {caidos & ficam}"
        assert nasceram == {eh.marca_do_aparelho(uniq)}, nasceram
        _o_primeiro_e_o_menor_assento(mesa, list(ordem))
    assert mesa.servidor.nossos() == sorted(eh.nome_do_endpoint(u) for u in ordem)


def test_quem_troca_de_lugar_de_verdade_renasce_sozinho_com_a_vez_nova(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    controles = _a_mesa_de_quatro(mesa, monkeypatch)
    presentes = [_P1, _P2, _P3, _P4]
    _o_que_caiu_e_nasceu(mesa, controles, presentes)
    mesa.assentos.update({_P1: 2, _P2: 1})
    caidos, nasceram = _o_que_caiu_e_nasceu(mesa, controles, presentes)
    assert not caidos, caidos
    assert nasceram == {eh.marca_do_aparelho(u) for u in (_P1, _P2)}, nasceram
    _o_primeiro_e_o_menor_assento(mesa, presentes)


@pytest.mark.parametrize("cartoes", [("0", "1"), ("1", "0"), ("1", "3")])
def test_a_placa_real_do_cabo_nunca_vence_nem_empata_com_o_assento(
    mesa: _Mesa, cartoes: tuple[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    controles = _a_mesa_de_quatro(mesa, monkeypatch, cartoes)
    sem_o_p1 = [_P2, _P3, _P4]
    _o_que_caiu_e_nasceu(mesa, controles, sem_o_p1)
    _o_primeiro_e_o_menor_assento(mesa, sem_o_p1)
    for uniq, cartao in zip((_P1, _P3), cartoes, strict=True):
        _a_placa_real_nasce(mesa, uniq, cartao)
    _o_primeiro_e_o_menor_assento(mesa, sem_o_p1)
    _o_que_caiu_e_nasceu(mesa, controles, [*sem_o_p1, _P1])
    _o_primeiro_e_o_menor_assento(mesa, [_P1, *sem_o_p1])
    for uniq, cartao in zip((_P1, _P3), cartoes, strict=True):
        _a_placa_real_nasce(mesa, uniq, cartao)
    _o_primeiro_e_o_menor_assento(mesa, [_P1, *sem_o_p1])


def test_o_assento_que_muda_espera_o_alto_falante_do_mesmo_aparelho_calar(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    controles = _a_mesa_de_quatro(mesa, monkeypatch)
    presentes = [_P1, _P2, _P3, _P4]
    _o_que_caiu_e_nasceu(mesa, controles, presentes)
    mesa.servidor.placa(af.nome_do_sink(_P1), "")
    mesa.servidor.jogo_em.add(af.nome_do_sink(_P1))
    mesa.assentos.update({_P1: 2, _P2: 1})
    caidos, nasceram = _o_que_caiu_e_nasceu(mesa, controles, presentes)
    assert not caidos, caidos
    assert nasceram == {eh.marca_do_aparelho(_P2)}, (
        f"o alto-falante do {_P1} tocava e o nó de vibração dele renasceu: {nasceram}"
    )
    mesa.servidor.jogo_em.discard(af.nome_do_sink(_P1))
    _caidos, nasceram = _o_que_caiu_e_nasceu(mesa, controles, presentes)
    assert nasceram == {eh.marca_do_aparelho(_P1)}, nasceram


def test_o_alto_falante_pergunta_a_vibracao_do_mesmo_aparelho(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    controles = _a_mesa_de_quatro(mesa, monkeypatch)
    mesa.volta(controles[_P1], controles[_P2])
    em_uso = mesa.sub._gerenciador_de_nos()._em_uso_por_controle
    assert em_uso is not None
    assert not em_uso(_P1)
    mesa.servidor.jogo_em.add(eh.nome_do_endpoint(_P1))
    assert em_uso(_P1), "a vibração do aparelho toca e o alto-falante dele renasceria"
    assert not em_uso(_P2)


def test_o_wireplumber_0_4_veste_a_placa_real_com_a_mesma_vez() -> None:
    placa = "alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Edge_Wireless_Controller-00.HiFi__Speaker__sink"
    vez = _o_wireplumber_veste_a_placa(placa, {"alsa.card": "0"})["alsa.card"]
    lua = _A_REGRA_DO_WIREPLUMBER.with_suffix(".lua").read_text(encoding="utf-8")
    bloco = re.search(
        r'"node\.name", "matches", "([^"]+)" \} \},\s*\},\s*apply_properties = \{\s*\["alsa\.card"\] = (\d+)',
        lua,
    )
    assert bloco is not None, "a forma Lua do WirePlumber 0.4 não veste a placa real"
    assert vez == bloco.group(2), (vez, bloco.group(2))
    assert fnmatch.fnmatchcase(placa, bloco.group(1))
    assert not fnmatch.fnmatchcase(eh.nome_do_endpoint(_P1).replace("alsa_output", "bluez_output"), bloco.group(1))
