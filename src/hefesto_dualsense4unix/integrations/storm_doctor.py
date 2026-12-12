from __future__ import annotations

import os
import re
import time
import warnings
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.core.numeros_da_sony import PAR_DUALSENSE_TEXTO
from hefesto_dualsense4unix.integrations.kernel_cmdline import (
    HEFESTO_QUIRK_IDS,
    HEFESTO_QUIRK_IDS_VELHOS,
)
from hefesto_dualsense4unix.utils.repo_files import (
    FRASE_DE_ATUALIZAR,
    esta_instalacao_e_um_checkout,
)

OK = "[ OK ]"
WARN = "[WARN]"
INFO = "[INFO]"

PREFIXO_DA_CURA = "O que fazer: "


_ROTULOS_EM_CACHE: dict[str, str] = {}

_ROTULOS_DE_RESERVA: dict[str, str] = {}


def rotulos_de_reserva() -> dict[str, str]:
    return dict(_ROTULOS_DE_RESERVA)


_NA_TELA_VIVA: dict[str, tuple[str, str]] = {
    "btn_storm_fix_safe": ("09-sistema.html", "correcoes-automaticas"),
}


def _rotulo_na_tela_viva(widget_id: str) -> str | None:
    alvo = _NA_TELA_VIVA.get(widget_id)
    if alvo is None:
        return None
    pagina, gesto = alvo
    try:
        import re as _re

        from hefesto_dualsense4unix.interface import onde as _onde

        doc = _onde.pagina(pagina, publicado=True).read_text(encoding="utf-8")
    except Exception:  # pragma: no cover
        return None
    achado = _re.search(
        rf'data-gesto="{_re.escape(gesto)}"[^>]*>(?:<span[^>]*></span>)?([^<]*)</button>', doc)
    if not achado:
        return None
    import html as _html

    return _html.unescape(achado.group(1)).strip() or None


def rotulo_do_botao(widget_id: str, se_faltar: str) -> str:
    if widget_id in _ROTULOS_EM_CACHE:
        return _ROTULOS_EM_CACHE[widget_id]
    da_tela = _rotulo_na_tela_viva(widget_id)
    if da_tela:
        _ROTULOS_EM_CACHE[widget_id] = da_tela
        return da_tela
    alvo = se_faltar
    lido_da_fonte = False
    try:
        import re as _re
        from pathlib import Path as _Path

        glade = (
            _Path(__file__).resolve().parents[1] / "gui" / "main.glade"
        ).read_text(encoding="utf-8")
        bloco = glade.split(f'id="{widget_id}"', 1)[1]
        bloco = bloco.split(' id="', 1)[0]
        achado = _re.search(
            r'<property name="label" translatable="yes">([^<]+)</property>', bloco
        )
        if achado:
            alvo = achado.group(1)
            lido_da_fonte = True
    except (OSError, IndexError):
        pass
    if not lido_da_fonte:
        _ROTULOS_DE_RESERVA[widget_id] = se_faltar
        warnings.warn(
            f"storm_doctor: o rótulo do botão {widget_id!r} não foi lido de "
            f"lugar nenhum e saiu da RESERVA ({se_faltar!r}). A frase de tela "
            "continua de pé, mas manda clicar num nome que ninguém "
            "conferiu — dê um dono ao rótulo (D-0609-GTK-LEVA-INTEIRA).",
            stacklevel=2,
        )
    _ROTULOS_EM_CACHE[widget_id] = alvo
    return alvo


FORMATO_CHECKOUT = "checkout"
FORMATO_FLATPAK = "flatpak"
FORMATO_NIX = "nix"
FORMATO_ARCH = "arch"
FORMATO_DEBIAN = "debian"
FORMATO_FEDORA = "fedora"
FORMATO_DESCONHECIDO = "desconhecido"

GESTO_DE_ATUALIZAR: dict[str, str] = {
    FORMATO_CHECKOUT: FRASE_DE_ATUALIZAR[True],
    FORMATO_FLATPAK: "rode flatpak update",
    FORMATO_ARCH: "rode sudo pacman -Syu",
    FORMATO_FEDORA: "rode sudo dnf upgrade",
    FORMATO_DEBIAN: "rode sudo apt upgrade",
    FORMATO_NIX: "rode nix profile upgrade",
    FORMATO_DESCONHECIDO: FRASE_DE_ATUALIZAR[False],
}

