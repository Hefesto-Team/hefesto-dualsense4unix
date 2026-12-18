from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.subsystems import alto_falante as mod
from hefesto_dualsense4unix.daemon.subsystems import governador_do_radio as gov
from hefesto_dualsense4unix.integrations import alto_falante_bt as af
from hefesto_dualsense4unix.integrations import ar_do_adaptador as ar
from hefesto_dualsense4unix.integrations import radio_da_mesa as rm

ADAPTADOR_A = "aa:bb:cc:00:00:0a"
ADAPTADOR_B = "aa:bb:cc:00:00:0b"
ADAPTADOR_C = "aa:bb:cc:00:00:0c"
CONTROLES = tuple(f"02:fe:00:00:00:{i:02x}" for i in range(1, 8))
TECLADO = "02:fe:00:00:00:71"
FONES = tuple(f"02:fe:00:00:00:{i:02x}" for i in range(0x81, 0x84))

JANELAS = 3 * rm.JANELAS_ABAIXO_DO_PISO_PARA_CORRIGIR
ESCRITAS_POR_JANELA = 24


class _Relogio:
    def __init__(self) -> None:
        self.agora = 1000.0

    def __call__(self) -> float:
        return self.agora


class _Medidor:

    def __init__(self, enlaces: dict[str, list[str]], entrada_por_s: float = 375.0) -> None:
        self.enlaces = enlaces
        self.entrada_por_s = entrada_por_s

    def amostrar(self) -> dict[str, ar.ArDoAdaptador]:
        return {
            adaptador: ar.ArDoAdaptador(
                hci=h, endereco=adaptador, entrada_por_s=self.entrada_por_s, saida_por_s=400.0,
                janela_s=gov.PERIODO_S,
                conexoes=tuple(
                    ar.Enlace(handle=16 * h + i, endereco=e, tipo=ar.TIPO_ACL, saida=True,
                              estado=1, link_mode=0)
                    for i, e in enumerate(enderecos)))
            for h, (adaptador, enderecos) in enumerate(self.enlaces.items())
        }


def _governador(
    medidor: _Medidor, controles: tuple[str, ...], onde: str = ADAPTADOR_A
) -> tuple[gov.GovernadorDoRadio, _Relogio]:
    relogio = _Relogio()
    governador = gov.GovernadorDoRadio(
        medidor=medidor, adaptador_de=lambda _u: onde, registrar=lambda *_a, **_k: None,
        relogio=relogio, controles_no_radio=lambda: list(controles))
    governador.tique()
    return governador, relogio


def _tres_pontes_escrevendo(
    entrada_por_s: float, livre_por_s: float | None = None
) -> tuple[gov.GovernadorDoRadio, list[gov.Vaga]]:
    tres = CONTROLES[:3]
    medidor = _Medidor(
        {ADAPTADOR_A: [*tres, TECLADO]},
        entrada_por_s=entrada_por_s if livre_por_s is None else livre_por_s)
    governador, relogio = _governador(medidor, tres)
    medidor.entrada_por_s = entrada_por_s
    vagas = []
    for uniq in tres:
        vaga = governador.pedir_vaga(uniq, "som")
        assert isinstance(vaga, gov.Vaga), vaga
        vaga.subiu()
        vagas.append(vaga)
    for _ in range(JANELAS):
        for vaga in vagas:
            for _ in range(ESCRITAS_POR_JANELA):
                vaga.contar_escrita()
        relogio.agora += gov.PERIODO_S
        governador.tique()
    return governador, vagas


def test_1_o_teclado_parado_nao_baixa_o_teto() -> None:
    governador, vagas = _tres_pontes_escrevendo(375.0)
    publicado = governador.publicar()[ADAPTADOR_A]
    assert publicado["medida"]["teto_corrigido"] is None, publicado
    assert publicado["medida"]["hz_por_controle"] == 125.0, publicado
    assert publicado["n_max"] == rm.PONTES_POR_ADAPTADOR_MEDIDO
    assert not [v.uniq for v in vagas if v.alem_do_limite], "o teclado marcou vaga além do limite"


def test_2_a_entrada_que_cai_de_verdade_ainda_corrige() -> None:
    governador, vagas = _tres_pontes_escrevendo(300.0, livre_por_s=375.0)
    publicado = governador.publicar()[ADAPTADOR_A]
    assert publicado["medida"]["teto_corrigido"] == 2, publicado
    assert publicado["medida"]["hz_por_controle"] == 100.0, publicado
    assert publicado["n_max"] == 2
    assert [v.alem_do_limite for v in vagas] == [False, False, True]
    assert not [v.uniq for v in vagas if v.derrubar], "o teto medido derrubou ponte"


def test_2b_a_entrada_que_ja_era_baixa_sem_ponte_nao_marca_vaga_alem_do_limite() -> None:
    governador, vagas = _tres_pontes_escrevendo(300.0)
    publicado = governador.publicar()[ADAPTADOR_A]
    assert publicado["medida"]["hz_por_controle"] == 100.0, publicado
    assert publicado["medida"]["teto_corrigido"] is None, publicado
    assert publicado["n_max"] == rm.PONTES_POR_ADAPTADOR_MEDIDO
    assert not [v.uniq for v in vagas if v.alem_do_limite], (
        "a ponte pagou por uma entrada que já era baixa sem ela")


