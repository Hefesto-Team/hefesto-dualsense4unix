from __future__ import annotations

import json
import pathlib
import threading
from typing import Any

import pytest


from hefesto_dualsense4unix.integrations import storm_doctor as exame_do_dono
from hefesto_dualsense4unix.interface import sistema as tela
from hefesto_dualsense4unix.interface.pacotes import Contexto
from hefesto_dualsense4unix.interface.pacotes import a09_sistema as a09


def _linha(cls: str, txt: str) -> dict[str, Any]:
    selo = {"ok": "OK", "aviso": "AVISO", "nt": "NOTA"}[cls]
    return {"selo": selo, "cls": cls, "g": "x", "txt": txt}


def _exame_completo(**trocas: tuple[str, str]) -> dict[str, Any]:
    linhas = [
        _linha("ok", "cura do travamento do USB ativa"),
        _linha("ok", "áudio presente nos 2 controles no cabo"),
        _linha("ok", "quirk anti-storm ativo (054c:0ce6)"),
        _linha("ok", "Steam Input desligado para o DualSense"),
        _linha("ok", "WirePlumber configurado"),
        _linha("ok", "regra áudio-off inativa — o mic e o fone estão liberados."),
    ]
    for posicao, (cls, txt) in trocas.items():
        linhas[int(posicao.removeprefix("p"))] = _linha(cls, txt)
    return {"linhas": linhas, "vazio": ""}


def _estado(controles: int = 2, vpads: int = 2, native: bool = False,
            emulacao: bool = True) -> dict[str, Any]:
    return {"controllers": [{"connected": True, "transport": "usb"} for _ in range(controles)],
            "rumble_ff": {"vpads": vpads}, "native_mode": native,
            "gamepad_emulation": {"enabled": emulacao}}


def _status(state: dict[str, Any]) -> list[dict[str, Any]]:
    return [dict(tela.status_do_bluetooth(1, state))]


def _textos(saida: dict[str, Any]) -> list[tuple[str, str]]:
    return [(a["cls"], a.get("curta") or a["txt"]) for a in saida["linhas"]]


def _do_exame(saida: dict[str, Any]) -> dict[str, Any]:
    return {"linhas": saida["linhas"][len(a09.LINHAS_DO_STATUS):]}


def test_o_exame_so_mostra_os_quatro_temas() -> None:
    estado = _estado()
    saida = _do_exame(a09._so_o_que_a_tela_mostra(_exame_completo(), _status(estado), estado))
    assert _textos(saida) == [
        ("ok", "Bluetooth: 1 adaptador · 0 controles"),
        ("ok", "Steam Input desligado para o DualSense"),
        ("ok", "Áudio roteado"),
        ("ok", "Um gamepad virtual por jogador"),
    ]
    html_ = a09._html_do_exame(saida)
    assert html_.count('class="saude') == 4
    assert 'href="08-conexoes.html#rd-secao"' in html_
    assert "title=" not in html_, "o exame fala pela dica curta, não pelo `title`"
    assert "Steam Input desligado" in html_


def test_o_aviso_fica_laranja_no_tema_e_fora_dele() -> None:
    estado = _estado()
    exame = _exame_completo(p3=("aviso", "Steam Input ligado para 2 jogos"),
                            p4=("aviso", "o ajuste de áudio do hefesto não está instalado"),
                            p2=("nt", "quirk não aplicável"))
    saida = _do_exame(a09._so_o_que_a_tela_mostra(exame, _status(estado), estado))
    cls = [a["cls"] for a in saida["linhas"]]
    assert cls == ["ok", "aviso", "aviso", "ok"], cls
    textos = [a.get("curta") or a["txt"] for a in saida["linhas"]]
    assert "o ajuste de áudio do hefesto não está instalado" in saida["linhas"][2]["dica"]
    assert not any("quirk não aplicável" in t for t in textos), "linha de nota fora dos temas"
    html_ = a09._html_do_exame(saida)
    assert html_.count('class="selo aviso"') == 2
    assert 'class="selo falha"' not in html_


def test_o_audio_que_nao_esta_bem_diz_a_frase_e_nao_o_rotulo_do_ok() -> None:
    estado = _estado()
    exame = _exame_completo(p1=("aviso", "áudio ausente em 1 dos 2 controles no cabo"))
    saida = a09._so_o_que_a_tela_mostra(exame, _status(estado), estado)
    audio = saida["linhas"][a09.TEMAS.index("audio")]
    assert audio["cls"] == "aviso"
    assert "Áudio roteado" not in json.dumps(saida, ensure_ascii=False)