_GERENCIADORES: tuple[tuple[str, str, str], ...] = (
    (FORMATO_ARCH, "pacman", "-Qo"),
    (FORMATO_DEBIAN, "dpkg", "-S"),
    (FORMATO_FEDORA, "rpm", "-qf"),
)


@lru_cache(maxsize=8)
def _dono_pelo(comando: Callable[[Sequence[str]], str | None], caminho: str) -> str | None:
    for formato, binario, flag in _GERENCIADORES:
        saida = comando([binario, flag, caminho])
        if saida and saida.strip():
            return formato
    return None


def _dono_do_arquivo(caminho: str) -> str | None:
    from hefesto_dualsense4unix.integrations import curas_da_casa

    return _dono_pelo(curas_da_casa.MAQUINA.comando, caminho)


def formato_desta_instalacao(
    *,
    e_checkout: bool | None = None,
    marca_flatpak: Path | None = None,
    raiz_do_codigo: Path | None = None,
    consultar_dono: Callable[[str], str | None] | None = None,
) -> str:
    if e_checkout is None:
        e_checkout = esta_instalacao_e_um_checkout()
    if e_checkout:
        return FORMATO_CHECKOUT

    marca = marca_flatpak or Path("/.flatpak-info")
    if marca.is_file() or os.environ.get("FLATPAK_ID"):
        return FORMATO_FLATPAK

    raiz = raiz_do_codigo or Path(__file__).resolve()
    if str(raiz).startswith("/nix/store"):
        return FORMATO_NIX

    dono = (consultar_dono or _dono_do_arquivo)(str(raiz))
    return dono or FORMATO_DESCONHECIDO


def gesto_de_atualizar(
    *,
    e_checkout: bool | None = None,
    marca_flatpak: Path | None = None,
    raiz_do_codigo: Path | None = None,
    consultar_dono: Callable[[str], str | None] | None = None,
) -> str:
    return GESTO_DE_ATUALIZAR[
        formato_desta_instalacao(
            e_checkout=e_checkout,
            marca_flatpak=marca_flatpak,
            raiz_do_codigo=raiz_do_codigo,
            consultar_dono=consultar_dono,
        )
    ]


PACOTE_POR_FORMATO: dict[str, dict[str, str]] = {
    "opus": {
        FORMATO_DEBIAN: "libopus0",
        FORMATO_FEDORA: "opus",
        FORMATO_ARCH: "opus",
    },
    "bubblewrap": dict.fromkeys((FORMATO_DEBIAN, FORMATO_FEDORA, FORMATO_ARCH), "bubblewrap"),
    "passt": dict.fromkeys((FORMATO_DEBIAN, FORMATO_FEDORA, FORMATO_ARCH), "passt"),
    "xdg-dbus-proxy": dict.fromkeys(
        (FORMATO_DEBIAN, FORMATO_FEDORA, FORMATO_ARCH), "xdg-dbus-proxy"),
}

NOME_DA_DEPENDENCIA: dict[str, str] = {
    "opus": "a libopus",
    "bubblewrap": "a caixa das extensões (o bwrap)",
    "passt": "a rede da caixa (o pasta)",
    "xdg-dbus-proxy": "o filtro do D-Bus da caixa",
}

GESTO_DE_INSTALAR: dict[str, str] = {
    FORMATO_ARCH: "rode sudo pacman -S {pacote}",
    FORMATO_FEDORA: "rode sudo dnf install {pacote}",
    FORMATO_DEBIAN: "rode sudo apt install {pacote}",
}

FRASE_DE_INSTALAR_GENERICA = (
    "instale {biblioteca} pelo gerenciador de pacotes da sua distribuição"
)


def gesto_de_instalar(
    chave: str,
    *,
    e_checkout: bool | None = None,
    marca_flatpak: Path | None = None,
    raiz_do_codigo: Path | None = None,
    consultar_dono: Callable[[str], str | None] | None = None,
) -> str:
    formato = formato_desta_instalacao(
        e_checkout=e_checkout,
        marca_flatpak=marca_flatpak,
        raiz_do_codigo=raiz_do_codigo,
        consultar_dono=consultar_dono,
    )
    pacote = PACOTE_POR_FORMATO.get(chave, {}).get(formato)
    molde = GESTO_DE_INSTALAR.get(formato)
    if pacote and molde:
        return molde.format(pacote=pacote)
    return FRASE_DE_INSTALAR_GENERICA.format(biblioteca=NOME_DA_DEPENDENCIA[chave])


