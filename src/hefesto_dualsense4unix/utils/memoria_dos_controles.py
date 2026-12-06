"""A memória dos controles: onde a memória mora, e como se guarda e se devolve."""
from __future__ import annotations

import configparser
import contextlib
import hashlib
import importlib
import importlib.util
import json
import os
import pwd
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any


def _carregar_irmao(nome: str, arquivo: Path) -> ModuleType:
    """Carrega um módulo stdlib pelo caminho, sem o pacote no ``sys.path``."""
    ja = sys.modules.get(nome)
    if ja is not None:
        return ja
    spec = importlib.util.spec_from_file_location(nome, arquivo)
    if spec is None or spec.loader is None:  # pragma: no cover
        raise ImportError(f"não consegui carregar {arquivo}")
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[nome] = modulo
    spec.loader.exec_module(modulo)
    return modulo


try:
    from hefesto_dualsense4unix.utils import identidade as _identidade
except ImportError:
    _identidade = _carregar_irmao(
        "_hefesto_identidade", Path(__file__).with_name("identidade.py")
    )

_ID = _identidade.atual()
SLUG: str = _ID.slug
UNIT_DO_DAEMON: str = _ID.unit_daemon

VARLIB_DO_PRODUTO = Path("/var/lib") / SLUG

BLUEZ_REAL = Path("/var/lib/bluetooth")

GUARDADO_DO_ROOT_REAL = Path("/var/lib/hefesto-memoria-guardada")

NOME_DO_GUARDADO = "hefesto-memoria-guardada"

CONTROLES = "controles"
CASA = "casa"
ALCANCES = (CONTROLES, CASA)

USUARIO = "pessoa"
ROOT = "root"

MOVER = "mover"
COPIAR = "copiar"
TIRAR_A_CHAVE = "tirar-a-chave-dos-perfis"
PAREAMENTOS = "pareamentos-do-bluez"

FORMA_DO_MANIFESTO = 1

CHAVE_DOS_AJUSTES_POR_CONTROLE = "controllers"

_FORMA_DO_MAC = re.compile(r"^[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}$")

_FORMA_DA_PASTA = re.compile(r"^\d{8}-\d{6}-(?:controles|casa)$")

VARIAVEIS_DO_PRODUTO: tuple[str, ...] = (
    "SDL_GAMECONTROLLER_IGNORE_DEVICES",
    "SDL_JOYSTICK_HIDAPI",
    "SDL_GAMECONTROLLER_USE_BUTTON_LABELS",
    "PROTON_DISABLE_HIDRAW",
    "__GL_SHADER_DISK_CACHE",
    "__GL_SHADER_DISK_CACHE_SKIP_CLEANUP",
    "SDL_ACCELEROMETER_AS_JOYSTICK",
    "PROTON_KEEP_SONY_AUDIO_ENDPOINT_VISIBLE",
    "PROTON_ENABLE_MHWILDS_USB_AUDIO",
    "PROTON_USE_XALIA",
)

_VARIAVEIS_QUE_PODEM_SER_DO_USUARIO = frozenset(
    {"__GL_SHADER_DISK_CACHE", "__GL_SHADER_DISK_CACHE_SKIP_CLEANUP", "PROTON_USE_XALIA"}
)

PASTAS_DO_HEROIC: tuple[str, ...] = (
    ".var/app/com.heroicgameslauncher.hgl/config/heroic",
    ".config/heroic",
)

PASTA_DOS_OVERRIDES = ".local/share/flatpak/overrides"

IDS_DE_FLATPAK_DO_HEFESTO: tuple[str, ...] = (
    "io.github.hefesto_team.hefesto_dualsense4unix",
    "br.andrefarias.Hefesto",
)

MARCA_DO_DEVICE_KS = "HEFESTOKS"

ENV_ENSAIO = "HEFESTO_MEMORIA_ENSAIO"


class RecusaError(RuntimeError):
    """O comando se recusou a seguir — a mensagem diz por quê e o que fazer."""


@dataclass(frozen=True)
class Raizes:
    """Onde cada coisa mora nesta máquina (ou no lar de mentira da régua)."""

    lar: Path
    config: Path
    estado: Path
    dados: Path
    cache: Path
    execucao: Path
    bluez: Path
    varlib: Path
    guardado_do_root: Path
    sistema: Path
    repositorio: Path | None = None

    @property
    def guardado(self) -> Path:
        return self.estado / NOME_DO_GUARDADO

    @property
    def raizes_do_root_sao_as_reais(self) -> bool:
        return (
            self.bluez == BLUEZ_REAL
            and self.varlib == VARLIB_DO_PRODUTO
            and self.guardado_do_root == GUARDADO_DO_ROOT_REAL
        )

    @property
    def raizes_do_root_desviadas(self) -> bool:
        return (
            self.bluez != BLUEZ_REAL
            and self.varlib != VARLIB_DO_PRODUTO
            and self.guardado_do_root != GUARDADO_DO_ROOT_REAL
        )

    @classmethod
    def do_ambiente(cls, env: dict[str, str] | None = None) -> Raizes:
        """As raízes pela regra XDG (a do ``platformdirs`` no Linux)."""
        e = dict(os.environ if env is None else env)
        lar = Path(e.get("HOME") or pwd.getpwuid(os.getuid()).pw_dir)

        def _xdg(nome: str, padrao: Path) -> Path:
            valor = e.get(nome, "").strip()
            return Path(valor) if valor and os.path.isabs(valor) else padrao

        uid = os.getuid()
        execucao = _xdg("XDG_RUNTIME_DIR", Path(f"/run/user/{uid}"))
        repo = Path(__file__).resolve().parents[3]
        return cls(
            lar=lar,
            config=_xdg("XDG_CONFIG_HOME", lar / ".config"),
            estado=_xdg("XDG_STATE_HOME", lar / ".local/state"),
            dados=_xdg("XDG_DATA_HOME", lar / ".local/share"),
            cache=_xdg("XDG_CACHE_HOME", lar / ".cache"),
            execucao=execucao,
            bluez=Path(e.get("HEFESTO_MEMORIA_BLUEZ") or BLUEZ_REAL),
            varlib=Path(e.get("HEFESTO_MEMORIA_VARLIB") or VARLIB_DO_PRODUTO),
            guardado_do_root=Path(
                e.get("HEFESTO_MEMORIA_GUARDADO_ROOT") or GUARDADO_DO_ROOT_REAL
            ),
            sistema=Path(e.get("HEFESTO_MEMORIA_SISTEMA") or "/"),
            repositorio=repo if (repo / "assets").is_dir() else None,
        )

    def em_texto(self) -> dict[str, str]:
        return {k: str(v) for k, v in asdict(self).items() if v is not None}


def conferir_o_ensaio(raizes: Raizes, env: dict[str, str] | None = None) -> None:
    """Com ``HEFESTO_MEMORIA_ENSAIO=1``, recusa qualquer raiz de verdade."""
    e = os.environ if env is None else env
    if e.get(ENV_ENSAIO) != "1":
        return
    lar_real = Path(pwd.getpwuid(os.getuid()).pw_dir)
    proibidos = [lar_real / ".config", lar_real / ".local", lar_real / ".cache",
                 lar_real / ".steam", lar_real / ".var"]
    if raizes.lar == lar_real:
        raise RecusaError(f"ensaio com o lar de verdade ({lar_real}) — recusado")
    for nome in ("config", "estado", "dados", "cache"):
        caminho: Path = getattr(raizes, nome)
        for proibido in proibidos:
            if caminho == proibido or proibido in caminho.parents:
                raise RecusaError(f"ensaio: {nome} aponta para {caminho} — recusado")
    if not raizes.raizes_do_root_desviadas:
        raise RecusaError("ensaio: as raízes do root não estão TODAS desviadas — recusado")
    if raizes.sistema == Path("/"):
        raise RecusaError("ensaio: a raiz do sistema é a de verdade — recusado")


@dataclass(frozen=True)
class Lugar:
    """Um lugar do inventário."""

    chave: str
    raiz: str
    caminho: str
    dono: str
    de_quem: str
    alcance: str
    ato: str
    guarda: str
    devolve: bool = True


_C = SLUG

