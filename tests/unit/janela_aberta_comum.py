"""O que as cinco réguas de A JANELA ABERTA NÃO GASTA O PROCESSADOR dividem.

O arquivo único levava 217 s sozinho (A-JANELA-ABERTA-CABE-NA-PARTE-01): o tempo é o do
relógio do produto, e cada cenário abre o piloto oculto de verdade. Partido em cinco, o
ajudante mora aqui, sem prefixo `test_` (como `ensaio_das_ordens.py` e `mesa_do_mockup.py`),
e cada arquivo de teste traz só as fixtures dele. O `scripts/rodar-a-suite.sh` conta este
módulo como carga do WebKit (o `_gtk` o pede): quem o importa roda em processo próprio.
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import itertools
import json
import pathlib
import shutil
import sys
import threading
import time
from types import SimpleNamespace
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))

FIXTURE = RAIZ / "tests/fixtures/state_full_quatro_controles.json"

MESAS = {1: (0,), 2: (0, 2), 4: (0, 1, 2, 3)}

TIQUES_POR_FASE = 40

VEZES_O_NOMINAL = 5

ASSENTAR_S = 0.6

ATRASO_NA_VOLTA_S = 0.12

TIQUE_REAL_MS = 100
CADENCIA_ACELERADA_MS = 10


def _estado_da_fixture(n: int) -> dict[str, Any]:
    d: dict[str, Any] = json.loads(FIXTURE.read_text(encoding="utf-8"))
    d["controllers"] = [d["controllers"][i] for i in MESAS[n]]
    return d


class _Estado:
    """O `state_full` de mentira — conta as leituras e anda como pedirem.

    Ele entra no lugar de `mesa_viva.estado_do_daemon`, que é o `ler` que o
    `LeitorDoEstado` do piloto usa. Contar AQUI é contar as perguntas ao
    daemon, que é o que a janela escondida não pode fazer.
    """

    def __init__(self, n: int, anda: str = "") -> None:
        self.base = _estado_da_fixture(n)
        self.anda = anda
        self.leituras = 0
        self.passo = 0
        self.fixo: dict[str, Any] | None = None
        self.atraso_s = 0.0
        self.pedidos: list[dict[str, Any]] = []
        self._trava = threading.Lock()

    def __call__(self, *_a: Any, **_k: Any) -> dict[str, Any]:
        if self.atraso_s:
            time.sleep(self.atraso_s)
        with self._trava:
            self.leituras += 1
            self.pedidos.append(dict(_k.get("params") or {}))
            self.passo += 1
            i = self.passo
        if self.fixo is not None:
            return self.fixo
        if not self.anda:
            return self.base
        st = copy.deepcopy(self.base)
        for k, c in enumerate(st["controllers"]):
            ent = c.setdefault("inputs", {})
            if "giro" in self.anda:
                ent["gyro"] = {eixo: round(((i * (3 + j) + k) % 31 - 15) / 10, 2)
                               for j, eixo in enumerate(("x", "y", "z"))}
            if "analogico" in self.anda:
                for j, eixo in enumerate(("lx", "ly", "rx", "ry")):
                    ent[eixo] = (i * 37 + 61 * j + 17 * k) % 256
        return st


class _PonteDeMentira:
    """A ponte do piloto com o daemon, sem daemon: anota cada pedido e devolve `{}`."""

    def __init__(self) -> None:
        self.chamadas: list[str] = []

    def __getattr__(self, nome: str) -> Any:
        if nome.startswith("_"):
            raise AttributeError(nome)

        def anotar(*_a: Any, **_k: Any) -> dict[str, Any]:
            self.chamadas.append(nome)
            return {}

        return anotar


def _carga_do_pedido(js: str) -> dict[str, Any] | None:
    """A carga que um `PEDIR_A_PINTURA` leva, ou `None` se o JS é outra coisa."""
    marca = "? window.__hef.pintar("
    if marca not in js:
        return None
    return dict(json.loads(js.split(marca, 1)[1].rsplit(") : -1", 1)[0]))


def _args(**extra: Any) -> argparse.Namespace:
    base = dict(
        oculta=True, segundos=0.0, passear=False, parada=900, foto="", abre="",
        prova_no_aparelho=False, entre=2500, espera=1200, incluir_perigosos=False,
        prova_clique="", sem_cor=True, sem_ondas=False, prova_de_mockup=False,
        voltas_por_aba=8, teto_de_mockup=-1, sem_cravado=False, sem_selo=False,
        conta_mutacoes=0)
    base.update(extra)
    return argparse.Namespace(**base)


def publicar_as_de_hoje(tmp_path_factory: pytest.TempPathFactory) -> pathlib.Path:
    """As páginas publicadas, copiadas para uma pasta do teste.

    Cada arquivo de teste a embrulha na fixture `publicado_de_hoje` do módulo dele."""
    from hefesto_dualsense4unix.interface import onde

    pasta = tmp_path_factory.mktemp("publicado-de-hoje")
    for p in onde.PUBLICADO.glob("*.html"):
        shutil.copy2(p, pasta / p.name)
    return pasta


def _gtk() -> Any:
    gi = pytest.importorskip("gi", reason="a GUI precisa do PyGObject do sistema")
    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import Gtk

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica — o WebKit não abre")
    return Gtk


def _nominal_s(quantos: int, fora: Any = None) -> float:
    """Quanto `quantos` tiques duram na cadência da corrida (a do produto, `hv.TIQUE_MS`)."""
    import hefesto_vivo as hv

    ms = getattr(fora, "cadencia_ms", None) or hv.TIQUE_MS
    return float(quantos * ms) / 1000.0


def _razao(fora: Any) -> float:
    """Quanto a corrida anda mais depressa que o produto: 1 no tempo real, 10 na acelerada."""
    return float(TIQUE_REAL_MS) / float(getattr(fora, "cadencia_ms", None) or TIQUE_REAL_MS)


def _passo_s(fora: Any) -> float:
    """A cadência do passo do roteiro, em segundos."""
    return max(5, int(50 / _razao(fora))) / 1000.0


def _passos_de(fora: Any, tiques: int) -> int:
    """Quantos passos do roteiro duram `tiques` tiques nominais: a fase de estado imóvel, que não
    tem tique a contar, anda pelo relógio do roteiro (`_fase(..., pelo_passo=True)`)."""
    return round(tiques * _nominal_s(1, fora) / _passo_s(fora))


def _teto_da_fase_s(fora: Any, quantos: int) -> float:
    """O teto de uma fase de `quantos` tiques: `VEZES_O_NOMINAL` o nominal da fase."""
    proprio = getattr(fora, "teto_da_fase_s", None)
    return float(proprio) if proprio else VEZES_O_NOMINAL * _nominal_s(quantos, fora)


def _maior_buraco(de: float, tiques: list[float], agora: float) -> float:
    """O maior intervalo sem tique na fase, contando da abertura da fase até agora."""
    marcas = [de, *tiques, agora]
    return max((b - a for a, b in itertools.pairwise(marcas)), default=0.0)


def _fase(fora: Any, nome: str, de: float, quantos: int, teto_s: float, *,
          ate: float = float("inf"), agora: float | None = None,
          pelo_passo: bool = False) -> bool:
    """A fase `nome` acabou? Acaba quando junta `quantos` tiques em `[de, ate]`.

    `pelo_passo` conta os passos do roteiro em vez dos tiques: a janela parada não tem tique
    (A-JANELA-QUE-NINGUEM-OLHA-PARA-01), e a aba à vista com o estado imóvel só tem o do relógio
    do tique lento (O-ESTADO-QUE-A-ABA-PEDE-01, parte D); essas fases andam pelo relógio do
    roteiro."""
    agora = time.monotonic() if agora is None else agora
    fora.fases[nome] = quantos
    marcas = fora.passos if pelo_passo else [x.t for x in fora.ticks]
    tiques = [t for t in marcas if de <= t <= ate]
    if len(tiques) >= quantos:
        return True
    if agora - de < teto_s:
        return False
    fora.famintas[nome] = (len(tiques), agora - de, _maior_buraco(de, tiques, agora))
    passos = getattr(fora, "passos", None)
    if passos is not None:
        fora.lacos[nome] = _maior_buraco(de, [p for p in passos if de <= p <= agora], agora)
    return True


def _virgula(x: float) -> str:
    return f"{x:.1f}".replace(".", ",")


def _o_tique_parou_com_o_laco_andando(
        buraco: float, laco: float | None, fora: Any = None) -> bool:
    """A fome é do PRODUTO? O tique e o `passo` do roteiro rodam no mesmo laço"""
    if laco is None:
        return False
    return buraco > 3 * max(laco, _nominal_s(1, fora))


def _sem_fome(fora: Any, *nomes: str) -> None:
    """Reprova, com a causa escrita, se alguma destas fases bateu o teto."""
    for nome in nomes:
        if nome in fora.famintas:
            tiques, segundos, buraco = fora.famintas[nome]
            laco = getattr(fora, "lacos", {}).get(nome)
            if _o_tique_parou_com_o_laco_andando(buraco, laco, fora):
                causa = (f"o laço do GTK andou (maior buraco dele: {_virgula(laco or 0.0)} "
                         "s) e o tique parou: é o produto, e não a máquina")
            else:
                causa = "o laço do GTK andou devagar demais para medir"
            raise AssertionError(
                f"a fase {nome} juntou {tiques} de {fora.fases[nome]} tiques em "
                f"{_virgula(segundos)} s (maior buraco: {_virgula(buraco)} s): {causa}")


def _na_cadencia(mp: pytest.MonkeyPatch, hv: Any, ms: int) -> None:
    """A cadência do piloto em `ms`: o `TIQUE_MS` do módulo e o intervalo do leitor do estado.

    O `LeitorDoEstado` leva `TIQUE_MS / 1000` como padrão da DEFINIÇÃO (lido quando o módulo
    carrega), então trocar a constante não o alcança: o `__init__` ganha o intervalo da cadência."""
    from hefesto_dualsense4unix.interface.pacotes import a05_vibracao as a05

    razao = float(TIQUE_REAL_MS) / float(ms)
    mp.setattr(hv, "TIQUE_MS", ms)
    mp.setattr(a05, "SEGUNDOS_ENTRE_BATIMENTOS", a05.SEGUNDOS_ENTRE_BATIMENTOS / razao)
    original = hv.LeitorDoEstado.__init__

    def init(self: Any, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("intervalo", ms / 1000.0)
        original(self, *args, **kwargs)

    mp.setattr(hv.LeitorDoEstado, "__init__", init)


def _correr(publicado: pathlib.Path, pagina: str, n: int, roteiro: Any, *,
            anda: str = "", teto_s: float | None = None,
            ajuste: Any = None, teto_da_fase_s: float | None = None,
            tempo_real: bool = False, atraso_da_pintura_s: float = 0.0) -> SimpleNamespace:
    """Roda o piloto oculto na página pedida, com `n` controles, e segue o `roteiro`.

    Por padrão a corrida anda na cadência ACELERADA (`CADENCIA_ACELERADA_MS`): o `hv.TIQUE_MS` e
    o intervalo do leitor do estado (que o guarda como padrão de definição) são trocados, e o
    resto do tempo do cenário anda na mesma razão. `tempo_real=True` é a cadência do produto.
    `atraso_da_pintura_s` segura a volta de cada pintura esse tanto de relógio de parede: o WebKit
    de uma máquina cheia, sem carregar a máquina. Quando o roteiro acaba, o tique para e a corrida
    espera a volta das pinturas no ar (até `_teto_da_espera_s`): a que não voltou foi perdida.
    A semeadura de perfis fica desligada na corrida, chame quem chamar: a fixture de módulo roda
    antes do isolamento por teste, e a janela não cria perfil dos jogos da máquina de quem roda."""
    cadencia_ms = None if tempo_real else CADENCIA_ACELERADA_MS
    gtk = _gtk()
    from gi.repository import GLib

    import hefesto_vivo as hv
    from hefesto_dualsense4unix.app import audio_saida
    from hefesto_dualsense4unix.integrations import eleicao_de_microfone as el
    from hefesto_dualsense4unix.integrations import ondas_de_som
    from hefesto_dualsense4unix.interface import onde
    from hefesto_dualsense4unix.interface.pacotes import a02_controles as a02
    from hefesto_dualsense4unix.interface.pacotes import a05_vibracao as a05
    from hefesto_dualsense4unix.profiles.loader import SEED_SKIP_ENV_VAR

    estado = _Estado(n, anda)
    fora = SimpleNamespace(ticks=[], pinturas=[], marcos={}, estado=estado,
                           pactl=[], ponte=_PonteDeMentira(), mudas=False,
                           avaliados={}, piloto=None, avisos=[], acabou=False,
                           comeco=0.0, fases={}, famintas={},
                           passos=[], no_passo=[], lacos={}, voos=[], fim=0.0, drenando=0.0,
                           teto_da_fase_s=teto_da_fase_s, cadencia_ms=cadencia_ms)
    if teto_s is None:
        teto_s = 8 * max(_teto_da_fase_s(fora, TIQUES_POR_FASE), _teto_da_espera_s(fora)) + 30.0

    def pactl(argv: list[str]) -> str:
        fora.pactl.append((time.monotonic(), " ".join(argv)))
        return ""

    def pactl_da_eleicao(argv: list[str]) -> tuple[int, str]:
        fora.pactl.append((time.monotonic(), " ".join(argv)))
        return (1, "")

    with pytest.MonkeyPatch.context() as mp:
        mp.setenv(SEED_SKIP_ENV_VAR, "1")
        mp.setattr(hv.mesa_viva, "estado_do_daemon", estado)
        mp.setattr(hv, "ponte", fora.ponte)
        mp.setattr(onde, "PUBLICADO", publicado)
        mp.setattr(a02, "_ENDERECOS", None)
        mp.setattr(audio_saida, "rodar_leitura", pactl)
        mp.setattr(el, "_rodar", pactl_da_eleicao)
        mp.setattr(ondas_de_som, "_LIGADO", [False])
        mp.setattr(a02, "no_do_microfone",
                   lambda c: f"mic-{c.get('uniq')}" if isinstance(c, dict) else "")
        if cadencia_ms is not None:
            _na_cadencia(mp, hv, cadencia_ms)
        if ajuste is not None:
            ajuste(mp, hv)
        piloto = hv.Piloto(_args())
        fora.piloto = piloto
        fora.relogio_s = float(hv.TIQUE_MS * hv.TIQUES_DO_TIQUE_LENTO) / 1000.0
        original_perguntar = piloto.ponte.perguntar
        no_tique = [False]

        def perguntar(js: str, cb: Any) -> None:
            carga = _carga_do_pedido(js)
            if carga is None:
                original_perguntar(js, cb)
                return
            no_tique[0] = True
            fora.pinturas.append((time.monotonic(), carga, len(js)))
            voo = [time.monotonic(), None]
            fora.voos.append(voo)

            def voltou(valor: Any, erro: Any) -> None:
                voo[1] = time.monotonic()
                cb(valor, erro)

            def segurada(valor: Any, erro: Any) -> None:
                def solta() -> bool:
                    voltou(valor, erro)
                    return False

                GLib.timeout_add(int(atraso_da_pintura_s * 1000), solta)

            original_perguntar(js, segurada if atraso_da_pintura_s else voltou)

        piloto.ponte.perguntar = perguntar
        tique_original = piloto._tique
        mandar_original = piloto._o_que_mandar
        no_mandar: list[Any] = [None]

        def o_que_mandar(carga: dict[str, Any]) -> dict[str, Any]:
            no_mandar[0] = _giro_da_carga(carga)
            enviar: dict[str, Any] = mandar_original(carga)
            return enviar

        piloto._o_que_mandar = o_que_mandar

        def tique() -> bool:
            if fora.acabou:
                return False
            if fora.drenando:
                return True
            no_tique[0] = False
            no_mandar[0] = None
            no_ar, voos = piloto._pintura_no_ar, piloto._pulados_por_voo
            volta: bool = tique_original()
            fora.ticks.append(SimpleNamespace(
                t=time.monotonic(), escondida=piloto._escondida, pintou=no_tique[0],
                voo=no_ar and piloto._pulados_por_voo > voos,
                livre=no_mandar[0] is not None, giro=no_mandar[0],
                produtivos=piloto.tiques.get(pagina, 0),
                leituras=estado.leituras, pactl=len(fora.pactl),
                batidas=fora.ponte.chamadas.count("rumble_set_checked"),
                externos=fora.ponte.chamadas.count("resultado"),
                ondas=len(ondas_de_som.o_de_sempre()._desejado)))
            if not volta and piloto._escondida:
                fora.marcos["desarmou"] = fora.ticks[-1].t
            return volta

        piloto._tique = tique
        mudou_original = piloto._a_janela_mudou

        def a_janela_mudou(escondida: bool) -> None:
            if escondida != piloto._escondida:
                fora.avisos.append((time.monotonic(), escondida, estado.leituras))
            mudou_original(escondida)

        piloto._a_janela_mudou = a_janela_mudou
        comeco = [0.0]

        def passo() -> bool:
            fora.passos.append(time.monotonic())
            fora.no_passo.append(SimpleNamespace(
                t=fora.passos[-1], leituras=estado.leituras, escondida=piloto._escondida,
                batidas=fora.ponte.chamadas.count("rumble_set_checked"),
                externos=fora.ponte.chamadas.count("resultado"),
                ondas=len(ondas_de_som.o_de_sempre()._desejado)))
            if fora.drenando:
                no_ar = any(v[1] is None for v in fora.voos)
                if no_ar and time.monotonic() - fora.drenando < _teto_da_espera_s(fora):
                    return True
                return _fechar()
            if not piloto.pronto or not piloto.tela.na_aba:
                return True
            if piloto.pagina != pagina:
                if "indo" not in fora.marcos:
                    fora.marcos["indo"] = time.monotonic()
                    piloto._ir(pagina)
                return True
            if not comeco[0]:
                comeco[0] = fora.comeco = time.monotonic()
                a05._EM_TESTE.add(str(estado.base["controllers"][0]["uniq"]))
                a05._BATEU_EM.clear()
            if roteiro(fora, piloto, time.monotonic() - comeco[0]):
                return True
            fora.drenando = time.monotonic()
            return True

        def _fechar() -> bool:
            with contextlib.suppress(SystemExit):
                try:
                    piloto._relatar()
                except SystemExit:
                    fora.mudas = True
            gtk.main_quit()
            return False

        guarda = GLib.timeout_add(int(teto_s * 1000), gtk.main_quit)
        GLib.timeout_add(int(_passo_s(fora) * 1000), passo)
        try:
            gtk.main()
        finally:
            fora.acabou = True
            fora.fim = time.monotonic()
            piloto.pronto = False
            GLib.source_remove(guarda)
            a05.parar_o_teste()
            piloto._estado_vivo.parar()
            piloto.tela.janela.destroy()
            ondas_de_som.o_de_sempre().seguir({})
    assert comeco[0], f"a página {pagina} nunca ficou de pé"
    return fora


def _giro_da_carga(carga: dict[str, Any]) -> dict[Any, Any]:
    """Os campos do giroscópio de cada coluna na carga que o tique decide: o que a página vê."""
    colunas = carga.get("colunas") if isinstance(carga, dict) else None
    pares = colunas.items() if isinstance(colunas, dict) else enumerate(colunas or ())
    return {chave: {k: v for k, v in campos.items() if k.startswith("giro")}
            for chave, campos in pares if isinstance(campos, dict)}


def _inteira(carga: dict[str, Any]) -> bool:
    """A carga inteira traz a FITA e o ALVO, que a diferença só traz se mudarem."""
    return "alvo" in carga and "fita" in carga


def _teto_da_espera_s(fora: Any = None) -> float:
    """O teto de uma ESPERA pelo produto (o `escondeu`, o `voltou`, uma leitura)."""
    return VEZES_O_NOMINAL * _nominal_s(TIQUES_POR_FASE, fora)


def _pinturas_voltaram(fora: Any, de: float, teto_s: float, quantas: int = 1) -> bool:
    """`quantas` pinturas mandadas desde `de` voltaram, ou a fase bateu o teto (e a régua reprova).

    Na cadência acelerada 40 tiques são 0,4 s, e com a máquina cheia a ida e a volta do WebKit
    passam disso (06/12/2026, 4 laços no núcleo: «40 de 40 tiques pulados por voo»). Pular o
    tique com a pintura no ar é o produto certo: a fase espera as voltas que a régua cobra."""
    voltaram = sum(1 for envio, volta in fora.voos if envio >= de and volta is not None)
    return voltaram >= quantas or time.monotonic() - de >= teto_s


def _roteiro_esconde_e_volta(fora: Any, piloto: Any, _t: float) -> bool:
    """40 tiques nominais à vista, 40 passos escondida, 40 tiques nominais de volta, contados em
    passos do roteiro: o estado imóvel não anda o tique. As fases à vista esperam também a volta
    de uma pintura."""
    marcos = fora.marcos
    quantos = TIQUES_POR_FASE
    teto = _teto_da_fase_s(fora, quantos)
    if "esconde" not in marcos:
        if not (_fase(fora, "à vista", fora.comeco, _passos_de(fora, quantos), teto,
                      pelo_passo=True)
                and _pinturas_voltaram(fora, fora.comeco, teto)):
            return True
        marcos["esconde"] = time.monotonic()
        piloto.tela.janela.hide()
        return True
    if "mostra" not in marcos:
        if "escondeu" not in marcos:
            if piloto._escondida:
                marcos["escondeu"] = time.monotonic()
            elif time.monotonic() - marcos["esconde"] < _teto_da_espera_s(fora):
                return True
            else:
                return _mostrar(fora, piloto)
        de, ate = _janela_escondida(fora)
        if not _fase(fora, "escondida", de, quantos, teto, ate=ate, pelo_passo=True):
            return True
        return _mostrar(fora, piloto)
    if "voltou" not in marcos:
        if piloto._escondida or "escondeu" not in marcos:
            return bool(time.monotonic() - marcos["mostra"] < _teto_da_espera_s(fora))
        marcos["voltou"] = time.monotonic()
    de_volta = _janela_escondida(fora)[1]
    return not (_fase(fora, "de volta", de_volta, _passos_de(fora, quantos), teto,
                      pelo_passo=True)
                and _pinturas_voltaram(fora, de_volta, teto))


def _mostrar(fora: Any, piloto: Any) -> bool:
    """A volta: o daemon passa a demorar como o de verdade, e a janela reaparece."""
    fora.marcos["mostra"] = time.monotonic()
    fora.estado.atraso_s = ATRASO_NA_VOLTA_S / _razao(fora)
    piloto.tela.janela.show_all()
    return True


CENARIOS = [(p, n) for p in ("01-jogar.html", "08-conexoes.html")
            for n in (1, 2, 4)]


def _janela_escondida(fora: Any) -> tuple[float, float]:
    """A fase escondida, com UM dono: `(de, ate)`, para o roteiro contar e as"""
    de = max(fora.marcos["escondeu"] + ASSENTAR_S / _razao(fora),
             fora.marcos.get("desarmou", 0.0) + 1e-6)
    ate = next((t for t, escondida, _ in fora.avisos
                if not escondida and t >= fora.marcos["esconde"]),
               fora.marcos.get("mostra", float("inf")))
    return de, ate


def _entre(fora: Any, de: float, ate: float) -> list[Any]:
    return [x for x in fora.ticks if de <= x.t <= ate]


def _passos_entre(fora: Any, de: float, ate: float) -> list[Any]:
    """O que o roteiro anotou a cada passo em `[de, ate]`: anda com a janela parada."""
    return [x for x in fora.no_passo if de <= x.t <= ate]


def _a_escondida_nao_trabalha(fora: Any) -> None:
    """As contas da R1 sobre a fase escondida de um cenário (ver a régua)."""
    assert "escondeu" in fora.marcos, (
        "a página nunca disse que estava escondida — o `hide()` da janela oculta "
        "não chegou ao `document.hidden`, ou o aviso não chegou ao piloto")
    _sem_fome(fora, "escondida")
    de, ate = _janela_escondida(fora)
    dentro = _passos_entre(fora, de, ate)
    assert len(dentro) >= 25, f"poucos passos escondidos para medir: {len(dentro)}"
    tiques = _entre(fora, de, ate)
    assert not tiques, (
        f"{len(tiques)} tique(s) com a janela parada em {fora.pagina} com {fora.n} "
        "controle(s): o temporizador do tique não se desarmou")
    pinturas = [p for p in fora.pinturas if de <= p[0] <= ate]
    assert not pinturas, (
        f"{len(pinturas)} pintura(s) com a janela escondida em "
        f"{fora.pagina} com {fora.n} controle(s)")
    leituras = dentro[-1].leituras - dentro[0].leituras
    assert leituras <= 1, (
        f"{leituras} leitura(s) do estado em {dentro[-1].t - dentro[0].t:.1f} s "
        "com a janela parada: o leitor espera a volta, sem prazo (no máximo a que estava no ar)")
    pactl = [c for t, c in fora.pactl if de <= t <= ate]
    assert not pactl, f"`pactl` com a janela escondida: {pactl[:4]}"
    assert all(x.ondas == 0 for x in dentro), (
        "as ondas seguiram querendo nós com a janela escondida")


def _o_teste_para_escondido(fora: Any) -> None:
    """Esconder larga o teste de motor: o coração bateu antes e não bate com a janela escondida.

    O-TESTE-DE-VIBRACAO-PARA-QUANDO-A-JANELA-SE-ESCONDE-01 trocou a régua que cobrava o batimento
    escondido («esconder não é largar», de 25/09/2026): o teste que ninguém vê não renova o teto."""
    _sem_fome(fora, "escondida")
    de, ate = _janela_escondida(fora)
    antes = [x for x in fora.ticks if x.t < fora.marcos["esconde"]]
    assert antes and antes[-1].batidas >= 1, (
        "o coração nem bateu com a janela à vista: a régua não provaria nada")
    dentro = _passos_entre(fora, de, ate)
    batidas = dentro[-1].batidas - dentro[0].batidas
    assert batidas == 0, (
        f"{batidas} batida(s) do coração em {ate - de:.1f} s com a janela escondida: "
        "o teste de motor seguiu renovando depois de esconder")


def _com_carga(roteiro: Any, *, buraco_s: float = 0.0, lento_s: float = 0.0) -> Any:
    """O roteiro com a máquina ocupada, SEM carregar a máquina do usuário.

    A carga é pedida em segundos DO PRODUTO e anda na razão da corrida: um buraco de 1,4 s no
    tempo real é um buraco de 0,14 s na acelerada, os mesmos 14 tiques."""
    def com_carga(fora: Any, piloto: Any, t: float) -> bool:
        seguir = roteiro(fora, piloto, t)
        if buraco_s and "esconde" in fora.marcos and "buraco" not in fora.marcos:
            fora.marcos["buraco"] = time.monotonic()
            time.sleep(buraco_s / _razao(fora))
        if lento_s and piloto._escondida:
            time.sleep(lento_s / _razao(fora))
        return bool(seguir)

    return com_carga


CARGAS = {"buraco": {"buraco_s": 1.4}, "laco-lento": {"lento_s": 0.2}}


def cenarios_da(pagina: str) -> list[tuple[str, int]]:
    """Os cenários de `esconde_e_volta` que são desta página (1, 2 e 4 controles)."""
    return [c for c in CENARIOS if c[0] == pagina]


def ids_dos_cenarios(cenarios: list[tuple[str, int]]) -> list[str]:
    return [f"{p[:2]}-{n}-controles" for p, n in cenarios]


CENARIO_NO_TEMPO_REAL = 1


def esconde_e_volta_de(publicado: pathlib.Path, cenario: tuple[str, int]) -> SimpleNamespace:
    """O cenário: o piloto oculto na página, 40 tiques à vista, escondido e de volta."""
    pagina, n = cenario
    fora = _correr(publicado, pagina, n, _roteiro_esconde_e_volta,
                   tempo_real=n == CENARIO_NO_TEMPO_REAL)
    fora.pagina, fora.n = pagina, n
    return fora


def _a_volta_leva_a_carga_inteira(fora: Any) -> None:
    assert "voltou" in fora.marcos, "a página nunca disse que voltou à vista"
    _sem_fome(fora, "de volta")
    voltou, _, leituras_na_volta = next(
        a for a in fora.avisos if not a[1] and a[0] >= fora.marcos["esconde"])
    depois = [x for x in fora.ticks if x.t >= voltou and not x.escondida]
    primeiro = next((i for i, x in enumerate(depois) if x.pintou), None)
    assert primeiro is not None and primeiro < 3, (
        f"a primeira pintura da volta saiu no tique {primeiro} — o teto é 3")
    pintura = next(p for p in fora.pinturas if p[0] >= voltou)
    assert _inteira(pintura[1]), (
        f"a primeira pintura da volta não é a carga inteira: {sorted(pintura[1])}")
    assert depois[primeiro].leituras > leituras_na_volta, (
        "a volta pintou antes de o leitor trazer um estado novo")


def _trocar_de_aba_nao_e_esconder(fora: Any) -> None:
    antes = [a for a in fora.avisos if a[0] < fora.marcos["esconde"]]
    assert not antes, (
        f"{len(antes)} troca(s) de visibilidade antes de a janela se esconder, "
        f"indo para {fora.pagina}: {[(round(t - antes[0][0], 3), e) for t, e, _ in antes]}")
    trocas = [e for _, e, _ in fora.avisos]
    assert trocas == [True, False], f"as trocas da janela foram {trocas}"


def _parada_pinta_so_as_cargas_inteiras(fora: Any) -> None:
    """Com o estado imóvel, a fase à vista tem só os tiques do relógio do tique lento, cada um com
    o da carga pronta que ele pediu (mais as gerações que a abertura ainda traz), e no máximo 5
    pinturas. O relógio de `TIQUE_MS` daria dez vezes os do relógio."""
    _sem_fome(fora, "à vista")
    de, ate = fora.comeco, fora.marcos["esconde"]
    janela = [x for x in fora.ticks if de <= x.t < ate]
    relogio_s = fora.relogio_s
    teto = 2 * int((ate - de) / relogio_s) + 5
    assert len(janela) <= teto, (
        f"{len(janela)} tiques em {_virgula(ate - de)} s com o estado imóvel em {fora.pagina} "
        f"({fora.n} controle(s)), e o relógio do tique é de {_virgula(relogio_s)} s: o tique "
        "voltou a andar pelo relógio, e não pelo estado novo")
    pintaram = sum(1 for x in janela if x.pintou)
    assert pintaram <= 5, (
        f"{pintaram} pinturas em {len(janela)} tiques com o estado imóvel em "
        f"{fora.pagina} ({fora.n} controle(s)) — o tique voltou a mandar a carga "
        "inteira")


def _sequencias_no_ar(fora: Any, ticks: list[Any]) -> list[tuple[int, int, float | None, float]]:
    """As sequências de tiques pulados por voo: `(início, tamanho, volta, último pulado)`.

    A pintura que prendeu a sequência é a última enviada antes do primeiro tique pulado; `volta`
    é quando essa pintura voltou (`None`, nunca). O tique e a volta rodam no mesmo laço do GTK,
    então a ordem entre os dois é exata, e não depende de quanto a máquina demora."""
    saida = []
    for voo, grupo in itertools.groupby(enumerate(ticks), key=lambda par: par[1].voo):
        if not voo:
            continue
        seguidos = list(grupo)
        primeiro, ultimo = seguidos[0][1].t, seguidos[-1][1].t
        _envio, volta = max((v for v in fora.voos if v[0] <= primeiro),
                            key=lambda v: v[0], default=(primeiro, None))
        saida.append((seguidos[0][0], len(seguidos), volta, ultimo))
    return saida


def _a_aba_quieta_nao_e_muda(fora: Any) -> None:
    """A aba à vista pinta: toda pintura que vai ao ar volta, nenhum tique se pula por voo depois
    da volta, e cada fase à vista conta tique produtivo. Não é teto de tempo nem piso de tiques,
    que mediriam a latência da máquina."""
    _sem_fome(fora, "à vista", "de volta")
    assert "voltou" in fora.marcos, "a página nunca disse que voltou à vista"
    antes = next((x.produtivos for x in reversed(fora.ticks) if x.t < fora.comeco), 0)
    de_volta = _janela_escondida(fora)[1]
    depois = next((x.produtivos for x in reversed(fora.ticks) if x.t < de_volta), 0)
    fases = (("à vista", _entre(fora, fora.comeco, fora.marcos["esconde"]), antes),
             ("de volta", _entre(fora, de_volta, fora.drenando or fora.fim), depois))
    for nome, ticks, base in fases:
        for inicio, tamanho, volta, ultimo in _sequencias_no_ar(fora, ticks):
            onde_ = (f"{fora.pagina} ({fora.n} controle(s)), fase {nome}: {tamanho} tique(s) "
                     f"seguido(s) pulado(s) por voo, do {inicio + 1}º ao "
                     f"{inicio + tamanho}º da fase")
            assert volta is not None, f"{onde_}, e a pintura que os prendeu nunca voltou"
            assert ultimo <= volta, (
                f"{onde_}, e o último saiu {(ultimo - volta) * 1000:.0f} ms depois de a pintura "
                "voltar: a volta não soltou o tique")
        assert ticks and ticks[-1].produtivos > base, (
            f"{fora.pagina} ({fora.n} controle(s)), fase {nome}: nenhum tique produtivo em "
            f"{len(ticks)} tiques ({sum(1 for x in ticks if x.voo)} pulados por voo)")
    assert not fora.mudas, f"o relato acusou {fora.pagina} de aba muda"


def _roteiro_so_o_giro(fora: Any, _piloto: Any, _t: float) -> bool:
    """15 tiques para a página assentar e 40 com só o giroscópio mexendo."""
    if "medindo" not in fora.marcos:
        if _fase(fora, "aquecendo", fora.comeco, 15, _teto_da_fase_s(fora, 15)):
            fora.marcos["medindo"] = time.monotonic()
        return True
    teto = _teto_da_fase_s(fora, TIQUES_POR_FASE)
    return not (_fase(fora, "giro", fora.marcos["medindo"], TIQUES_POR_FASE, teto)
                and _pinturas_voltaram(fora, fora.marcos["medindo"], teto, quantas=2))


def _o_giro_que_mudou_pintou(fora: Any, de: float, ate: float) -> int:
    """Todo tique livre em que o giro da carga mudou desde o tique livre anterior pintou.

    Livre é o tique que chegou a decidir a carga (nem pulado por voo, nem pelo custo do anterior):
    quantos são depende da máquina, e o que se cobra é que nenhum deles cale um giro novo."""
    anterior = next((x.giro for x in reversed(fora.ticks) if x.t < de and x.livre), None)
    mudaram = 0
    for i, x in enumerate(t for t in fora.ticks if de <= t.t <= ate):
        if not x.livre:
            continue
        if x.giro != anterior:
            mudaram += 1
            assert x.pintou, (
                f"o {i + 1}º tique da fase do giro estava livre, o giro da carga mudou, e o "
                "tique não pintou")
        anterior = x.giro
    return mudaram


def _so_o_giro_vai(fora: Any) -> None:
    """Todo giro novo pinta, e toda pintura que não é inteira leva só as chaves do giroscópio."""
    _sem_fome(fora, "aquecendo", "giro")
    de = fora.marcos["medindo"]
    ate = [x for x in fora.ticks if x.t >= de][-1].t
    pinturas = [c for t, c, _ in fora.pinturas if de <= t <= ate]
    mudaram = _o_giro_que_mudou_pintou(fora, de, ate)
    assert mudaram, "nenhum tique livre viu o giro mudar: a régua não provou nada"
    assert any(not _inteira(c) for c in pinturas), (
        f"{len(pinturas)} pintura(s), todas inteiras: a diferença do giro nunca saiu sozinha")
    inteiras = [c for c in pinturas if _inteira(c)]
    assert len(inteiras) <= 5, f"{len(inteiras)} cargas inteiras na fase do giro"
    outras: set[str] = set()
    for c in pinturas:
        if _inteira(c):
            continue
        assert set(c) <= {"colunas"}, f"a diferença levou {sorted(c)}"
        for campos in c["colunas"].values():
            outras |= {k for k in campos if not k.startswith("giro")}
    assert not outras, f"só o giro mexeu e a diferença levou {sorted(outras)}"