_QUIRK_RE = re.compile("|".join(re.escape(i.rsplit(":", 1)[0]) for i in HEFESTO_QUIRK_IDS))
_QUIRK_DO_PAD_VIRTUAL_RE = re.compile(
    "|".join(re.escape(i.rsplit(":", 1)[0]) + ":[a-z]*n" for i in HEFESTO_QUIRK_IDS_VELHOS)
)
_SND_QUIRK_RE = re.compile(PAR_DUALSENSE_TEXTO + ":.*ignore_ctl_error")
_CARD_HEADER_RE = re.compile(r"^\s*\d+\s*\[")
_STEAM_INPUT_RE = re.compile(
    r'"(SteamController_PSSupport|UseSteamControllerConfig)"\s+"[12]"'
)

def _allowlist_path() -> Path:
    from hefesto_dualsense4unix.integrations.steam_launch_options import (
        steam_input_allowlist_path,
    )

    return steam_input_allowlist_path()
_SI_KEY_RE = re.compile(
    r'"(SteamController_PSSupport|SteamController_SwitchSupport|'
    r'UseSteamControllerConfig)"\s+"[12]"'
)
_VDF_BLOCK_NAME_RE = re.compile(r'^\s*"([^"]*)"\s*$')


def steam_input_allowlist(path: Path | None = None) -> set[str]:
    caminho = path or _allowlist_path()
    out: set[str] = set()
    try:
        for linha in caminho.read_text(encoding="utf-8").splitlines():
            token = linha.split("#", 1)[0].strip()
            if token:
                out.add(token)
    except OSError:
        pass
    return out


def steam_input_fora_da_allowlist(text: str, allow: set[str]) -> tuple[list[str], bool]:
    appids: list[str] = []
    global_ligado = False
    stack: list[str] = []
    pending = ""
    for line in text.splitlines():
        m = _VDF_BLOCK_NAME_RE.match(line)
        if m:
            pending = m.group(1)
            continue
        s = line.strip()
        if s == "{":
            stack.append(pending)
            pending = ""
            continue
        if s == "}":
            if stack:
                stack.pop()
            continue
        km = _SI_KEY_RE.search(line)
        if km is None:
            continue
        if km.group(1) != "UseSteamControllerConfig":
            global_ligado = True
            continue
        appid = stack[-1] if stack else ""
        if appid in allow:
            continue
        if appid and appid not in appids:
            appids.append(appid)
        elif not appid:
            global_ligado = True
    return appids, global_ligado


def check_quirk(quirks_text: str | None = None) -> tuple[str, str]:
    if quirks_text is None:
        try:
            quirks_text = Path(
                "/sys/module/usbcore/parameters/quirks"
            ).read_text(encoding="utf-8", errors="ignore")
        except Exception:
            quirks_text = ""
    if _QUIRK_DO_PAD_VIRTUAL_RE.search(quirks_text or ""):
        return WARN, (
            "defeito: o pad virtual (054c:0df2) espera 200 ms por pedido; com 4 "
            f"controles o jogo perde os controles. {PREFIXO_DA_CURA}"
            f"{gesto_de_atualizar()} e reinicie o computador (a linha do kernel "
            "troca no próximo boot)."
        )
    if _QUIRK_RE.search(quirks_text or ""):
        return OK, "quirk anti-storm ativo (054c:0ce6 — áudio USB espaçado)"
    return WARN, (
        "o cinto extra do áudio USB não está posto (sob carga o travamento "
        f"pode voltar). {PREFIXO_DA_CURA}nada, enquanto a linha da cura do "
        "travamento do USB, logo acima, estiver verde — é essa linha que resolve na "
        "raiz."
    )


def find_localconfig_vdfs(home: Path) -> list[Path]:
    from hefesto_dualsense4unix.integrations.steam_launch_options import (
        RAIZES_STEAM_RELATIVAS,
    )

    globs = [f"{raiz}/userdata/*/config/localconfig.vdf" for raiz in RAIZES_STEAM_RELATIVAS]
    seen: set[Path] = set()
    out: list[Path] = []
    for pattern in globs:
        for path in home.glob(pattern):
            real = path.resolve()
            if real.is_file() and real not in seen:
                seen.add(real)
                out.append(real)
    return out