INVENTARIO: tuple[Lugar, ...] = (
    Lugar(
        "fila-dos-numeros", "config", f"{_C}/controllers.json",
        "daemon/subsystems/identity.py:_CONTROLLERS_FILE e "
        "daemon/subsystems/external_identity.py:_CONTROLLERS_FILE",
        USUARIO, CONTROLES, MOVER,
        "a fila de números (quem é P1..P4) por endereço, DualSense e externos",
    ),
    Lugar(
        "fila-ilegivel", "config", f"{_C}/controllers.json.ilegivel-*",
        "daemon/subsystems/identity.py:SUFIXO_DO_ILEGIVEL",
        USUARIO, CONTROLES, MOVER,
        "os bytes do controllers.json que não se leram, guardados antes da escrita",
    ),
    Lugar(
        "mascaras-por-aparelho", "config", f"{_C}/controller_masks.json",
        "daemon/subsystems/external_mask.py:ARQUIVO_DE_MASCARAS_DE_ANTES",
        USUARIO, CONTROLES, MOVER,
        "a máscara de cada controle de antes do modo único, que o boot leva ao modo e apaga",
    ),
    Lugar(
        "mascaras-ilegiveis", "config", f"{_C}/controller_masks.json.ilegivel-*",
        "daemon/subsystems/external_mask.py:ARQUIVO_DE_MASCARAS_DE_ANTES",
        USUARIO, CONTROLES, MOVER,
        "os bytes do controller_masks.json que não se leram, guardados antes do modo único",
    ),
    Lugar(
        "declaracao-da-mesa", "config", f"{_C}/maquina.json",
        "utils/maquina.py:_MAQUINA_FILE",
        USUARIO, CONTROLES, MOVER,
        "o que o usuário declarou: a cor e a chave de cada controle (por endereço), "
        "os nomes das portas, os rádios vizinhos, a antena",
    ),
    Lugar(
        "declaracao-recusada", "config", f"{_C}/maquina.json.invalido",
        "utils/maquina.py:_MAQUINA_INVALIDO_SUFIXO",
        USUARIO, CONTROLES, MOVER,
        "os bytes do maquina.json que o esquema recusou",
    ),
    Lugar(
        "ajustes-por-controle", "config", f"{_C}/profiles/*.json",
        "profiles/schema.py:Profile.controllers",
        USUARIO, CONTROLES, TIRAR_A_CHAVE,
        "os ajustes por controle dentro de cada perfil (chave = endereço); "
        "o resto do perfil fica",
    ),
    Lugar(
        "ajustes-por-controle-dos-estilos", "config",
        f"{_C}/profiles/estilos-de-jogo/*.json",
        "profiles/loader.py:ESTILOS_DE_JOGO_DIR_NAME",
        USUARIO, CONTROLES, TIRAR_A_CHAVE,
        "os mesmos ajustes nos estilos de jogo guardados",
    ),
    Lugar(
        "versoes-antigas-dos-perfis", "config", f"{_C}/profiles/.historico",
        "profiles/loader.py:HISTORICO_DIR_NAME",
        USUARIO, CONTROLES, MOVER,
        "as dez últimas versões de cada perfil, com os ajustes por controle dentro",
    ),
    Lugar(
        "lugares-dos-adaptadores", "estado", f"{_C}/lugares-dos-adaptadores.json",
        "integrations/bluez_dbus.py:_memoria_dos_lugares",
        USUARIO, CONTROLES, MOVER,
        "em qual porta USB cada adaptador Bluetooth estava",
    ),
    Lugar(
        "conexao-zumbi", "estado", f"{_C}/conexao-zumbi.json",
        "daemon/subsystems/conexoes.py:caminho_do_diario",
        USUARIO, CONTROLES, MOVER,
        "a última volta do vigia de conexões, com o endereço de cada link",
    ),
    Lugar(
        "dono-do-p1", "execucao", f"{_C}/dono-do-p1",  # (noqa-acento)
        "daemon/subsystems/gamepad.py:_arquivo_do_dono_do_p1",
        USUARIO, CONTROLES, MOVER,
        "o endereço do dono do posto do P1 nesta sessão, para o pad virtual renascer com ele",
    ),
    Lugar(
        "diario-do-radio", "estado", f"{_C}/radio-diario*.jsonl*",
        "integrations/diario_do_radio.py:NOME_DO_DIARIO",
        USUARIO, CONTROLES, MOVER,
        "o diário do rádio (endereços de controle e de adaptador), com o "
        "girado (.1) e os que um uninstall anterior guardou",
    ),
    Lugar(
        "pareamentos-dos-controles", "bluez", "<adaptador>/<controle>",
        "bluetoothd (BlueZ); lido por integrations/bluez_dbus.py",
        ROOT, CONTROLES, PAREAMENTOS,
        "o pareamento de cada controle (a chave) e o cache SDP dele, em cada "
        "adaptador. Só aparelho com classe de controle — fone e mouse ficam",
    ),
    Lugar(
        "copias-de-pareamento", "varlib", "bt-bonds",
        "scripts/bt_bonds_snapshot.sh:DST_ROOT",
        ROOT, CONTROLES, MOVER,
        "as cópias de pareamento que o Hefesto tira (com as chaves) e as lápides",
    ),
    Lugar(
        "copias-de-pareamento-de-uninstall", "varlib", "bt-bonds.pre-uninstall-*",
        "uninstall.sh (o acervo preservado sem --purge-config)",
        ROOT, CONTROLES, MOVER,
        "as cópias de pareamento que um uninstall anterior guardou (com as chaves)",
    ),
    Lugar(
        "diario-do-root", "varlib", "radio-diario.jsonl*",
        "integrations/diario_do_radio.py:DIARIO_DO_ROOT",
        ROOT, CONTROLES, MOVER,
        "o diário dos motores root do rádio",
    ),
    Lugar(
        "estado-do-atualizador", "varlib", "atualizador",
        "scripts/hefesto_atualizador_raiz.sh:ESTADO",
        ROOT, CASA, COPIAR,
        "o kernel anterior que o ajudante do atualizador trocou (uma volta por subida); "
        "não identifica controle",
        devolve=False,
    ),
    Lugar(
        "acionadores-autorizados", "varlib", "acionadores",
        "broker/hidraw_broker.py:ACIONADORES_PATH e scripts/hefesto_acionador_raiz.sh:LISTA",
        ROOT, CASA, COPIAR,
        "os teclados e os pedais que a senha de administrador deixou virar botão; "
        "não identifica controle",
        devolve=False,
    ),
    Lugar(
        "core-pattern-de-antes", "varlib", "core-pattern.anterior",
        "scripts/bt_crash_capture.sh:GUARDADO",
        ROOT, CASA, COPIAR,
        "o core_pattern de antes da captura forense, que o --off devolve; "
        "não identifica controle",
        devolve=False,
    ),
    Lugar(
        "apelidos-do-adaptador", "varlib", "apelidos-do-adaptador.tsv*",
        "scripts/bt_active_mode.sh:APELIDOS",
        ROOT, CASA, COPIAR,
        "o nome de cada adaptador antes do prefixo Nintendo, que volta quando ele deixa de "
        "hospedar; não identifica controle",
        devolve=False,
    ),
    Lugar(
        "padrao-do-carregador-trocado", "varlib", "kernel-padrao-trocado",
        "integrations/diario_do_radio.py:MARCA_DO_PADRAO_TROCADO e "
        "scripts/hefesto_atualizador_raiz.sh:_marca_do_padrao",
        ROOT, CASA, COPIAR,
        "a marca de que o ajudante do atualizador trocou o kernel padrão do carregador, que a "
        "conferência do kernel lê; não identifica controle",
        devolve=False,
    ),
    Lugar(
        "zeros-dos-sensores", "config", f"{_C}/zeros-dos-sensores.json",
        "utils/session.py:_ZEROS_DOS_SENSORES_FILE",
        USUARIO, CONTROLES, MOVER,
        "o zero do giroscópio de cada controle (o «Começar» da Calibrar), por endereço",
    ),
    Lugar(
        "configuracao-inteira", "config", _C,
        "utils/xdg_paths.py:config_dir",
        USUARIO, CASA, COPIAR,
        "perfis, jogos, modos, listas, preferências, o maquina.json — tudo",
    ),
    Lugar(
        "configuracao-antiga", "config", "hefesto",
        "utils/migrate_legacy_paths.py",
        USUARIO, CASA, COPIAR,
        "a pasta de antes do nome longo (versões antigas gravavam perfis ali)",
    ),
    Lugar(
        "configuracao-do-flatpak", "lar", f".var/app/*/config/{_C}",
        "uninstall.sh:HEFESTO_FLATPAK_APP_IDS",
        USUARIO, CASA, COPIAR,
        "a configuração de quem instalou pelo Flatpak",
    ),
    Lugar(
        "codigo-das-modificacoes", "dados", f"{_C}/mods",
        "utils/xdg_paths.py:mods_codigo_dir",
        USUARIO, CASA, COPIAR,
        "o código de cada modificação instalada (ADR-021); a linha da modificação no "
        "registro mora no mods.json, dentro da configuração",
    ),
    Lugar(
        "dados-das-modificacoes", "estado", f"{_C}/mods",
        "utils/xdg_paths.py:mods_dados_dir",
        USUARIO, CASA, COPIAR,
        "os dados que cada modificação grava e o próprio diário",
    ),
    Lugar(
        "camadas-vulkan", "estado", f"{_C}/camadas-vulkan.json",
        "integrations/camadas_vulkan.py:ESTADO_BASENAME",
        USUARIO, CASA, COPIAR,
        "o que o produto desligou nos prefixos, e o que o usuário mandou manter",
        devolve=False,
    ),
    Lugar(
        "historico-do-kernel", "estado", f"{_C}/kernel*",
        "scripts/storm_watch.sh:LOG",
        USUARIO, CASA, COPIAR,
        "o kernel.log da vigia e a marca do boot (histórico)",
        devolve=False,
    ),
    Lugar(
        "steam-opcoes-e-entrada", "lar", "<steam>/userdata/*/config/localconfig.vdf",
        "integrations/steam_launch_options.py:discover_vdfs",
        USUARIO, CASA, COPIAR,
        "as Opções de Inicialização (o atalho hefesto-launch) e o Steam Input",
    ),
    Lugar(
        "steam-proton-pinado", "lar", "<steam>/config/config.vdf",
        "integrations/proton_pin.py:default_config_vdf",
        USUARIO, CASA, COPIAR,
        "o CompatToolMapping (o Proton pinado por jogo)",
    ),
    Lugar(
        "heroic-ambiente", "lar", "<heroic>/config.json",
        "integrations/cura_por_estrada.py:_escrever_no_heroic",
        USUARIO, CASA, COPIAR,
        "o ambiente que o Hefesto põe em todo jogo do Heroic "
        "(defaultSettings.enviromentOptions)",
    ),
    Lugar(
        "flatpak-ambiente", "lar", f"{PASTA_DOS_OVERRIDES}/*",
        "integrations/cura_por_estrada.py:_escrever_no_override",
        USUARIO, CASA, COPIAR,
        "o [Environment] que o Hefesto põe no Flatpak de cada lançador "
        "(Lutris, RetroArch, Dolphin, mGBA)",
    ),
)


def lugares(alcance: str, de_quem: str | None = None) -> tuple[Lugar, ...]:
    """Os lugares de um alcance. A casa inteira INCLUI o alcance dos controles."""
    if alcance not in ALCANCES:
        raise ValueError(f"alcance desconhecido: {alcance!r}")
    escolhidos = [
        lg for lg in INVENTARIO
        if lg.alcance == alcance or (alcance == CASA and lg.alcance == CONTROLES)
    ]
    if de_quem is not None:
        escolhidos = [lg for lg in escolhidos if lg.de_quem == de_quem]
    return tuple(escolhidos)


def _constante_do_dono(dono: str, nome: str) -> str:
    """Uma constante de texto de ``integrations/<dono>.py``, lida sem importar."""
    import ast

    arquivo = Path(__file__).resolve().parents[1] / "integrations" / f"{dono}.py"
    for no in ast.parse(arquivo.read_text(encoding="utf-8")).body:
        if isinstance(no, ast.Assign) and len(no.targets) == 1:
            alvo, valor = no.targets[0], no.value
        elif isinstance(no, ast.AnnAssign) and no.value is not None:
            alvo, valor = no.target, no.value
        else:
            continue
        if isinstance(alvo, ast.Name) and alvo.id == nome:
            texto = ast.literal_eval(valor)
            if isinstance(texto, str):
                return texto
    raise ImportError(f"{arquivo} não tem mais a constante {nome}")


_ALLOWLIST_DA_STEAM = _constante_do_dono(
    "steam_launch_options", "STEAM_INPUT_ALLOWLIST_RELPATH")


