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


def _so_o_radio_tem_porta(monkeypatch: pytest.MonkeyPatch, *no_radio: str) -> None:
    from hefesto_dualsense4unix.integrations import pad_usb

    monkeypatch.setattr(pad_usb, "_INTERFACE_DO_APARELHO", {})
    for uniq in no_radio:
        porta.dar_porta(uniq, int(uniq[-1]))


def _a_mesa_de_quatro(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch, cartoes: tuple[str, str] = ("0", "1")
) -> dict[str, _Controle]:
    from hefesto_dualsense4unix.integrations import dualsense_bt_audio as dba

    monkeypatch.setattr(dba, "_NUMERADOR_DE_ASSENTO", mesa.assentos.get)
    _so_o_radio_tem_porta(monkeypatch, _P2, _P4)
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


_PIDS_DA_SONY = {0x05C4, 0x09CC, 0x0CE6, 0x0DF2}


def _hexa(valor: object) -> int:
    try:
        return int(str(valor or "0"), 16)
    except ValueError:
        return 0


def _o_que_o_ge_ve(mesa: _Mesa) -> dict[str, str]:
    from hefesto_dualsense4unix.integrations import pad_usb

    vistos: list[dict[str, Any]] = []
    for _indice, no in sorted(mesa.servidor.sinks.items()):
        props, nome = no["props"], str(no["nome"])
        produto = _hexa(props.get("device.product.id"))
        if not (
            "Speaker__sink" in nome
            and props.get("device.bus") == "usb"
            and _hexa(props.get("device.vendor.id")) == 0x054C
            and produto in _PIDS_DA_SONY
        ):
            continue
        base = "edge" if produto == 0x0DF2 or "DualSense_Edge_Wireless" in nome else "dualsense"
        cartao = props.get("alsa.card", props.get("api.alsa.card"))
        este = {
            "nome": nome,
            "base": base,
            "caixa": pad_usb.usb_device_do_caminho(str(props.get("sysfs.path", ""))),
            "cartao": -1 if cartao is None else int(cartao),
        }

        def _o_mesmo(a: dict[str, Any], b: dict[str, Any]) -> bool:
            if a["caixa"] and b["caixa"]:
                return bool(a["caixa"] == b["caixa"])
            return bool(a["nome"] == b["nome"])

        irmaos = [o for o in vistos if o["base"] == base]
        mesmo = next((o for o in irmaos if _o_mesmo(este, o)), None)
        canonico = next(
            (o for o in irmaos if o["id"] == base and not _o_mesmo(este, o)), None
        )
        if mesmo is not None:
            este["id"] = mesmo["id"]
        elif canonico is not None and este["cartao"] >= 0 and (
            canonico["cartao"] < 0 or este["cartao"] < canonico["cartao"]
        ):
            canonico["id"] = f"{base}#{canonico['caixa'] or canonico['nome']}"
            este["id"] = base
        elif irmaos:
            este["id"] = f"{base}#{este['caixa'] or este['nome']}"
        else:
            este["id"] = base
        vistos.append(este)
    return {o["nome"]: o["id"] for o in vistos}


def _o_primeiro_dualsense_do_ge(mesa: _Mesa, base: str = "dualsense") -> list[str]:
    return sorted(nome for nome, ident in _o_que_o_ge_ve(mesa).items() if ident == base)


