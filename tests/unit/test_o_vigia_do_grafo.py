from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.cli import cmd_doctor
from hefesto_dualsense4unix.daemon.subsystems import alto_falante as af
from hefesto_dualsense4unix.integrations import alto_falante_bt as som

NO = "hefesto_som_aabbcc"
HDMI = "alsa_output.pci-0000_01_00.1.hdmi-stereo"
ANALOGICA = "alsa_output.pci-0000_0b_00.4.analog-stereo"
USB = "alsa_output.usb-fone_de_mentira-00.analog-stereo"
PLACA_DO_CONTROLE = (
    "alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_Controller-00"
    ".analog-surround-40"
)
MODULO_DO_NO, MODULO_DO_MIX, MODULO_MORTO = "536870917", "536870918", "536870911"


class Grafo:

    def __init__(self) -> None:
        self.objetos: list[dict[str, Any]] = []
        self._proximo = 40

    def no(self, nome: str, **props: Any) -> int:
        ident = self._proximo
        self._proximo += 2
        self.objetos.append({
            "id": ident, "type": "PipeWire:Interface:Node",
            "info": {"props": {"node.name": nome, "object.serial": ident + 9, **props}},
        })
        return ident

    def saida(self, nome: str, prioridade: int, **props: Any) -> int:
        return self.no(nome, **{"media.class": "Audio/Sink", "priority.session": prioridade,
                                **props})

    def liga(self, de: int, ate: int) -> None:
        for _porta in ("FL", "FR"):
            self.objetos.append({
                "id": self._proximo, "type": "PipeWire:Interface:Link",
                "info": {"output-node-id": de, "input-node-id": ate, "state": "active"},
            })
            self._proximo += 1

    def padrao(self, efetivo: str, escolhido: str | None) -> None:
        itens = [{"subject": 0, "key": "default.audio.sink", "type": "Spa:String:JSON",
                  "value": {"name": efetivo}}]
        if escolhido is not None:
            itens.append({"subject": 0, "key": "default.configured.audio.sink",
                          "type": "Spa:String:JSON", "value": {"name": escolhido}})
        self.objetos.append({"id": 0, "type": "PipeWire:Interface:Metadata",
                             "props": {"metadata.name": "default"}, "metadata": itens})

    def mover(self, fluxo: int, no: int) -> None:
        default = next(o for o in self.objetos if o["type"] == "PipeWire:Interface:Metadata")
        default["metadata"] += [
            {"subject": fluxo, "key": "target.node", "type": "Spa:Id", "value": no},
            {"subject": fluxo, "key": "target.object", "type": "Spa:Id", "value": no + 9},
        ]

    def texto(self) -> str:
        return json.dumps(self.objetos)


def _a_mesa() -> tuple[Grafo, int]:
    g = Grafo()
    no = g.saida(NO, 10, **{"pulse.module.id": int(MODULO_DO_NO)})
    g.saida(HDMI, 1000)
    mix = g.no("output.loopback-1-13", **{"media.class": "Stream/Output/Audio",
                                          "pulse.module.id": int(MODULO_DO_MIX),
                                          "target.object": NO})
    jogo = g.no("jogo_de_mentira", **{"media.class": "Stream/Output/Audio",
                                      "application.name": "Jogo", "target.object": NO})
    aviso = g.no("aviso_do_sistema", **{"media.class": "Stream/Output/Audio",
                                   "application.name": "Notificações"})
    for de in (mix, jogo, aviso):
        g.liga(de, no)
    g.padrao(HDMI, HDMI)
    return g, no


def _anotador(lista: list[list[str]], resposta: str = "") -> Any:

    def anotar(argv: list[str]) -> str:
        lista.append(list(argv))
        return resposta

    return anotar


PEDIDOS = {MODULO_DO_NO: "o nó", MODULO_DO_MIX: "a rota do mix"}


def test_toda_ligacao_ate_o_no_tem_dono_e_a_que_seguiu_o_padrao_sobra() -> None:
    g, _no = _a_mesa()
    veredito = som.julgar_o_grafo(g.texto(), PEDIDOS)
    assert veredito is not None
    donos = {lig.de: lig.dono for lig in veredito.ligacoes}
    assert len(veredito.ligacoes) == 3, "o estéreo contou duas vezes a mesma ligação"
    assert donos["output.loopback-1-13"] == "a rota do mix"
    assert donos["jogo_de_mentira"] == "pedido por Jogo"
    assert [s.de for s in veredito.sobras] == ["aviso_do_sistema"], (
        "a notificação chegou ao controle sem ninguém ter pedido e o vigia não acusou")


def _fluxo(g: Grafo, nome: str) -> int:
    return g.no(nome, **{"media.class": "Stream/Output/Audio", "application.name": nome})