def check_steam_input(home: Path | None = None) -> tuple[str, str]:
    from hefesto_dualsense4unix.integrations.steam_launch_options import (
        lista_de_jogos,
    )

    home = home or Path.home()
    vdfs = find_localconfig_vdfs(home)
    if not vdfs:
        return INFO, (
            "Steam Input: não encontrei a Steam nesta máquina (nenhum "
            f"localconfig.vdf). {PREFIXO_DA_CURA}nada, se você não usa a "
            "Steam. Se usa, abra a Steam e faça login uma vez — depois volte "
            "a esta aba."
        )
    allow = steam_input_allowlist()
    appids: list[str] = []
    global_ligado = False
    for v in vdfs:
        ids, glob_on = steam_input_fora_da_allowlist(_safe_read(v), allow)
        for appid in ids:
            if appid not in appids:
                appids.append(appid)
        global_ligado = global_ligado or glob_on
    if appids or global_ligado:
        partes: list[str] = []
        if appids:
            jogos = lista_de_jogos(appids, home)
            sujeito = "esse jogo não está" if len(appids) == 1 else "esses jogos não estão"
            partes.append(
                f"Steam Input ligado para {jogos} — o Hefesto vai desligá-lo no "
                f"próximo ciclo do guarda, porque {sujeito} na sua lista de "
                f"exceções. {PREFIXO_DA_CURA}para manter a sua escolha, abra o "
                "jogo e clique 'Este jogo não funciona' na aba Sistema."
            )
        if global_ligado:
            partes.append(
                "Steam Input LIGADO no ajuste GLOBAL da Steam (vale para todo "
                f"jogo, não é escolha por jogo). {PREFIXO_DA_CURA}dê dois cliques em "
                f"'{rotulo_do_botao('btn_storm_fix_safe', 'Permitir correções automáticas')}' "
                "na aba Sistema para desligar."
            )
        return WARN, " ".join(partes)
    excecoes = [
        v for v in vdfs if _STEAM_INPUT_RE.search(_safe_read(v))
    ]
    if excecoes:
        return OK, (
            "Steam Input desligado (com exceções por jogo, marcadas por "
            "você — nesses o controle físico fica escondido)"
        )
    return OK, "Steam Input desligado para o DualSense"


def check_wireplumber(dropin_dir: Path | None = None) -> tuple[str, str]:
    if dropin_dir is None:
        from hefesto_dualsense4unix.utils.xdg_paths import wireplumber_config_dir

        dropin_dir = wireplumber_config_dir()
    from hefesto_dualsense4unix.utils.xdg_paths import wireplumber_nome_do_dropin

    names = [
        wireplumber_nome_do_dropin("51-hefesto-dualsense-no-default-source.conf"),
        wireplumber_nome_do_dropin("52-hefesto-dualsense-disable-source.conf"),
    ]
    present = [n for n in names if (dropin_dir / n).is_file()]
    if present:
        return OK, f"WirePlumber configurado ({', '.join(present)})"
    return INFO, (
        "o ajuste de áudio do Hefesto não está instalado — sem ele o controle "
        "pode virar o microfone padrão do sistema sozinho. "
        f"{PREFIXO_DA_CURA}{gesto_de_atualizar()}."
    )


def check_authorized_rule(rules_dir: Path | None = None) -> tuple[str, str]:
    rules_dir = rules_dir or Path("/etc/udev/rules.d")
    rule = rules_dir / "75-ps5-controller-disable-usb-audio.rules"
    if rule.is_file():
        return INFO, (
            "o mic e o fone do controle estão DESLIGADOS de propósito (regra "
            f"áudio-off ATIVA). {PREFIXO_DA_CURA}nada, se foi você que pediu. "
            "Para ter mic e fone de volta, reinstale o Hefesto sem a opção de "
            "desligar o áudio do controle."
        )
    return INFO, (
        "regra áudio-off inativa — o mic e o fone do controle estão "
        f"liberados. {PREFIXO_DA_CURA}nada."
    )


def check_snd_quirk(
    quirk_flags_text: str | None = None, conf_path: Path | None = None
) -> tuple[str, str]:
    if quirk_flags_text is None:
        try:
            quirk_flags_text = Path(
                "/sys/module/snd_usb_audio/parameters/quirk_flags"
            ).read_text(encoding="utf-8", errors="ignore")
        except Exception:
            quirk_flags_text = ""
    active = bool(_SND_QUIRK_RE.search(quirk_flags_text or ""))
    conf = conf_path or Path("/etc/modprobe.d/hefesto-dualsense-storm.conf")
    persisted = bool(conf.is_file() and _SND_QUIRK_RE.search(_safe_read(conf)))
    if active:
        return OK, "cura do travamento do USB ATIVA (mic e fone do controle preservados)"
    if persisted:
        return INFO, (
            "a cura do travamento está agendada. "
            f"{PREFIXO_DA_CURA}desconecte e reconecte os controles para a cura "
            "valer agora."
        )
    return (
        WARN,
        f"cura do travamento do USB AUSENTE — sem a cura os controles podem "
        f"desconectar no meio do jogo. {PREFIXO_DA_CURA}{gesto_de_atualizar()} "
        f"e reconecte os controles (o interruptor "
        f"'{rotulo_do_botao('btn_storm_fix_safe', 'Permitir correções automáticas')}' "
        "não instala esta cura).",
    )