def test_exame_incompleto_mostra_o_que_nao_esta_bem_sem_adivinhar_a_posicao() -> None:
    estado = _estado()
    exame = {"linhas": [_linha("ok", "alguma coisa"), _linha("aviso", "algo falhou"),
                        _linha("nt", "uma nota")], "vazio": ""}
    saida = a09._so_o_que_a_tela_mostra(exame, _status(estado), estado)
    assert _textos(saida)[3:] == [("nt", "Steam Input: sem leitura"),
                                  ("nt", "Áudio: sem leitura"),
                                  ("ok", "Um gamepad virtual por jogador")]
    assert _textos(saida)[0] == ("aviso", "Algo falhou"), _textos(saida)
    assert saida["linhas"][3]["dica"] == "uma nota"


def test_exame_que_nao_respondeu_diz_isso_numa_linha_de_nota() -> None:
    estado = _estado()
    exame = {"linhas": [],
             "vazio": "O exame não respondeu — não dá para dizer o que esta máquina tem."}
    saida = a09._so_o_que_a_tela_mostra(exame, _status(estado), estado)
    for tema in ("steam-input", "audio"):
        linha = saida["linhas"][a09.TEMAS.index(tema)]
        assert linha["cls"] == "nt", linha
        assert "O exame não respondeu" in linha["dica"], linha


def test_as_posicoes_do_exame_sao_as_do_dono(tmp_path: pathlib.Path) -> None:
    pasta = tmp_path / "vazio"
    pasta.mkdir()
    relatorio = exame_do_dono.storm_report(
        home=pasta, quirks_text="", dropin_dir=pasta, rules_dir=pasta, snd_quirk_text="",
        snd_conf_path=pasta / "x.conf", cards_text="", controles_no_cabo=None)
    assert relatorio[a09.POSICAO_NO_EXAME["steam-input"]] == exame_do_dono.check_steam_input(pasta)
    assert relatorio[a09.POSICAO_NO_EXAME["audio"]] == exame_do_dono.check_snd_audio_healthy(
        "", controles_no_cabo=None)
    assert len(relatorio) >= a09.LINHAS_DO_EXAME_COMPLETO


@pytest.mark.parametrize(("estado", "cls", "texto"), [
    (_estado(2, 2), "ok", "Um gamepad virtual por jogador"),
    (_estado(4, 4), "ok", "Um gamepad virtual por jogador"),
    (_estado(2, 0), "falha", "Nenhum gamepad virtual subiu"),
    (_estado(2, 1), "nt", "1 de 2 controles com gamepad virtual"),
    (_estado(2, 0, native=True), "nt", "Modo Nativo: sem gamepad virtual"),
    (_estado(2, 0, emulacao=False), "nt", "Gamepad virtual: emulação desligada"),
    ({"controllers": []}, "nt", "Gamepads virtuais: sem leitura do serviço"),
    (None, "nt", "Gamepads virtuais: sem leitura do serviço"),
])
def test_a_linha_do_gamepad_virtual(estado: Any, cls: str, texto: str) -> None:
    linha = a09.linha_do_gamepad_por_jogador(estado)
    assert (linha["cls"], linha["txt"]) == (cls, texto), linha


@pytest.mark.parametrize("estado", [
    _estado(0, 0), _estado(0, 0, native=True), _estado(0, 0, emulacao=False)])
def test_sem_controle_a_linha_do_gamepad_diz_nenhum_controle(estado: Any) -> None:
    linha = a09.linha_do_gamepad_por_jogador(estado)
    assert (linha["cls"], linha["txt"]) == ("nt", "Nenhum controle ligado"), linha


def test_linha_do_status_e_do_exame_falam_pela_dica_curta() -> None:
    saida = a09.linha_do_status({"id": "hefesto-estado", "selo": "LIGADO", "cls": "ok", "g": "✓",
                                 "txt": "Serviço", "dica": "Roda por trás."})
    assert 'data-dica="Serviço. Roda por trás."' in saida
    assert "title=" not in saida


@pytest.fixture
def casa(monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path) -> pathlib.Path:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setattr(a09._vigia, "_recarregar_o_systemd", lambda: True)
    a09._LENTO.clear()
    a09._BARATO.clear()
    a09._ULTIMO_CLIQUE_DAS_CORRECOES.clear()
    return tmp_path