CLASSIFICACAO: dict[str, tuple[str, str]] = {
    "controllers.json": (CONTROLES, "fila-dos-numeros"),
    "controller_masks.json": (CONTROLES, "mascaras-por-aparelho"),
    "maquina.json": (CONTROLES, "declaracao-da-mesa"),
    "lugares-dos-adaptadores.json": (CONTROLES, "lugares-dos-adaptadores"),
    "conexao-zumbi.json": (CONTROLES, "conexao-zumbi"),
    "dono-do-p1": (CONTROLES, "dono-do-p1"),
    "radio-diario.jsonl": (CONTROLES, "diario-do-radio"),
    "zeros-dos-sensores.json": (CONTROLES, "zeros-dos-sensores"),
    "profiles": (CONTROLES, "ajustes-por-controle (a chave controllers de cada perfil)"),
    "session.json": (CASA, "o nome do último perfil ativado; não identifica controle"),
    "active_profile.txt": (CASA, "o marcador do perfil ativo; não identifica controle"),
    "ultimo_jogo.json": (CASA, "o nome do perfil do último jogo; não identifica controle"),
    "usb-diario.jsonl": (
        CASA, "o barramento da máquina: tipo, vid:pid e a porta; nunca o serial nem o endereço",
    ),
    "usb-vistos.json": (
        CASA, "os aparelhos já vistos no barramento: tipo, vid:pid e a porta; nunca o serial",
    ),
    "paused.flag": (CASA, "o daemon pausado"),
    "freestyle_ligado.flag": (CASA, "o Modo Freestyle ligado"),
    "session-antes-da-escolha.json": (
        CASA, "a cópia do session.json de antes da migração da escolha do usuário",
    ),
    "autoswitch_locked.flag": (CASA, "o cadeado de 23/07; a migração o lê e o apaga"),
    "native_mode.flag": (CASA, "o modo nativo"),
    "mouse_emulation.flag": (CASA, "a emulação de mouse"),
    "keyboard_emulation.flag": (CASA, "a emulação de teclado"),
    "navegacao_interna.flag": (CASA, "a Navegação Interna e o tipo de navegação"),
    "arranjo_do_desktop.json": (CASA, "o arranjo do modo desktop: Navegação ou Point and click"),
    "big_picture.flag": (CASA, "o Modo Big Picture ligado (escolha da máquina, não do controle)"),
    "plugins.flag": (CASA, "os plugins ligados pela mão (`hefesto plugin ligar`)"),
    "metrics.flag": (CASA, "as métricas ligadas pela mão (`hefesto metrics ligar`)"),
    "gamepad_emulation.flag": (CASA, "a emulação de gamepad"),
    "gamepad_disabled.flag": (CASA, "a emulação de gamepad desligada"),
    "gamepad_caminho.flag": (CASA, "o caminho do gamepad"),
    "coop_disabled.flag": (CASA, "o co-op desligado"),
    "coop_enabled.flag": (CASA, "o co-op ligado (legado)"),
    "DESLIGADO-pela-chave.flag": (CASA, "a chave geral do produto"),
    "gui_preferences.json": (CASA, "as preferências da janela"),
    "launch_dialog_dismissed.json": (CASA, "o aviso do atalho já dispensado"),
    "hefesto-dualsense4unix/jogos_fora_do_pino.txt": (CASA, "os jogos fora do Proton pinado"),
    "hefesto-dualsense4unix/jogos_sem_wrapper.txt": (CASA, "os jogos sem o atalho"),
    "hefesto-dualsense4unix/lista_de_exclusao.json": (CASA, "a lista de exclusão"),
    "hefesto-dualsense4unix/camadas_da_steam_fora.env": (CASA, "a escolha do «Corrigir Vulkan»"),
    "hefesto-dualsense4unix/opcoes_por_jogo.txt": (CASA, "as opções por jogo do usuário"),
    _ALLOWLIST_DA_STEAM: (CASA, "os jogos com o Steam Input"),
    "freestyle.json": (CASA, "um perfil semeado"),
    "meu_perfil.json": (CASA, "um perfil semeado"),
    "personalizado.json": (CASA, "um perfil semeado"),
    "camadas-vulkan.json": (CASA, "camadas-vulkan: guardado, não devolvido"),
    "gabinete.json": ("install", "o censo do gabinete: o install o grava lendo o SMBIOS"),
    "proton-pin-lock.json": ("install", "o registro do pino: o install novo grava o dele"),
    "wrapper-visto.json": ("install", "o registro da sentinela do atalho"),
    "opcoes-escritas.json": ("install", "o registro das opções por jogo que o aplicar escreveu"),
    "correcoes-de-video.json": (
        "install", "o registro das correções de vídeo que o Hefesto pôs sozinho, e as lápides"),
    "instalacao.json": ("install", "o registro da instalação: o que o install deixou pronto, o que "
                                   "espera o reinício e o que pulou; não identifica controle"),
    "primeiros-passos.json": (CASA, "o que quem usa já viu nos primeiros passos: as regras, os "
                                    "reinícios, a faixa e as entradas; não identifica controle"),
    "launch_env": ("install", "o ambiente que o daemon materializa a cada transição"),
    "teclado-na-tela.json": ("install", "a sessão do teclado na tela (pasta de execução)"),
    "daemon.pid": ("install", "o pid do daemon (pasta de execução)"),
    "radio.lock": ("install", "a trava do rádio (pasta de execução)"),
    "cosmic_tray_warned.flag": ("install", "o aviso da bandeja (pasta de execução)"),
    "bandeja.vez": ("install", "a vez da bandeja da sessão (pasta de execução)"),
    "abrir-do-lancador": ("install", "a pasta vazia do jogo que a extensão abre (execução)"),
    "runtime": ("install", "a pasta de execução de reserva"),
    "51-hefesto-dualsense-no-default-source.conf": ("install", "drop-in do WirePlumber"),
    "54-hefesto-dualsense-alto-falante-nunca-dorme.conf": ("install", "drop-in do WirePlumber"),
    "caminhos.conf": ("install", "drop-in do guarda da Steam: os arquivos que a Steam regrava"),
    "ritmo.conf": ("install", "drop-in do guarda da Steam: o limite de partidas por minuto"),
    "hefesto-btusb-no-autosuspend.conf": (
        "install", "a regra do btusb no modprobe.d; o exame e o doctor só leem"),
    ".hefesto-proton-pin.json": ("install", "o manifesto do Proton que o install extrai"),
    "ultima-do-ge.json": ("install", "a GE-Proton mais nova consultada e conferida no cache"),
    "mods": (CASA, "o código e os dados das modificações (codigo-das-modificacoes e "
             "dados-das-modificacoes); não identificam controle"),
    "mods.json": (CASA, "o registro das modificações instaladas e ligadas"),
    "mods-de-fabrica.json": (CASA, "as extensões de fábrica já trazidas uma vez: a removida "
                                   "não volta"),
    "opcoes.json": (CASA, "os valores das opções de uma modificação; não identifica controle"),
    "por-jogo.json": (CASA, "os valores das opções de uma modificação em cada jogo; não "
                            "identifica controle"),
    "opcoes-de-agora.json": (CASA, "os valores das opções de uma modificação que valem agora, "
                                   "com o do jogo em cena; não identifica controle"),
    "atalhos-dos-lancadores.json": (CASA, "os atalhos de jogo que cada extensão de lançador pôs "
                                          "no menu; não identifica controle"),
    "indice.json": (CASA, "o nome do índice dos perfis da comunidade no repositório das receitas; "
                          "lido pela rede a cada busca, nunca gravado no disco"),
    "vitrine.json": (CASA, "o catálogo da vitrine das extensões, baixado e conferido pela "
                           "assinatura; não identifica controle"),
    "desfazer.log": (CASA, "a saída do último desfazer de cada modificação, na pasta do "
                           "supervisor (.diarios/<id>)"),
    "diario.log": (CASA, "o diário de cada modificação, na pasta do supervisor (.diarios/<id>)"),
    "sonda-do-pasta.json": (CASA, "o que a sonda do supervisor mediu do pasta desta máquina; não "
                                  "identifica controle"),
    "preparo.log": (CASA, "a saída do último preparo de cada modificação, na pasta do supervisor "
                          "(.diarios/<id>)"),
    "servico.log": (CASA, "o registro do serviço, já pela máscara; não identifica controle"),
    "gestos-das-extensoes.log": (CASA, "o diário dos gestos que mudam as modificações; não "
                                       "identifica controle"),
    "atualizador.json": (CASA, "a escolha do atualizador (as peças marcadas, a «Atualização "
                                "automática» "
                               "e o prazo); não identifica controle"),
    "atualizador-conferencia.json": (CASA, "as versões instaladas e publicadas de cada peça"),
    "atualizador-andamento.json": (CASA, "o andamento da última atualização"),
    "curas-avisadas.json": (CASA, "o kernel em que a cura da casa desfeita já se avisou; não "
                                  "identifica controle"),
    "atualizador-anteriores.json": (CASA, "a versão anterior de cada peça, para voltar"),
    "atualizador": (CASA, "o cache dos downloads do atualizador (o MangoHud baixado)"),
    "atualizador.log": (CASA, "o registro das atualizações; não identifica controle"),
    "atualizador-ja-esta.json": (CASA, "a versão de cada peça que não tinha o que subir aqui, e "
                                       "o porquê; não identifica controle"),
    "versao-baixada.json": (CASA, "o que a última baixada do clone conferiu: o commit, o ramo do "
                                  "remoto e o veredito; não identifica controle"),
    "versao-anterior.json": (CASA, "o commit de onde o último avanço do clone saiu, para o "
                                   "«Voltar»; não identifica controle"),
    "python-sem-roda.json": (CASA, "os pacotes Python cuja versão nova não montou roda, e o "
                                   "porquê; não identifica controle"),
    "python-provado.txt": (CASA, "as versões das bibliotecas Python que o atualizador provou, "
                                 "e o install lê como trava; não identifica controle"),
    "memoria_dos_jogos.json": (CASA, "a chave Memória de cada jogo; não identifica controle"),
    "peso_da_mira_dos_jogos.json": (CASA, "a chave do peso da mira de cada jogo com anticheat; "
                                          "não identifica controle"),
    "tela-do-portal.ficha": (CASA, "a ficha de restauração da captura da tela pelo portal"),
    "roupa-dos-jogos.json": (CASA, "o controle que cada jogo instalado conhece; não "
                                   "identifica controle"),
    "sinais-dos-arquivos.json": (CASA, "os sinais Sony de cada arquivo de jogo; não "
                                       "identifica controle"),
    "mods.sock": ("install", "a porta das modificações (pasta de execução)"),
    "mods-estado.json": ("install", "o estado vivo das modificações (pasta de execução)"),
    "install-ao-fechar.log": (CASA, "a saída do último install que o fecho da janela soltou"),
    "vigia-do-laco.json": ("install", "os números do laço do serviço (pasta de execução)"),
    "pilhas": (CASA, "a pilha de cada parada do laço do serviço, já pela máscara; não "
                     "identifica controle"),
    "hefesto-mod.json": ("fora", "o manifesto que vem dentro de cada modificação"),
    "winevulkan.json": ("fora", "o driver Vulkan do Wine, lido no prefixo"),
    "PROVA-DA-FOTO.txt": ("fora", "saída do instrumento de fotos (olhar.py)"),
    "USB-Audio/Sony/DualSense-PS5-HiFi.conf": ("fora", "o UCM do alsa-ucm-conf; o doctor só lê"),
    "USB-Audio/Hefesto/DualSense-HiFi.conf": ("install", "o verbo UCM do install; o doctor só lê"),
    "LICENCA-DA-ORIGEM.txt": ("install", "o texto da licença da peça GDK, gravado ao lado da peça"),
}


def _ler_ini(texto: str) -> configparser.ConfigParser:
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str  # type: ignore[assignment,method-assign]
    with contextlib.suppress(configparser.Error):
        cp.read_string(texto)
    return cp


def e_controle_pelo_info(texto: str) -> bool:
    """O ``info`` de um aparelho do BlueZ descreve um controle de jogo?

    Pela CLASSE do aparelho (Bluetooth clássico): classe maior 0x05 (periférico),
    sem os bits de teclado/apontador, e subclasse joystick (1) ou gamepad (2) —
    é a mesma conta com que o BlueZ escolhe o ícone ``input-gaming``. O DualSense,
    o DualShock 4, o Pro Controller e o 8BitDo respondem ``0x002508``. Pela
    APARÊNCIA (só LE): ``0x03C3`` joystick e ``0x03C4`` gamepad.

    Nenhum modelo, fabricante ou endereço entra na conta: um controle que o
    produto nunca viu é reconhecido pela classe que ele mesmo anuncia.
    """
    cp = _ler_ini(texto)
    classe = cp.get("General", "Class", fallback="").strip()
    if classe:
        try:
            c = int(classe, 0)
        except ValueError:
            c = -1
        if c >= 0:
            maior = (c >> 8) & 0x1F
            sub = (c >> 2) & 0x0F
            if maior == 0x05 and (c & 0xC0) == 0 and sub in (0x01, 0x02):
                return True
    aparencia = cp.get("General", "Appearance", fallback="").strip()
    if aparencia:
        try:
            if int(aparencia, 0) in (0x03C3, 0x03C4):
                return True
        except ValueError:
            pass
    return False


def _tem_chave(pasta: Path) -> bool:
    """A pasta é um pareamento VIVO — tem ``info`` com chave? (a pergunta do"""
    info = pasta / "info"
    if not info.is_file() or info.is_symlink():
        return False
    try:
        texto = info.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return bool(re.search(r"^\[(LinkKey|LongTermKey)\]", texto, re.M))


@dataclass(frozen=True)
class Pareamento:
    adaptador: str
    controle: str


