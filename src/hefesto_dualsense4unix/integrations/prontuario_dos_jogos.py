"""PRONTUARIO-01 — o que o DISCO sabe sobre cada jogo, e o que ele NÃO sabe.
"""
from __future__ import annotations

import argparse
import json
import os
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    from .a_roupa_do_jogo import roupa_do_jogo
    from .api_de_entrada import Evidencia, Veredito, examinar_pasta
    from .escada_de_rotas import campos_da_identidade, ler_a_escada
    from .escada_de_rotas import desfazer as desfazer_a_rota
    from .ficha_declarada import FichaDeclarada, explicar_a_capa, fichas_dos_jogos
    from .receitas_de_ambiente import jogo_gdk_sem_ajudante, pecas_que_faltam
    from .steam_em_caixa import FRASE_DO_SNAP
    from .steam_input_ponte import (
        PONTE_LIGADA,
        PONTE_NADA,
        arvore_viva,
        conferir_reguas,
        garantir_ponte,
        ler_arvores,
    )
    from .steam_launch_options import (
        _PAR_ACF,
        _desescapar_acf,
        a_caixa_recusa,
        atalho_no_lugar,
        discover_vdfs,
        has_extended_ignore,
        parse_steam_input_allowlist,
        pastas_steamapps,
        read_apps_by_appid,
        steam_input_allowlist_path,
    )
    from .steam_launch_options import WRAPPER_PREFIX as WRAPPER_PREFIX
except ImportError:  # pragma: no cover
    from a_roupa_do_jogo import roupa_do_jogo  # type: ignore[no-redef]
    from api_de_entrada import Evidencia, Veredito, examinar_pasta  # type: ignore[no-redef]
    from escada_de_rotas import campos_da_identidade, ler_a_escada  # type: ignore[no-redef]
    from escada_de_rotas import desfazer as desfazer_a_rota  # type: ignore[no-redef]
    from ficha_declarada import (  # type: ignore[no-redef]
        FichaDeclarada,
        explicar_a_capa,
        fichas_dos_jogos,
    )
    from receitas_de_ambiente import (  # type: ignore[no-redef]
        jogo_gdk_sem_ajudante,
        pecas_que_faltam,
    )
    from steam_em_caixa import FRASE_DO_SNAP  # type: ignore[no-redef]
    from steam_input_ponte import (  # type: ignore[no-redef]
        PONTE_LIGADA,
        PONTE_NADA,
        arvore_viva,
        conferir_reguas,
        garantir_ponte,
        ler_arvores,
    )
    from steam_launch_options import (  # type: ignore[no-redef]
        _PAR_ACF,
        _desescapar_acf,
        a_caixa_recusa,
        atalho_no_lugar,
        discover_vdfs,
        has_extended_ignore,
        parse_steam_input_allowlist,
        pastas_steamapps,
        read_apps_by_appid,
        steam_input_allowlist_path,
    )
    from steam_launch_options import WRAPPER_PREFIX as WRAPPER_PREFIX  # type: ignore[no-redef]

IMPEDIDO = "impedido"
SEM_IMPEDIMENTO = "sem_impedimento_conhecido"
NAO_SEI = "nao_sei"

PONTE_CONFIRMADA = "ponte_confirmada"

SEM_WRAPPER = "sem_wrapper"
LINHA_INTOCAVEL = "linha_intocavel"
SEM_EXECUTAVEL = "sem_executavel"
EXCECAO_INERTE = "excecao_inerte"
PONTE_DIVERGENTE = "ponte_divergente"
FALTA_A_PECA = "falta_a_peca"
SEM_CONTA = "sem_conta"