def _ctx(estado: dict[str, Any] | None = None) -> Contexto:
    return Contexto(state=estado if estado is not None else _estado(), mesa=[], conectados=[],
                    estados={})


def test_o_pacote_pinta_duas_linhas_de_status_quatro_de_exame_e_os_dois_campos_novos(
        monkeypatch: pytest.MonkeyPatch, casa: pathlib.Path) -> None:
    ctx = _ctx()
    achados = [("[OK]", "cura do travamento do USB ativa"),
               ("[OK]", "áudio presente nos 2 controles no cabo"),
               ("[OK]", "quirk anti-storm ativo (054c:0ce6)"),
               ("[OK]", "Steam Input desligado para o DualSense"),
               ("[OK]", "WirePlumber configurado"),
               ("[OK]", "regra áudio-off inativa — o mic e o fone estão liberados.")]
    leitura = tela.Leitura(status="online_systemd", autostart="enabled", state=ctx.state,
                           achados=achados, deteccao=None, ambiente=None, perfil=None,
                           sessao="Wayland · COSMIC", adaptadores=1)
    monkeypatch.setattr(a09, "_leitura", lambda _c: leitura)
    monkeypatch.setattr(a09, "_faixa_lenta",
                        lambda *_a, **_k: ("enabled", achados, None, "online_systemd", "—"))
    monkeypatch.setattr(a09, "_avisos_do_produto", lambda _c: [])
    fora = a09.pacote(ctx)
    assert "fita-chips" not in fora, "a barra «Selecionar» saiu da tela, e o tique a escrevia"
    assert fora[a09.CAMPO_DO_STATUS].count('class="saude') == 2
    assert fora["exame-lista"].count('class="saude') == 4
    assert "ambiente" not in fora[a09.CAMPO_DO_STATUS].lower()
    assert fora[a09.CAMPO_DAS_CORRECOES] is True
    assert fora[a09.CAMPO_DO_TAMANHO] == "100"
    for morto in ("proton-fixado", "vulkan-corrigido"):
        assert morto not in fora, f"`{morto}` não tem mais botão e não deve ser pintado"
    a09._guardar_o_interruptor(False)
    a09.guardar_o_tamanho(125)
    outra = a09.pacote(ctx)
    assert outra[a09.CAMPO_DAS_CORRECOES] is False
    assert outra[a09.CAMPO_DO_TAMANHO] == "125"


def _mesa_de(quantos: int) -> list[dict[str, Any]]:
    return [{"pref": f"p{i}", "uniq": f"02fe0000000{i}", "jogador": i,
             "cor": "white" if i == 1 else "", "nome": "White" if i == 1 else "",
             "via": "USB" if i == 1 else "BT", "transporte": "usb" if i == 1 else "bt",
             "alvo": i == 1, "mascara": "DualSense"} for i in range(1, quantos + 1)]


@pytest.mark.parametrize("quantos", [1, 2, 4])
def test_o_tique_da_09_com_controles_na_mesa_nao_escreve_a_fita(
        monkeypatch: pytest.MonkeyPatch, casa: pathlib.Path, quantos: int) -> None:
    mesa = _mesa_de(quantos)
    estado = _estado(controles=quantos)
    leitura = tela.Leitura(status="online_systemd", autostart="enabled", state=estado,
                           achados=[], deteccao=None, ambiente=None, perfil=None,
                           sessao="Wayland · COSMIC", adaptadores=1)
    monkeypatch.setattr(a09, "_leitura", lambda _c: leitura)
    monkeypatch.setattr(a09, "_faixa_lenta",
                        lambda *_a, **_k: ("enabled", [], None, "online_systemd", "—"))
    monkeypatch.setattr(a09, "_avisos_do_produto", lambda _c: [])
    ctx = Contexto(state=estado, mesa=mesa, conectados=estado["controllers"], estados={})
    fora = a09.pacote(ctx)
    assert a09.CAMPO_DO_STATUS in fora, sorted(fora)
    assert "fita-chips" not in fora, f"com {quantos} na mesa o tique escreveu a barra"