def contar_placas_dualsense(cards_text: str | None) -> int:
    total = 0
    for linha in (cards_text or "").splitlines():
        if _CARD_HEADER_RE.match(linha) and "dualsense" in linha.lower():
            total += 1
    return total


def controles_no_cabo(state: object) -> int | None:
    if not isinstance(state, dict):
        return None
    controles = state.get("controllers")
    if not isinstance(controles, list):
        return None
    total = 0
    for entrada in controles:
        if not isinstance(entrada, dict):
            continue
        if entrada.get("connected") is False:
            continue
        if str(entrada.get("transport", "")).lower() == "usb":
            total += 1
    return total


def _frase_do_cabo(quantos: int) -> str:
    if quantos == 1:
        return "no único controle no cabo"
    return f"nos {quantos} controles no cabo"


def _frase_das_placas(quantas: int) -> str:
    if quantas == 1:
        return "1 placa DualSense"
    return f"{quantas} placas DualSense"


def check_snd_audio_healthy(
    cards_text: str | None = None, *, controles_no_cabo: int | None = None
) -> tuple[str, str]:
    if cards_text is None:
        cards_text = _safe_read(Path("/proc/asound/cards"))
    placas = contar_placas_dualsense(cards_text)
    esperados = controles_no_cabo
    if esperados is None:
        if placas:
            return OK, "áudio do controle presente (mic+fone do DualSense ativos)"
        return INFO, (
            "áudio do controle ausente (controle desconectado? — ou "
            f"áudio-off). {PREFIXO_DA_CURA}conecte o controle pelo cabo — no "
            "rádio não há placa de som; o microfone ainda chega pela ponte do "
            "Hefesto, o fone é que não."
        )
    if esperados == 0:
        if placas:
            return (
                OK,
                f"áudio presente em {_frase_das_placas(placas)} (nenhum no cabo)",
            )
        return (
            INFO,
            "nenhum controle no cabo — o áudio USB não se aplica (no rádio o "
            f"controle não publica placa de som). {PREFIXO_DA_CURA}"
            "nada; no rádio o microfone chega pela ponte do Hefesto — só o "
            "fone é que pede o cabo.",
        )
    if placas >= esperados:
        return (
            OK,
            f"áudio presente {_frase_do_cabo(esperados)} "
            "(mic+fone do DualSense ativos)",
        )
    if placas == 0:
        return (
            INFO,
            f"áudio ausente {_frase_do_cabo(esperados)} "
            f"(áudio-off ligado? — ou a placa ainda subindo). {PREFIXO_DA_CURA}"
            "espere alguns segundos e olhe de novo; se não voltar, desconecte "
            "e reconecte o cabo.",
        )
    faltam = "o outro está" if esperados - placas == 1 else "os demais estão"
    return (
        WARN,
        f"áudio presente em {placas} de {esperados} controles no cabo — "
        f"{faltam} sem mic nem fone. {PREFIXO_DA_CURA}desconecte e reconecte "
        "no cabo quem ficou de fora.",
    )


def check_curas_da_casa(curas: Sequence[Any] | None = None) -> tuple[str, str]:
    from hefesto_dualsense4unix.integrations import curas_da_casa as cc

    total = cc.resumo(cc.curas_de_agora() if curas is None else curas)
    if total.estado == cc.CAIU:
        return (WARN, f"{total.frase}. {PREFIXO_DA_CURA}{total.dica}")
    if total.estado == cc.VALE:
        return (OK, f"{cc.ROTULO}: as correções do Hefesto valem")
    return (INFO, f"{cc.ROTULO}: nenhuma correção do Hefesto se aplica a esta máquina. "
                  f"{PREFIXO_DA_CURA}nada.")