_ESTORVOS: dict[str, tuple[str, str, bool, bool]] = {
    SEM_WRAPPER: (
        "A linha de Opções de Inicialização não chama o hefesto-launch, "
        "então o jogo nunca lê o modo e vale a lista da Steam — que manda "
        "ignorar o nosso controle virtual.",
        "O Hefesto repõe sozinho: ao salvar ou aplicar um perfil, e também "
        "assim que a Steam fechar (é o único instante em que a reposição "
        "sobrevive — com a Steam viva, regrava o arquivo ao sair e engole).",
        True,
        True,
    ),
    LINHA_INTOCAVEL: (
        "A linha tem uma lista de dispositivos ignorados numa forma que eu não "
        "sei desmontar sem risco de quebrar o que está lá.",
        "O Hefesto repõe sozinho: ao salvar ou aplicar um perfil, e também "
        "assim que a Steam fechar (é o único instante em que a reposição "
        "sobrevive — com a Steam viva, regrava o arquivo ao sair e engole).",
        True,
        True,
    ),
    SEM_EXECUTAVEL: (
        "Não foi possível ler nenhum executável na pasta do jogo, então não dá "
        "para saber que API de entrada ele usa.",
        "Nenhuma — é cegueira do instrumento, não defeito do jogo.",
        False,
        True,
    ),
    EXCECAO_INERTE: (
        "Este jogo está na sua lista de exceções do Steam Input, mas o Steam "
        "Input está DESLIGADO para ele — a exceção não está fazendo nada.",
        "O Hefesto liga sozinho: escreve o UseSteamControllerConfig do jogo "
        "assim que a Steam fechar (é o único instante em que a escrita "
        "sobrevive — aberta, a Steam regrava o arquivo ao sair e "
        "engole).",
        True,
        True,
    ),
    FALTA_A_PECA: (
        "O jogo traz no disco o sinal de que precisa de uma variável de ambiente para "
        "abrir, mas a peça que a variável exige não está no lugar. Sem a peça, passar a "
        "variável quebraria o jogo, e o Hefesto não a passa.",
        "Se a peça é a do Hefesto (a peça GDK), rode o instalador do Hefesto de novo: "
        "ele a baixa ou a compila, e só a aceita se bate com a versão conferida. Se é "
        "um arquivo do jogo, ponha-o ao lado do executável. Com a peça no lugar, o "
        "Hefesto passa a variável sozinho ao abrir o jogo.",
        False,
        True,
    ),
    SEM_CONTA: (
        "O jogo abre e joga só neste computador: sem conta, sem amigos e sem online. "
        "A peça GDK do Hefesto não faz o login do Xbox Live, quem o faz é o ajudante "
        "de login, e ele não está em ~/.local/share/dungeons2-compat/xauth.py. Se o "
        "tokens.txt dessa pasta ainda for válido, o jogo entra com a conta até o token "
        "vencer.",
        "Para entrar na conta, instale o ajudante de login da origem nessa pasta; o "
        "Hefesto não instala um. Para jogar local não precisa de nada.",
        False,
        False,
    ),
    PONTE_DIVERGENTE: (
        "A ponte que já foi CONFIRMADA neste jogo não é a que está de pé hoje: "
        "uma das duas usa o Steam Input e a outra não. O jogo está recebendo o "
        "controle por um caminho diferente do que funcionou.",
        "A decisão é sua, e são duas: repor a ponte confirmada (devolver o jogo "
        "à sua lista de exceções, ou tirá-lo da lista), ou confirmar a ponte de "
        "hoje, se foi você que mudou de ideia. O Hefesto NÃO desfaz gesto seu "
        "na lista — foi você que mexeu na lista por último.",
        False,
        True,
    ),
}

_PS_SUPPORT_GLOBAL = "steamcontroller_pssupport"

_SO_CHAVE_RE = re.compile(r'^\s*"([^"]+)"\s*$')

_INFRAESTRUTURA_RE = re.compile(
    r"^(proton\b|steam linux runtime|steamworks common|steam controller configs)",
    re.IGNORECASE,
)


_PERFIS_RELPATH = "hefesto-dualsense4unix/profiles"

_STEAM_APP_WC_RE = re.compile(r"^steam_app_(\d+)$", re.IGNORECASE)


@dataclass(frozen=True)
class Ponte:
    kind: str
    gamepad_flavor: str | None = None
    steam_input: bool = False
    confirmada_em: str | None = None
    confirmada_por: str | None = None

    def como_dicionario(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "gamepad_flavor": self.gamepad_flavor,
            "steam_input": self.steam_input,
            "confirmada_em": self.confirmada_em,
            "confirmada_por": self.confirmada_por,
        }


def pasta_de_perfis(config_home: Path | None = None) -> Path:
    if config_home is not None:
        base = config_home
    else:
        env = os.environ.get("XDG_CONFIG_HOME")
        base = Path(env) if env else Path.home() / ".config"
    return base / _PERFIS_RELPATH