def test_o_interruptor_alterna_e_o_duplo_clique_reaplica(
        monkeypatch: pytest.MonkeyPatch, casa: pathlib.Path) -> None:
    clique = [100_000.0]
    reaplicou: list[str] = []
    monkeypatch.setattr(a09, "_reaplicar_as_correcoes",
                        lambda: reaplicou.append("sim") or "Reaplicado.")
    arquivo = a09._vigia.caminho_do_interruptor()
    assert a09._vigia.interruptor_ligado() is True

    a09.correcoes_automaticas(_ctx(), {"carimbo": clique[0]}, None)
    assert arquivo.read_text(encoding="utf-8") == "desligado\n"
    assert a09._vigia.interruptor_ligado() is False
    assert reaplicou == []

    clique[0] += 2000.0
    a09.correcoes_automaticas(_ctx(), {"carimbo": clique[0]}, None)
    assert arquivo.read_text(encoding="utf-8") == "ligado\n"
    assert reaplicou == [], "um clique só liga e deixa o guarda cuidar do resto"

    clique[0] += 2000.0
    a09.correcoes_automaticas(_ctx(), {"carimbo": clique[0]}, None)
    clique[0] += 200.0
    a09.correcoes_automaticas(_ctx(), {"carimbo": clique[0]}, None)
    assert a09._vigia.interruptor_ligado() is True, "o duplo clique termina ligado"
    assert reaplicou == ["sim"], "o duplo clique reaplica uma vez"

    clique[0] += 200.0
    a09.correcoes_automaticas(_ctx(), {"carimbo": clique[0]}, None)
    assert a09._vigia.interruptor_ligado() is False, "o terceiro clique seguido volta a alternar"
    assert reaplicou == ["sim"]


def test_o_duplo_clique_nao_espera_o_systemd_do_primeiro(
        monkeypatch: pytest.MonkeyPatch, casa: pathlib.Path) -> None:
    clique = [100_000.0]
    reaplicou: list[str] = []
    monkeypatch.setattr(a09, "_reaplicar_as_correcoes",
                        lambda: reaplicou.append("sim") or "Reaplicado.")
    solta = threading.Event()
    vistos: list[bool] = []

    def garantir_lento() -> str:
        solta.wait(5)
        vistos.append(a09._vigia.interruptor_ligado())
        return "escrito"

    monkeypatch.setattr(a09._vigia, "garantir", garantir_lento)
    primeiro = threading.Thread(target=a09.correcoes_automaticas,
                                args=(_ctx(), {"carimbo": clique[0]}, None))
    primeiro.start()
    primeiro.join(1.0)
    voltou = not primeiro.is_alive()
    clique[0] += 200.0
    if voltou:
        a09.correcoes_automaticas(_ctx(), {"carimbo": clique[0]}, None)
    solta.set()
    primeiro.join(5)
    for _ in range(50):
        if len(vistos) >= 2:
            break
        threading.Event().wait(0.05)
    assert voltou, "o clique esperou o guarda (o systemd) antes de voltar"
    assert reaplicou == ["sim"], "o segundo clique em 0,2 s é o duplo e reaplica"
    assert vistos == [True, True], "o guarda roda uma vez por clique, depois de gravado"


def test_reaplicar_roda_o_doctor_os_lancadores_o_vulkan_e_o_proton(
        monkeypatch: pytest.MonkeyPatch, casa: pathlib.Path) -> None:
    from hefesto_dualsense4unix.integrations import camadas_vulkan as cv
    from hefesto_dualsense4unix.integrations import cura_por_estrada as cpe

    chamou: list[str] = []
    monkeypatch.setattr(a09._daemon, "medir_jogos_com_steam_input", lambda: [])
    monkeypatch.setattr(a09, "_rodar_os_consertos",
                        lambda jogos: chamou.append("consertos") or {"ran": 1, "missing": 0,
                                                                     "steam_input": None,
                                                                     "steam_input_jogos": jogos})
    monkeypatch.setattr(cpe, "curar_todas_as_estradas", lambda **k: chamou.append("estradas") or [])
    monkeypatch.setattr(cv, "gravar_camadas_da_steam_fora",
                        lambda fora, *a, **k: chamou.append(f"vulkan={fora}"))
    monkeypatch.setattr(a09, "_o_pino", lambda: (None, None))
    recibo = a09._reaplicar_as_correcoes()
    assert chamou == ["consertos", "estradas", "vulkan=True"], chamou
    assert recibo, "o recibo não pode ser vazio"