def storm_report(
    home: Path | None = None,
    *,
    quirks_text: str | None = None,
    dropin_dir: Path | None = None,
    rules_dir: Path | None = None,
    snd_quirk_text: str | None = None,
    snd_conf_path: Path | None = None,
    cards_text: str | None = None,
    controles_no_cabo: int | None = None,
    curas: Sequence[Any] | None = None,
) -> list[tuple[str, str]]:
    home = home or Path.home()
    achados = [
        check_snd_quirk(snd_quirk_text, snd_conf_path),
        check_snd_audio_healthy(cards_text, controles_no_cabo=controles_no_cabo),
        check_quirk(quirks_text),
        check_steam_input(home),
        check_wireplumber(dropin_dir),
        check_authorized_rule(rules_dir),
        check_curas_da_casa(curas),
    ]
    reserva = rotulos_de_reserva()
    if reserva:
        nomes = ", ".join(f"'{r}'" for r in sorted(set(reserva.values())))
        achados.append((
            INFO,
            f"o nome de botão que este exame cita ({nomes}) não pôde ser "
            "conferido no produto — o exame continua valendo, o NOME é que "
            f"pode estar velho. {PREFIXO_DA_CURA}nada agora; quem cuida do "
            "produto tem de dar um dono a esse rótulo.",
        ))
    return achados


FAMILIAS_DO_RADIO: dict[str, tuple[str, str]] = {
    "[USB-71]": ("1", "porta USB"),
    "[BT-SOCKET]": ("2A", "rádio afogado"),
    "[FILA-CHEIA]": ("2B", "fila parada"),
    "[ENLACE-PARADO]": ("2", "enlace parado"),
    "[BT-TRAVADO]": ("3", "adaptador travado"),
    "[CRC]": ("4", "entrada corrompida"),
}

FAMILIA_DA_QUEDA = "2A"

_TAGS_GENERICAS = frozenset({"[BT-HCI]", "[KERNEL]"})
_RECLASSIFICAR: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"output queue is full", re.I), "[FILA-CHEIA]"),
    (re.compile(r"bt socket write error", re.I), "[BT-SOCKET]"),
    (re.compile(r"link tx timeout|killing stalled connection", re.I), "[ENLACE-PARADO]"),
    (
        re.compile(
            r"command 0x[0-9a-f]{4} tx timeout|read reg16 failed|"
            r"failed to generate devcoredump",
            re.I,
        ),
        "[BT-TRAVADO]",
    ),
    (re.compile(r"crc.s check failed", re.I), "[CRC]"),
)

JANELA_DA_RAJADA_S = 10.0

_LINHA_DO_VIGIA = re.compile(
    r"^(?P<ts>\S+) (?P<tag>\[[A-Z0-9-]+\]) "
    r"(?:(?P<resumo>repetiu|segue) \+(?P<n>\d+) \([^)]*\): )?(?P<texto>.*)$"
)


@dataclass(frozen=True)
class EventoDoRadio:
    quando: str
    carimbo: float
    tag: str
    familia: str
    ocorrencias: int
    borda: bool
    texto: str


@dataclass
class ContagemDaFamilia:
    familia: str
    nome: str
    rajadas: int = 0
    ocorrencias: int = 0
    primeira: str = ""
    ultima: str = ""
    medida_desde: str = ""


_BANNER_DO_VIGIA = re.compile(
    r"^# (?P<data>\d{4}-\d{2}-\d{2}) (?P<hora>\d{2}:\d{2}:\d{2}) "
    r"kernel-watch iniciado \(padrões: (?P<lista>[^+)]*)"
)

_VISTA_PELA_TAG_GENERICA = {"2": "BT-HCI", "3": "BT-HCI"}


def _desde_quando_se_mede(linhas: Iterable[str]) -> dict[str, str]:
    desde: dict[str, str] = {}
    for linha in linhas:
        casou = _BANNER_DO_VIGIA.match(linha)
        if casou is None:
            continue
        procuradas = set(casou["lista"].split())
        quando = f"{casou['data']}T{casou['hora']}"
        for tag, (familia, _nome) in FAMILIAS_DO_RADIO.items():
            if tag.strip("[]") in procuradas or (
                _VISTA_PELA_TAG_GENERICA.get(familia) in procuradas
            ):
                desde.setdefault(familia, quando)
    return desde


def _carimbo(ts: str) -> float | None:
    try:
        return datetime.fromisoformat(ts).timestamp()
    except ValueError:
        return None


