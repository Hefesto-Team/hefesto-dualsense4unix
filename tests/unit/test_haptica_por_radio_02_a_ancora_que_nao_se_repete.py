from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar

import pytest

from hefesto_dualsense4unix.daemon.subsystems import alto_falante as mod
from hefesto_dualsense4unix.integrations import alto_falante_bt as af
from hefesto_dualsense4unix.integrations import endpoint_de_haptica as eh
from tests.unit import porta_de_mentira as porta

_A = "aa:bb:cc:00:00:01"
_B = "aa:bb:cc:00:00:02"
_C = "aa:bb:cc:00:00:03"
_D = "aa:bb:cc:00:00:04"
_MENOR, _MAIOR = sorted((_A, _B), key=eh.marca_do_aparelho)


def _ancora(i: int) -> eh.Ancora:
    ancora = eh.ancora_da_interface(porta.interface_da_porta(i + 1))
    assert ancora is not None
    return ancora


_QUATRO = [_ancora(i) for i in range(4)]
_A_QUINTA = _ancora(4)


class _Servidor:
    def __init__(self) -> None:
        self.modulos: dict[str, tuple[str, str]] = {}
        self.cargas: list[str] = []
        self.quedas: list[str] = []
        self.jogo_em: set[str] = set()
        self.som_de: set[str] = set()
        self._proximo = 500

    def por(self, uniq: str, ancora: eh.Ancora) -> str:
        self._proximo += 1
        self.modulos[str(self._proximo)] = (eh.nome_do_endpoint(uniq), ancora.declarado)
        return str(self._proximo)

    def caminho_de(self, uniq: str) -> list[str]:
        nome = eh.nome_do_endpoint(uniq)
        return [c for n, c in self.modulos.values() if n == nome]

    def __call__(self, argv: list[str]) -> str | None:
        if argv[:4] == ["pactl", "list", "short", "modules"]:
            return "\n".join(
                f"{mid}\tmodule-null-sink\tsink_name={nome} format=float32le "
                f'sink_properties="device.bus=usb sysfs.path={caminho} '
                f'priority.session=0 priority.driver={eh.PRIORIDADE_DO_RELOGIO}"\t'
                for mid, (nome, caminho) in self.modulos.items()
            )
        if argv[:2] == ["pactl", "load-module"]:
            nome = next(a.split("=", 1)[1] for a in argv if a.startswith("sink_name="))
            props = next(a for a in argv if a.startswith("sink_properties="))
            caminho = next(
                p.split("=", 1)[1] for p in props.split() if p.startswith("sysfs.path=")
            )
            self._proximo += 1
            self.modulos[str(self._proximo)] = (nome, caminho)
            self.cargas.append(nome)
            return f"{self._proximo}\n"
        if argv[:2] == ["pactl", "unload-module"]:
            self.modulos.pop(argv[2], None)
            self.quedas.append(argv[2])
            return ""
        if argv[:4] == ["pactl", "list", "short", "sinks"]:
            linhas = [
                f"{mid}\t{nome}\tPipeWire\tfloat32le 4ch 48000Hz\tRUNNING"
                for mid, (nome, _c) in self.modulos.items()
            ]
            linhas += [
                f"8{i}\t{nome}\tPipeWire\tfloat32le 2ch 48000Hz\tRUNNING"
                for i, nome in enumerate(sorted(self.som_de))
            ]
            return "\n".join(linhas)
        if argv[:4] == ["pactl", "list", "short", "sink-inputs"]:
            linhas = [
                f"9{mid}\t{mid}\t12\tprotocol-native.c\tfloat32le 4ch 48000Hz"
                for mid, (nome, _c) in self.modulos.items()
                if nome in self.jogo_em
            ]
            linhas += [
                f"98{i}\t8{i}\t12\tprotocol-native.c\tfloat32le 2ch 48000Hz"
                for i, nome in enumerate(sorted(self.som_de))
            ]
            return "\n".join(linhas)
        return None


class _PonteDeMentira:
    criadas: ClassVar[list[Any]] = []

    def __init__(self, **kw: Any) -> None:
        self.uniq = kw["uniq"]
        self.kw = kw
        self.desceu = False
        self.motivo = ""
        _PonteDeMentira.criadas.append(self)

    def subir(self) -> bool:
        return True

    def descer(self, **_: Any) -> bool:
        self.desceu = True
        return True

    def esta_de_pe(self) -> bool:
        return not self.desceu

    @property
    def leva(self) -> bool:
        leva = self.kw.get("leva_a_haptica", False)
        return bool(leva() if callable(leva) else leva)