def pareamentos_de_controle(bluez: Path) -> list[Pareamento]:
    """Todos os pareamentos de controle no armazenamento do BlueZ."""
    achados: list[Pareamento] = []
    if not bluez.is_dir():
        return achados
    for adaptador in sorted(bluez.iterdir()):
        if not _FORMA_DO_MAC.match(adaptador.name) or adaptador.is_symlink():
            continue
        if not adaptador.is_dir():
            continue
        for aparelho in sorted(adaptador.iterdir()):
            if not _FORMA_DO_MAC.match(aparelho.name) or aparelho.is_symlink():
                continue
            info = aparelho / "info"
            if not info.is_file() or info.is_symlink():
                continue
            try:
                texto = info.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if e_controle_pelo_info(texto):
                achados.append(Pareamento(adaptador.name, aparelho.name))
    return achados


def sha256_de(caminho: Path) -> str:
    h = hashlib.sha256()
    with caminho.open("rb") as fh:
        for bloco in iter(lambda: fh.read(1 << 16), b""):
            h.update(bloco)
    return h.hexdigest()


def retrato(caminho: Path) -> dict[str, str]:
    """``{relativo: sha256}`` de cada arquivo (e ``->alvo`` de cada link)."""
    saida: dict[str, str] = {}
    if caminho.is_symlink():
        return {".": "->" + os.readlink(caminho)}
    if caminho.is_file():
        return {".": sha256_de(caminho)}
    if not caminho.is_dir():
        return saida
    for raiz, pastas, arquivos in os.walk(caminho):
        pastas.sort()
        base = Path(raiz)
        for nome in sorted(arquivos) + [p for p in pastas if (base / p).is_symlink()]:
            alvo = base / nome
            rel = str(alvo.relative_to(caminho))
            if alvo.is_symlink():
                saida[rel] = "->" + os.readlink(alvo)
            elif alvo.is_file():
                saida[rel] = sha256_de(alvo)
    return saida


def _copiar_stat(origem: Path, destino: Path) -> None:
    """Modo, datas e — sob root — o dono."""
    st = origem.lstat()
    with contextlib.suppress(OSError):
        os.utime(destino, ns=(st.st_atime_ns, st.st_mtime_ns), follow_symlinks=False)
    if not destino.is_symlink():
        with contextlib.suppress(OSError):
            os.chmod(destino, st.st_mode & 0o7777)
    if os.geteuid() == 0:
        with contextlib.suppress(OSError):
            os.lchown(destino, st.st_uid, st.st_gid)


def copiar(origem: Path, destino: Path) -> None:
    """Cópia fiel (links como links, modo, datas; sob root, o dono)."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    if origem.is_symlink():
        os.symlink(os.readlink(origem), destino)
        return
    if origem.is_dir():
        shutil.copytree(origem, destino, symlinks=True, copy_function=shutil.copy2)
        if os.geteuid() == 0:
            for raiz, pastas, arquivos in os.walk(origem):
                for nome in pastas + arquivos:
                    o = Path(raiz) / nome
                    _copiar_stat(o, destino / o.relative_to(origem))
        _copiar_stat(origem, destino)
        return
    shutil.copy2(origem, destino, follow_symlinks=False)
    _copiar_stat(origem, destino)


def mover(origem: Path, destino: Path) -> None:
    """Move sem apagar nada antes de a cópia estar conferida."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.exists() or destino.is_symlink():
        raise RecusaError(f"o destino já existe, não sobrescrevo: {destino}")
    try:
        os.rename(origem, destino)
        return
    except OSError as erro:
        if erro.errno != 18:
            raise
    antes = retrato(origem)
    copiar(origem, destino)
    if retrato(destino) != antes:
        raise RecusaError(f"a cópia de {origem} não confere — a origem ficou onde estava")
    if origem.is_dir() and not origem.is_symlink():
        shutil.rmtree(origem)
    else:
        origem.unlink()


def _preparar_pasta(pasta: Path) -> None:
    pasta.mkdir(parents=True, exist_ok=True, mode=0o700)
    with contextlib.suppress(OSError):
        os.chmod(pasta, 0o700)


@dataclass
class Item:
    """Uma coisa guardada: de onde veio, onde está na pasta, e o retrato."""

    chave: str
    origem: str
    guardado: str
    como: str
    de_quem: str
    devolve: bool = True
    retrato: dict[str, str] = field(default_factory=dict)
    nota: str = ""