def test_com_o_controle_escolhido_o_fluxo_que_segue_o_padrao_tem_dono() -> None:
    g = Grafo()
    no = g.saida(NO, 10)
    g.saida(HDMI, 1000)
    for nome in ("navegador", "jogo_sem_alvo"):
        g.liga(_fluxo(g, nome), no)
    g.padrao(NO, NO)
    veredito = som.julgar_o_grafo(g.texto(), {})
    assert veredito is not None and len(veredito.ligacoes) == 2
    assert veredito.sobras == (), (
        "com «Tudo no controle» escolhido, todo fluxo que segue o padrão virou sobra")
    assert {lig.dono for lig in veredito.ligacoes} == {som.DONO_DO_PADRAO_ESCOLHIDO}


def test_o_fluxo_que_segue_o_no_eleito_sozinho_segue_sobra() -> None:
    g = _eleito_pelo_historico()
    no = next(o["id"] for o in g.objetos if o["info"].get("props", {}).get("node.name") == NO)
    g.liga(_fluxo(g, "navegador"), no)
    veredito = som.julgar_o_grafo(g.texto(), {})
    assert veredito is not None
    assert [s.de for s in veredito.sobras] == ["navegador"], (
        "o fluxo que caiu no nó pela eleição do WirePlumber ganhou dono de escolha")


def test_o_fluxo_movido_a_mao_para_o_no_tem_dono() -> None:
    g, no = _a_mesa()
    movido = _fluxo(g, "movido_a_mao")
    g.liga(movido, no)
    g.mover(movido, no)
    veredito = som.julgar_o_grafo(g.texto(), PEDIDOS)
    assert veredito is not None
    donos = {lig.de: lig.dono for lig in veredito.ligacoes}
    assert donos["movido_a_mao"] == "pedido por movido_a_mao", (
        "o fluxo que quem usa mandou ao controle (o alvo no metadado) virou sobra")
    assert [s.de for s in veredito.sobras] == ["aviso_do_sistema"]


def test_o_laco_de_um_modulo_que_ninguem_guarda_e_sobra_mesmo_apontando_para_ca() -> None:
    g, no = _a_mesa()
    morto = g.no("output.loopback-9-1", **{"media.class": "Stream/Output/Audio",
                                           "pulse.module.id": int(MODULO_MORTO),
                                           "target.object": NO})
    g.liga(morto, no)
    veredito = som.julgar_o_grafo(g.texto(), PEDIDOS)
    assert veredito is not None
    assert "output.loopback-9-1" in {s.de for s in veredito.sobras}, (
        "o laço de um serviço que morreu ganhou dono só porque aponta para o nó")


def test_a_escuta_que_o_produto_abre_tem_dono_e_a_sobra_na_saida_segue() -> None:
    g, _no = _a_mesa()
    hdmi = next(o["id"] for o in g.objetos if o["info"].get("props", {}).get("node.name") == HDMI)
    referencia = g.no("hefesto-voz-referencia-aabbcc", **{
        "media.class": "Stream/Input/Audio", "stream.capture.sink": True})
    g.liga(hdmi, referencia)
    ponte = g.no("hefesto-ponte-aabbcc-haptica", **{
        "media.class": "Stream/Input/Audio", "application.name": "pw-record",
        "target.object": 7})
    g.liga(g.saida(PLACA_DO_CONTROLE, 5), ponte)
    veredito = som.julgar_o_grafo(g.texto(), PEDIDOS)
    assert veredito is not None
    donos = {lig.ate: lig.dono for lig in veredito.ligacoes}
    assert donos["hefesto-voz-referencia-aabbcc"] == "o Hefesto (hefesto-voz-referencia-aabbcc)", (
        "a referência do filtro de voz segue a saída padrão de propósito e virou sobra")
    assert donos["hefesto-ponte-aabbcc-haptica"] == "o Hefesto (hefesto-ponte-aabbcc-haptica)", (
        "a ponte da háptica, com o alvo de um nó que renasceu, virou sobra")
    assert [s.de for s in veredito.sobras] == ["aviso_do_sistema"], (
        "a notificação que caiu na saída do produto tem de seguir acusada")


def test_sem_o_grafo_o_vigia_diz_nao_sei() -> None:
    assert som.julgar_o_grafo(None, PEDIDOS) is None
    assert som.julgar_o_grafo("pw-dump: erro", PEDIDOS) is None


class _Store:
    def __init__(self) -> None:
        self.contas: dict[str, int] = {}

    def bump(self, nome: str) -> None:
        self.contas[nome] = self.contas.get(nome, 0) + 1


class _No:

    nome = NO
    module_id = MODULO_DO_NO
    _rotas = (MODULO_DO_MIX,)


class _Gerenciador:
    def __init__(self) -> None:
        self.nos = {"aa:bb:cc:00:00:01": _No()}