@dataclass
class _Controle:
    uniq: str
    caminho: str = "/dev/hidraw9"
    transporte: str = "bluetooth"


@dataclass
class _Mesa:
    sub: Any
    servidor: _Servidor

    def a_porta_muda(self, uniq: str) -> None:
        porta.dar_porta(uniq, 5)

    def casar(self, *uniqs: str) -> None:
        for u in uniqs:
            nome = af.nome_do_sink(u)
            if nome:
                self.servidor.som_de.add(nome)
        self.sub._casar_as_pontes([_Controle(u) for u in uniqs])


@pytest.fixture
def mesa(monkeypatch: pytest.MonkeyPatch) -> _Mesa:
    from hefesto_dualsense4unix.integrations import hidraw_broker_client as broker

    _PonteDeMentira.criadas = []
    servidor = _Servidor()
    porta.dar_portas((_A, _B, _C, _D))
    monkeypatch.setattr(eh, "rodar_pactl", servidor)
    monkeypatch.setattr(af, "rodar_pactl", servidor)
    monkeypatch.setattr(
        af, "fonte_do_monitor_do_no", lambda no, **kw: ((lambda _n: b""), f"gravador:{no}", "")
    )
    monkeypatch.setattr(af, "PonteDeSomPorRadio", _PonteDeMentira)
    monkeypatch.setattr(broker, "abrir_hidraw", lambda no, **_: type("N", (), {"fd": 7})())
    monkeypatch.setattr(mod.AltoFalanteSubsystem, "_donos_dos_fluxos", lambda self: frozenset())
    monkeypatch.setattr(mod.AltoFalanteSubsystem, "_ha_jogo_aberto", lambda self: False)

    class _Ger:
        def reconciliar(self, *_a: Any, **_k: Any) -> None:
            return None

        def dormir(self, _s: float) -> bool:
            return False

        def parar(self) -> None:
            return None

    sub = mod.AltoFalanteSubsystem(gerenciador=_Ger(), fonte_de_controles=list)
    return _Mesa(sub=sub, servidor=servidor)


def test_quem_chega_depois_nao_herda_a_ancora_de_quem_estava(mesa: _Mesa) -> None:
    mesa.casar(_MAIOR)
    antes = mesa.servidor.caminho_de(_MAIOR)
    mesa.casar(_MENOR, _MAIOR)
    assert len(mesa.servidor.modulos) == 2
    caminhos = [c for _n, c in mesa.servidor.modulos.values()]
    assert len(set(caminhos)) == 2, f"dois nós com o mesmo ContainerId: {caminhos}"
    assert mesa.servidor.caminho_de(_MAIOR) == antes
    assert mesa.servidor.quedas == []


def test_a_queda_e_a_volta_em_outra_ordem_nao_repete(mesa: _Mesa) -> None:
    mesa.casar(_A, _B)
    mesa.casar()
    assert mesa.servidor.modulos == {}, "sem DualSense e sem jogo, os endpoints ficaram"
    mesa.casar(_MAIOR)
    antes = mesa.servidor.caminho_de(_MAIOR)
    quedas = len(mesa.servidor.quedas)
    mesa.casar(_MENOR, _MAIOR)
    caminhos = [c for _n, c in mesa.servidor.modulos.values()]
    assert len(caminhos) == 2
    assert len(set(caminhos)) == 2, caminhos
    assert mesa.servidor.caminho_de(_MAIOR) == antes
    assert len(mesa.servidor.quedas) == quedas, "a volta do menor derrubou o nó do maior"


def test_o_restart_com_os_nos_de_pe_nao_recarrega_nada(mesa: _Mesa) -> None:
    mesa.servidor.por(_A, _QUATRO[0])
    mesa.servidor.por(_B, _QUATRO[1])
    mesa.casar(_A, _B)
    assert mesa.servidor.cargas == [], "recarregou nó que estava de pé"
    assert mesa.servidor.quedas == []
    assert mesa.servidor.caminho_de(_A) == [_QUATRO[0].declarado]
    assert mesa.servidor.caminho_de(_B) == [_QUATRO[1].declarado]