@dataclass
class Manifesto:
    alcance: str
    carimbo: str
    raizes: dict[str, str]
    itens: list[Item] = field(default_factory=list)
    root: str = ""
    devolvido_em: list[str] = field(default_factory=list)
    forma: int = FORMA_DO_MANIFESTO
    ausentes: list[str] = field(default_factory=list)
    curingas: list[dict[str, Any]] = field(default_factory=list)

    def gravar(self, pasta: Path) -> None:
        alvo = pasta / "manifesto.json"
        tmp = alvo.with_name(alvo.name + ".novo")
        texto = json.dumps(asdict(self), ensure_ascii=False, indent=2) + "\n"
        tmp.write_text(texto, encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, alvo)

    @classmethod
    def ler(cls, pasta: Path) -> Manifesto:
        try:
            dado = json.loads((pasta / "manifesto.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as erro:
            raise RecusaError(f"a pasta {pasta} não tem um manifesto legível ({erro})") from erro
        if not isinstance(dado, dict) or dado.get("forma") != FORMA_DO_MANIFESTO:
            raise RecusaError(f"o manifesto de {pasta} é de outra forma — não mexo")
        itens = [Item(**i) for i in dado.get("itens", [])]
        return cls(
            alcance=str(dado["alcance"]),
            carimbo=str(dado["carimbo"]),
            raizes=dict(dado.get("raizes", {})),
            itens=itens,
            root=str(dado.get("root", "")),
            devolvido_em=list(dado.get("devolvido_em", [])),
            ausentes=[str(a) for a in dado.get("ausentes", [])],
            curingas=[dict(c) for c in dado.get("curingas", []) if isinstance(c, dict)],
        )


def carimbo_agora(agora: float | None = None) -> str:
    return time.strftime("%Y%m%d-%H%M%S", time.localtime(agora))


def pastas_guardadas(raizes: Raizes) -> list[Path]:
    """As pastas guardadas, da mais velha para a mais nova."""
    if not raizes.guardado.is_dir():
        return []
    return sorted(
        p for p in raizes.guardado.iterdir()
        if p.is_dir() and _FORMA_DA_PASTA.match(p.name)
        and (p / "manifesto.json").is_file()
    )


def _ja_devolvida(pasta: Path) -> bool:
    try:
        return bool(Manifesto.ler(pasta).devolvido_em)
    except RecusaError:
        return False


def escolher_pasta(raizes: Raizes, pedida: str | None, alcance: str | None = None) -> Path:
    """A pasta pedida (nome ou caminho), ou a mais nova AINDA NÃO devolvida."""
    if pedida:
        candidata = Path(pedida)
        if not candidata.is_absolute():
            candidata = raizes.guardado / pedida
        if not (candidata / "manifesto.json").is_file():
            raise RecusaError(f"não há pasta guardada em {candidata}")
        return candidata
    todas = [p for p in pastas_guardadas(raizes)
             if alcance is None or p.name.endswith(f"-{alcance}")]
    if not todas:
        qual = f" do alcance {alcance}" if alcance else ""
        raise RecusaError(f"nenhuma pasta guardada{qual} em {raizes.guardado}")
    pendentes = [p for p in todas if not _ja_devolvida(p)]
    return (pendentes or todas)[-1]


class Sistema:
    """O que o comando pede à máquina. A régua troca por um de mentira."""

    @property
    def ensaio(self) -> bool:
        return os.environ.get(ENV_ENSAIO) == "1"

    def _systemctl_do_usuario(self, *args: str) -> int:
        if self.ensaio:
            return 3
        try:
            r = subprocess.run(["systemctl", "--user", *args], check=False,
                               capture_output=True)
        except OSError:
            return 127
        return r.returncode

    def daemon_ativo(self) -> bool:
        return self._systemctl_do_usuario("is-active", "--quiet", UNIT_DO_DAEMON) == 0

    def parar_daemon(self) -> None:
        self._anotar_o_pedido("stop")
        self._systemctl_do_usuario("stop", UNIT_DO_DAEMON)

    def subir_daemon(self) -> None:
        self._anotar_o_pedido("start")
        self._systemctl_do_usuario("start", UNIT_DO_DAEMON)

    def _anotar_o_pedido(self, verbo: str) -> None:
        if not self.ensaio:
            from hefesto_dualsense4unix.utils import pedido_ao_servico

            pedido_ao_servico.anotar(verbo, "controles-esquecer", "a memória dos controles")

    def steam_aberta(self) -> bool:
        if self.ensaio:
            return False
        mod = _modulo_de_integracao("steam_launch_options")
        if mod is None:
            return False
        return bool(mod.steam_running())

    def rodar_parte_do_root(
        self, raizes: Raizes, verbo: str, pasta_root: Path | None, seco: bool
    ) -> dict[str, Any]:
        """Roda a parte do root; devolve o que a parte relatou."""
        if raizes.raizes_do_root_desviadas:
            return executar_parte_do_root(raizes, verbo, pasta_root, seco=seco)
        if self.ensaio:
            raise RecusaError("ensaio: a parte do root só roda com as raízes desviadas")
        if not raizes.raizes_do_root_sao_as_reais:
            raise RecusaError("as raízes do root estão meio desviadas — recuso misturar")
        argv = [
            sys.executable if os.path.isabs(sys.executable) else "/usr/bin/python3",
            "-I", str(Path(__file__).resolve()), "raiz", verbo,
        ]
        if pasta_root is not None:
            argv += ["--pasta", str(pasta_root)]
        if seco:
            argv.append("--seco")
        if os.geteuid() == 0:
            cmd = argv
        elif os.environ.get("SUDO_ASKPASS"):
            cmd = ["sudo", "-A", "--", *argv]
        else:
            cmd = ["sudo", "-n", "--", *argv]
        r = subprocess.run(cmd, check=False, capture_output=True, text=True)
        if r.returncode != 0:
            raise RecusaError(
                "a parte do root não rodou (" + (r.stderr.strip() or f"rc={r.returncode}")
                + "). A parte precisa de privilégio sem pedir senha no meio: exporte "
                "SUDO_ASKPASS, ou rode `sudo -v` antes neste terminal, e repita."
            )
        try:
            dado = json.loads(r.stdout or "{}")
        except ValueError as erro:
            raise RecusaError(f"a parte do root respondeu fora da forma: {r.stdout!r}") from erro
        return dado if isinstance(dado, dict) else {}

    def olhar_o_bluez(self, raizes: Raizes) -> dict[str, Any] | None:
        """O que só o root lê no BlueZ, para o «limpa?». ``None`` = sem privilégio."""
        try:
            return self.rodar_parte_do_root(raizes, "olhar", None, seco=True)
        except (RecusaError, OSError):
            return None

    def root_precisa(self, raizes: Raizes) -> bool:
        """Há algo do lado do root para olhar? (sem privilégio: só o ``isdir``)."""
        return raizes.bluez.is_dir() or raizes.varlib.is_dir()


def _raiz_das_integracoes() -> Path:
    return Path(__file__).resolve().parents[1] / "integrations"


def _modulo_de_integracao(nome: str) -> ModuleType | None:
    """Um módulo stdlib de ``integrations/`` (os que o uninstall roda avulsos)."""
    try:
        return importlib.import_module(f"hefesto_dualsense4unix.integrations.{nome}")
    except ImportError:
        pass
    pasta = _raiz_das_integracoes()
    arquivo = pasta / f"{nome}.py"
    if not arquivo.is_file():
        return None
    if str(pasta) not in sys.path:
        sys.path.insert(0, str(pasta))
    try:
        return importlib.import_module(nome)
    except ImportError:
        return None


def _quirks_do_usbcore() -> tuple[str, ...]:
    modulo = _modulo_de_integracao("kernel_cmdline")
    if modulo is None:
        return ()
    return tuple(modulo.HEFESTO_QUIRK_IDS) + tuple(modulo.HEFESTO_QUIRK_IDS_VELHOS)


def _raiz_de(raizes: Raizes, nome: str) -> Path:
    valor = getattr(raizes, nome)
    if not isinstance(valor, Path):
        raise ValueError(f"raiz desconhecida: {nome}")
    return valor


def _achar_steam(raizes: Raizes, lugar: Lugar) -> list[Path]:
    slo = _modulo_de_integracao("steam_launch_options")
    pp = _modulo_de_integracao("proton_pin")
    if lugar.chave == "steam-opcoes-e-entrada":
        if slo is None:
            return []
        return [Path(p) for p in slo.discover_vdfs(raizes.lar)]
    if pp is None:
        return []
    alvo = Path(pp.default_config_vdf(raizes.lar))
    return [alvo] if alvo.is_file() else []


def _achar_heroic(raizes: Raizes) -> list[Path]:
    """O ``config.json`` de toda casa do Heroic em que a carona pode ter escrito."""
    casas = [raizes.lar / rel for rel in PASTAS_DO_HEROIC]
    if raizes.config / "heroic" not in casas:
        casas.append(raizes.config / "heroic")
    return [casa / "config.json" for casa in casas if (casa / "config.json").is_file()]


def variaveis_do_produto_no_override(texto: str) -> list[str]:
    """As chaves do produto no ``[Environment]`` de um override do Flatpak."""
    cp = _ler_ini(texto)
    if not cp.has_section("Environment"):
        return []
    return [k for k in cp.options("Environment") if k in VARIAVEIS_DO_PRODUTO]


def variaveis_do_produto_no_heroic(texto: str) -> list[str]:
    """As chaves do produto no ``defaultSettings.enviromentOptions`` do Heroic."""
    try:
        dado = json.loads(texto)
    except ValueError:
        return []
    padroes = dado.get("defaultSettings") if isinstance(dado, dict) else None
    lista = padroes.get("enviromentOptions") if isinstance(padroes, dict) else None
    if not isinstance(lista, list):
        return []
    return [
        str(item.get("key")) for item in lista
        if isinstance(item, dict) and item.get("key") in VARIAVEIS_DO_PRODUTO
    ]


def _achar_overrides(raizes: Raizes) -> list[Path]:
    pasta = raizes.lar / PASTA_DOS_OVERRIDES
    if not pasta.is_dir():
        return []
    achados: list[Path] = []
    for arq in sorted(pasta.iterdir()):
        if not arq.is_file() or arq.is_symlink():
            continue
        try:
            texto = arq.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if variaveis_do_produto_no_override(texto):
            achados.append(arq)
    return achados


def achar(raizes: Raizes, lugar: Lugar) -> list[Path]:
    """Os caminhos que EXISTEM agora para um lugar do lado do usuário."""
    if lugar.raiz == "lar" and lugar.caminho.startswith("<steam>"):
        return _achar_steam(raizes, lugar)
    if lugar.raiz == "lar" and lugar.caminho.startswith("<heroic>"):
        return _achar_heroic(raizes)
    if lugar.chave == "flatpak-ambiente":
        return _achar_overrides(raizes)
    base = _raiz_de(raizes, lugar.raiz)
    if any(c in lugar.caminho for c in "*?["):
        return sorted(p for p in base.glob(lugar.caminho) if p.exists() or p.is_symlink())
    alvo = base / lugar.caminho
    return [alvo] if (alvo.exists() or alvo.is_symlink()) else []


def _relativo_na_pasta(raizes: Raizes, caminho: Path) -> str:
    """Onde um caminho do lar mora dentro da pasta: ``pessoa/<raiz>/<rel>``."""
    for nome in ("config", "estado", "dados", "cache", "lar"):
        base = _raiz_de(raizes, nome)
        try:
            return f"pessoa/{nome}/{caminho.relative_to(base)}"
        except ValueError:
            continue
    return "pessoa/fora/" + str(caminho).lstrip("/")


def _perfil_com_ajustes(caminho: Path) -> dict[str, Any] | None:
    """O perfil como dicionário, se ele tem ajustes por controle."""
    if not caminho.is_file() or caminho.is_symlink():
        return None
    try:
        dado = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(dado, dict) or not dado.get(CHAVE_DOS_AJUSTES_POR_CONTROLE):
        return None
    return dado


def _gravar_perfil_sem_ajustes(caminho: Path, dado: dict[str, Any]) -> None:
    """Regrava o perfil sem a chave, no formato do ``profiles/loader.py``"""
    limpo = {k: v for k, v in dado.items() if k != CHAVE_DOS_AJUSTES_POR_CONTROLE}
    texto = json.dumps(limpo, indent=2, ensure_ascii=False) + "\n"
    tmp = caminho.with_name("." + caminho.name + ".esquecer")
    tmp.write_text(texto, encoding="utf-8")
    with contextlib.suppress(OSError):
        os.chmod(tmp, caminho.stat().st_mode & 0o7777)
    os.replace(tmp, caminho)


@dataclass(frozen=True)
class Passo:
    lugar: Lugar
    caminho: Path
    como: str


def montar_plano(raizes: Raizes, alcance: str) -> list[Passo]:
    """O que o guardar faria do lado do usuário, sem tocar em nada."""
    plano: list[Passo] = []
    vistos: set[Path] = set()
    for lugar in lugares(alcance, USUARIO):
        for caminho in achar(raizes, lugar):
            if caminho in vistos:
                continue
            if lugar.ato == TIRAR_A_CHAVE:
                com_ajustes = _perfil_com_ajustes(caminho) is not None
                como = TIRAR_A_CHAVE if com_ajustes and alcance == CONTROLES else COPIAR
            elif alcance == CASA:
                como = COPIAR
            else:
                como = lugar.ato
            vistos.add(caminho)
            plano.append(Passo(lugar, caminho, como))
    if alcance == CASA:
        cfg = raizes.config / SLUG
        plano = [
            p for p in plano
            if p.lugar.chave == "configuracao-inteira" or cfg not in p.caminho.parents
        ]
    return plano


def o_que_nao_existia(
    raizes: Raizes, alcance: str
) -> tuple[list[str], list[dict[str, Any]]]:
    """Os lugares do lado do usuário que o devolver tem de deixar como NÃO estavam."""
    cfg = raizes.config / SLUG
    ausentes: list[str] = []
    curingas: list[dict[str, Any]] = []
    for lugar in lugares(alcance, USUARIO):
        if not lugar.devolve or lugar.caminho.startswith("<"):
            continue
        if lugar.chave == "flatpak-ambiente":
            continue
        base = _raiz_de(raizes, lugar.raiz)
        alvo = base / lugar.caminho
        if alcance == CASA and lugar.chave != "configuracao-inteira" and cfg in alvo.parents:
            continue
        if any(c in lugar.caminho for c in "*?["):
            curingas.append({"base": str(base), "glob": lugar.caminho,
                             "existiam": [str(p) for p in sorted(base.glob(lugar.caminho))]})
        elif not (alvo.exists() or alvo.is_symlink()):
            ausentes.append(str(alvo))
    return ausentes, curingas


@dataclass
class Relato:
    """O que o comando fez, em linhas curtas para o terminal."""

    pasta: Path | None = None
    linhas: list[str] = field(default_factory=list)
    sobrescritos: list[str] = field(default_factory=list)
    pulados: list[str] = field(default_factory=list)
    tirados: list[str] = field(default_factory=list)
    iguais: list[str] = field(default_factory=list)

    def diz(self, texto: str) -> None:
        self.linhas.append(texto)


def guardar(
    raizes: Raizes,
    alcance: str,
    sistema: Sistema,
    *,
    seco: bool = False,
    agora: float | None = None,
    parar_o_daemon: bool = True,
) -> Relato:
    """Guarda (move ou copia) a memória do alcance numa pasta datada."""
    conferir_o_ensaio(raizes)
    relato = Relato()
    plano = montar_plano(raizes, alcance)
    ausentes, curingas = o_que_nao_existia(raizes, alcance)
    if alcance == CASA and sistema.steam_aberta():
        raise RecusaError("a Steam está aberta: feche-a antes de guardar (a Steam regrava "
                     "o localconfig.vdf ao sair, e a cópia sairia velha)")
    carimbo = f"{carimbo_agora(agora)}-{alcance}"
    pasta = raizes.guardado / carimbo
    pasta_root = raizes.guardado_do_root / carimbo
    precisa_root = sistema.root_precisa(raizes)
    root_plano: dict[str, Any] = {}
    if precisa_root:
        root_plano = sistema.rodar_parte_do_root(raizes, "esquecer", pasta_root, seco=True)

    if seco:
        relato.diz(f"(a seco) guardaria em {pasta}")
        for passo in plano:
            relato.diz(f"  {passo.como:<24} {passo.caminho}")
        for linha in root_plano.get("linhas", []):
            relato.diz(f"  root                     {linha}")
        if not precisa_root:
            relato.diz("  (nada do lado do root nesta máquina)")
        return relato

    if pasta.exists():
        raise RecusaError(f"a pasta {pasta} já existe — espere um segundo e repita")
    estava_de_pe = parar_o_daemon and sistema.daemon_ativo()
    if parar_o_daemon:
        sistema.parar_daemon()
    try:
        _preparar_pasta(raizes.guardado)
        _preparar_pasta(pasta)
        manifesto = Manifesto(alcance, carimbo, raizes.em_texto(),
                              root=str(pasta_root) if precisa_root else "",
                              ausentes=ausentes, curingas=curingas)
        manifesto.gravar(pasta)
        relato.pasta = pasta
        if precisa_root:
            feito = sistema.rodar_parte_do_root(raizes, "esquecer", pasta_root, seco=False)
            for linha in feito.get("linhas", []):
                relato.diz(f"root: {linha}")
        for passo in plano:
            _guardar_um(raizes, passo, pasta, manifesto)
            manifesto.gravar(pasta)
            relato.diz(f"{passo.como}: {passo.caminho}")
    finally:
        if estava_de_pe:
            sistema.subir_daemon()
    relato.diz(f"guardado em {pasta}")
    return relato


def _guardar_um(raizes: Raizes, passo: Passo, pasta: Path, manifesto: Manifesto) -> None:
    rel = _relativo_na_pasta(raizes, passo.caminho)
    destino = pasta / rel
    if passo.como == TIRAR_A_CHAVE:
        dado = _perfil_com_ajustes(passo.caminho)
        if dado is None:
            return
        copiar(passo.caminho, destino)
        item = Item(passo.lugar.chave, str(passo.caminho), rel, TIRAR_A_CHAVE, USUARIO,
                    devolve=True, retrato=retrato(destino),
                    nota=f"{len(dado[CHAVE_DOS_AJUSTES_POR_CONTROLE])} controle(s)")
        manifesto.itens.append(item)
        manifesto.gravar(pasta)
        _gravar_perfil_sem_ajustes(passo.caminho, dado)
        return
    antes = retrato(passo.caminho)
    if passo.como == MOVER:
        mover(passo.caminho, destino)
    else:
        copiar(passo.caminho, destino)
    depois = retrato(destino)
    if depois != antes:
        raise RecusaError(f"a cópia de {passo.caminho} não confere com o original")
    devolve = passo.lugar.devolve
    manifesto.itens.append(Item(passo.lugar.chave, str(passo.caminho), rel, passo.como,
                                USUARIO, devolve=devolve, retrato=depois))


def devolver(
    raizes: Raizes,
    sistema: Sistema,
    pedida: str | None = None,
    *,
    seco: bool = False,
    agora: float | None = None,
    alcance: str | None = None,
) -> Relato:
    """Devolve o que uma pasta guardou, byte a byte, por cima do que houver."""
    conferir_o_ensaio(raizes)
    pasta = escolher_pasta(raizes, pedida, alcance)
    manifesto = Manifesto.ler(pasta)
    relato = Relato(pasta=pasta)
    tem_steam = any(i.chave.startswith("steam-") for i in manifesto.itens if i.devolve)
    if tem_steam and sistema.steam_aberta():
        raise RecusaError("a Steam está aberta: feche-a antes de devolver (a Steam regrava "
                     "os próprios arquivos ao sair, por cima do que eu devolver)")
    depois_do_teste = pasta / "depois-do-teste" / carimbo_agora(agora)
    pasta_root = Path(manifesto.root) if manifesto.root else None

    if seco:
        relato.diz(f"(a seco) devolveria {pasta}")
        for item in manifesto.itens:
            origem = Path(item.origem)
            existe = origem.exists() or origem.is_symlink()
            if not item.devolve:
                relato.diz(f"  fica só na pasta         {item.origem}")
            elif existe and retrato(origem) == item.retrato:
                relato.iguais.append(item.origem)
            elif existe:
                relato.diz(f"  devolver por cima        {item.origem}")
            else:
                relato.diz(f"  devolver                 {item.origem}")
        for novo in _o_que_apareceu(manifesto):
            relato.diz(f"  tirar (não existia)      {novo}")
        if relato.iguais:
            relato.diz(f"  ({len(relato.iguais)} já estão como estavam: nada a fazer)")
        if pasta_root is not None:
            dado = sistema.rodar_parte_do_root(raizes, "restaurar", pasta_root, seco=True)
            for linha in dado.get("linhas", []):
                relato.diz(f"  root                     {linha}")
        return relato

    estava_de_pe = sistema.daemon_ativo()
    sistema.parar_daemon()
    try:
        if pasta_root is not None:
            dado = sistema.rodar_parte_do_root(raizes, "restaurar", pasta_root, seco=False)
            for linha in dado.get("linhas", []):
                relato.diz(f"root: {linha}")
        for item in manifesto.itens:
            if not item.devolve:
                relato.pulados.append(item.origem)
                continue
            _devolver_um(pasta, item, depois_do_teste, relato)
        for novo in _o_que_apareceu(manifesto):
            mover(novo, depois_do_teste / _relativo_na_pasta(raizes, novo))
            relato.tirados.append(str(novo))
            relato.diz(f"tirado (não existia antes): {novo}")
        manifesto.devolvido_em.append(carimbo_agora(agora))
        manifesto.gravar(pasta)
    finally:
        if estava_de_pe:
            sistema.subir_daemon()
    if relato.iguais:
        relato.diz(f"{len(relato.iguais)} já estavam como estavam")
    if relato.sobrescritos or relato.tirados:
        relato.diz(f"o que estava no lugar foi para {depois_do_teste}")
    for caminho in relato.pulados:
        relato.diz(f"ficou só na pasta (o produto o recria): {caminho}")
    _dizer_as_escolhas_de_camada(pasta, manifesto, relato)
    relato.diz(f"devolvido de {pasta}")
    return relato


def _o_que_apareceu(manifesto: Manifesto) -> list[Path]:
    """O que existe agora num lugar do inventário que o guardar achou vazio."""
    achados: list[Path] = []
    for ausente in manifesto.ausentes:
        caminho = Path(ausente)
        if caminho.exists() or caminho.is_symlink():
            achados.append(caminho)
    for curinga in manifesto.curingas:
        existiam = {str(e) for e in curinga.get("existiam", [])}
        for caminho in sorted(Path(str(curinga["base"])).glob(str(curinga["glob"]))):
            if str(caminho) in existiam or caminho in achados:
                continue
            if any(p in achados for p in caminho.parents):
                continue
            achados.append(caminho)
    return achados


def _devolver_um(pasta: Path, item: Item, depois_do_teste: Path, relato: Relato) -> None:
    guardado = pasta / item.guardado
    origem = Path(item.origem)
    if not (guardado.exists() or guardado.is_symlink()):
        raise RecusaError(f"a pasta perdeu {guardado} — não devolvo pela metade")
    if retrato(guardado) != item.retrato:
        raise RecusaError(f"{guardado} mudou dentro da pasta — não devolvo o que não confere")
    if (origem.exists() or origem.is_symlink()) and retrato(origem) == item.retrato:
        relato.iguais.append(str(origem))
        return
    if origem.exists() or origem.is_symlink():
        rel = item.guardado
        mover(origem, depois_do_teste / rel)
        relato.sobrescritos.append(str(origem))
    copiar(guardado, origem)
    if retrato(origem) != item.retrato:
        raise RecusaError(f"{origem} não ficou igual ao guardado")
    relato.diz(f"devolvido: {origem}")


def _dizer_as_escolhas_de_camada(pasta: Path, manifesto: Manifesto, relato: Relato) -> None:
    """As camadas que o usuário mandou MANTER não voltam sozinhas — ditas por nome."""
    for item in manifesto.itens:
        if item.chave != "camadas-vulkan":
            continue
        with contextlib.suppress(OSError, ValueError, AttributeError):
            dado = json.loads((pasta / item.guardado).read_text(encoding="utf-8"))
            for prefixo, camadas in dado.items():
                for camada, registro in camadas.items():
                    if isinstance(registro, dict) and registro.get("escolha") == "manter":
                        relato.diz(f"você tinha mandado manter a camada {camada} em "
                                   f"{prefixo}: devolva-a de novo pela aba Lançadores")


def raizes_do_root(env: dict[str, str] | None = None) -> Raizes:
    """As raízes que a parte do root pode usar."""
    raizes = Raizes.do_ambiente(env)
    if os.geteuid() == 0:
        raizes = Raizes(
            lar=raizes.lar, config=raizes.config, estado=raizes.estado,
            dados=raizes.dados, cache=raizes.cache, execucao=raizes.execucao,
            bluez=BLUEZ_REAL, varlib=VARLIB_DO_PRODUTO,
            guardado_do_root=GUARDADO_DO_ROOT_REAL, sistema=Path("/"),
            repositorio=raizes.repositorio,
        )
    return raizes


def _conferir_pasta_do_root(raizes: Raizes, pasta: Path) -> None:
    if pasta.parent != raizes.guardado_do_root or not _FORMA_DA_PASTA.match(pasta.name):
        raise RecusaError(f"pasta do root fora da forma: {pasta}")


class Bluetooth:
    """Parar e subir o ``bluetoothd`` pelo roteiro do ``bt_bonds_restore.sh``."""

    def __init__(self, raizes: Raizes) -> None:
        self.de_verdade = raizes.raizes_do_root_sao_as_reais and os.geteuid() == 0
        self.parado = False
        self.chamadas: list[str] = []

    def _systemctl(self, *args: str) -> int:
        self.chamadas.append(" ".join(args))
        if not self.de_verdade:
            return 0
        return subprocess.run(["systemctl", *args], check=False,
                              capture_output=True).returncode

    def parar(self) -> None:
        self.parado = True
        self._systemctl("mask", "--runtime", "bluetooth.service")
        self._systemctl("stop", "--job-mode=replace-irreversibly", "bluetooth.service")
        if not self.de_verdade:
            return
        for _ in range(60):
            if self._systemctl("is-active", "--quiet", "bluetooth.service") != 0:
                return
            time.sleep(1)
        raise RecusaError("o bluetooth.service não parou em 60 s — nada foi movido")

    def subir(self) -> None:
        if not self.parado:
            return
        self._systemctl("unmask", "--runtime", "bluetooth.service")
        self._systemctl("start", "bluetooth.service")
        self._systemctl("reset-failed", "hefesto-bt-agent.service")
        self._systemctl("start", "hefesto-bt-agent.service")
        self.parado = False


@contextlib.contextmanager
def _bluetooth_parado(bt: Bluetooth, precisa: bool) -> Iterator[None]:
    if not precisa:
        yield
        return
    try:
        bt.parar()
        yield
    finally:
        bt.subir()


def _apelidos_dos_adaptadores(bluez: Path) -> dict[str, str]:
    """O ``Alias`` que cada adaptador tem gravado (``<adaptador>/settings``)."""
    apelidos: dict[str, str] = {}
    if not bluez.is_dir():
        return apelidos
    for adaptador in sorted(bluez.iterdir()):
        if not _FORMA_DO_MAC.match(adaptador.name) or adaptador.is_symlink():
            continue
        settings = adaptador / "settings"
        if not settings.is_file() or settings.is_symlink():
            continue
        try:
            texto = settings.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        alias = _ler_ini(texto).get("General", "Alias", fallback="").strip()
        if alias:
            apelidos[adaptador.name] = alias
    return apelidos


def _olhar_no_root(raizes: Raizes) -> dict[str, Any]:
    """O verbo ``olhar``: só LÊ o BlueZ — os pareamentos de controle e os nomes"""
    pares = pareamentos_de_controle(raizes.bluez)
    return {
        "linhas": [f"pareamento do controle {p.controle} no adaptador {p.adaptador}"
                   for p in pares],
        "pareamentos": [[p.adaptador, p.controle] for p in pares],
        "apelidos": _apelidos_dos_adaptadores(raizes.bluez),
    }


def executar_parte_do_root(
    raizes: Raizes, verbo: str, pasta: Path | None, *, seco: bool,
    bluetooth: Bluetooth | None = None,
) -> dict[str, Any]:
    """O verbo do root: ``esquecer``, ``restaurar`` ou ``olhar`` (só lê)."""
    if verbo == "olhar":
        return {**_olhar_no_root(raizes), "bluetooth": []}
    if pasta is None:
        raise RecusaError(f"o verbo do root {verbo} precisa da pasta")
    _conferir_pasta_do_root(raizes, pasta)
    bt = bluetooth if bluetooth is not None else Bluetooth(raizes)
    if verbo == "esquecer":
        linhas = _esquecer_no_root(raizes, pasta, seco=seco, bt=bt)
    elif verbo == "restaurar":
        linhas = _restaurar_no_root(raizes, pasta, seco=seco, bt=bt)
    else:
        raise RecusaError(f"verbo do root desconhecido: {verbo}")
    return {"linhas": linhas, "bluetooth": bt.chamadas}


def _caminhos_do_root(raizes: Raizes) -> list[tuple[Lugar, Path]]:
    saida: list[tuple[Lugar, Path]] = []
    for lugar in lugares(CONTROLES, ROOT):
        if lugar.ato == PAREAMENTOS:
            continue
        base = _raiz_de(raizes, lugar.raiz)
        if "*" in lugar.caminho:
            saida.extend((lugar, p) for p in sorted(base.glob(lugar.caminho)))
        elif (base / lugar.caminho).exists():
            saida.append((lugar, base / lugar.caminho))
    return saida


def _esquecer_no_root(raizes: Raizes, pasta: Path, *, seco: bool, bt: Bluetooth) -> list[str]:
    pares = pareamentos_de_controle(raizes.bluez)
    controles = sorted({p.controle for p in pares})
    caches: list[Path] = []
    if raizes.bluez.is_dir():
        for adaptador in sorted(raizes.bluez.iterdir()):
            if not _FORMA_DO_MAC.match(adaptador.name):
                continue
            for controle in controles:
                c = adaptador / "cache" / controle
                if c.is_file() and not c.is_symlink():
                    caches.append(c)
    outros = _caminhos_do_root(raizes)
    linhas: list[str] = []
    for p in pares:
        linhas.append(f"pareamento do controle {p.controle} no adaptador {p.adaptador}")
    for c in caches:
        linhas.append(f"cache SDP {c.relative_to(raizes.bluez)}")
    for _lugar, caminho in outros:
        linhas.append(str(caminho))
    if seco:
        return linhas
    _preparar_pasta(raizes.guardado_do_root)
    if pasta.exists():
        raise RecusaError(f"a pasta do root {pasta} já existe")
    _preparar_pasta(pasta)
    manifesto = Manifesto(CONTROLES, pasta.name, raizes.em_texto())
    manifesto.gravar(pasta)

    def _mover_e_anotar(chave: str, origem: Path, rel: str, nota: str = "") -> None:
        antes = retrato(origem)
        mover(origem, pasta / rel)
        manifesto.itens.append(Item(chave, str(origem), rel, MOVER, ROOT,
                                    retrato=antes, nota=nota))
        manifesto.gravar(pasta)

    with _bluetooth_parado(bt, bool(pares or caches)):
        for p in pares:
            _mover_e_anotar("pareamentos-dos-controles", raizes.bluez / p.adaptador / p.controle,
                            f"bluez/{p.adaptador}/{p.controle}", p.controle)
        for c in caches:
            _mover_e_anotar("pareamentos-dos-controles", c,
                            f"bluez/{c.relative_to(raizes.bluez)}", c.name)
        for lugar, caminho in outros:
            _mover_e_anotar(lugar.chave, caminho,
                            f"varlib/{caminho.relative_to(raizes.varlib)}")
    return linhas


def _pareamento_vivo(bluez: Path, controle: str) -> str | None:
    """O adaptador em que este controle tem pareamento VIVO agora, ou None."""
    if not bluez.is_dir():
        return None
    for adaptador in sorted(bluez.iterdir()):
        if _FORMA_DO_MAC.match(adaptador.name) and _tem_chave(adaptador / controle):
            return adaptador.name
    return None


def _restaurar_no_root(raizes: Raizes, pasta: Path, *, seco: bool, bt: Bluetooth) -> list[str]:
    manifesto = Manifesto.ler(pasta)
    depois = pasta / "depois-do-teste" / carimbo_agora()
    linhas: list[str] = []
    pular: set[str] = set()
    enterrar: list[tuple[str, str]] = []
    plano: list[Item] = []
    for item in manifesto.itens:
        if item.chave == "pareamentos-dos-controles" and "/cache/" not in item.guardado:
            controle = Path(item.guardado).name
            vivo = _pareamento_vivo(raizes.bluez, controle)
            if vivo is not None:
                pular.add(controle)
                enterrar.append((Path(item.guardado).parent.name, controle))
                linhas.append(f"o controle {controle} já está pareado de novo (adaptador "
                              f"{vivo}): o pareamento vivo fica, o antigo fica na pasta")
                continue
        if (item.chave == "pareamentos-dos-controles" and "/cache/" in item.guardado
                and Path(item.guardado).name in pular):
            continue
        plano.append(item)
    tocar_o_bluez = any(i.chave == "pareamentos-dos-controles" for i in plano)
    for item in plano:
        linhas.append(f"devolveria {item.origem}" if seco else f"devolvido {item.origem}")
    lapides = raizes.varlib / "bt-bonds" / ".lapides"
    for adaptador, controle in enterrar:
        linhas.append(f"{'gravaria' if seco else 'gravada'} a lápide de {controle} em "
                      f"{adaptador}: o autorestore não o ressuscita")
    if seco:
        return linhas
    with _bluetooth_parado(bt, tocar_o_bluez):
        for item in plano:
            guardado = pasta / item.guardado
            origem = Path(item.origem)
            if retrato(guardado) != item.retrato:
                raise RecusaError(f"{guardado} mudou dentro da pasta — não devolvo")
            if origem.exists() or origem.is_symlink():
                mover(origem, depois / item.guardado)
            copiar(guardado, origem)
        _gravar_lapides(lapides, enterrar)
    manifesto.devolvido_em.append(carimbo_agora())
    manifesto.gravar(pasta)
    return linhas


def _gravar_lapides(lapides: Path, enterrar: list[tuple[str, str]]) -> None:
    """A lápide do pareamento que o devolver deixou de fora — a MESMA do verbo"""
    if not enterrar or not lapides.parent.is_dir() or lapides.parent.is_symlink():
        return
    if lapides.is_symlink():
        raise RecusaError(f"recusando a lápide: {lapides} é link simbólico")
    agora = int(time.time())
    with lapides.open("a", encoding="utf-8") as fh:
        for adaptador, controle in enterrar:
            fh.write(f"{agora} {adaptador} {controle}\n")
    with contextlib.suppress(OSError):
        os.chmod(lapides, 0o600)


@dataclass(frozen=True)
class Rastro:
    """Uma sobra do Hefesto depois do uninstall."""

    onde: str
    o_que: str
    de_proposito: bool = False
    nao_sei: bool = False


_REGRAS_HISTORICAS = (
    "70-ps5-controller.rules",
    "73-ps5-controller-hotplug.rules",
    "74-ps5-controller-hotplug-bt.rules",
)


def _regras_udev(raizes: Raizes) -> list[str]:
    nomes = list(_REGRAS_HISTORICAS)
    if raizes.repositorio is not None:
        nomes.extend(p.name for p in (raizes.repositorio / "assets").glob("[0-9][0-9]-*.rules"))
    return sorted(set(nomes))


def _globs_do_sistema(raizes: Raizes) -> list[tuple[str, str]]:
    """``(glob relativo à raiz do sistema, o que é)`` — o que o install escreve."""
    globs = [(f"etc/udev/rules.d/{n}", "regra udev") for n in _regras_udev(raizes)]
    globs += [
        ("etc/modprobe.d/hefesto-*", "opção de módulo"),
        ("etc/modules-load.d/hefesto*", "módulo carregado no boot"),
        ("etc/systemd/system/hefesto-*", "unit do sistema"),
        ("etc/systemd/system/*.d/*hefesto*", "drop-in de unit do sistema"),
        ("etc/tmpfiles.d/hefesto*", "tmpfiles"),
        ("etc/sysctl.d/*hefesto*", "sysctl"),
        ("etc/NetworkManager/conf.d/hefesto*", "configuração do NetworkManager"),
        ("etc/NetworkManager/dispatcher.d/*hefesto*", "gancho do NetworkManager"),
        ("etc/bluetooth/main.conf.d/*hefesto*", "configuração do BlueZ"),
        ("usr/local/lib/hefesto*", "scripts do root"),
        ("usr/local/share/hefesto*", "dados do root"),
        ("usr/local/bin/hefesto*", "binário"),
        ("usr/local/sbin/hefesto*", "binário do root"),
        ("usr/share/alsa/ucm2/USB-Audio/Hefesto", "perfil UCM do DualSense"),
        ("usr/src/hefesto-*", "fonte DKMS"),
        ("run/hefesto-*", "pasta de execução do root"),
    ]
    return globs


PREFIXO_DO_ADAPTADOR = "Nintendo "

_O_QUE_FAZER_SEM_ROOT = (
    "exporte SUDO_ASKPASS (ou rode `sudo -v` neste terminal) e pergunte de novo"
)


def _rastros_do_bluez(raizes: Raizes, sistema: Sistema | None) -> list[Rastro]:
    """Os pareamentos de controle e os nomes dos adaptadores — que só o root lê."""
    try:
        olhado: dict[str, Any] | None = _olhar_no_root(raizes)
    except PermissionError:
        olhado = sistema.olhar_o_bluez(raizes) if sistema is not None else None
    if olhado is None:
        return [Rastro(str(raizes.bluez), "não sei se sobrou controle pareado ou nome de "
                       f"adaptador do Hefesto: só o root lê — {_O_QUE_FAZER_SEM_ROOT}",
                       nao_sei=True)]
    rastros: list[Rastro] = []
    for adaptador, controle in olhado.get("pareamentos", []):
        rastros.append(Rastro(str(raizes.bluez / str(adaptador) / str(controle)),
                              "um controle ainda pareado: a primeira vez não será a primeira"))
    for adaptador, alias in sorted(dict(olhado.get("apelidos", {})).items()):
        if str(alias).startswith(PREFIXO_DO_ADAPTADOR):
            rastros.append(Rastro(str(raizes.bluez / str(adaptador) / "settings"),
                                  f"o nome do adaptador ainda leva o prefixo do Hefesto "
                                  f"({alias})"))
    return rastros


def _rastros_do_sistema(raizes: Raizes, sistema: Sistema | None = None) -> list[Rastro]:
    rastros: list[Rastro] = []
    base = raizes.sistema
    if raizes.varlib.exists():
        rastros.append(Rastro(str(raizes.varlib), "pasta do root do produto (cópias de "
                              "pareamento, diário do root)"))
    rastros.extend(_rastros_do_bluez(raizes, sistema))
    for padrao, o_que in _globs_do_sistema(raizes):
        for achado in sorted(base.glob(padrao)):
            rastros.append(Rastro(str(achado), o_que))
    sudoers = base / "etc/sudoers.d/49-hefesto-bt-ponte"
    try:
        if sudoers.exists():
            rastros.append(Rastro(str(sudoers), "a ponte privilegiada (sudoers)"))
    except PermissionError:
        rastros.append(Rastro(str(sudoers), f"não sei: só o root lê — {_O_QUE_FAZER_SEM_ROOT}",
                              nao_sei=True))
    main_conf = base / "etc/bluetooth/main.conf"
    with contextlib.suppress(OSError):
        if "hefesto" in main_conf.read_text(encoding="utf-8", errors="replace").lower():
            rastros.append(Rastro(str(main_conf), "bloco do Hefesto no main.conf"))
    grupo = base / "etc/group"
    with contextlib.suppress(OSError):
        for linha in grupo.read_text(encoding="utf-8", errors="replace").splitlines():
            if linha.split(":", 1)[0] == "hefesto":
                rastros.append(Rastro(str(grupo), "o grupo hefesto"))
    for cmdline in (base / "etc/kernelstub/configuration", base / "etc/default/grub"):
        with contextlib.suppress(OSError):
            texto = cmdline.read_text(encoding="utf-8", errors="replace").lower()
            if any(quirk in texto for quirk in _quirks_do_usbcore()):
                rastros.append(Rastro(
                    str(cmdline), "o quirk usbcore do DualSense na linha do kernel "
                    "(o uninstall o preserva sem --remove-usb-quirk)", de_proposito=True))
    return rastros


def _rastros_do_lar(raizes: Raizes) -> list[Rastro]:
    rastros: list[Rastro] = []
    for base, nomes in (
        (raizes.config, (SLUG, "hefesto")),
        (raizes.estado, (SLUG,)),
        (raizes.dados, (SLUG, "hefesto")),
        (raizes.cache, (SLUG, "hefesto")),
        (raizes.execucao, (SLUG,)),
    ):
        for nome in nomes:
            alvo = base / nome
            if alvo.exists():
                rastros.append(Rastro(str(alvo), "pasta do produto"))
    for backup in sorted(raizes.config.glob(f"{SLUG}.backup-*")):
        rastros.append(Rastro(str(backup), "o backup que o uninstall faz", de_proposito=True))
    padroes = [
        (raizes.config / "systemd/user", "hefesto*", "unit do usuário"),
        (raizes.config / "systemd/user", "*/hefesto*", "unit do usuário (habilitada)"),
        (raizes.config / "autostart", "*hefesto*", "abrir com a sessão"),
        (raizes.lar / ".local/bin", "hefesto*", "comando no PATH"),
        (raizes.dados / "applications", "*hefesto*", "atalho do menu"),
        (raizes.dados / "icons/hicolor", f"*/apps/{_ID.icone}.*", "ícone"),
        (raizes.dados / "pixmaps", f"{_ID.app_id}*", "ícone"),
        (raizes.dados / "locale", f"*/LC_MESSAGES/{SLUG}.mo", "tradução"),
        (raizes.config / "environment.d", "*hefesto*", "ambiente da sessão"),
        (raizes.lar / ".var/app", "*", ""),
    ]
    for pasta, padrao, o_que in padroes:
        if not pasta.is_dir():
            continue
        for achado in sorted(pasta.glob(padrao)):
            if o_que == "":
                if achado.name in IDS_DE_FLATPAK_DO_HEFESTO:
                    rastros.append(Rastro(str(achado), "a casa do Flatpak do Hefesto"))
                continue
            rastros.append(Rastro(str(achado), o_que))
    for sub_wp in ("wireplumber.conf.d", "main.lua.d"):
        wp = raizes.config / "wireplumber" / sub_wp
        if not wp.is_dir():
            continue
        for achado in sorted(wp.glob("*hefesto*")):
            try:
                marcado = "recriado manualmente" in achado.read_text(
                    encoding="utf-8", errors="replace")
            except OSError:
                marcado = False
            rastros.append(Rastro(str(achado), "drop-in do WirePlumber"
                                  + (" (marcado para ficar)" if marcado else ""),
                                  de_proposito=marcado))
    return rastros


ARQUIVOS_DO_ESTADO_DO_WIREPLUMBER = ("default-nodes", "stream-properties")
_INICIOS_DE_NOME_NOSSO = ("hefesto", "br.com.hefesto", "br.dev.hefesto")


def _nome_e_nosso(nome: str) -> bool:
    """O nó, o app ou o fluxo é do Hefesto: o prefixo nosso, ou o ``HEFESTO`` do endpoint.

    O endpoint da háptica se chama ``alsa_output.usb-…_HEFESTO…`` (é ele que o
    jogo acha como um DualSense de cabo); o nó cru do DualSense de verdade não
    tem o ``HEFESTO`` e é do usuário.
    """
    return nome.strip().lower().startswith(_INICIOS_DE_NOME_NOSSO) or "HEFESTO" in nome


def linha_nossa_do_wireplumber(arquivo: str, linha: str) -> bool:
    """A linha ``chave=valor`` do estado do WirePlumber que lembra um nome nosso.

    No ``default-nodes`` o nome é o VALOR (``default.configured.audio.source=…``);
    no ``stream-properties`` é o fim da CHAVE (``Audio/Sink:node.name:…``).
    """
    chave, igual, valor = linha.partition("=")
    if not igual:
        return False
    if arquivo == "default-nodes":
        return _nome_e_nosso(valor)
    partes = chave.split(":", 2)
    return len(partes) == 3 and _nome_e_nosso(partes[2])


def chaves_nossas_do_wireplumber(pasta: Path) -> dict[str, list[str]]:
    """``{arquivo: [linhas nossas]}`` do estado do WirePlumber em ``pasta``. Só lê."""
    achadas: dict[str, list[str]] = {}
    for nome in ARQUIVOS_DO_ESTADO_DO_WIREPLUMBER:
        arquivo = pasta / nome
        if not arquivo.is_file() or arquivo.is_symlink():
            continue
        try:
            linhas = arquivo.read_text(encoding="utf-8", errors="surrogateescape").splitlines()
        except OSError:
            linhas = []
        nossas = [linha for linha in linhas if linha_nossa_do_wireplumber(nome, linha)]
        if nossas:
            achadas[nome] = nossas
    return achadas


def tirar_as_chaves_nossas_do_wireplumber(pasta: Path) -> int:
    """Reescreve o estado do WirePlumber sem as linhas nossas. Devolve quantas saíram.

    As linhas do arquivo ficam byte a byte, na ordem. Quem chama para o WirePlumber
    antes (ele grava o estado ao sair, e regravaria as nossas) e o religa depois.
    """
    tiradas = 0
    for nome in chaves_nossas_do_wireplumber(pasta):
        arquivo = pasta / nome
        bruto = arquivo.read_bytes()
        ficam = [
            linha
            for linha in bruto.splitlines(keepends=True)
            if not linha_nossa_do_wireplumber(
                nome, linha.decode("utf-8", errors="surrogateescape").rstrip("\r\n")
            )
        ]
        tiradas += len(bruto.splitlines()) - len(ficam)
        tmp = arquivo.with_name("." + arquivo.name + ".hefesto-novo")
        tmp.write_bytes(b"".join(ficam))
        with contextlib.suppress(OSError):
            os.chmod(tmp, arquivo.stat().st_mode & 0o7777)
        os.replace(tmp, arquivo)
    return tiradas


def _rastros_do_wireplumber(raizes: Raizes) -> list[Rastro]:
    pasta = raizes.estado / "wireplumber"
    return [
        Rastro(str(pasta / nome), f"{len(linhas)} chave(s) com nome do Hefesto no estado "
               "do WirePlumber")
        for nome, linhas in chaves_nossas_do_wireplumber(pasta).items()
    ]


_SUFIXOS_DAS_COPIAS = (".bak.hefesto-", ".bak.steam-input")


def _copias_ao_lado(arquivo: Path) -> list[Rastro]:
    """As cópias de antes de o Hefesto mexer neste arquivo — uma linha só."""
    try:
        copias = [c for c in arquivo.parent.glob(f"{arquivo.name}.bak.*")
                  if any(c.name.startswith(arquivo.name + s) for s in _SUFIXOS_DAS_COPIAS)]
    except OSError:
        return []
    if not copias:
        return []
    return [Rastro(f"{arquivo}.bak.*", f"{len(copias)} cópia(s) de antes de o Hefesto "
                   "mexer neste arquivo (ficam: são o seu desfazer)", de_proposito=True)]


def _rastros_nos_lancadores(raizes: Raizes) -> list[Rastro]:
    rastros: list[Rastro] = []
    lugar_vdf = next(lg for lg in INVENTARIO if lg.chave == "steam-opcoes-e-entrada")
    for vdf in _achar_steam(raizes, lugar_vdf):
        with contextlib.suppress(OSError):
            n = sum(
                1 for linha in vdf.read_text(encoding="utf-8", errors="replace").splitlines()
                if '"LaunchOptions"' in linha and "hefesto" in linha.lower()
            )
            if n:
                rastros.append(Rastro(str(vdf), f"{n} jogo(s) com o atalho do Hefesto "
                                      "nas Opções de Inicialização"))
        rastros.extend(_copias_ao_lado(vdf))
    pp = _modulo_de_integracao("proton_pin")
    if pp is not None:
        with contextlib.suppress(OSError, ValueError, AttributeError):
            cfg = Path(pp.default_config_vdf(raizes.lar))
            rastros.extend(_copias_ao_lado(cfg))
            conf_path = pp.default_pin_conf_path()
            if cfg.is_file() and conf_path is not None:
                nome = pp.conf_que_vale(
                    pp.parse_pin_conf(Path(conf_path).read_text(encoding="utf-8")),
                    pp.default_compat_dir(raizes.lar))["name"]
                mapa = pp.extract_compat_tool_mapping(cfg.read_text(encoding="utf-8"))
                n = sum(1 for v in mapa.values() if v == nome)
                if n:
                    rastros.append(Rastro(str(cfg), f"{n} jogo(s) ainda no Proton pinado "
                                          f"({nome}) — pode ser escolha sua"))
            compat = Path(pp.default_compat_dir(raizes.lar))
            if compat.is_dir():
                for manifesto in sorted(compat.glob(f"*/{pp.MANIFEST_BASENAME}")):
                    rastros.append(Rastro(str(manifesto.parent),
                                          "o Proton que o Hefesto extraiu (fica: é seu)",
                                          de_proposito=True))
    for heroic in _achar_heroic(raizes):
        with contextlib.suppress(OSError):
            chaves = variaveis_do_produto_no_heroic(heroic.read_text(encoding="utf-8"))
            certas = [k for k in chaves if k not in _VARIAVEIS_QUE_PODEM_SER_DO_USUARIO]
            if certas:
                rastros.append(Rastro(str(heroic), "o ambiente do Hefesto em todo jogo do "
                                      "Heroic: " + ", ".join(certas)))
    for override in _achar_overrides(raizes):
        with contextlib.suppress(OSError):
            chaves = variaveis_do_produto_no_override(override.read_text(encoding="utf-8"))
            certas = [k for k in chaves if k not in _VARIAVEIS_QUE_PODEM_SER_DO_USUARIO]
            if certas:
                rastros.append(Rastro(str(override), "o ambiente do Hefesto no Flatpak "
                                      "deste lançador: " + ", ".join(certas)))
    cv = _modulo_de_integracao("camadas_vulkan")
    if cv is not None:
        with contextlib.suppress(OSError, AttributeError):
            for prefixo in cv.raizes_de_prefixo(raizes.lar):
                reg = Path(prefixo) / "pfx" / "system.reg"
                rastros.extend(_copias_ao_lado(reg))
                with contextlib.suppress(OSError):
                    if MARCA_DO_DEVICE_KS in reg.read_text(encoding="utf-8", errors="replace"):
                        rastros.append(Rastro(str(reg), "o device de áudio KS do Hefesto "
                                              "no registro do jogo"))
    return rastros


def conferir_a_casa(raizes: Raizes, sistema: Sistema | None = None) -> list[Rastro]:
    """Depois do uninstall: o que sobrou do Hefesto, lugar por lugar."""
    return (_rastros_do_lar(raizes) + _rastros_do_wireplumber(raizes)
            + _rastros_nos_lancadores(raizes) + _rastros_do_sistema(raizes, sistema))


def _principal_do_root(argv: Sequence[str]) -> int:
    import argparse

    p = argparse.ArgumentParser(prog="memoria_dos_controles raiz")
    p.add_argument("verbo", choices=("esquecer", "restaurar", "olhar"))
    p.add_argument("--pasta", default=None)
    p.add_argument("--seco", action="store_true")
    a = p.parse_args(list(argv))
    raizes = raizes_do_root()
    try:
        pasta = Path(a.pasta) if a.pasta else None
        dado = executar_parte_do_root(raizes, a.verbo, pasta, seco=a.seco)
    except RecusaError as erro:
        print(str(erro), file=sys.stderr)
        return 2
    print(json.dumps(dado, ensure_ascii=False))
    return 0


def principal(argv: Iterable[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["raiz"]:
        return _principal_do_root(args[1:])
    if args[:1] == ["wireplumber"] and "--pasta" in args[1:-1]:
        pasta = Path(args[args.index("--pasta") + 1])
        if "--tirar" in args:
            print(f"{tirar_as_chaves_nossas_do_wireplumber(pasta)} chave(s) do Hefesto tiradas "
                  f"do estado do WirePlumber em {pasta}")
        else:
            for nome, linhas in chaves_nossas_do_wireplumber(pasta).items():
                print(f"{nome}: {len(linhas)}")
        return 0
    print("uso: memoria_dos_controles.py raiz {esquecer,restaurar} --pasta P [--seco]"
          " | raiz olhar | wireplumber --pasta P [--tirar]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(principal())
