"""O layout montado em outro programa vira o que o perfil do Hefesto entende.

Por valor, sem guardar o formato alheio: da Steam (o ``controller_*.vdf`` do jogo) saem a troca de
botões e a mira no giro; do DS4Windows (o XML do perfil), a troca de botões, a luz e a zona
morta. O resultado é um :class:`LayoutDeFora`; layout sem nada que o perfil entenda é vazio e não
cria seção nenhuma.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.core.remapeamento_de_botao import (
    MOTIVO_COLISAO,
    REMAPEAVEIS,
    RemapeamentoRecusadoError,
    resolver,
)

ORIGEM_STEAM = "steam"
ORIGEM_DS4WINDOWS = "ds4windows"
TETO_DO_ARQUIVO = 1 << 20
ESCALA_DA_ZONA_MORTA_DO_DS4WINDOWS = 127
TETO_DA_ZONA_MORTA = 50

NOMES = {
    "cross": "Cruz", "circle": "Círculo", "square": "Quadrado", "triangle": "Triângulo",
    "l1": "L1", "r1": "R1", "l2": "L2", "r2": "R2", "l3": "L3", "r3": "R3",
    "dpad_up": "Cima", "dpad_down": "Baixo", "dpad_left": "Esquerda", "dpad_right": "Direita",
    "options": "Options", "create": "Create",
}

_ENTRADAS_DA_STEAM = {
    "button_a": "cross", "button_b": "circle", "button_x": "square", "button_y": "triangle",
    "left_bumper": "l1", "right_bumper": "r1",
    "dpad_north": "dpad_up", "dpad_south": "dpad_down",
    "dpad_west": "dpad_left", "dpad_east": "dpad_right",
}

_BOTOES_XINPUT = {
    "A": "cross", "B": "circle", "X": "square", "Y": "triangle",
    "SHOULDER_LEFT": "l1", "SHOULDER_RIGHT": "r1",
    "JOYSTICK_LEFT": "l3", "JOYSTICK_RIGHT": "r3",
    "TRIGGER_LEFT": "l2", "TRIGGER_RIGHT": "r2",
    "DPAD_UP": "dpad_up", "DPAD_DOWN": "dpad_down",
    "DPAD_LEFT": "dpad_left", "DPAD_RIGHT": "dpad_right",
    "START": "options", "SELECT": "create",
}

_BOTOES_DO_DS4WINDOWS = {
    "cross": "cross", "circle": "circle", "square": "square", "triangle": "triangle",
    "l1": "l1", "r1": "r1", "l2": "l2", "r2": "r2", "l3": "l3", "r3": "r3",
    "up": "dpad_up", "down": "dpad_down", "left": "dpad_left", "right": "dpad_right",
    "options": "options", "share": "create",
}

_PREFERENCIA_DO_ARQUIVO = ("controller_ps5", "controller_ps4", "controller_xboxone",
                           "controller_generic", "controller_xbox360")


@dataclass(frozen=True)
class LayoutDeFora:
    """O que se aproveitou do layout de fora, nos campos do perfil."""

    origem: str
    remapeamento: Mapping[str, str] = field(default_factory=dict)
    giro_no_analogico: bool = False
    luz: tuple[int, int, int] | None = None
    zona_morta: int | None = None

    @property
    def vazio(self) -> bool:
        return not (self.remapeamento or self.giro_no_analogico or self.luz is not None
                    or self.zona_morta is not None)

    def resumo(self, teto: int = 3) -> str:
        """A linha curta que a tela mostra: ``Cruz ↔ Círculo · mira no giro``."""
        partes: list[str] = []
        vistos: set[str] = set()
        for origem, destino in self.remapeamento.items():
            if origem in vistos:
                continue
            volta = self.remapeamento.get(destino) == origem
            vistos.update({origem, destino} if volta else {origem})
            seta = "↔" if volta else "→"
            partes.append(f"{NOMES.get(origem, origem)} {seta} {NOMES.get(destino, destino)}")
        if len(partes) > teto:
            partes = [*partes[:teto], f"+{len(partes) - teto}"]
        if self.giro_no_analogico:
            partes.append("mira no giro")
        if self.luz is not None:
            partes.append("luz")
        if self.zona_morta is not None:
            partes.append("zona morta")
        return " · ".join(partes)

    def aplicar(self, dados: Mapping[str, Any]) -> dict[str, Any]:
        """Os dados do perfil com as seções que o layout traz; o que ele não diz fica como está.

        Layout vazio devolve os dados iguais: nenhuma seção nasce.
        """
        novos = dict(dados)
        if self.remapeamento:
            novos["remapeamento"] = dict(self.remapeamento)
        if self.giro_no_analogico:
            movimento = dict(novos.get("movimento") or {})
            movimento["destino"] = "analogico_direito"
            novos["movimento"] = movimento
        if self.luz is not None:
            leds = dict(novos.get("leds") or {})
            leds["lightbar"] = list(self.luz)
            novos["leds"] = leds
        if self.zona_morta is not None:
            analogicos = dict(novos.get("analogicos") or {})
            analogicos["zona_morta"] = self.zona_morta
            novos["analogicos"] = analogicos
        return novos


def _remapeamento_valido(bruto: Mapping[str, str]) -> dict[str, str]:
    """O mapa sem o que o remapeamento recusa: a troca igual, a colisão e o que não alcança."""
    mapa = {o: d for o, d in bruto.items() if o != d and o in REMAPEAVEIS and d in REMAPEAVEIS}
    while mapa:
        try:
            return resolver(mapa)
        except RemapeamentoRecusadoError as recusa:
            if recusa.motivo == MOTIVO_COLISAO:
                sai = set(recusa.botoes[1:-1])
                mapa = {o: d for o, d in mapa.items() if o not in sai}
            else:
                sai = set(recusa.botoes)
                mapa = {o: d for o, d in mapa.items() if o not in sai and d not in sai}
            if not sai:
                return {}
    return {}


def _ler_vdf(texto: str) -> list[tuple[str, Any]]:
    """O VDF como lista de pares: o valor é texto, ou uma lista de pares quando é bloco."""
    pilha: list[list[tuple[str, Any]]] = [[]]
    chaves: list[str] = []
    pendente: str | None = None
    for crua in texto.splitlines():
        linha = crua.strip()
        if not linha or linha.startswith("//"):
            continue
        if linha == "{":
            if pendente is None:
                raise ValueError("bloco sem nome")
            chaves.append(pendente)
            pendente = None
            pilha.append([])
            continue
        if linha == "}":
            if len(pilha) < 2:
                raise ValueError("chave que fecha sem abrir")
            filho = pilha.pop()
            pilha[-1].append((chaves.pop(), filho))
            continue
        achou = re.fullmatch(r'"((?:[^"\\]|\\.)*)"\s+"((?:[^"\\]|\\.)*)"', linha)
        if achou:
            pilha[-1].append((achou.group(1), achou.group(2)))
            continue
        so_chave = re.fullmatch(r'"((?:[^"\\]|\\.)*)"', linha)
        if so_chave:
            pendente = so_chave.group(1)
            continue
        raise ValueError("linha fora da forma do VDF")
    if len(pilha) != 1:
        raise ValueError("bloco sem fechar")
    return pilha[0]


def _blocos(pares: list[tuple[str, Any]], nome: str) -> list[list[tuple[str, Any]]]:
    return [v for k, v in pares if k == nome and isinstance(v, list)]


def _texto(pares: list[tuple[str, Any]], nome: str) -> str:
    for k, v in pares:
        if k == nome and isinstance(v, str):
            return v
    return ""


def _binding_de_press(entrada: list[tuple[str, Any]]) -> str:
    for ativadores in _blocos(entrada, "activators"):
        for nome, bloco in ativadores:
            if nome.lower() != "full_press" or not isinstance(bloco, list):
                continue
            for ligacoes in _blocos(bloco, "bindings"):
                for chave, valor in ligacoes:
                    if chave == "binding" and isinstance(valor, str):
                        return valor
    return ""


def layout_da_steam(texto: str) -> LayoutDeFora:
    """O layout do ``controller_*.vdf`` do jogo: a troca de botões e o giro no analógico.

    Só o toque cheio ligado a um botão do controle conta; tecla, mouse, camada e outro ativador
    ficam de fora. Texto que não é VDF, ou sem o bloco ``controller_mappings``, é layout vazio.
    """
    vazio = LayoutDeFora(ORIGEM_STEAM)
    if len(texto) > TETO_DO_ARQUIVO:
        return vazio
    try:
        raiz = _ler_vdf(texto)
    except ValueError:
        return vazio
    bruto: dict[str, str] = {}
    giro = False
    for mapeamentos in _blocos(raiz, "controller_mappings"):
        for grupo in _blocos(mapeamentos, "group"):
            if _texto(grupo, "mode").lower().startswith("gyro_to_joystick"):
                giro = True
            for entradas in _blocos(grupo, "inputs"):
                for nome, entrada in entradas:
                    fisico = _ENTRADAS_DA_STEAM.get(nome.lower())
                    if fisico is None or not isinstance(entrada, list):
                        continue
                    ligacao = _binding_de_press(entrada).split()
                    if len(ligacao) == 2 and ligacao[0].lower() == "xinput_button":
                        destino = _BOTOES_XINPUT.get(ligacao[1].upper())
                        if destino is not None:
                            bruto[fisico] = destino
    return LayoutDeFora(ORIGEM_STEAM, _remapeamento_valido(bruto), giro)


def layout_do_jogo_na_steam(pasta_do_jogo: Path) -> LayoutDeFora:
    """O layout da pasta ``<configs>/<appid>``: o primeiro arquivo, na preferência, com algo."""
    try:
        arquivos = sorted(p for p in pasta_do_jogo.glob("controller_*.vdf") if p.is_file())
    except OSError:
        return LayoutDeFora(ORIGEM_STEAM)

    def ordem(caminho: Path) -> tuple[int, str]:
        estudo = _PREFERENCIA_DO_ARQUIVO
        return (estudo.index(caminho.stem) if caminho.stem in estudo else len(estudo), caminho.name)

    for arquivo in sorted(arquivos, key=ordem):
        try:
            with open(arquivo, "rb") as aberto:
                texto = aberto.read(TETO_DO_ARQUIVO + 1).decode("utf-8", errors="replace")
        except OSError:
            continue
        layout = layout_da_steam(texto)
        if not layout.vazio:
            return layout
    return LayoutDeFora(ORIGEM_STEAM)


def _byte(texto: str) -> int | None:
    try:
        valor = int(texto.strip())
    except ValueError:
        return None
    return valor if 0 <= valor <= 255 else None


def _luz_do_ds4windows(raiz: ET.Element) -> tuple[int, int, int] | None:
    junto = (raiz.findtext("Color") or "").split(",")
    if len(junto) == 3:
        rgb = [_byte(p) for p in junto]
        if None not in rgb:
            return (rgb[0] or 0, rgb[1] or 0, rgb[2] or 0)
    cores = [_byte(raiz.findtext(nome) or "") for nome in ("Red", "Green", "Blue")]
    if None not in cores:
        return (cores[0] or 0, cores[1] or 0, cores[2] or 0)
    return None


def _zona_morta_do_ds4windows(raiz: ET.Element) -> int | None:
    pontos: list[int] = []
    for nome in ("LSDeadZone", "RSDeadZone"):
        texto = (raiz.findtext(nome) or "").strip()
        if texto.isdigit():
            pontos.append(int(texto))
    if not pontos or max(pontos) <= 0:
        return None
    cru = max(pontos)
    return min(TETO_DA_ZONA_MORTA, round(cru * 100 / ESCALA_DA_ZONA_MORTA_DO_DS4WINDOWS))


def layout_do_ds4windows(texto: str) -> LayoutDeFora:
    """O perfil XML do DS4Windows: a troca de botões, a luz e a zona morta (de 0 a 127 vira %).

    Documento com declaração de tipo ou entidade é recusado antes de ler. XML que não abre, ou
    sem nada que o perfil entenda, é layout vazio.
    """
    vazio = LayoutDeFora(ORIGEM_DS4WINDOWS)
    if len(texto) > TETO_DO_ARQUIVO or re.search(r"<!(DOCTYPE|ENTITY)", texto, re.IGNORECASE):
        return vazio
    try:
        raiz = ET.fromstring(texto.lstrip("﻿"))
    except ET.ParseError:
        return vazio
    bruto: dict[str, str] = {}
    for controle in raiz.iter("Control"):
        for botoes in controle.iter("Button"):
            for filho in botoes:
                origem = _BOTOES_DO_DS4WINDOWS.get(filho.tag.lower())
                destino = _BOTOES_DO_DS4WINDOWS.get((filho.text or "").strip().lower())
                if origem is not None and destino is not None:
                    bruto[origem] = destino
    return LayoutDeFora(ORIGEM_DS4WINDOWS, _remapeamento_valido(bruto),
                        luz=_luz_do_ds4windows(raiz), zona_morta=_zona_morta_do_ds4windows(raiz))


def e_perfil_do_ds4windows(texto: str) -> bool:
    """O texto é um perfil XML do DS4Windows (pela raiz), e não um perfil do Hefesto."""
    corpo = texto.lstrip("\ufeff").lstrip()
    if not corpo.startswith("<") or re.search(r"<!(DOCTYPE|ENTITY)", corpo, re.IGNORECASE):
        return False
    try:
        return ET.fromstring(corpo).tag.lower() == "ds4windows"
    except ET.ParseError:
        return False


def pasta_do_jogo(appid: str, home: Path | None = None) -> list[Path]:
    """As pastas ``<configs por jogo>/<appid>`` das contas da Steam desta máquina que existem."""
    from hefesto_dualsense4unix.integrations import steam_input_ponte as sip
    from hefesto_dualsense4unix.integrations.steam_launch_options import discover_vdfs

    if not re.fullmatch(r"[0-9]+", appid):
        return []
    achadas: list[Path] = []
    for vdf in discover_vdfs(home):
        configs = sip.pasta_das_configs_por_jogo(vdf)
        if configs is not None and (configs / appid).is_dir():
            achadas.append(configs / appid)
    return achadas


def layout_do_jogo(appid: str, home: Path | None = None) -> LayoutDeFora:
    """O layout que a Steam guarda para o jogo ``appid``, ou vazio quando não há nenhum."""
    for pasta in pasta_do_jogo(appid, home):
        layout = layout_do_jogo_na_steam(pasta)
        if not layout.vazio:
            return layout
    return LayoutDeFora(ORIGEM_STEAM)


def perfil_do_layout(layout: LayoutDeFora, nome: str) -> Any:
    """Um perfil novo, para qualquer jogo, só com o que o layout traz. Layout vazio recusa."""
    from hefesto_dualsense4unix.profiles.schema import Profile

    if layout.vazio:
        raise ValueError("o arquivo não traz botões, luz nem zona morta que o perfil entenda")
    base = {"name": nome, "version": 1, "match": {"type": "any"}}
    return Profile.model_validate(layout.aplicar(base))


def _perfil_que_casa_com_o_jogo(appid: str) -> str | None:
    from hefesto_dualsense4unix.profiles import loader

    classe = f"steam_app_{appid}".lower()
    for perfil in loader.load_all_profiles():
        casa = getattr(perfil.match, "window_class", None) or []
        if any(str(c).lower() == classe for c in casa):
            return str(perfil.name)
    return None


def levar_ao_perfil_do_jogo(appid: str, layout: LayoutDeFora, nome_do_jogo: str = "") -> str:
    """Leva o layout ao perfil do jogo ``appid`` e devolve o nome dele.

    Sem perfil para o jogo, nasce um que casa só com ele. Só as seções que o layout traz mudam; o
    resto do perfil fica como está. Layout vazio recusa, sem gravar.
    """
    from hefesto_dualsense4unix.profiles import loader
    from hefesto_dualsense4unix.profiles.schema import Profile

    if layout.vazio:
        raise ValueError("o layout da Steam não traz troca de botões nem mira que o perfil entenda")
    nome = _perfil_que_casa_com_o_jogo(appid)
    if nome is None:
        nome = loader.nome_livre(nome_do_jogo or f"Jogo {appid}")
        novo = Profile.model_validate({
            "name": nome, "version": 1,
            "match": {"type": "criteria", "window_class": [f"steam_app_{appid}"]}})
        loader.save_profile(novo, origem="layout-da-steam")

    def mudar(atual: Profile) -> tuple[Profile | None, None]:
        dados = atual.model_dump(mode="json")
        return Profile.model_validate(layout.aplicar(dados)), None

    loader.mudar_o_perfil(nome, mudar)
    return nome


__all__ = [
    "ORIGEM_DS4WINDOWS",
    "ORIGEM_STEAM",
    "LayoutDeFora",
    "e_perfil_do_ds4windows",
    "layout_da_steam",
    "layout_do_ds4windows",
    "layout_do_jogo",
    "layout_do_jogo_na_steam",
    "levar_ao_perfil_do_jogo",
    "pasta_do_jogo",
    "perfil_do_layout",
]