def test_os_nos_que_o_defeito_deixou_repetidos_se_separam(mesa: _Mesa) -> None:
    mesa.servidor.por(_A, _QUATRO[0])
    mesa.servidor.por(_B, _QUATRO[0])
    mesa.casar(_A, _B)
    assert mesa.servidor.caminho_de(_A) == [_QUATRO[0].declarado]
    assert mesa.servidor.caminho_de(_B) == [_QUATRO[1].declarado]


def test_a_ancora_cujo_aparelho_saiu_e_trocada_fora_do_jogo(mesa: _Mesa) -> None:
    mesa.casar(_A)
    antes = mesa.servidor.caminho_de(_A)
    mesa.a_porta_muda(_A)
    mesa.casar(_A)
    depois = mesa.servidor.caminho_de(_A)
    assert depois == [_A_QUINTA.declarado] != antes


def test_com_o_jogo_tocando_a_ancora_nao_troca(mesa: _Mesa) -> None:
    mesa.casar(_A)
    antes = mesa.servidor.caminho_de(_A)
    mesa.servidor.jogo_em.add(eh.nome_do_endpoint(_A))
    mesa.casar(_A)
    mesa.a_porta_muda(_A)
    mesa.casar(_A)
    assert mesa.servidor.caminho_de(_A) == antes


