from __future__ import annotations

import asyncio
import json
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.backend_pydualsense import PyDualSenseController
from hefesto_dualsense4unix.core.trigger_effects import build_from_name, off
from hefesto_dualsense4unix.daemon import connection
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles import schema as esquema
from hefesto_dualsense4unix.profiles.autoswitch import AutoSwitcher
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.profiles.schema import MatchCriteria, Profile
from hefesto_dualsense4unix.utils import session
from hefesto_dualsense4unix.utils.xdg_paths import profiles_dir

from tests.conftest import EnvelopeDeTransporte, envelope_de

RAIZ = Path(__file__).resolve().parents[2]
FABRICA = RAIZ / "assets" / "profiles_default"
ASSET = FABRICA / "freestyle.json"

MESA: tuple[tuple[str, str], ...] = (
    ("AA:BB:CC:00:00:01", "usb"),
    ("AA:BB:CC:00:00:02", "bt"),
    ("AA:BB:CC:00:00:03", "usb"),
    ("AA:BB:CC:00:00:04", "bt"),
)

JANELA_DO_JOGO = "steam_app_9931993"
JOGO = "Ficticio07"

CAMINHOS = ("sessao-vazia", "sessao-com-perfil-de-janela", "sessao-com-o-freestyle",
            "sessao-vazia-com-perfil-de-jogo")

OFFSETS_DO_GATILHO = {"right": (10, 11, 19), "left": (21, 22, 30)}