def test_o_vigia_acusa_na_segunda_leitura_uma_vez_e_nunca_desfaz(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    g, _no = _a_mesa()
    escritas: list[list[str]] = []
    monkeypatch.setattr(som, "_rodar", _anotador(escritas))
    sub = af.AltoFalanteSubsystem()
    sub._ler_o_grafo_injetado = g.texto
    sub._gerenciador = _Gerenciador()
    sub._store = _Store()
    sub.vigiar_o_grafo()
    assert sub._store.contas.get("som.grafo.sobras", 0) == 0, (
        "acusou na primeira leitura: o módulo que a volta acabou de carregar viraria sobra")
    sub.vigiar_o_grafo()
    sub.vigiar_o_grafo()
    assert sub._store.contas.get("som.grafo.sobras") == 1, "a sobra se acusa uma vez, vista duas"
    assert [s.de for s in sub.ultimo_veredito.sobras] == ["aviso_do_sistema"]
    assert escritas == [], f"o vigia mexeu no servidor de som: {escritas}"


def _leitor(lidas: list[str], g: Grafo) -> Any:
    def ler() -> str:
        lidas.append("x")
        return g.texto()

    return ler


def test_o_vigia_le_o_grafo_pelo_dono_unico(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.integrations import retrato_do_som

    g, _no = _a_mesa()
    lidas: list[str] = []
    monkeypatch.setattr(retrato_do_som, "ler_o_pw_dump", _leitor(lidas, g))
    sub = af.AltoFalanteSubsystem()
    sub._gerenciador = _Gerenciador()
    assert sub.vigiar_o_grafo() is not None
    assert lidas == ["x"]


class _Parada:

    def __init__(self, voltas: int) -> None:
        self.voltas = voltas

    def wait(self, _s: float) -> bool:
        self.voltas -= 1
        return self.voltas < 0


def test_o_vigia_le_o_grafo_parado_ao_menos_a_cada_teto(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.integrations import retrato_do_som

    relogio = [0.0]

    def monotonic() -> float:
        relogio[0] += af.VIGIA_DO_GRAFO_S
        return relogio[0]

    class _Retrato:
        vivo = True

        def marca(self, _tipos: Any) -> int:
            return 7

    g = Grafo()
    g.saida(NO, 10)
    g.padrao(HDMI, HDMI)
    lidas: list[str] = []
    monkeypatch.setattr(retrato_do_som, "RETRATO", _Retrato())
    monkeypatch.setattr(af, "time", SimpleNamespace(monotonic=monotonic))
    sub = af.AltoFalanteSubsystem(fonte_de_controles=list)
    sub._ler_o_grafo_injetado = _leitor(lidas, g)
    sub._gerenciador = _Gerenciador()
    monkeypatch.setattr(sub, "_parar", _Parada(int(3 * af.TETO_DO_VIGIA_S / af.VIGIA_DO_GRAFO_S)))
    sub._vigiar_em_laco()
    assert len(lidas) >= 3, (
        f"com o retrato parado o vigia leu o grafo {len(lidas)} vez(es) em três tetos: a ligação "
        "feita por fora não se veria nunca")
    assert len(lidas) <= 4, f"o vigia leu o grafo parado a cada intervalo ({len(lidas)} vezes)"


def _eleito_pelo_historico() -> Grafo:
    g = Grafo()
    g.saida(NO, 10)
    g.saida(ANALOGICA, 500)
    g.saida(USB, 2000)
    g.saida(PLACA_DO_CONTROLE, 1109)
    g.padrao(NO, HDMI)
    return g


HISTORICO = [HDMI, NO, ANALOGICA]


def test_o_no_que_o_wireplumber_elegeu_sozinho_sai_para_a_escolhida_antes() -> None:
    veredito = som.julgar_o_grafo(_eleito_pelo_historico().texto(), {})
    assert veredito is not None and veredito.padrao_eleito_sozinho
    escritas: list[list[str]] = []
    destino = som.tirar_o_hefesto_do_padrao(
        veredito, HISTORICO, [PLACA_DO_CONTROLE], runner=_anotador(escritas))
    assert destino == ANALOGICA, (
        "a saída escolhida antes (no histórico) perdeu para a de maior prioridade")
    assert escritas == [som.argv_do_padrao_efetivo(ANALOGICA)]
    plano = " ".join(escritas[0])
    assert "default.audio.sink" in plano and "configured" not in plano, (
        "escreveu a escolha de quem usa: o HDMI não voltaria sozinho")


def test_sem_historico_vale_a_prioridade_fora_do_hefesto_e_do_controle() -> None:
    veredito = som.julgar_o_grafo(_eleito_pelo_historico().texto(), {})
    assert veredito is not None
    assert som.padrao_sem_o_hefesto(veredito, [], [PLACA_DO_CONTROLE]) == USB


def test_a_escolha_explicita_do_controle_vale() -> None:
    g = Grafo()
    g.saida(NO, 10)
    g.saida(HDMI, 1000)
    g.padrao(NO, NO)
    veredito = som.julgar_o_grafo(g.texto(), {})
    assert veredito is not None and not veredito.padrao_eleito_sozinho
    escritas: list[list[str]] = []
    assert som.tirar_o_hefesto_do_padrao(
        veredito, [NO, HDMI], runner=_anotador(escritas)) == ""
    assert escritas == [], "o «Tudo no controle» escolhido foi desfeito"


def test_a_volta_tira_o_no_eleito_sozinho_do_padrao(monkeypatch: pytest.MonkeyPatch) -> None:
    g = _eleito_pelo_historico()
    escritas: list[list[str]] = []

    def retrato_vivo(argv: list[str]) -> str | None:
        if argv[:2] == ["pactl", "get-default-sink"]:
            return NO + "\n"
        if argv[:4] == ["pactl", "list", "sinks", "short"]:
            nomes = (NO, ANALOGICA, USB, PLACA_DO_CONTROLE)
            return "".join(f"{i}\t{n}\tPipeWire\ts16le\tIDLE\n" for i, n in enumerate(nomes))
        return None

    from hefesto_dualsense4unix.integrations import retrato_do_som

    monkeypatch.setattr(retrato_do_som, "responder", retrato_vivo)
    monkeypatch.setattr(som, "_rodar", _anotador(escritas))
    monkeypatch.setattr(som, "historico_das_saidas", lambda: list(HISTORICO))
    sub = af.AltoFalanteSubsystem(fonte_de_controles=list)
    sub._ler_o_grafo_injetado = g.texto
    for nome in ("_anotar_o_que_a_volta_viu", "_anotar_as_placas", "_anotar_o_pc_inteiro",
                 "_casar_as_pontes", "_cuidar_da_saida_padrao"):
        monkeypatch.setattr(sub, nome, lambda *_a: None)

    class _G:
        def __init__(self) -> None:
            self.nos: dict[str, Any] = {}

        def reconciliar(self, _alvos: Any) -> None:
            return None

    sub._reconciliar(_G())
    assert escritas == [som.argv_do_padrao_efetivo(ANALOGICA)], (
        f"a volta deixou o nó do Hefesto na saída padrão que ninguém escolheu: {escritas}")


def test_sem_o_retrato_vivo_a_volta_nao_pergunta_ao_servidor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.integrations import retrato_do_som

    perguntas: list[list[str]] = []
    monkeypatch.setattr(som, "_rodar", _anotador(perguntas))
    monkeypatch.setattr(som, "rodar_pactl", _anotador(perguntas))
    sub = af.AltoFalanteSubsystem(fonte_de_controles=list)
    sub._ler_o_grafo_injetado = _eleito_pelo_historico().texto
    for resposta in (None, retrato_do_som.NAO_SEI):
        monkeypatch.setattr(retrato_do_som, "responder", lambda _argv, r=resposta: r)
        sub._o_no_do_hefesto_nao_fica_padrao(None)
    assert perguntas == [], f"a volta perguntou ao servidor sem o retrato vivo: {perguntas}"


def test_o_historico_se_le_da_escolhida_ao_mais_velho() -> None:
    guardado = {
        "default.configured.audio.sink": HDMI,
        "default.configured.audio.sink.0": NO,
        "default.configured.audio.sink.1": ANALOGICA,
    }
    assert som.historico_das_saidas(guardado.get) == HISTORICO


def test_o_doctor_diz_a_sobra_o_padrao_eleito_e_o_padrao_anterior() -> None:
    g, _no = _a_mesa()
    modulos = [
        (MODULO_DO_NO, "module-null-sink", f"sink_name={NO} format=s16le"),
        (MODULO_DO_MIX, "module-loopback", f"source={HDMI}.monitor sink={NO}"),
    ]
    linhas = cmd_doctor._linhas_do_grafo_do_som(g.texto(), modulos, [HDMI, NO])
    avisos = [m for t, m in linhas if t == "[WARN]"]
    assert avisos == [f"som: aviso_do_sistema toca em {NO} sem ninguém ter pedido"]
    assert any(t == "[INFO]" and NO in m for t, m in linhas), "o padrão anterior não se disse"
    eleito = cmd_doctor._linhas_do_grafo_do_som(_eleito_pelo_historico().texto(), [], [])
    assert any(t == "[WARN]" and "sem ninguém a ter escolhido" in m for t, m in eleito)
    assert cmd_doctor._linhas_do_grafo_do_som(None, None, []) == []