def test_o_servidor_mudo_numa_volta_nao_reancora_quem_ja_estava(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa.casar(_MAIOR)
    antes = mesa.servidor.caminho_de(_MAIOR)
    servidor = mesa.servidor
    monkeypatch.setattr(
        eh,
        "rodar_pactl",
        lambda argv: None if argv[:4] == ["pactl", "list", "short", "modules"] else servidor(argv),
    )
    mesa.casar(_MENOR, _MAIOR)
    assert mesa.servidor.caminho_de(_MAIOR) == antes, "o nó do maior trocou de âncora"
    assert mesa.servidor.quedas == []
    caminhos = [c for _n, c in mesa.servidor.modulos.values()]
    assert len(set(caminhos)) == 2, caminhos


def test_o_endpoint_tirado_por_fora_sobe_de_novo_na_volta_seguinte(mesa: _Mesa) -> None:
    mesa.casar(_MENOR, _MAIOR)
    nome = eh.nome_do_endpoint(_MAIOR)
    (antigo,) = [m for m, (n, _c) in mesa.servidor.modulos.items() if n == nome]
    del mesa.servidor.modulos[antigo]
    mesa.casar(_MENOR, _MAIOR)
    depois = mesa.servidor.caminho_de(_MAIOR)
    assert len(depois) == 1, f"o endpoint não voltou, ou voltou duplicado: {depois}"
    assert len(mesa.servidor.caminho_de(_MENOR)) == 1


def _o_aparelho_da_ancora_sai(mesa: _Mesa, antes: list[str]) -> None:
    assert antes != [_A_QUINTA.declarado]
    mesa.a_porta_muda(_A)


def test_o_jogo_que_abre_na_mesma_volta_segura_o_no(mesa: _Mesa) -> None:
    mesa.casar(_A)
    antes = mesa.servidor.caminho_de(_A)
    mesa.servidor.jogo_em.add(eh.nome_do_endpoint(_A))
    _o_aparelho_da_ancora_sai(mesa, antes)
    mesa.casar(_A)
    assert mesa.servidor.caminho_de(_A) == antes, "o nó caiu com o jogo tocando nele"
    assert mesa.servidor.quedas == []


def test_a_fonte_da_haptica_que_nao_sobe_nao_derruba_o_no(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:

    def _fonte(no: str, **kw: Any) -> tuple[Any, Any, str]:
        if kw.get("canais") == af.CANAIS_DA_HAPTICA:
            return None, None, "sem_monitor"
        return (lambda _n: b""), f"gravador:{no}", ""

    monkeypatch.setattr(af, "fonte_do_monitor_do_no", _fonte)
    mesa.casar(_A)
    antes = mesa.servidor.caminho_de(_A)
    mesa.servidor.jogo_em.add(eh.nome_do_endpoint(_A))
    mesa.casar(_A)
    assert _PonteDeMentira.criadas[-1].kw.get("fonte_de_haptica") is None, (
        "sem a fonte da háptica, a ponte devia ter ficado só com o som"
    )
    _o_aparelho_da_ancora_sai(mesa, antes)
    mesa.casar(_A)
    assert mesa.servidor.caminho_de(_A) == antes, "o nó caiu com o jogo tocando nele"
    assert mesa.servidor.quedas == []


def test_o_controle_sem_ponte_nao_perde_o_no_com_o_jogo_aberto(mesa: _Mesa) -> None:
    sem_ponte = [_Controle(_A, caminho="")]
    mesa.sub._casar_as_pontes(sem_ponte)
    assert _PonteDeMentira.criadas == []
    antes = mesa.servidor.caminho_de(_A)
    assert len(antes) == 1
    mesa.servidor.jogo_em.add(eh.nome_do_endpoint(_A))
    _o_aparelho_da_ancora_sai(mesa, antes)
    mesa.sub._casar_as_pontes(sem_ponte)
    assert mesa.servidor.caminho_de(_A) == antes, "o nó caiu com o jogo tocando nele"
    assert mesa.servidor.quedas == []


def test_o_servidor_mudo_nao_e_ninguem_tocando(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa.casar(_A)
    antes = mesa.servidor.caminho_de(_A)
    mesa.servidor.jogo_em.add(eh.nome_do_endpoint(_A))
    _o_aparelho_da_ancora_sai(mesa, antes)
    with monkeypatch.context() as mudo:
        mudo.setattr(eh, "rodar_pactl", lambda _argv: None)
        mudo.setattr(af, "rodar_pactl", lambda _argv: None)
        mesa.casar(_A)
    assert mesa.servidor.caminho_de(_A) == antes, "o nó caiu na volta muda"
    assert mesa.servidor.quedas == []
    mesa.casar(_A)
    assert mesa.servidor.caminho_de(_A) == antes
    mesa.servidor.jogo_em.clear()
    mesa.casar(_A)
    mesa.casar(_A)
    assert mesa.servidor.caminho_de(_A) == [_A_QUINTA.declarado] != antes


def test_na_duvida_e_resposta_so_do_servidor_mudo() -> None:
    servidor = _Servidor()
    servidor.por(_A, _QUATRO[0])
    nome = eh.nome_do_endpoint(_A)
    assert af.sink_esta_tocando(nome, lambda _argv: None) is False
    assert af.sink_esta_tocando(nome, lambda _argv: None, na_duvida=True) is True
    assert af.sink_esta_tocando(nome, servidor, na_duvida=True) is False
    assert af.sink_esta_tocando(nome, lambda _argv: "", na_duvida=True) is False

    def _sem_resposta_das_entradas(argv: list[str]) -> str | None:
        return None if argv[:4] == ["pactl", "list", "short", "sink-inputs"] else servidor(argv)

    assert af.sink_esta_tocando(nome, _sem_resposta_das_entradas, na_duvida=True) is True


def test_o_leitor_do_monitor_nao_conta_como_jogo() -> None:
    servidor = _Servidor()
    servidor.por(_A, _QUATRO[0])
    assert af.sink_esta_tocando(eh.nome_do_endpoint(_A), servidor) is False
    servidor.jogo_em.add(eh.nome_do_endpoint(_A))
    assert af.sink_esta_tocando(eh.nome_do_endpoint(_A), servidor) is True


def test_o_stream_de_outro_sink_nao_e_deste() -> None:
    servidor = _Servidor()
    servidor.por(_A, _QUATRO[0])
    servidor.por(_B, _QUATRO[1])
    servidor.jogo_em.add(eh.nome_do_endpoint(_B))
    assert af.sink_esta_tocando(eh.nome_do_endpoint(_A), servidor) is False


def test_o_jogo_que_fecha_tira_a_haptica_do_fio_e_o_som_segue(mesa: _Mesa) -> None:
    mesa.casar(_A)
    assert _PonteDeMentira.criadas[-1].leva is False
    mesa.servidor.jogo_em.add(eh.nome_do_endpoint(_A))
    mesa.casar(_A)
    assert _PonteDeMentira.criadas[-1].leva is True
    mesa.servidor.jogo_em.clear()
    mesa.casar(_A)
    assert _PonteDeMentira.criadas[-1].leva is False, "a ponte ficou presa na háptica"
    assert _PonteDeMentira.criadas[-1].kw.get("fonte_de_haptica") is None, (
        "a ponte segue lendo o endpoint que o jogo fechou, e ele não se reancora"
    )
    assert _PonteDeMentira.criadas[-1].desceu is False, "o jogo fechado derrubou o som"
    assert len(_PonteDeMentira.criadas) == 3, "uma subida para ganhar a háptica, uma para soltá-la"