def test_o_tamanho_so_aceita_os_tres_da_lista(casa: pathlib.Path) -> None:
    assert a09.tamanho_da_interface() == 100, "sem arquivo, o tamanho é o de hoje"
    for v in (125, 150, 100):
        a09.tamanho_da_interface_gesto(_ctx(), {"v": str(v)}, None)
        assert a09.tamanho_da_interface() == v
    for ruim in ("", "130", "abc", "-100", "0"):
        antes = a09._arquivo_do_tamanho().read_text(encoding="utf-8")
        with pytest.raises(ValueError, match="tamanho"):
            a09.tamanho_da_interface_gesto(_ctx(), {"v": ruim}, None)
        assert a09._arquivo_do_tamanho().read_text(encoding="utf-8") == antes
    a09._arquivo_do_tamanho().write_text("999\n", encoding="utf-8")
    assert a09.tamanho_da_interface() == 100, "valor fora da lista cai no padrão"
    a09._arquivo_do_tamanho().write_text("# nota\n150%\n", encoding="utf-8")
    assert a09.tamanho_da_interface() == 150


class _Ponte:
    def __init__(self, destino: pathlib.Path | None) -> None:
        self.destino = destino
        self.pedidos: list[tuple[str, str]] = []

    def salvar_arquivo(self, titulo: str, sugestao: str = "", **_: Any) -> str | None:
        self.pedidos.append((titulo, sugestao))
        return str(self.destino) if self.destino else None


def test_salvar_o_registro_grava_o_painel_mascarado(
        monkeypatch: pytest.MonkeyPatch, casa: pathlib.Path) -> None:
    mac = "aa:bb:cc:12:34:44"
    estado = _estado()
    estado["controllers"][0]["uniq"] = mac
    a09._para_o_painel(f"controle {mac} ligado")
    destino = casa / "guardado.txt"
    ponte = _Ponte(destino)
    try:
        a09.salvar_registro(_ctx(estado), {}, ponte)
    finally:
        a09._limpar_o_painel()
    texto = destino.read_text(encoding="utf-8")
    assert "ligado" in texto
    assert mac not in texto, "o endereço do controle saiu sem máscara"
    assert ponte.pedidos and ponte.pedidos[0][0] == "Onde guardar o registro"
    assert ponte.pedidos[0][1].endswith("hefesto-registro.txt")


def test_salvar_o_registro_cancelado_nao_grava_nada(casa: pathlib.Path) -> None:
    a09._para_o_painel("algum texto")
    try:
        a09.salvar_registro(_ctx(), {}, _Ponte(None))
    finally:
        a09._limpar_o_painel()
    assert list(casa.glob("*.txt")) == []


MEDIR = r"""
(function () {
  const q = document.querySelector('.quadro.estica');
  const log = document.querySelector('.registro > .log');
  const r = (e) => { const b = e.getBoundingClientRect(); return [b.top, b.bottom, b.height]; };
  return JSON.stringify({
    quadro: r(q), log: r(log), innerH: innerHeight,
    scrollH: document.documentElement.scrollHeight,
    linhas: document.querySelectorAll('.status3 .saude').length,
    ajudas: document.querySelectorAll('.ajuda').length,
    cadeados: Array.from(document.querySelectorAll('.cadeado')).map(b => b.textContent.trim()),
  });
})()
"""


def _na_tela(tamanho: tuple[int, int]) -> dict[str, Any]:
    from tests.unit import apoio_o_mapa_das_conexoes_cabe_na_aba as vizinha

    anterior = vizinha.NO_ENSAIO
    vizinha.NO_ENSAIO = True
    try:
        lido = vizinha._no_webkit("09-sistema.html", tamanho, [MEDIR])[0]
    finally:
        vizinha.NO_ENSAIO = anterior
    assert isinstance(lido, dict), lido
    return lido


@pytest.mark.parametrize("tamanho", [(1212, 700), (1212, 809)])
def test_o_registro_cabe_em_1212x700(tamanho: tuple[int, int]) -> None:
    lido = _na_tela(tamanho)
    assert lido["linhas"] == 7
    assert lido["ajudas"] == 0
    assert lido["log"][1] <= lido["quadro"][1] + 0.5, (
        f"o registro passa do quadro: {lido['log']} contra {lido['quadro']}")
    assert lido["scrollH"] <= lido["innerH"] + 1, f"a aba rola na vertical: {lido}"
    assert lido["log"][2] > 20, "o registro encolheu até sumir"