def test_3_a_previsao_conta_so_os_controles() -> None:
    quatro = CONTROLES[:4]
    medidor = _Medidor({ADAPTADOR_A: [*quatro, FONES[0]]}, entrada_por_s=700.0)
    governador, _relogio = _governador(medidor, quatro)
    assert rm.n_max_do_adaptador(5, ligado=False) < rm.n_max_do_adaptador(4, ligado=False)
    assert governador.tetos() == {ADAPTADOR_A: rm.n_max_do_adaptador(4, ligado=False)}


def test_3b_sem_a_lista_todo_acl_conta_como_antes() -> None:
    quatro = CONTROLES[:4]
    governador = gov.GovernadorDoRadio(
        medidor=_Medidor({ADAPTADOR_A: [*quatro, FONES[0]]}, entrada_por_s=700.0),
        adaptador_de=lambda _u: ADAPTADOR_A, registrar=lambda *_a, **_k: None,
        relogio=_Relogio())
    governador.tique()
    assert governador.tetos() == {ADAPTADOR_A: rm.n_max_do_adaptador(5, ligado=False)}


def test_4_o_fone_que_entra_zera_a_media() -> None:
    tres = CONTROLES[:3]
    medidor = _Medidor({ADAPTADOR_A: list(tres)}, entrada_por_s=375.0)
    governador, relogio = _governador(medidor, tres)
    for _ in range(JANELAS):
        relogio.agora += gov.PERIODO_S
        governador.tique()
    assert governador._tetos[ADAPTADOR_A].medida().entrada_livre == rm.entrada_em_fatias(375.0)
    medidor.enlaces[ADAPTADOR_A] = [*tres, FONES[0]]
    medidor.entrada_por_s = 400.0
    relogio.agora += gov.PERIODO_S
    governador.tique()
    medida = governador._tetos[ADAPTADOR_A].medida()
    assert medida.entrada_livre == rm.entrada_em_fatias(400.0), "a média velha ficou"
    assert medida.controles == 3


@pytest.fixture
def _subsystem_sem_fios(monkeypatch: pytest.MonkeyPatch) -> Any:

    class _FioParado:
        def __init__(self, *_a: Any, **_k: Any) -> None:
            pass

        def start(self) -> None:
            pass

        def is_alive(self) -> bool:
            return False

    controles = [
        mod.ControleNaLista(uniq=CONTROLES[0], caminho="/dev/hidraw90", transporte="rádio"),
        mod.ControleNaLista(uniq=CONTROLES[1], caminho="/dev/hidraw91", transporte="cabo"),
    ]
    sub = mod.AltoFalanteSubsystem(
        fonte_de_controles=lambda: list(controles),
        gerenciador=SimpleNamespace(),
        daemon=SimpleNamespace(),
    )
    monkeypatch.setattr(sub, "_instalar_o_numerador", lambda: None)
    monkeypatch.setattr(sub, "_ouvir_os_assinantes_da_haptica", lambda: None)
    monkeypatch.setattr(af, "registrar_dizedor_da_fonte", lambda _d: None)
    monkeypatch.setattr(mod, "threading", SimpleNamespace(Thread=_FioParado))
    return sub


def test_5_o_alto_falante_entrega_a_lista(
    monkeypatch: pytest.MonkeyPatch, _subsystem_sem_fios: Any
) -> None:
    recebido: dict[str, Any] = {}
    medidor = _Medidor({ADAPTADOR_A: [CONTROLES[0], FONES[0]]})

    def _de_producao(
        cls: type[gov.GovernadorDoRadio], /, **kwargs: Any
    ) -> gov.GovernadorDoRadio:
        recebido.update(kwargs)
        governador = cls(medidor=medidor, registrar=lambda *_a, **_k: None,
                         relogio=_Relogio(), **kwargs)
        governador.iniciar = lambda: None  # type: ignore[method-assign]
        return governador

    monkeypatch.setattr(gov.GovernadorDoRadio, "de_producao", classmethod(_de_producao))
    sub = _subsystem_sem_fios
    asyncio.run(sub.start(SimpleNamespace(controller=None, store=None)))
    assert "controles_no_radio" in recebido, "o governador nasceu sem saber quem é controle"
    assert list(recebido["controles_no_radio"]()) == [CONTROLES[0]]
    governador = sub.governador
    governador.tique()
    with governador._trava:
        assert governador._controles_do_adaptador(ADAPTADOR_A) == [
            gov._chave(CONTROLES[0])]


def test_6_a_ordem_da_d8_conta_so_os_controles() -> None:
    em_b, em_c = CONTROLES[:2], CONTROLES[2:5]
    medidor = _Medidor({
        ADAPTADOR_A: [CONTROLES[5]],
        ADAPTADOR_B: [*em_b, *FONES],
        ADAPTADOR_C: list(em_c),
    }, entrada_por_s=700.0)
    governador, _relogio = _governador(medidor, (*em_b, *em_c, CONTROLES[5]))
    with governador._trava:
        ordem = governador._adaptadores_com_vaga(ADAPTADOR_A)
    assert ordem == (ADAPTADOR_B, ADAPTADOR_C), ordem


