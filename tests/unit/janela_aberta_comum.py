from __future__ import annotations

import argparse
import contextlib
import copy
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


TIQUE_REAL_MS = 100
CADENCIA_ACELERADA_MS = 10


def _estado_da_fixture(n: int) -> dict[str, Any]:
    d: dict[str, Any] = json.loads(FIXTURE.read_text(encoding="utf-8"))
    d["controllers"] = [d["controllers"][i] for i in MESAS[n]]
    return d


class _Estado:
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
    import hefesto_vivo as hv

    ms = getattr(fora, "cadencia_ms", None) or hv.TIQUE_MS
    return float(quantos * ms) / 1000.0


def _razao(fora: Any) -> float:
    return float(TIQUE_REAL_MS) / float(getattr(fora, "cadencia_ms", None) or TIQUE_REAL_MS)


def _passo_s(fora: Any) -> float:
    return max(5, int(50 / _razao(fora))) / 1000.0


def _teto_da_fase_s(fora: Any, quantos: int) -> float:
    proprio = getattr(fora, "teto_da_fase_s", None)
    return float(proprio) if proprio else VEZES_O_NOMINAL * _nominal_s(quantos, fora)


def _na_cadencia(mp: pytest.MonkeyPatch, hv: Any, ms: int) -> None:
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
    colunas = carga.get("colunas") if isinstance(carga, dict) else None
    pares = colunas.items() if isinstance(colunas, dict) else enumerate(colunas or ())
    return {chave: {k: v for k, v in campos.items() if k.startswith("giro")}
            for chave, campos in pares if isinstance(campos, dict)}


def _teto_da_espera_s(fora: Any = None) -> float:
    return VEZES_O_NOMINAL * _nominal_s(TIQUES_POR_FASE, fora)