def pontes_confirmadas(config_home: Path | None = None) -> dict[str, Ponte]:
    pasta = pasta_de_perfis(config_home)
    try:
        arquivos = sorted(pasta.glob("*.json"))
    except OSError:  # pragma: no cover
        return {}
    melhor: dict[str, tuple[int, str, Ponte]] = {}
    for arquivo in arquivos:
        try:
            dados = json.loads(arquivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(dados, dict):
            continue
        crua = dados.get("ponte")
        if not isinstance(crua, dict) or not isinstance(crua.get("kind"), str):
            continue
        ponte = Ponte(
            kind=str(crua.get("kind")),
            gamepad_flavor=(
                str(crua["gamepad_flavor"])
                if isinstance(crua.get("gamepad_flavor"), str)
                else None
            ),
            steam_input=bool(crua.get("steam_input")),
            confirmada_em=(
                str(crua["confirmada_em"])
                if isinstance(crua.get("confirmada_em"), str)
                else None
            ),
            confirmada_por=(
                str(crua["confirmada_por"])
                if isinstance(crua.get("confirmada_por"), str)
                else None
            ),
        )
        prioridade = dados.get("priority")
        peso = (
            prioridade
            if isinstance(prioridade, int) and not isinstance(prioridade, bool)
            else 0
        )
        nome = dados.get("name") if isinstance(dados.get("name"), str) else arquivo.stem
        for appid in _appids_do_perfil(dados):
            atual = melhor.get(appid)
            if atual is None or (peso, str(nome)) > (atual[0], atual[1]):
                melhor[appid] = (peso, str(nome), ponte)
    return {appid: item[2] for appid, item in melhor.items()}


def classes_com_ponte(config_home: Path | None = None) -> set[str]:
    pasta = pasta_de_perfis(config_home)
    try:
        arquivos = sorted(pasta.glob("*.json"))
    except OSError:  # pragma: no cover
        return set()
    achadas: set[str] = set()
    for arquivo in arquivos:
        try:
            dados = json.loads(arquivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(dados, dict):
            continue
        crua = dados.get("ponte")
        if not isinstance(crua, dict) or not isinstance(crua.get("kind"), str):
            continue
        match = dados.get("match")
        if not isinstance(match, dict) or match.get("type") != "criteria":
            continue
        classes = match.get("window_class")
        if isinstance(classes, list):
            achadas |= {c.strip().casefold() for c in classes
                        if isinstance(c, str) and c.strip()}
    return achadas


def _appids_do_perfil(dados: dict[str, object]) -> set[str]:
    match = dados.get("match")
    if not isinstance(match, dict) or match.get("type") != "criteria":
        return set()
    classes = match.get("window_class")
    if not isinstance(classes, list):
        return set()
    achados: set[str] = set()
    for item in classes:
        if not isinstance(item, str):
            continue
        casou = _STEAM_APP_WC_RE.match(item.strip())
        if casou is not None:
            achados.add(casou.group(1))
    return achados


@dataclass(frozen=True)
class Estorvo:
    chave: str
    detalhe: str = ""

    @property
    def o_que(self) -> str:
        texto = _ESTORVOS[self.chave][0]
        return f"{texto} (falta: {self.detalhe})" if self.detalhe else texto

    @property
    def a_cura(self) -> str:
        return _ESTORVOS[self.chave][1]

    @property
    def automatica(self) -> bool:
        return _ESTORVOS[self.chave][2]

    @property
    def impede(self) -> bool:
        return _ESTORVOS[self.chave][3]


@dataclass(frozen=True)
class Prontuario:
    appid: str
    nome: str
    raiz: Path | None = None
    linha: str | None = None
    evidencia: Evidencia | None = None
    steam_input: str | None = None
    steam_input_global: str | None = None
    na_allowlist: bool = False
    ponte: Ponte | None = None
    pecas_que_faltam: tuple[str, ...] = ()
    sem_conta: bool = False
    declarado: FichaDeclarada | None = None
    roupa: tuple[str, str] | None = None
    rota_do_proton: dict[str, Any] = field(default_factory=dict)

    @property
    def dualsense_nativo(self) -> str | None:
        valor = self.rota_do_proton.get("dualsense_nativo")
        return str(valor) if valor else None

    @property
    def capa_da_steam(self) -> str | None:
        if self.declarado is None:
            return None
        return explicar_a_capa(
            self.declarado,
            steam_input_ligado=self.steam_input_ligado,
            ps_support_global=self.steam_input_global,
        )

    @property
    def tem_wrapper(self) -> bool:
        return atalho_no_lugar(self.linha or "")

    @property
    def linha_intocavel(self) -> bool:
        return has_extended_ignore(self.linha or "")

    @property
    def steam_input_ligado(self) -> bool | None:
        valor = self.steam_input if self.steam_input is not None else self.steam_input_global
        if valor is None:
            return None
        return valor.strip() != "0"

    @property
    def api(self) -> Veredito:
        return self.evidencia.veredito if self.evidencia else Veredito.SEM_EVIDENCIA

    @property
    def depende_de_espelho(self) -> bool:
        return self.api is Veredito.INDECISO

    @property
    def ponte_confirmada(self) -> bool:
        return self.ponte is not None

    @property
    def ponte_divergente(self) -> bool:
        return self.ponte is not None and bool(self.ponte.steam_input) != self.na_allowlist

    @property
    def estorvos(self) -> list[Estorvo]:
        achados: list[Estorvo] = []
        if not self.tem_wrapper:
            achados.append(Estorvo(LINHA_INTOCAVEL if self.linha_intocavel else SEM_WRAPPER))
        if self.na_allowlist and self.steam_input_ligado is False:
            achados.append(Estorvo(EXCECAO_INERTE))
        if self.raiz is not None and (self.evidencia is None or not self.evidencia.executavel):
            achados.append(Estorvo(SEM_EXECUTAVEL))
        if self.pecas_que_faltam:
            achados.append(Estorvo(FALTA_A_PECA, ", ".join(self.pecas_que_faltam)))
        if self.sem_conta:
            achados.append(Estorvo(SEM_CONTA))
        if self.ponte_divergente:
            achados.append(Estorvo(PONTE_DIVERGENTE))
        return achados

    @property
    def impedimentos(self) -> list[Estorvo]:
        return [e for e in self.estorvos if e.impede]

    @property
    def avisos(self) -> list[Estorvo]:
        return [e for e in self.estorvos if not e.impede]

    @property
    def veredito(self) -> str:
        if self.impedimentos:
            return IMPEDIDO
        if self.ponte_confirmada and self.raiz is not None:
            return PONTE_CONFIRMADA
        if self.raiz is None or self.evidencia is None:
            return NAO_SEI
        return SEM_IMPEDIMENTO

    def como_dicionario(self) -> dict[str, object]:
        return {
            "appid": self.appid,
            "nome": self.nome,
            "veredito": self.veredito,
            "tem_wrapper": self.tem_wrapper,
            "api": self.api.value,
            "depende_de_espelho": self.depende_de_espelho,
            "steam_input_ligado": self.steam_input_ligado,
            "na_allowlist": self.na_allowlist,
            "ponte": self.ponte.como_dicionario() if self.ponte else None,
            "ponte_divergente": self.ponte_divergente,
            "pecas_que_faltam": list(self.pecas_que_faltam),
            "sem_conta": self.sem_conta,
            "declarado": self.declarado.como_dicionario() if self.declarado else None,
            "roupa": (
                {"roupa": self.roupa[0], "fonte": self.roupa[1]} if self.roupa else None
            ),
            "capa_da_steam": self.capa_da_steam,
            "dualsense_nativo": self.dualsense_nativo,
            "rota_do_proton": list(self.rota_do_proton.get("rota_do_proton", ())),
            "estorvos": [
                {"chave": e.chave, "o_que": e.o_que, "cura": e.a_cura,
                 "automatica": e.automatica, "impede": e.impede}
                for e in self.estorvos
            ],
        }


@dataclass(frozen=True)
class Censo:
    jogos: list[Prontuario] = field(default_factory=list)
    erros: list[str] = field(default_factory=list)

    @property
    def impedidos(self) -> list[Prontuario]:
        return [j for j in self.jogos if j.veredito == IMPEDIDO]

    @property
    def curaveis_sozinho(self) -> list[Prontuario]:
        return [j for j in self.impedidos if all(e.automatica for e in j.impedimentos)]

    @property
    def dependem_de_espelho(self) -> list[Prontuario]:
        return [j for j in self.jogos if j.depende_de_espelho]

    @property
    def com_ponte_confirmada(self) -> list[Prontuario]:
        return [j for j in self.jogos if j.ponte_confirmada]

    def por_api(self) -> dict[str, list[Prontuario]]:
        saida: dict[str, list[Prontuario]] = {v.value: [] for v in Veredito}
        for jogo in self.jogos:
            saida[jogo.api.value].append(jogo)
        return saida

    def frase(self) -> str:
        if not self.jogos:
            return "Nenhum jogo da Steam instalado por aqui."
        confirmadas = len(self.com_ponte_confirmada)
        pontes = (
            f" {confirmadas} com ponte já confirmada." if confirmadas else ""
        )
        impedidos = self.impedidos
        if not impedidos:
            return (
                f"{len(self.jogos)} jogos, nenhum com pendência conhecida "
                f"({len(self.dependem_de_espelho)} dependem do espelho "
                f"XInput).{pontes}"
            )
        nomes = ", ".join(j.nome for j in impedidos[:3])
        resto = f" e mais {len(impedidos) - 3}" if len(impedidos) > 3 else ""
        automaticos = len(self.curaveis_sozinho)
        cauda = (
            f" O Hefesto repõe {automaticos} ao salvar um perfil."
            if automaticos
            else " Nenhuma se conserta sozinha — veja o detalhe de cada uma."
        )
        return f"Com pendência: {nomes}{resto}.{cauda}{pontes}"

    def como_dicionario(self) -> dict[str, object]:
        return {
            "jogos": [j.como_dicionario() for j in self.jogos],
            "erros": list(self.erros),
            "resumo": {
                "total": len(self.jogos),
                "impedidos": len(self.impedidos),
                "curaveis_sozinho": len(self.curaveis_sozinho),
                "dependem_de_espelho": len(self.dependem_de_espelho),
                "com_ponte_confirmada": len(self.com_ponte_confirmada),
                "por_api": {k: len(v) for k, v in self.por_api().items()},
            },
        }


def e_infraestrutura(nome: str) -> bool:
    return _INFRAESTRUTURA_RE.match(nome.strip()) is not None


def _campos_do_manifesto(texto: str) -> dict[str, str]:
    campos: dict[str, str] = {}
    for linha in texto.splitlines():
        par = _PAR_ACF.match(linha)
        if par is not None:
            campos.setdefault(
                _desescapar_acf(par.group("chave")).lower(),
                _desescapar_acf(par.group("valor")),
            )
    return campos


def jogos_instalados(home: Path | None = None) -> list[tuple[str, str, Path | None]]:
    achados: dict[str, tuple[str, str, Path | None]] = {}
    for pasta in pastas_steamapps(home):
        try:
            manifestos = sorted(pasta.glob("appmanifest_*.acf"))
        except OSError:  # pragma: no cover
            continue
        for acf in manifestos:
            try:
                campos = _campos_do_manifesto(acf.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            appid = campos.get("appid", "").strip()
            nome = campos.get("name", "").strip()
            if not appid or not nome or e_infraestrutura(nome):
                continue
            instalada = campos.get("installdir", "").strip()
            raiz = pasta / "common" / instalada if instalada else None
            if raiz is not None and not raiz.is_dir():
                raiz = None
            achados.setdefault(appid, (appid, nome, raiz))
    return sorted(achados.values(), key=lambda t: t[1].lower())


def _steam_input_do_vdf(texto: str) -> tuple[dict[str, str], str | None]:
    global_ps: str | None = None
    pilha: list[str] = []
    pendente: str | None = None
    for cru in texto.splitlines():
        linha = cru.strip()
        if not linha:
            continue
        if linha == "{":
            pilha.append(pendente if pendente is not None else "")
            pendente = None
            continue
        if linha == "}":
            if pilha:
                pilha.pop()
            pendente = None
            continue
        par = _PAR_ACF.match(cru)
        if par is not None:
            pendente = None
            if _desescapar_acf(par.group("chave")).lower() == _PS_SUPPORT_GLOBAL:
                global_ps = _desescapar_acf(par.group("valor"))
            continue
        so_chave = _SO_CHAVE_RE.match(cru)
        if so_chave is not None:
            pendente = _desescapar_acf(so_chave.group(1))

    arvores = ler_arvores(texto)
    if conferir_reguas(texto, arvores) is not None:
        return {}, global_ps
    viva = arvore_viva(arvores)
    if viva is None:
        return {}, global_ps
    return {appid: valor for appid, (valor, _) in viva.chaves.items()}, global_ps


def levantar_censo(
    home: Path | None = None,
    *,
    allowlist: Sequence[str] | None = None,
    examinar: bool = True,
    pontes: dict[str, Ponte] | None = None,
) -> Censo:
    linhas: dict[str, str | None] = {}
    steam_input: dict[str, str] = {}
    global_ps: str | None = None
    erros: list[str] = []
    for vdf in discover_vdfs(home):
        if a_caixa_recusa(vdf):
            if FRASE_DO_SNAP not in erros:
                erros.append(FRASE_DO_SNAP)
            continue
        try:
            texto = vdf.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            erros.append(f"{vdf}: {exc}")
            continue
        for appid, valor in read_apps_by_appid(texto).items():
            linhas.setdefault(appid, valor)
        do_vdf, ps = _steam_input_do_vdf(texto)
        for appid, valor in do_vdf.items():
            steam_input.setdefault(appid, valor)
        if global_ps is None:
            global_ps = ps

    if allowlist is None:
        try:
            allowlist = parse_steam_input_allowlist(
                steam_input_allowlist_path().read_text(encoding="utf-8")
            )
        except OSError:
            allowlist = []
    permitidos = {str(a).strip() for a in allowlist}
    carimbos = pontes if pontes is not None else pontes_confirmadas()
    escada = ler_a_escada()

    fichas: list[Prontuario] = []
    instalados = jogos_instalados(home)
    evidencias: dict[str, Evidencia | None] = {}
    for appid, nome, raiz in instalados:
        evidencia: Evidencia | None = None
        if raiz is not None and examinar:
            try:
                evidencia = examinar_pasta(raiz)
            except OSError as exc:  # pragma: no cover
                erros.append(f"{nome}: {exc}")
        evidencias[appid] = evidencia
    declaradas = fichas_dos_jogos(
        [(appid, raiz, evidencias[appid]) for appid, _nome, raiz in instalados],
        home=home,
        examinar=examinar,
    )
    for appid, nome, raiz in instalados:
        evidencia = evidencias[appid]
        fichas.append(
            Prontuario(
                appid=appid,
                nome=nome,
                raiz=raiz,
                linha=linhas.get(appid),
                evidencia=evidencia,
                steam_input=steam_input.get(appid),
                steam_input_global=global_ps,
                na_allowlist=appid in permitidos,
                ponte=carimbos.get(appid),
                pecas_que_faltam=pecas_que_faltam(raiz) if examinar else (),
                sem_conta=jogo_gdk_sem_ajudante(raiz) if examinar else False,
                declarado=declaradas.get(appid),
                roupa=(
                    roupa_do_jogo(
                        raiz,
                        opcoes_de_lancamento=linhas.get(appid) or "",
                        no_steam_input=appid in permitidos,
                    )
                    if examinar and raiz is not None
                    else None
                ),
                rota_do_proton=campos_da_identidade(appid, escada),
            )
        )
    return Censo(jogos=fichas, erros=erros)


CURA_NADA = "nada_a_curar"
CURA_FEITA = "curado"
CURA_ADIADA = "adiado"
CURA_SO_MANUAL = "so_reparo_manual"


@dataclass(frozen=True)
class Cura:
    status: str
    desfechos: dict[str, str] = field(default_factory=dict)
    tocados: dict[str, list[str]] = field(default_factory=dict)
    manuais: list[str] = field(default_factory=list)
    simulacao: bool = False

    def frase(self) -> str:
        if self.status == CURA_NADA:
            return "Nada a consertar sozinho."
        if self.status == CURA_ADIADA:
            return (
                "Tenho conserto para fazer, mas a Steam (ou um jogo) está "
                "aberta — faço assim que fechar."
            )
        if self.status == CURA_SO_MANUAL:
            return "O que sobrou só se conserta à mão — está descrito por jogo."
        tudo = sorted({a for lista in self.tocados.values() for a in lista})
        verbo = "Consertaria" if self.simulacao else "Consertei"
        cauda = " (simulação: nada foi escrito)" if self.simulacao else ""
        return f"{verbo} sozinho: {len(tudo)} jogo(s) — {', '.join(tudo)}.{cauda}"


def _curar_excecao_inerte(
    home: Path | None, *, dry_run: bool
) -> tuple[str, list[str]]:
    status, _estado, detalhe = garantir_ponte(home, dry_run=dry_run)
    tocados = [
        item["appid"]
        for item in detalhe
        if item["desfecho"] == PONTE_LIGADA and item["appid"]
    ]
    return status, tocados


def _curar_sem_wrapper(home: Path | None, *, dry_run: bool) -> tuple[str, list[str]]:
    try:
        from .sentinela_do_wrapper import reparar_ou_adiar
    except ImportError:  # pragma: no cover
        from sentinela_do_wrapper import reparar_ou_adiar  # type: ignore[no-redef]
    status, _censo, resultado = reparar_ou_adiar(home, dry_run=dry_run)
    tocados = (
        [item["appid"] for item in resultado["applied"]] if resultado else []
    )
    return status, tocados


_CURAS: dict[str, Callable[..., tuple[str, list[str]]]] = {
    EXCECAO_INERTE: _curar_excecao_inerte,
    SEM_WRAPPER: _curar_sem_wrapper,
    LINHA_INTOCAVEL: _curar_sem_wrapper,
}


def curar_o_que_e_automatico(
    home: Path | None = None, *, dry_run: bool = False, censo: Censo | None = None
) -> Cura:
    ficha = censo if censo is not None else levantar_censo(home, examinar=False)
    presentes: set[str] = set()
    manuais: set[str] = set()
    for jogo in ficha.impedidos:
        for estorvo in jogo.impedimentos:
            if estorvo.automatica:
                presentes.add(estorvo.chave)
            else:
                manuais.add(estorvo.chave)
    if not presentes:
        return Cura(
            status=CURA_SO_MANUAL if manuais else CURA_NADA,
            manuais=sorted(manuais),
        )
    desfechos: dict[str, str] = {}
    tocados: dict[str, list[str]] = {}
    for chave in sorted(presentes):
        cura = _CURAS.get(chave)
        if cura is None:
            manuais.add(chave)
            continue
        status, alvos = cura(home, dry_run=dry_run)
        desfechos[chave] = status
        if alvos:
            tocados[chave] = alvos
    if any(t for t in tocados.values()):
        estado = CURA_FEITA
    elif any(d.startswith("adiado") for d in desfechos.values()):
        estado = CURA_ADIADA
    elif manuais:
        estado = CURA_SO_MANUAL
    elif all(d == PONTE_NADA for d in desfechos.values()):
        estado = CURA_NADA
    else:
        estado = CURA_ADIADA
    return Cura(
        status=estado,
        desfechos=desfechos,
        tocados=tocados,
        manuais=sorted(manuais),
        simulacao=dry_run,
    )


def _texto_da_ponte(ponte: Ponte | None) -> str:
    if ponte is None:
        return "-"
    if ponte.kind == "gamepad":
        base = ponte.gamepad_flavor or "gamepad"
    elif ponte.kind == "desktop":
        base = "mouse_teclado"
    else:
        base = ponte.kind
    return f"{base}+steam_input" if ponte.steam_input else base


def _tabela(censo: Censo) -> str:
    largura = max((len(j.nome) for j in censo.jogos), default=4)
    largura = min(largura, 34)
    linhas = [
        f"{'jogo':{largura}} | {'veredito':26} | {'api':25} | wrapper | "
        f"{'ponte confirmada':20} | {'Steam Input':22} | {'declara':18} | roupa",
        "-" * (largura + 153),
    ]
    for jogo in censo.jogos:
        si = jogo.steam_input_ligado
        texto_si = "herdado" if si is None else ("ligado" if si else "desligado")
        if jogo.na_allowlist:
            texto_si += " (allowlist)"
        linhas.append(
            f"{jogo.nome[:largura]:{largura}} | {jogo.veredito:26} | "
            f"{jogo.api.value:25} | {'sim' if jogo.tem_wrapper else 'NÃO':7} | "
            f"{_texto_da_ponte(jogo.ponte):20} | {texto_si:22} | "
            f"{jogo.declarado.veredito if jogo.declarado else '-':18} | "
            f"{jogo.roupa[0] if jogo.roupa else '-'}"
        )
    for jogo in censo.jogos:
        if not jogo.estorvos:
            continue
        linhas.append("")
        linhas.append(f"  {jogo.nome}:")
        for estorvo in jogo.estorvos:
            marca = "o Hefesto repõe sozinho" if estorvo.automatica else "só reparo manual"
            quando = "" if estorvo.impede else "aviso, não impede o jogo: "
            linhas.append(f"    - {quando}{estorvo.o_que}")
            linhas.append(f"      cura: {estorvo.a_cura} ({marca})")
    vestidos = [j for j in censo.jogos if j.roupa is not None]
    if vestidos:
        linhas.append("")
        linhas.append("A roupa do controle virtual em cada jogo:")
        linhas.extend(f"  {j.nome}: {j.roupa[0]} ({j.roupa[1]})" for j in vestidos if j.roupa)
    declarados = [j for j in censo.jogos if j.declarado is not None and j.declarado.fontes]
    if declarados:
        linhas.append("")
        linhas.append("O que cada jogo declara sobre controle:")
        for jogo in declarados:
            ficha = jogo.declarado
            if ficha is None:  # pragma: no cover
                continue
            linhas.append(f"  {jogo.nome}: {ficha.veredito}")
            linhas.extend(f"    - {fonte}" for fonte in ficha.fontes)
            linhas.extend(f"    - aviso: {aviso}" for aviso in ficha.avisos)
            if jogo.capa_da_steam:
                linhas.append(f"    - capa da Steam: {jogo.capa_da_steam}")
    com_rota = [j for j in censo.jogos if j.rota_do_proton]
    if com_rota:
        linhas.append("")
        linhas.append("A rota do Proton de cada jogo com DualSense:")
        for jogo in com_rota:
            degraus = ", ".join(
                f"{d['transporte']} {d['degrau']} ({d['estado']})"
                for d in jogo.rota_do_proton.get("rota_do_proton", ()))
            linhas.append(f"  {jogo.nome}: {jogo.dualsense_nativo}; {degraus}")
    linhas.append("")
    linhas.append(censo.frase())
    return "\n".join(linhas)


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__ and __doc__.splitlines()[0])
    ap.add_argument("--json", action="store_true", help="a forma JSON, para `jq`")
    ap.add_argument(
        "--rapido",
        action="store_true",
        help="não varre os executáveis (só a linha de inicialização)",
    )
    ap.add_argument(
        "--curar",
        action="store_true",
        help="conserta o que o prontuário declara automático (sem clique do usuário)",
    )
    ap.add_argument(
        "--dry-run", action="store_true", help="não escreve nada (com --curar)"
    )
    ap.add_argument(
        "--desfazer-rota", metavar="APPID",
        help="desfaz a rota do Proton que a escada guardou para o jogo (volta ao R0)",
    )
    args = ap.parse_args(list(argv) if argv is not None else None)
    if args.desfazer_rota:
        desfeita = desfazer_a_rota(args.desfazer_rota)
        feito = "desfeita" if desfeita else "nada a desfazer"
        print(f"[prontuario] rota de {args.desfazer_rota}: {feito}")
        return 0
    if args.curar:
        cura = curar_o_que_e_automatico(dry_run=args.dry_run)
        print(f"[prontuario] resultado={cura.status}")
        for chave, desfecho in sorted(cura.desfechos.items()):
            alvos = ", ".join(cura.tocados.get(chave, ())) or "-"
            print(f"[prontuario] {chave}: {desfecho} ({alvos})")
        for chave in cura.manuais:
            print(f"[prontuario] {chave}: só reparo manual")
        print(f"[prontuario] {cura.frase()}")
        return 0
    censo = levantar_censo(examinar=not args.rapido)
    if args.json:
        print(json.dumps(censo.como_dicionario(), ensure_ascii=False, indent=2))
    else:
        print(_tabela(censo))
    return 1 if censo.impedidos else 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