def test_7_em_repouso_a_vaga_se_decide_so_pelos_controles() -> None:
    quatro = CONTROLES[:4]
    governador = gov.GovernadorDoRadio(
        medidor=_Medidor({ADAPTADOR_A: [*quatro, FONES[0]]}, entrada_por_s=500.0),
        adaptador_de=lambda _u: ADAPTADOR_A, registrar=lambda *_a, **_k: None,
        relogio=_Relogio(), controles_no_radio=lambda: list(quatro))
    governador._ligado = True
    governador._garantir_o_fio = lambda: False  # type: ignore[method-assign]
    vagas = [governador.pedir_vaga(uniq, "som") for uniq in quatro]
    assert all(isinstance(v, gov.Vaga) for v in vagas), vagas
    assert not [v.uniq for v in vagas if isinstance(v, gov.Vaga) and v.alem_do_limite]


def test_8_a_lista_se_le_uma_vez_por_amostra_e_a_falha_guarda_a_anterior() -> None:
    tres = CONTROLES[:3]
    lidas: list[int] = []
    quebrada = {"agora": False}

    def _ler() -> list[str]:
        lidas.append(1)
        if quebrada["agora"]:
            raise OSError("sysfs ilegível")
        return list(tres)

    relogio = _Relogio()
    governador = gov.GovernadorDoRadio(
        medidor=_Medidor({ADAPTADOR_A: [*tres, TECLADO]}),
        adaptador_de=lambda _u: ADAPTADOR_A, registrar=lambda *_a, **_k: None,
        relogio=relogio, controles_no_radio=_ler)
    governador.tique()
    governador.tetos()
    governador.publicar()
    assert len(lidas) == 1, lidas
    quebrada["agora"] = True
    relogio.agora += gov.PERIODO_S
    governador.tique()
    assert len(lidas) == 2, lidas
    with governador._trava:
        assert governador._controles_do_adaptador(ADAPTADOR_A) == [gov._chave(c) for c in tres]


BOA = 2.0 * rm.HZ_MINIMO_DE_ENTRADA_COM_PONTE
BAIXA = 0.8 * rm.HZ_MINIMO_DE_ENTRADA_COM_PONTE
PARA_CORRIGIR = rm.JANELAS_ABAIXO_DO_PISO_PARA_CORRIGIR


class _Teto:

    def __init__(self, controles: int) -> None:
        self.teto = rm.TetoMedido()
        self.controles = controles
        self.agora = 1000.0

    def ver(self, hz_por_controle: float, pontes: int, janelas: int = PARA_CORRIGIR) -> int | None:
        for _ in range(janelas):
            self.agora += gov.PERIODO_S
            self.teto.ver(
                formacao=CONTROLES[:self.controles], controles=self.controles,
                pontes_de_pe=pontes, pontes_escrevendo=pontes,
                entrada_por_s=hz_por_controle * self.controles, agora=self.agora)
        return self.teto.medida(self.agora).teto_corrigido


@pytest.mark.parametrize("controles", [1, 2, 3, 4])
def test_9_a_entrada_baixa_com_e_sem_ponte_nao_baixa_o_teto(controles: int) -> None:
    teto = _Teto(controles)
    assert teto.ver(BAIXA, 0) is None
    assert teto.ver(BAIXA, controles, janelas=JANELAS) is None, (
        "o teto desceu por uma entrada que já era baixa sem ponte nenhuma")


@pytest.mark.parametrize("controles", [1, 2, 3, 4])
def test_10_a_ponte_que_tira_a_entrada_baixa_o_teto_e_a_entrada_que_volta_o_mantem(
    controles: int,
) -> None:
    teto = _Teto(controles)
    assert teto.ver(BOA, 0) is None
    assert teto.ver(BAIXA, controles) == controles - 1
    assert teto.ver(BOA, 0, janelas=JANELAS) == controles - 1, (
        "a entrada voltou ao tirar as pontes e a correção caiu mesmo assim")


@pytest.mark.parametrize("controles", [1, 2, 3, 4])
def test_11_a_correcao_que_a_entrada_sem_ponte_desmente_cai_e_nao_volta(controles: int) -> None:
    teto = _Teto(controles)
    assert teto.ver(BOA, 0) is None
    assert teto.ver(BAIXA, controles) == controles - 1
    assert teto.ver(BAIXA, 0, janelas=PARA_CORRIGIR - 1) == controles - 1
    assert teto.ver(BAIXA, 0, janelas=1) is None, (
        "sem ponte nenhuma a entrada seguiu baixa, e o teto ficou corrigido")
    assert teto.ver(BAIXA, controles, janelas=JANELAS) is None, (
        "as pontes voltaram e o teto desceu de novo pela mesma entrada baixa")
    assert teto.ver(BOA, controles) is None
    assert teto.ver(BAIXA, controles) == controles - 1, (
        "a entrada ficou boa com as pontes de pé e a queda seguinte não corrigiu")