def ler_eventos_do_radio(linhas: Iterable[str]) -> list[EventoDoRadio]:
    eventos: list[EventoDoRadio] = []
    for linha in linhas:
        casou = _LINHA_DO_VIGIA.match(linha.rstrip("\n"))
        if casou is None:
            continue
        tag = casou["tag"]
        if tag in _TAGS_GENERICAS:
            tag = next(
                (nova for padrao, nova in _RECLASSIFICAR if padrao.search(casou["texto"])),
                tag,
            )
        familia = FAMILIAS_DO_RADIO.get(tag)
        if familia is None:
            continue
        carimbo = _carimbo(casou["ts"])
        if carimbo is None:
            continue
        resumo = casou["resumo"]
        eventos.append(
            EventoDoRadio(
                quando=casou["ts"],
                carimbo=carimbo,
                tag=tag,
                familia=familia[0],
                ocorrencias=int(casou["n"]) if resumo else 1,
                borda=resumo is None,
                texto=casou["texto"],
            )
        )
    return eventos


def classificar_o_historico(linhas: Iterable[str]) -> dict[str, ContagemDaFamilia]:
    linhas = list(linhas)
    medida_desde = _desde_quando_se_mede(linhas)
    contagens: dict[str, ContagemDaFamilia] = {}
    ultima_vista: dict[str, float] = {}
    for evento in ler_eventos_do_radio(linhas):
        nome = FAMILIAS_DO_RADIO[evento.tag][1]
        conta = contagens.setdefault(
            evento.familia, ContagemDaFamilia(familia=evento.familia, nome=nome)
        )
        conta.ocorrencias += evento.ocorrencias
        anterior = ultima_vista.get(evento.familia)
        if evento.borda and (
            anterior is None or abs(evento.carimbo - anterior) > JANELA_DA_RAJADA_S
        ):
            conta.rajadas += 1
        ultima_vista[evento.familia] = evento.carimbo
        if not conta.primeira:
            conta.primeira = evento.quando
        conta.ultima = evento.quando
    nomes = dict(FAMILIAS_DO_RADIO.values())
    for familia in medida_desde:
        contagens.setdefault(familia, ContagemDaFamilia(familia=familia, nome=nomes[familia]))
    for conta in contagens.values():
        candidatos = [c for c in (medida_desde.get(conta.familia), conta.primeira[:19]) if c]
        conta.medida_desde = min(candidatos) if candidatos else ""
    return contagens


def quedas(eventos: Iterable[EventoDoRadio]) -> list[EventoDoRadio]:
    return [e for e in eventos if e.familia == FAMILIA_DA_QUEDA and e.borda]


JANELA_DOS_RESETS_DIAS = 7


@dataclass(frozen=True)
class ResetsDaPorta:
    lugar: str
    porta: str
    quantos: int
    ultimo: float
    hubs: tuple[str, ...]
    tipos: tuple[str, ...]


def _lugar_da_entrada(entrada: Mapping[str, Any]) -> str:
    from hefesto_dualsense4unix.utils.lugar import lugar_de

    porta = str(entrada.get("no") or "")
    controladora = str(entrada.get("controladora") or "")
    devpath = porta.partition("-")[2]
    return lugar_de(controladora, devpath) or porta


def _contar_por_porta(
    entradas: Iterable[Mapping[str, Any]], o_que: str, *, agora: float, dias: int
) -> list[ResetsDaPorta]:
    corte = agora - dias * 86400.0
    por_lugar: dict[str, list[Mapping[str, Any]]] = {}
    for entrada in entradas:
        if entrada.get("o_que") != o_que or float(entrada.get("carimbo") or 0.0) < corte:
            continue
        por_lugar.setdefault(_lugar_da_entrada(entrada), []).append(entrada)
    contagem: list[ResetsDaPorta] = []
    for lugar, linhas in por_lugar.items():
        ultima = max(linhas, key=lambda e: float(e["carimbo"]))
        contagem.append(ResetsDaPorta(
            lugar=lugar,
            porta=str(ultima.get("no") or ""),
            quantos=len(linhas),
            ultimo=float(ultima["carimbo"]),
            hubs=tuple(str(h) for h in ultima.get("hubs") or ()),
            tipos=tuple(sorted({str(e["tipo"]) for e in linhas if e.get("tipo")})),
        ))
    return sorted(contagem, key=lambda c: (-c.quantos, c.porta))


def contar_os_resets(
    entradas: Iterable[Mapping[str, Any]],
    *,
    agora: float,
    dias: int = JANELA_DOS_RESETS_DIAS,
) -> list[ResetsDaPorta]:
    return _contar_por_porta(entradas, "resetou", agora=agora, dias=dias)


def contar_as_quedas_do_cabo(
    entradas: Iterable[Mapping[str, Any]],
    *,
    agora: float,
    dias: int = JANELA_DOS_RESETS_DIAS,
) -> list[ResetsDaPorta]:
    return _contar_por_porta(entradas, "caiu", agora=agora, dias=dias)