@pytest.fixture
def semeadura_ligada(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(loader.SEED_SKIP_ENV_VAR, raising=False)
    monkeypatch.setattr(loader, "_seed_attempted", False)
    monkeypatch.setattr(loader, "_DEFAULT_SEED_SOURCE_DIRS", (FABRICA,))
    monkeypatch.setattr(loader, "_talvez_semear_jogos", lambda: None)


class _FioDeMentira:
    def __init__(self) -> None:
        self.quadros: list[bytes] = []

    def write(self, quadro: bytes) -> int:
        self.quadros.append(bytes(quadro))
        return len(quadro)


def _mesa_de_quatro(
    fabrica_de_ensaio: Any,
) -> tuple[PyDualSenseController, list[tuple[Any, EnvelopeDeTransporte]]]:
    ctl = PyDualSenseController()
    pecas: list[tuple[Any, EnvelopeDeTransporte]] = []
    for mac, transporte in MESA:
        envelope = envelope_de(transporte)
        handle = fabrica_de_ensaio(envelope)
        handle.device = _FioDeMentira()
        ctl._handles[mac] = handle
        pecas.append((handle, envelope))
    return ctl, pecas


async def _bloqueante(fn: Any, *args: Any) -> Any:
    return fn(*args)


def _boot(controle: Any, store: StateStore, *, nativo: bool = False) -> None:
    asyncio.run(connection.restore_last_profile(SimpleNamespace(  # type: ignore[arg-type]
        controller=controle, store=store, _run_blocking=_bloqueante,
        _native_mode=nativo)))


def _o_jogo_de_janela() -> None:
    loader.save_profile(Profile(name=JOGO,
                                match=MatchCriteria(window_class=[JANELA_DO_JOGO]),
                                priority=80))


def _prepara_a_sessao(caminho: str) -> None:
    if caminho != "sessao-vazia":
        _o_jogo_de_janela()
    if caminho == "sessao-com-perfil-de-janela":
        session.save_last_profile(JOGO)
        session.save_active_marker(JOGO)
    elif caminho == "sessao-com-o-freestyle":
        session.save_last_profile(loader.NOME_DO_PADRAO)
        session.save_active_marker(loader.NOME_DO_PADRAO)
    loader.load_all_profiles()


def _o_gatilho_no_fio(handle: Any, envelope: EnvelopeDeTransporte) -> dict[str, tuple[int, ...]]:
    report = handle.prepareReport()
    assert envelope.problemas_do_envelope(report) == [], envelope.nome
    common = envelope.extrair_common(report)
    lidos: dict[str, tuple[int, ...]] = {}
    for lado, (modo, forcas, setima) in OFFSETS_DO_GATILHO.items():
        lidos[lado] = (common[modo], *common[forcas:forcas + 6], common[setima])
    return lidos


GATILHO_DO_FREESTYLE = {"mode": "Rigid", "params": [5, 200]}


def _o_gatilho_de_nascimento() -> tuple[int, ...]:
    efeito = build_from_name(esquema.MODO_DE_NASCIMENTO_DO_GATILHO,
                             list(esquema.PARAMS_DE_NASCIMENTO_DO_GATILHO))
    return (int(efeito.mode), *efeito.forces)


def _o_gatilho_do_freestyle() -> tuple[int, ...]:
    efeito = build_from_name(GATILHO_DO_FREESTYLE["mode"], GATILHO_DO_FREESTYLE["params"])
    return (int(efeito.mode), *efeito.forces)


VALE_NO_BOOT = {
    "sessao-vazia": (loader.NOME_DO_PADRAO, True),
    "sessao-com-perfil-de-janela": (JOGO, False),
    "sessao-com-o-freestyle": (None, False),
    "sessao-vazia-com-perfil-de-jogo": (None, False),
}


@pytest.mark.parametrize("caminho", CAMINHOS)
def test_o_boot_deixa_valendo_o_que_o_usuario_escolheu_nos_quatro(
    semeadura_ligada: None, fabrica_de_ensaio: Any, caminho: str,
) -> None:
    _prepara_a_sessao(caminho)
    controle, pecas = _mesa_de_quatro(fabrica_de_ensaio)
    store = StateStore()
    store.set_freestyle_ligado(session.load_freestyle_ligado())

    _boot(controle, store)

    esperado_nome, aceso = VALE_NO_BOOT[caminho]
    assert (store.active_profile, store.freestyle_ligado) == (esperado_nome, aceso), (
        f"{caminho}: o boot terminou com {store.active_profile!r} valendo")
    if esperado_nome is None:
        assert all(h.device.quadros == [] for h, _ in pecas), "sem escolha, nada vai ao fio"
        return
    if esperado_nome == loader.NOME_DO_PADRAO:
        nascimento = _o_gatilho_do_freestyle()
        assert nascimento[0] != int(off().mode)
    else:
        nascimento = _o_gatilho_de_nascimento()
        assert nascimento[0] == int(off().mode)
    no_fio = {f"{mac} ({transporte})": _o_gatilho_no_fio(handle, envelope)
              for (mac, transporte), (handle, envelope) in zip(MESA, pecas, strict=True)}
    esperado = {chave: {"right": nascimento, "left": nascimento} for chave in no_fio}
    assert no_fio == esperado, f"{caminho}: o gatilho que chegou ao fio"


def test_o_boot_nao_reescreve_a_escolha_do_usuario(
    semeadura_ligada: None, fabrica_de_ensaio: Any,
) -> None:
    _prepara_a_sessao("sessao-com-perfil-de-janela")
    controle, _ = _mesa_de_quatro(fabrica_de_ensaio)
    store = StateStore()

    _boot(controle, store)

    import time

    assert (session.load_last_profile(), session.read_active_marker()) == (JOGO, JOGO)
    assert not store.manual_profile_lock_active(time.monotonic()), (
        "o boot armou a trava da troca à mão: ele virou escolha de quem usa")


def test_com_o_modo_ligado_o_jogo_nao_entra_e_desligado_entra(
    semeadura_ligada: None, fabrica_de_ensaio: Any,
) -> None:
    _prepara_a_sessao("sessao-com-o-freestyle")
    controle, _ = _mesa_de_quatro(fabrica_de_ensaio)
    store = StateStore()
    _boot(controle, store)
    gerente = ProfileManager(controller=controle, store=store)

    gerente.activate(loader.NOME_DO_PADRAO, origin="manual")
    assert store.freestyle_ligado is True, "o «Ativar» do Freestyle liga o modo"
    vigia = AutoSwitcher(manager=gerente, window_reader=lambda: {}, store=store)

    for t in (0.0, 0.6, 30.0):
        vigia._tick({"wm_class": "firefox", "wm_name": "Mozilla Firefox"}, t)
    for t in (31.0, 31.6, 60.0):
        vigia._tick({"wm_class": JANELA_DO_JOGO, "wm_name": "Ficticio07"}, t)
    assert store.active_profile == loader.NOME_DO_PADRAO

    gerente.apagar_o_freestyle(None)
    assert (store.active_profile, store.freestyle_ligado) == (None, False)
    for t in (61.0, 61.6):
        vigia._tick({"wm_class": JANELA_DO_JOGO, "wm_name": "Ficticio07"}, t)
    assert store.active_profile == JOGO


@pytest.mark.parametrize("caminho", ["sessao-vazia", "sessao-com-o-freestyle"])
def test_o_boot_nao_entra_por_cima_do_jogo_que_ja_vale(
    semeadura_ligada: None, fabrica_de_ensaio: Any, caminho: str,
) -> None:
    _prepara_a_sessao(caminho)
    controle, pecas = _mesa_de_quatro(fabrica_de_ensaio)
    store = StateStore()
    store.set_active_profile(JOGO)

    _boot(controle, store)

    assert store.active_profile == JOGO
    assert all(h.device.quadros == [] for h, _ in pecas)


def test_no_modo_nativo_o_boot_nao_aplica_perfil_nenhum(
    semeadura_ligada: None, fabrica_de_ensaio: Any,
) -> None:
    _prepara_a_sessao("sessao-com-perfil-de-janela")
    controle, pecas = _mesa_de_quatro(fabrica_de_ensaio)
    store = StateStore()

    _boot(controle, store, nativo=True)

    assert store.active_profile is None
    assert all(h.device.quadros == [] for h, _ in pecas)


class _PonteDoRodape:
    def __init__(self, salva: str | None = None) -> None:
        self.enviados: list[str] = []
        self.salvar_pedido: list[str] = []
        self._salva = salva

    def profile_reaplicar(self, nome: str, *, prender: bool = False) -> dict[str, Any]:
        self.enviados.append(nome)
        return {"active_profile": nome, "mode_aplicado": True, "secoes": {}}

    def salvar_arquivo(self, titulo: str, sugestao: str = "", **_: Any) -> str | None:
        self.salvar_pedido.append(sugestao)
        return self._salva

    def chamar(self, metodo: str, timeout: float | None = None, **params: Any) -> bool:
        return True

    def resultado(self, metodo: str, timeout: float | None = None, **params: Any) -> Any:
        return {"status": "ok"}


def _ctx_sem_perfil() -> Any:
    from hefesto_dualsense4unix.interface.pacotes import Contexto

    return Contexto(state={"connected": True, "active_profile": None},
                    mesa=[], conectados=[], estados={})


@pytest.mark.parametrize("gesto", ["aplicar", "salvar", "exportar"])
def test_os_tres_gestos_sem_perfil_ativo_agem_no_freestyle(
    semeadura_ligada: None, tmp_path: Path, gesto: str,
) -> None:
    from hefesto_dualsense4unix.interface import pacotes
    from hefesto_dualsense4unix.interface.pacotes import rodape

    loader.load_all_profiles()
    assert session.load_freestyle_ligado() is True, "a máquina nova nasce acesa"
    arquivo = profiles_dir() / loader.ARQUIVO_DO_PADRAO
    antes = arquivo.read_bytes()
    levado = tmp_path / "levado.json"
    ponte = _PonteDoRodape(salva=str(levado))
    ctx = _ctx_sem_perfil()

    getattr(rodape, gesto)(ctx, {}, ponte)

    if gesto == "aplicar":
        assert ponte.enviados == [loader.NOME_DO_PADRAO]
        assert arquivo.read_bytes() == antes, "o Aplicar não grava"
    elif gesto == "salvar":
        assert json.loads(arquivo.read_text(encoding="utf-8"))["name"] == "Freestyle"
        historico = profiles_dir() / loader.HISTORICO_DIR_NAME / loader.SLUG_DO_PADRAO
        assert [c.read_bytes() for c in sorted(historico.glob("*.json"))] == [antes]
    else:
        assert levado.read_bytes() == antes
        assert ponte.salvar_pedido[0].endswith(f"hefesto-{loader.ARQUIVO_DO_PADRAO}")
    dicas = pacotes.topo(ctx)
    assert "no perfil Freestyle" in dicas["rodape.salvar"]
    assert "o perfil Freestyle" in dicas["rodape.exportar"]


@pytest.mark.parametrize("gesto", ["aplicar", "exportar"])
def test_sem_freestyle_no_disco_os_tres_recusam_dizendo(
    semeadura_ligada: None, tmp_path: Path, gesto: str,
) -> None:
    from hefesto_dualsense4unix.interface.pacotes import rodape

    loader.load_all_profiles()
    (profiles_dir() / loader.ARQUIVO_DO_PADRAO).unlink()
    levado = tmp_path / "levado.json"
    ponte = _PonteDoRodape(salva=str(levado))

    with pytest.raises(ValueError, match="não há perfil ativo"):
        getattr(rodape, gesto)(_ctx_sem_perfil(), {}, ponte)

    assert ponte.enviados == [] and ponte.salvar_pedido == []
    assert not levado.exists()
    assert list(profiles_dir().glob("*.json")) == []


def test_sem_perfil_ativo_o_salvar_grava_no_computador_e_nao_inventa_perfil(
    semeadura_ligada: None, tmp_path: Path,
) -> None:
    from hefesto_dualsense4unix.interface.pacotes import rodape
    from hefesto_dualsense4unix.utils.maquina import caminho_da_maquina

    loader.load_all_profiles()
    (profiles_dir() / loader.ARQUIVO_DO_PADRAO).unlink()
    ponte = _PonteDoRodape(salva=str(tmp_path / "levado.json"))

    rodape.salvar(_ctx_sem_perfil(), {}, ponte)

    assert list(profiles_dir().glob("*.json")) == []
    assert caminho_da_maquina().is_file(), "o Salvar sem perfil não gravou o computador"


def _grava(pasta: Path, dados: dict[str, Any]) -> bytes:
    pasta.mkdir(parents=True, exist_ok=True)
    bruto = (json.dumps(dados, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    (pasta / loader.ARQUIVO_DO_PADRAO).write_bytes(bruto)
    return bruto


def _copias(pasta: Path) -> list[bytes]:
    historico = pasta / loader.HISTORICO_DIR_NAME / loader.SLUG_DO_PADRAO
    return [c.read_bytes() for c in sorted(historico.glob("*.json"))]


@pytest.mark.parametrize("versao", range(6), ids=[
    "22-04-fe27e7b2a", "22-04-d08b5995d", "23-04-34503c512",
    "28-06-425429a7e", "20-07-c81846696", "24-09-o-modo-freestyle-03"])
def test_a_copia_de_fabrica_antiga_vira_a_de_hoje_e_tem_volta(
    semeadura_ligada: None, versao: int,
) -> None:
    pasta = profiles_dir(ensure=True)
    bruto = _grava(pasta, loader._FABRICAS_ANTERIORES_DO_FREESTYLE[versao])
    (pasta / loader.SEED_MARKER_NAME).write_text("freestyle.json\n", encoding="utf-8")

    assert [p.name for p in loader.load_all_profiles()] == ["Freestyle"]

    assert (pasta / loader.ARQUIVO_DO_PADRAO).read_bytes() == ASSET.read_bytes()
    assert _copias(pasta) == [bruto]
    assert loader.o_freestyle_de_fabrica_nasce_ligado() is None, "não é one-shot"

    loader.restaurar_do_historico(loader.SLUG_DO_PADRAO)
    assert (pasta / loader.ARQUIVO_DO_PADRAO).read_bytes() == bruto
    assert loader.o_freestyle_de_fabrica_nasce_ligado() is None, (
        "a volta pedida foi desfeita pela migração")


@pytest.mark.parametrize("arquivo_antigo", ["meu_perfil.json", "personalizado.json"])
def test_a_fabrica_de_antes_com_o_nome_de_antes_chega_a_de_hoje_numa_carga(
    semeadura_ligada: None, arquivo_antigo: str,
) -> None:
    pasta = profiles_dir(ensure=True)
    nome_antigo = "meu_perfil" if arquivo_antigo == "meu_perfil.json" else "Personalizado"
    velha = dict(loader._FABRICAS_ANTERIORES_DO_FREESTYLE[4], name=nome_antigo)
    (pasta / arquivo_antigo).write_text(json.dumps(velha, indent=2), encoding="utf-8")

    assert [p.name for p in loader.load_all_profiles()] == ["Freestyle"]

    assert (pasta / loader.ARQUIVO_DO_PADRAO).read_bytes() == ASSET.read_bytes()
    assert not (pasta / arquivo_antigo).exists()


def _o_freestyle_do_usuario() -> dict[str, Any]:
    do_usuario = json.loads(json.dumps(loader._FABRICAS_ANTERIORES_DO_FREESTYLE[4]))
    do_usuario["controllers"] = {"AA:BB:CC:00:00:01": {"leds": {"lightbar": [255, 0, 128]}}}
    return do_usuario


def test_o_freestyle_do_usuario_nao_muda(semeadura_ligada: None) -> None:
    pasta = profiles_dir(ensure=True)
    bruto = _grava(pasta, _o_freestyle_do_usuario())
    (pasta / loader.SEED_MARKER_NAME).write_text("freestyle.json\n", encoding="utf-8")

    loader.load_all_profiles()

    assert (pasta / loader.ARQUIVO_DO_PADRAO).read_bytes() == bruto
    assert _copias(pasta) == []


def test_sem_a_copia_no_historico_nada_muda_e_a_proxima_carga_tenta(
    semeadura_ligada: None, monkeypatch: pytest.MonkeyPatch,
) -> None:
    pasta = profiles_dir(ensure=True)
    bruto = _grava(pasta, loader._FABRICAS_ANTERIORES_DO_FREESTYLE[4])
    monkeypatch.setattr(loader, "_arquivar_versao", lambda *a, **k: None)

    assert loader.o_freestyle_de_fabrica_nasce_ligado() is None

    assert (pasta / loader.ARQUIVO_DO_PADRAO).read_bytes() == bruto
    assert not (pasta / loader._FREESTYLE_DE_FABRICA_NASCE_LIGADO_MARKER).exists()


def _install_profiles(home: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(RAIZ / "scripts" / "install_profiles.sh"), str(RAIZ)],
        env={"HOME": str(home), "PATH": "/usr/bin:/bin"},
        capture_output=True, text=True, check=False, timeout=60,
    )


@pytest.mark.parametrize("disco", ["maquina-nova", "fabrica-de-antes", "o-do-usuario"])
def test_o_que_o_install_faz_num_disco_que_ja_tem_o_freestyle(
    tmp_path: Path, semeadura_ligada: None, monkeypatch: pytest.MonkeyPatch, disco: str,
) -> None:
    home = tmp_path / "home"
    pasta = home / ".config" / "hefesto-dualsense4unix" / "profiles"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    assert profiles_dir() == pasta
    bruto = b""
    if disco != "maquina-nova":
        dados = (loader._FABRICAS_ANTERIORES_DO_FREESTYLE[4] if disco == "fabrica-de-antes"
                 else _o_freestyle_do_usuario())
        bruto = _grava(pasta, dados)
        (pasta / loader.SEED_MARKER_NAME).write_text("freestyle.json\n", encoding="utf-8")

    feito = _install_profiles(home)

    assert feito.returncode == 0, feito.stderr
    depois_do_shell = (pasta / loader.ARQUIVO_DO_PADRAO).read_bytes()
    assert depois_do_shell == (ASSET.read_bytes() if disco == "maquina-nova" else bruto)

    loader.load_all_profiles()

    final = (pasta / loader.ARQUIVO_DO_PADRAO).read_bytes()
    assert final == (bruto if disco == "o-do-usuario" else ASSET.read_bytes())


def _ctx(nome: str) -> Any:
    return SimpleNamespace(state={"active_profile": nome}, mesa=[])


def _um_perfil(nome: str, match: dict[str, Any]) -> None:
    pasta = profiles_dir(ensure=True)
    (pasta / f"{nome.lower()}.json").write_text(json.dumps(
        {"name": nome, "version": 1, "priority": 10, "match": match}), encoding="utf-8")


PROMETE_O_JOGO = "este jogo abrir"


@pytest.mark.parametrize(("match", "de_jogo"), [
    ({"type": "criteria", "window_class": [JANELA_DO_JOGO]}, True),
    ({"type": "criteria", "process_name": ["ficticio07.exe"]}, True),
    ({"type": "criteria", "window_title_regex": "Ficticio07"}, True),
    ({"type": "any"}, False),
    ({"type": "manual"}, False),
    ({"type": "criteria"}, False),
], ids=["janela", "processo", "titulo", "todos", "manual", "criteria-vazio"])
def test_a_dica_do_salvar_so_promete_o_jogo_a_perfil_de_jogo(
    match: dict[str, Any], de_jogo: bool,
) -> None:
    from hefesto_dualsense4unix.interface import pacotes

    _um_perfil("Alvo", match)
    dica = pacotes.topo(_ctx("Alvo"))["rodape.salvar"]

    assert dica.startswith("Grava no perfil Alvo. É onde a mudança vai cair: "), dica
    assert (PROMETE_O_JOGO in dica) is de_jogo, dica
    assert "\n" not in dica and len(dica) <= 120, "curta"


def test_a_dica_do_freestyle_diz_onde_ele_vale(semeadura_ligada: None) -> None:
    from hefesto_dualsense4unix.interface import pacotes

    loader.load_all_profiles()
    dica = pacotes.topo(_ctx(""))["rodape.salvar"]

    assert dica == "Grava no perfil Freestyle. É onde a mudança vai cair."
    assert PROMETE_O_JOGO not in dica


def test_perfil_que_nao_se_le_nao_ganha_promessa() -> None:
    from hefesto_dualsense4unix.interface import pacotes

    dica = pacotes.topo(_ctx("Fantasma"))["rodape.salvar"]

    assert dica.startswith("Grava no perfil Fantasma. ")
    assert dica.endswith("É onde a mudança vai cair."), dica


def _o_titulo_do_salvar(html: str) -> str:
    achado = re.search(r'<button class="r-salvar"[^>]*?title="([^"]*)"', html, re.S)
    assert achado, "o botão do Salvar sumiu do rodapé"
    return achado.group(1)


def test_o_rodape_congelado_diz_o_mesmo_que_a_tela_pinta_sem_perfil() -> None:
    from hefesto_dualsense4unix.interface import onde, pacotes

    congelado = _o_titulo_do_salvar((onde.AQUI / "fim.html").read_text(encoding="utf-8"))

    assert congelado == pacotes._dica_do_salvar("")
    assert PROMETE_O_JOGO not in congelado


DEZ = [f"{n:02d}-" for n in range(1, 11)]


@pytest.mark.parametrize("pagina", DEZ)
def test_o_ensaio_das_dez_traz_o_rodape_novo(pagina: str) -> None:
    from hefesto_dualsense4unix.interface import onde

    caminhos = sorted(onde.saida().glob(f"{pagina}*.html"))
    if not caminhos:
        pytest.skip(f"não há página na máquina de teste para {pagina}")
    congelado = _o_titulo_do_salvar((onde.AQUI / "fim.html").read_text(encoding="utf-8"))

    assert _o_titulo_do_salvar(caminhos[0].read_text(encoding="utf-8")) == congelado