def _o_primeiro_e_o_menor_assento(mesa: _Mesa, presentes: list[str]) -> None:
    menor = min(presentes, key=lambda u: mesa.assentos[u])
    assert _o_primeiro_dualsense_do_ge(mesa) == [eh.nome_do_endpoint(menor)], (
        f"com {presentes} na mesa, o jogo toma {_o_primeiro_dualsense_do_ge(mesa)} "
        f"como o primeiro DualSense, não o nó do {menor}"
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
    marca = _o_wireplumber_veste_a_placa(placa, {})["device.vendor.id"]
    assert _hexa(marca) != 0x054C, "a placa real segue com a marca da Sony no jogo"
    assert f'["device.vendor.id"] = "{marca}"' in lua, "a forma Lua não tira a marca da Sony"
    assert fnmatch.fnmatchcase(placa, bloco.group(1))
    assert not fnmatch.fnmatchcase(eh.nome_do_endpoint(_P1).replace("alsa_output", "bluez_output"), bloco.group(1))


@pytest.mark.parametrize("cartao", ["0", "3"])
@pytest.mark.parametrize("primeiro_a_ligar", [_P1, _P2, _P4])
def test_o_cabo_sem_porta_e_o_primeiro_dualsense_que_o_jogo_ve(
    mesa: _Mesa, cartao: str, primeiro_a_ligar: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.integrations import dualsense_bt_audio as dba

    monkeypatch.setattr(dba, "_NUMERADOR_DE_ASSENTO", mesa.assentos.get)
    _so_o_radio_tem_porta(monkeypatch, _P2, _P3, _P4)
    controles = {_P1: _no_cabo(mesa, _P1, 1, "3-8", 28)}
    controles.update({u: _Controle(u, "bt", f"/dev/hidraw{u[-1]}") for u in (_P2, _P3, _P4)})
    mesa.assentos.update({_P2: 2, _P3: 3, _P4: 4})
    ordem = [primeiro_a_ligar, *[u for u in controles if u != primeiro_a_ligar]]
    for n in range(1, 5):
        _o_que_caiu_e_nasceu(mesa, controles, ordem[:n])
    _a_placa_real_nasce(mesa, _P1, cartao)
    assert _o_primeiro_dualsense_do_ge(mesa) == [eh.nome_do_endpoint(_P1)], (
        f"o jogo toma {_o_que_o_ge_ve(mesa)} e o P1 no cabo fica de fora"
    )
    no = _o_no(mesa, _P1)["props"]
    assert no["sysfs.path"] == "/devices/pci0000:00/usb3/3-8/3-8:1.3", no
    assert no.get("device.vendor.id") == eh.VID_SONY and no.get("api.alsa.card") == "0", no
    assert mesa.placas[_P1] not in _o_que_o_ge_ve(mesa), "a placa real do cabo segue na disputa"
    assert mesa.lacos.vivos[_chave(_P1)]["destino"], "o laço do cabo não toca a placa real"


def test_o_edge_no_cabo_e_o_edge_que_o_jogo_ve_e_o_dualsense_segue_o_assento(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.integrations import dualsense_bt_audio as dba
    from tests.unit.apoio_a_haptica_chega_a_quem_entra_depois import (
        _aparelho,
        _caminho_da_placa,
        _hidraw_do_cabo,
    )

    monkeypatch.setattr(dba, "_NUMERADOR_DE_ASSENTO", mesa.assentos.get)
    _so_o_radio_tem_porta(monkeypatch, _P2, _P3)
    _aparelho(mesa.sysfs, "3-8", vid="054c", pid="0df2", devnum=28, placa=True)
    _hidraw_do_cabo(mesa.sysfs, _P1, "3-8", pid="0df2")
    placa = (
        "alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Edge_Wireless_Controller"
        "-00.HiFi__Speaker__sink"
    )
    mesa.servidor.placa(placa, _caminho_da_placa("3-8"))
    mesa.placas[_P1] = placa
    mesa.assentos.update({_P1: 1, _P2: 2, _P3: 3})
    controles = {
        _P1: _Controle(_P1, "usb"),
        _P2: _Controle(_P2, "bt", "/dev/hidraw2"),
        _P3: _Controle(_P3, "bt", "/dev/hidraw3"),
    }
    _o_que_caiu_e_nasceu(mesa, controles, [_P3, _P1, _P2])
    _a_placa_real_nasce(mesa, _P1, "0")
    assert _o_no(mesa, _P1)["props"].get("device.product.id") == "0df2"
    assert _o_primeiro_dualsense_do_ge(mesa, "edge") == [eh.nome_do_endpoint(_P1)]
    assert _o_primeiro_dualsense_do_ge(mesa) == [eh.nome_do_endpoint(_P2)]


@pytest.mark.parametrize("cabo_com_pad", [True, False])
def test_o_registro_do_wine_guarda_o_cabo_com_o_no_que_o_serve(
    mesa: _Mesa, cabo_com_pad: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    if not cabo_com_pad:
        _so_o_radio_tem_porta(monkeypatch, _P3)
    mesa.volta(_no_cabo(mesa, _P1, 1, "3-8", 28), _Controle(_P3, "bt", "/dev/hidraw3"))
    assert _chave(_P1) in mesa.lacos.vivos
    instancias = _instancias(mesa.registro())
    caixa = _o_no(mesa, _P1)["props"]["sysfs.path"].split("/")[-2]
    devnum = int((mesa.sysfs / "bus" / "usb" / "devices" / caixa / "devnum").read_text())
    assert f"HEFESTOKS&003&{devnum:03d}&0" in instancias, instancias
    assert ("HEFESTOKS&003&028&0" in instancias) is not cabo_com_pad, instancias
    assert len(instancias) == 2, instancias


def test_a_placa_do_controle_no_cabo_nunca_e_o_no_de_vibracao(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.integrations import porta_do_som, usb_pai

    nosso = eh.nome_do_endpoint(_P1)
    real = "alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_Controller-00.2.HiFi__Speaker__sink"
    caixa = "/sys/devices/pci0000:00/usb3/3-8"
    no_ar = {nosso: "/devices/pci0000:00/usb3/3-8/3-8:1.3"}

    def _pactl(argv: list[str]) -> str:
        return "".join(f"{i}\t{n}\tPipeWire\tfloat32le 4ch 48000Hz\tIDLE\n" for i, n in enumerate(no_ar))

    monkeypatch.setattr(porta_do_som, "sysfs_por_no", lambda _t, _l: dict(no_ar))
    monkeypatch.setattr(usb_pai, "usb_pai_por_uniq", lambda us: {u: caixa for u in us})
    monkeypatch.setattr(usb_pai, "usb_pai_por_no", lambda m: {n: caixa for n in m})
    assert af.sink_do_controle(_P1, [_P1, _P2], runner=_pactl) == "", (
        "sem a placa real no ar, o som do cabo iria para o nó de vibração"
    )
    no_ar[real] = "/devices/pci0000:00/usb3/3-8/3-8:1.0/sound/card3"
    assert af.sink_do_controle(_P1, [_P1, _P2], runner=_pactl) == real


def test_a_ancora_do_cabo_e_o_hid_usb_do_proprio_aparelho_e_nunca_o_do_radio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.integrations import usb_pai
    from tests.unit.apoio_a_haptica_chega_a_quem_entra_depois import (
        _aparelho,
        _hidraw_do_cabo,
    )

    sysfs = tmp_path / "sys"
    classe = sysfs / "class" / "hidraw"
    classe.mkdir(parents=True)
    monkeypatch.setattr(usb_pai, "RAIZ_HIDRAW", str(classe))
    dongle = _aparelho(sysfs, "1-4", vid="8087", pid="0033", devnum=3)
    hid_bt = dongle / "1-4:1.0" / "bluetooth" / "hci0" / "hci0:256" / "0005:054C:0CE6.0009"
    hid_bt.mkdir(parents=True)
    (hid_bt / "uevent").write_text(f"HID_ID=0005:0000054C:00000CE6\nHID_UNIQ={_P1}\n")
    (classe / "hidraw3").mkdir()
    (classe / "hidraw3" / "device").symlink_to(hid_bt)
    assert eh.ancora_do_cabo(_P1) is None, "o controle no rádio ganhou a âncora do adaptador"
    _aparelho(sysfs, "3-8", vid="054c", pid="0ce6", devnum=28, placa=True)
    _hidraw_do_cabo(sysfs, _P1, "3-8")
    ancora = eh.ancora_do_cabo(_P1)
    assert ancora is not None, "o cabo ligado depois não foi visto"
    assert ancora.declarado == "/devices/pci0000:00/usb3/3-8/3-8:1.3"
    assert ancora.produto == "0ce6"


@pytest.mark.parametrize("ordem", list(itertools.permutations(range(4)))[::5])
def test_dois_cabos_e_dois_radios_cada_cabo_no_seu_no_e_o_p1_e_o_primeiro(
    mesa: _Mesa, ordem: tuple[int, ...], monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.integrations import dualsense_bt_audio as dba

    monkeypatch.setattr(dba, "_NUMERADOR_DE_ASSENTO", mesa.assentos.get)
    _so_o_radio_tem_porta(monkeypatch, _P3, _P4)
    controles = {
        _P1: _no_cabo(mesa, _P1, 1, "3-8", 28),
        _P2: _no_cabo(mesa, _P2, 2, "3-7", 27),
        _P3: _Controle(_P3, "bt", "/dev/hidraw3"),
        _P4: _Controle(_P4, "bt", "/dev/hidraw4"),
    }
    mesa.assentos.update({_P3: 3, _P4: 4})
    uniqs = [list(controles)[i] for i in ordem]
    for n in range(1, 5):
        _o_que_caiu_e_nasceu(mesa, controles, uniqs[:n])
    _a_placa_real_nasce(mesa, _P1, "3")
    _a_placa_real_nasce(mesa, _P2, "1")
    vistos = _o_que_o_ge_ve(mesa)
    assert _o_primeiro_dualsense_do_ge(mesa) == [eh.nome_do_endpoint(_P1)], vistos
    assert mesa.placas[_P1] not in vistos and mesa.placas[_P2] not in vistos, vistos
    assert _o_no(mesa, _P1)["props"]["sysfs.path"] == "/devices/pci0000:00/usb3/3-8/3-8:1.3"
    assert _o_no(mesa, _P2)["props"]["sysfs.path"] == "/devices/pci0000:00/usb3/3-7/3-7:1.3"
    destinos = {u: mesa.lacos.vivos[_chave(u)]["destino"] for u in (_P1, _P2)}
    assert destinos[_P1] and destinos[_P2] and destinos[_P1] != destinos[_P2], destinos


def test_o_cabo_que_sai_e_volta_nao_derruba_quem_ficou_e_volta_a_ser_o_primeiro(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.integrations import dualsense_bt_audio as dba

    monkeypatch.setattr(dba, "_NUMERADOR_DE_ASSENTO", mesa.assentos.get)
    _so_o_radio_tem_porta(monkeypatch, _P2, _P3)
    controles = {
        _P1: _no_cabo(mesa, _P1, 1, "3-8", 28),
        _P2: _Controle(_P2, "bt", "/dev/hidraw2"),
        _P3: _Controle(_P3, "bt", "/dev/hidraw3"),
    }
    mesa.assentos.update({_P2: 2, _P3: 3})
    _o_que_caiu_e_nasceu(mesa, controles, [_P1, _P2, _P3])
    caidos, nascidos = _o_que_caiu_e_nasceu(mesa, controles, [_P2, _P3])
    assert caidos <= {eh.marca_do_aparelho(_P1)} and not nascidos, (caidos, nascidos)
    caidos, nascidos = _o_que_caiu_e_nasceu(mesa, controles, [_P1, _P2, _P3])
    assert not caidos and nascidos <= {eh.marca_do_aparelho(_P1)}, (caidos, nascidos)
    _a_placa_real_nasce(mesa, _P1, "0")
    assert _o_primeiro_dualsense_do_ge(mesa) == [eh.nome_do_endpoint(_P1)], _o_que_o_ge_ve(mesa)


def test_o_cabo_que_troca_de_porta_com_o_mesmo_hidraw_ancora_na_porta_nova(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    import shutil

    from tests.unit.apoio_a_haptica_chega_a_quem_entra_depois import _aparelho

    _so_o_radio_tem_porta(monkeypatch)
    p1 = _no_cabo(mesa, _P1, 1, "3-8", 28)
    mesa.volta(p1)
    assert _o_no(mesa, _P1)["props"]["sysfs.path"] == "/devices/pci0000:00/usb3/3-8/3-8:1.3"
    (no,) = list((mesa.sysfs / "class" / "hidraw").iterdir())
    (no / "device").unlink()
    shutil.rmtree(mesa.sysfs / "devices" / "pci0000:00" / "usb3" / "3-8")
    (mesa.sysfs / "bus" / "usb" / "devices" / "3-8").unlink()
    hid = _aparelho(mesa.sysfs, "3-5", vid="054c", pid="0ce6", devnum=31, placa=True)
    hid = hid / "3-5:1.3" / "0003:054C:0CE6.0099"
    hid.mkdir(parents=True)
    (hid / "uevent").write_text(
        f"HID_ID=0003:0000054C:00000CE6\nHID_UNIQ={_P1}\nHID_PHYS=usb-0000:00:14.0-3-5/input3\n",
        encoding="utf-8",
    )
    (no / "device").symlink_to(hid)
    ancora = eh.ancora_do_cabo(_P1)
    assert ancora is not None and ancora.declarado == "/devices/pci0000:00/usb3/3-5/3-5:1.3", (
        "o cabo religado noutra porta com o mesmo hidraw segue ancorado na porta que já não existe"
    )


def _o_que_o_servidor_ouviu(mesa: _Mesa, monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    ouvidos: list[list[str]] = []
    original = type(mesa.servidor).__call__

    def _ouvir(servidor: Any, argv: list[str]) -> str | None:
        ouvidos.append(list(argv))
        return original(servidor, argv)

    monkeypatch.setattr(type(mesa.servidor), "__call__", _ouvir)
    return ouvidos


def _quando(ouvidos: list[list[str]], *prefixo: str) -> list[int]:
    return [i for i, a in enumerate(ouvidos) if tuple(a[: len(prefixo)]) == prefixo]


def test_a_troca_na_tela_com_jogo_aberto_renasce_so_os_trocados_e_o_jogo_segue_o_numero(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    controles = _a_mesa_de_quatro(mesa, monkeypatch)
    presentes = [_P1, _P2, _P3, _P4]
    _o_que_caiu_e_nasceu(mesa, controles, presentes)
    no_do_p1, no_do_p2 = eh.nome_do_endpoint(_P1), eh.nome_do_endpoint(_P2)
    mesa.servidor.jogo_em.update({no_do_p1, eh.nome_do_endpoint(_P3)})
    fluxo_do_jogo = f"9{mesa.servidor.indice(no_do_p1)}"
    modulo_do_p1 = mesa.sub._endpoints[eh.marca_do_aparelho(_P1)].module_id
    ouvidos = _o_que_o_servidor_ouviu(mesa, monkeypatch)

    mesa.assentos.update({_P1: 2, _P2: 1})
    mesa.sub.a_tela_trocou([_P1, _P2])
    caidos, nasceram = _o_que_caiu_e_nasceu(mesa, controles, presentes)

    assert not caidos, caidos
    assert nasceram == {eh.marca_do_aparelho(_P1), eh.marca_do_aparelho(_P2)}, nasceram
    calou = _quando(ouvidos, "pactl", "set-sink-volume", no_do_p1, "0%")
    mudo = _quando(ouvidos, "pactl", "set-sink-input-mute", fluxo_do_jogo, "1")
    caiu = _quando(ouvidos, "pactl", "unload-module", str(modulo_do_p1))
    foi = _quando(ouvidos, "pactl", "move-sink-input", fluxo_do_jogo, no_do_p2)
    voltou_o_som = _quando(ouvidos, "pactl", "set-sink-input-mute", fluxo_do_jogo, "0")
    assert calou and mudo and caiu, "o nó caiu sem calar antes: daria estalo"
    assert max(calou) < min(caiu) and max(mudo) < min(caiu), ouvidos
    assert foi and voltou_o_som and min(foi) < min(voltou_o_som), (
        "a vibração do jogo não seguiu o número 1 até o controle que a tela diz")
    tocados = {a[2] for a in ouvidos if a[:2] == ["pactl", "set-sink-volume"]}
    assert tocados <= {no_do_p1, no_do_p2}, f"mexeu no volume de quem não trocou: {tocados}"


def test_sem_o_gesto_da_tela_o_jogo_aberto_segura_o_no_de_todos(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    controles = _a_mesa_de_quatro(mesa, monkeypatch)
    presentes = [_P1, _P2, _P3, _P4]
    _o_que_caiu_e_nasceu(mesa, controles, presentes)
    mesa.servidor.jogo_em.update(eh.nome_do_endpoint(u) for u in presentes)
    ouvidos = _o_que_o_servidor_ouviu(mesa, monkeypatch)

    mesa.assentos.update({_P1: 2, _P2: 1})
    caidos, nasceram = _o_que_caiu_e_nasceu(mesa, controles, presentes)

    assert not caidos and not nasceram, (caidos, nasceram)
    assert not _quando(ouvidos, "pactl", "move-sink-input"), ouvidos
    assert not _quando(ouvidos, "pactl", "set-sink-input-mute"), ouvidos


def test_a_troca_vencida_nao_renasce_com_o_jogo_aberto(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import alto_falante as sub_af

    controles = _a_mesa_de_quatro(mesa, monkeypatch)
    presentes = [_P1, _P2, _P3, _P4]
    _o_que_caiu_e_nasceu(mesa, controles, presentes)
    mesa.servidor.jogo_em.update(eh.nome_do_endpoint(u) for u in presentes)
    agora = [1000.0]
    mesa.sub._relogio = lambda: agora[0]
    mesa.sub.a_tela_trocou([_P1, _P2])
    agora[0] += sub_af.PRAZO_DA_TROCA_PELA_TELA_S + 1

    mesa.assentos.update({_P1: 2, _P2: 1})
    caidos, nasceram = _o_que_caiu_e_nasceu(mesa, controles, presentes)

    assert not caidos and not nasceram, (caidos, nasceram)


def test_a_troca_na_tela_nao_leva_junto_quem_mudou_de_numero_sem_o_gesto(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    controles = _a_mesa_de_quatro(mesa, monkeypatch)
    presentes = [_P1, _P2, _P3, _P4]
    _o_que_caiu_e_nasceu(mesa, controles, presentes)
    mesa.servidor.jogo_em.update(eh.nome_do_endpoint(u) for u in presentes)

    mesa.assentos.update({_P1: 2, _P2: 1, _P3: 4, _P4: 3})
    mesa.sub.a_tela_trocou([_P1, _P2])
    caidos, nasceram = _o_que_caiu_e_nasceu(mesa, controles, presentes)

    assert not caidos, caidos
    assert nasceram == {eh.marca_do_aparelho(_P1), eh.marca_do_aparelho(_P2)}, (
        f"o gesto da tela renasceu quem o jogo segura sem ter sido trocado: {nasceram}")



def _a_mesa_que_o_jogo_le(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch, nativo: list[bool]
) -> dict[str, _Controle]:
    from hefesto_dualsense4unix.daemon.subsystems import alto_falante as mod
    from hefesto_dualsense4unix.integrations import dualsense_bt_audio as dba
    from hefesto_dualsense4unix.integrations import pad_usb

    monkeypatch.setattr(dba, "_NUMERADOR_DE_ASSENTO", mesa.assentos.get)
    monkeypatch.setattr(mod.AltoFalanteSubsystem, "_o_jogo_manda_nos_motores", lambda _s: nativo[0])
    monkeypatch.setattr(pad_usb, "_INTERFACE_DO_APARELHO", {})
    controles = {
        _P1: _no_cabo(mesa, _P1, 1, "3-8", 28),
        _P2: _Controle(_P2, "bt", "/dev/hidraw2"),
        _P3: _no_cabo(mesa, _P3, 3, "3-7", 29),
        _P4: _Controle(_P4, "bt", "/dev/hidraw4"),
    }
    mesa.assentos.update({_P2: 2, _P4: 4})
    return controles


_O_CABO_DE = {_P1: "/devices/pci0000:00/usb3/3-8/3-8:1.3", _P3: "/devices/pci0000:00/usb3/3-7/3-7:1.3"}


@pytest.mark.parametrize("ordem", list(itertools.permutations((_P1, _P2, _P3, _P4)))[::3])
def test_o_no_de_vibracao_declara_o_usb_do_pad_que_o_jogo_le_no_cabo_e_no_radio(
    mesa: _Mesa, ordem: tuple[str, ...], monkeypatch: pytest.MonkeyPatch
) -> None:
    nativo = [False]
    controles = _a_mesa_que_o_jogo_le(mesa, monkeypatch, nativo)
    portas: dict[str, str] = {}
    for n, uniq in enumerate(ordem, start=1):
        portas[uniq] = porta.dar_porta(uniq, n)
        _o_que_caiu_e_nasceu(mesa, controles, list(ordem[:n]))
    for uniq in ordem:
        assert _o_no(mesa, uniq)["props"]["sysfs.path"] == portas[uniq], (
            f"com a emulação ligada, o nó de {uniq} não declara o USB do pad que o jogo lê"
        )
    caidos, nascidos = _o_que_caiu_e_nasceu(mesa, controles, list(ordem))
    assert not caidos and not nascidos, (caidos, nascidos)

    nativo[0] = True
    _o_que_caiu_e_nasceu(mesa, controles, list(ordem))
    for uniq in ordem:
        esperado = _O_CABO_DE.get(uniq, portas[uniq])
        assert _o_no(mesa, uniq)["props"]["sysfs.path"] == esperado, (
            f"no modo nativo o nó de {uniq} não segue o aparelho que o jogo lê"
        )
    nativo[0] = False
    caidos, nascidos = _o_que_caiu_e_nasceu(mesa, controles, list(ordem))
    assert nascidos == {eh.marca_do_aparelho(u) for u in _O_CABO_DE}, nascidos
    assert all(_o_no(mesa, u)["props"]["sysfs.path"] == portas[u] for u in ordem)


def test_o_no_do_cabo_acompanha_o_pad_que_cai_volta_e_troca_de_porta(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.integrations import pad_usb

    controles = _a_mesa_que_o_jogo_le(mesa, monkeypatch, [False])
    porta.dar_porta(_P2, 2)
    primeira = porta.dar_porta(_P1, 1)
    presentes = [_P1, _P2]
    _o_que_caiu_e_nasceu(mesa, controles, presentes)
    assert _o_no(mesa, _P1)["props"]["sysfs.path"] == primeira

    pad_usb.esquecer_gadget(_P1, primeira)
    caidos, _ = _o_que_caiu_e_nasceu(mesa, controles, presentes)
    assert _o_no(mesa, _P1)["props"]["sysfs.path"] == _O_CABO_DE[_P1], (
        "o pad sem porta não ficou como antes, declarado no cabo"
    )
    assert eh.marca_do_aparelho(_P2) not in caidos

    nova = porta.dar_porta(_P1, 4)
    caidos, nascidos = _o_que_caiu_e_nasceu(mesa, controles, presentes)
    assert _o_no(mesa, _P1)["props"]["sysfs.path"] == nova, (
        "o pad que voltou noutra porta não levou o nó junto"
    )
    assert caidos <= {eh.marca_do_aparelho(_P1)} and nascidos == {eh.marca_do_aparelho(_P1)}
    assert _o_no(mesa, _P2)["props"]["sysfs.path"] == porta.interface_da_porta(2)


def test_o_modo_nativo_de_uma_volta_nao_fica_preso_na_ancora_de_quem_pergunta_depois(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    controles = _a_mesa_que_o_jogo_le(mesa, monkeypatch, [True])
    do_pad = porta.dar_porta(_P1, 1)
    _o_que_caiu_e_nasceu(mesa, controles, [_P1])
    assert _o_no(mesa, _P1)["props"]["sysfs.path"] == _O_CABO_DE[_P1]
    propria = eh.ancora_propria(_P1)
    assert propria is not None and propria.declarado == do_pad, (
        "o modo nativo de uma volta vazou para quem pergunta a âncora depois dela"
    )
    no_cabo = eh.ancora_propria(_P1, nativo=True)
    assert no_cabo is not None and no_cabo.declarado == _O_CABO_DE[_P1]
    assert eh.a_porta_e_dele(_P1, propria) and eh.a_porta_e_dele(_P1, no_cabo)
    assert not eh.a_porta_e_dele(_P3, no_cabo)