def _laudo_por_porta(
    contagem: Sequence[ResetsDaPorta], *, vazio: str, total: str, hub: str
) -> list[tuple[str, str]]:
    if not contagem:
        return [("vazio", vazio)]
    soma = sum(c.quantos for c in contagem)
    laudo = [("total", total.format(soma=soma, portas=len(contagem), dias=JANELA_DOS_RESETS_DIAS))]
    for c in contagem:
        atras = f", atrás do hub {c.hubs[0]}" if c.hubs else ", direto no computador"
        quem = f" ({', '.join(c.tipos)})" if c.tipos else ""
        quando = datetime.fromtimestamp(c.ultimo).strftime("%d/%m")
        laudo.append((
            "porta", f"porta {c.porta}{atras}{quem}: {c.quantos} vez(es), a última em {quando}"))
    com_hub = [c for c in contagem if c.hubs]
    if com_hub and len(com_hub) == len(contagem):
        hubs = sorted({c.hubs[0] for c in com_hub})
        laudo.append(("hub", hub.format(hubs=", ".join(hubs))))
    return laudo


def laudo_dos_resets(contagem: Sequence[ResetsDaPorta]) -> list[tuple[str, str]]:
    return _laudo_por_porta(
        contagem,
        vazio=f"nenhum reset de aparelho USB registrado nos últimos {JANELA_DOS_RESETS_DIAS} dias",
        total="{soma} reset(s) de aparelho USB nos últimos {dias} dias, em {portas} porta(s)",
        hub="todos os resets foram em portas atrás de hub ({hubs}) e nenhum em porta do "
            "computador: a queda acompanha o hub",
    )


def laudo_das_quedas_do_cabo(contagem: Sequence[ResetsDaPorta]) -> list[tuple[str, str]]:
    return _laudo_por_porta(
        contagem,
        vazio="nenhuma queda de aparelho USB registrada nos últimos "
              f"{JANELA_DOS_RESETS_DIAS} dias",
        total="{soma} queda(s) de aparelho USB nos últimos {dias} dias, em {portas} porta(s): "
              "o aparelho saiu e voltou à mesma porta em menos de um segundo, sem reset",
        hub="todas as quedas foram em portas atrás de hub ({hubs}) e nenhuma em porta do "
            "computador: a queda acompanha o hub",
    )


def laudo_dos_resets_do_diario(
    caminho: Path | None = None, *, agora: float | None = None
) -> list[tuple[str, str]]:
    from hefesto_dualsense4unix.integrations import diario_do_usb

    entradas = diario_do_usb.ler(caminho)
    quando = time.time() if agora is None else agora
    laudo = laudo_dos_resets(contar_os_resets(entradas, agora=quando))
    laudo += [
        (f"queda-{marca}", texto)
        for marca, texto in laudo_das_quedas_do_cabo(
            contar_as_quedas_do_cabo(entradas, agora=quando))
    ]
    return laudo


def _safe_read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


__all__ = [
    "FAMILIAS_DO_RADIO",
    "FAMILIA_DA_QUEDA",
    "FRASE_DE_INSTALAR_GENERICA",
    "GESTO_DE_ATUALIZAR",
    "GESTO_DE_INSTALAR",
    "JANELA_DA_RAJADA_S",
    "JANELA_DOS_RESETS_DIAS",
    "NOME_DA_DEPENDENCIA",
    "PACOTE_POR_FORMATO",
    "PREFIXO_DA_CURA",
    "ContagemDaFamilia",
    "EventoDoRadio",
    "ResetsDaPorta",
    "check_authorized_rule",
    "check_quirk",
    "check_snd_audio_healthy",
    "check_snd_quirk",
    "check_steam_input",
    "check_wireplumber",
    "classificar_o_historico",
    "contar_as_quedas_do_cabo",
    "contar_os_resets",
    "contar_placas_dualsense",
    "controles_no_cabo",
    "find_localconfig_vdfs",
    "formato_desta_instalacao",
    "gesto_de_atualizar",
    "gesto_de_instalar",
    "laudo_das_quedas_do_cabo",
    "laudo_dos_resets",
    "laudo_dos_resets_do_diario",
    "ler_eventos_do_radio",
    "quedas",
    "rotulo_do_botao",
    "rotulos_de_reserva",
    "steam_input_allowlist",
    "steam_input_fora_da_allowlist",
    "storm_report",
]
