from __future__ import annotations

import atexit
import contextlib
import datetime
import json
import re
import threading
import time
from collections.abc import Callable, Collection, Mapping, MutableMapping
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.core.formas_do_endereco import mascarar_endereco
from hefesto_dualsense4unix.core.modos import NO_SERVICO_DUALSENSE, NO_SERVICO_XBOX, POR_SERVICO
from hefesto_dualsense4unix.utils.logging_config import (
    _MARCA_DO_AGREGADO,
    ESPERA_DO_REGISTRO_NA_SAIDA_S,
    RegistroDoServico,
)

NOME_DOS_ESTIMULOS = "estimulos.jsonl"
VERSAO_DO_FORMATO = 1
TETO_DOS_ESTIMULOS = 512 << 10
GERACOES_DOS_ESTIMULOS = 1
PRAZO_DOS_ESTIMULOS_DIAS = 7
TETO_POR_MINUTO = 30
APARELHOS = 4
FORA, SERVICO = "fora", "servico"
NAO_LIDO = "nao_lido"
MODELOS = ("dualsense", "edge")
PERFIS = ("nenhum", "padrao", "geral", "jogo")
TETO_DAS_ESCOLHAS = 32
FOTO, LUGARES = "foto", "lugares"
ESPERA_DOS_LUGARES_S = 2.0
ESPERA_DO_NUMERO_S = 30.0
OLHADA_DOS_LUGARES_S = 0.5

ESTIMULOS_DO_EVENTO: dict[str, tuple[str, ...]] = {
    "daemon_starting": ("servico.sobe",),
    "controller_connected": ("controle.volta",),
    "controller_disconnected": ("controle.sai",),
    "troca_de_transporte_concluida": ("controle.volta",),
    "game_signal_transition": ("jogo.abre", "jogo.fecha"),
    "modo_unico_pedido": ("servico.modo",),
    "ponte_troca_pedida_por_gesto": ("servico.modo",),
    "native_mode_changed": ("servico.modo",),
    "arranjo_do_desktop_aplicado": ("servico.modo",),
}
PEDEM_A_FOTO = (
    "daemon_starting",
    "last_profile_restored",
    "last_profile_restore_failed",
    "last_profile_restore_skipped_native_mode",
    "boot_sem_escolha",
    "a_escolha_nao_entra_por_cima",
)
ESTIMULOS = frozenset(
    gesto for gestos in ESTIMULOS_DO_EVENTO.values() for gesto in gestos
) | {"som.saida_some", "som.saida_volta"}
_FIO_NO_ROTEIRO = {"usb": "cabo", "bt": "radio", "cabo": "cabo", "radio": "radio"}
_GESTO = re.compile(r"[a-z]+\.[a-z_]{1,40}")
_EVENTO = re.compile(r"[a-z][a-z0-9_]{0,79}")
_TIPO = re.compile(r"[a-z]{1,16}")
_VERSAO = re.compile(r"\d{1,4}(\.[0-9a-z+-]{1,12}){1,4}")


class _ArquivoDosEstimulos(RegistroDoServico):
    NOME_DO_FIO = "registro-de-estimulos"
    NASCE_AO_ABRIR = False

    def __init__(self, a_foto: Callable[[], bytes], os_lugares: Callable[[], bytes],
                 esperam_os_lugares: Callable[[], bool]) -> None:
        super().__init__()
        self._a_foto = a_foto
        self._os_lugares = os_lugares
        self._esperam_os_lugares = esperam_os_lugares

    @property
    def teto(self) -> int:
        return TETO_DOS_ESTIMULOS

    @property
    def geracoes(self) -> int:
        return GERACOES_DOS_ESTIMULOS

    def _aviso_das_perdidas(self, _perdidas: int) -> bytes:
        return b""

    def _girar(self, caminho: Path) -> None:
        super()._girar(caminho)
        if foto := self._a_foto():
            self._gravar(foto)

    def _tirar_da_fila(self) -> bytes | None:
        with self._vez:
            if self._esperam_os_lugares():
                self._no_disco = False
                self._vez.notify_all()
                if not self._vez.wait_for(
                    lambda: bool(self._linhas) or self._parar, OLHADA_DOS_LUGARES_S
                ):
                    self._no_disco = True
                    return b""
        return super()._tirar_da_fila()

    def _gravar_contando(self, dados: bytes) -> None:
        bordas = b"".join(x for x in dados.splitlines(keepends=True) if x != b"\n")
        if bordas:
            super()._gravar_contando(bordas)
        if bordas != dados and (foto := self._a_foto()):
            super()._gravar_contando(foto)
        if lugares := self._os_lugares():
            super()._gravar_contando(lugares)


def _o_modo(nome: str, evento: MutableMapping[str, Any]) -> str | None:
    if nome == "native_mode_changed":
        return "nativo" if evento.get("native") is True else None
    if nome == "arranjo_do_desktop_aplicado":
        return "mouse_teclado"
    if nome == "ponte_troca_pedida_por_gesto":
        alvo = evento.get("para")
        return alvo if alvo in (NO_SERVICO_DUALSENSE, NO_SERVICO_XBOX) else None
    modo = evento.get("modo")
    return modo if isinstance(modo, str) and modo in POR_SERVICO else None


def _os_valores(evento: MutableMapping[str, Any]) -> dict[str, str]:
    valores: dict[str, str] = {}
    fio = _FIO_NO_ROTEIRO.get(str(evento.get("transporte", evento.get("transport"))))
    if fio is not None:
        valores["transporte"] = fio
    modo = _o_modo("", evento)
    if modo is not None:
        valores["modo"] = modo
    if (tipo := _o_tipo(evento.get("tipo"))) != NAO_LIDO:
        valores["tipo"] = tipo
    return valores


def _o_tipo(tipo: object) -> str:
    serve = isinstance(tipo, str) and _TIPO.fullmatch(tipo) and mascarar_endereco(tipo) is None
    return str(tipo) if serve else NAO_LIDO


def _um_de(valor: object, aceitos: Collection[str]) -> str:
    return valor if isinstance(valor, str) and valor in aceitos else NAO_LIDO


def _o_que_se_viu(visto: Mapping[str, Any]) -> dict[str, Any]:
    escolhas, de_fora, versao = visto.get("escolhas"), visto.get("de_fora"), visto.get("versao")
    return {
        "de_fora": de_fora if type(de_fora) is int else NAO_LIDO,
        "modo": _um_de(visto.get("modo"), POR_SERVICO),
        "perfil": _um_de(visto.get("perfil"), PERFIS),
        "som": {
            "saida": _o_tipo(visto.get("saida")),
            "fonte": _o_tipo(visto.get("fonte")),
            "escolhas": ([_o_tipo(x) for x in escolhas[:TETO_DAS_ESCOLHAS]]
                         if isinstance(escolhas, list) else NAO_LIDO),
        },
        "versao": versao if isinstance(versao, str) and _VERSAO.fullmatch(versao) else NAO_LIDO,
    }


def _qual_controle(evento: Mapping[str, Any]) -> str | None:
    uniq = evento.get("uniq")
    if not isinstance(uniq, str) or uniq in ("", "None"):
        return None
    return mascarar_endereco(uniq) or uniq


class RegistroDeEstimulos:
    def __init__(
        self,
        relogio: Callable[[], float] = time.time,
        mono: Callable[[], float] = time.monotonic,
    ) -> None:
        self.relogio = relogio
        self.mono = mono
        self.arquivo = _ArquivoDosEstimulos(
            self._a_foto, self._os_lugares, lambda: self._lugares_ate is not None)
        self._trava = threading.Lock()
        self._comecar_a_vida()

    def _comecar_a_vida(self) -> None:
        self._n = 0
        self._lugares: dict[str, int] = {}
        self._na_mesa: dict[str | None, str | None] = {}
        self._ausentes: dict[str, None] = {}
        self._jogo_aberto = False
        self._minutos: dict[str, tuple[float, int]] = {}
        self._passaram: dict[str, int] = {}
        self._lugares_ate: float | None = None
        self._numero_ate = 0.0
        self.fotografo: Callable[[], Mapping[str, Any]] | None = None

    def abrir(self, caminho: Path) -> None:
        tirar_o_vencido(caminho, self.relogio())
        with self._trava:
            self._comecar_a_vida()
        self.arquivo.abrir(caminho)

    def anotar(self, evento: MutableMapping[str, Any]) -> None:
        if not self.arquivo.aberto or evento.get(_MARCA_DO_AGREGADO):
            return
        self._a_borda(evento)
        if self.fotografo is not None and evento.get("event") in PEDEM_A_FOTO:
            self.arquivo.enfileirar(b"")

    def _a_borda(self, evento: MutableMapping[str, Any]) -> None:
        nome, dito = evento.get("event"), evento.get("estimulo")
        if not isinstance(nome, str) or not _EVENTO.fullmatch(nome):
            return
        origem = FORA
        if isinstance(dito, str) and _GESTO.fullmatch(dito):
            valores = _os_valores(evento)
            origem = SERVICO if evento.get("origem") == SERVICO else FORA
        elif nome in ESTIMULOS_DO_EVENTO:
            dito = ESTIMULOS_DO_EVENTO[nome][0]
            valores = {}
            if dito == "controle.volta":
                valores = _os_valores(evento)
            elif dito == "servico.modo":
                modo = _o_modo(nome, evento)
                if modo is None:
                    return
                valores = {"modo": modo}
                origem = FORA if evento.get("origin", "manual") == "manual" else SERVICO
        else:
            return
        chave = _qual_controle(evento)
        with self._trava:
            if nome == "game_signal_transition":
                mudou = self._o_jogo(evento.get("para"))
                if mudou is None:
                    return
                dito = mudou
            for em in self._quem(dito, chave, evento):
                self._escrever(dito, em, evento.get("jogador"), valores, origem, nome)
            if dito.startswith("controle.") and self.fotografo is not None:
                self._numero_ate = self.mono() + ESPERA_DO_NUMERO_S
                self._lugares_ate = self.mono() + ESPERA_DOS_LUGARES_S

    def _o_jogo(self, para: object) -> str | None:
        if para not in ("game", "daemon") or (para == "game") == self._jogo_aberto:
            return None
        self._jogo_aberto = para == "game"
        return "jogo.abre" if self._jogo_aberto else "jogo.fecha"

    def _quem(
        self, gesto: str, chave: str | None, evento: MutableMapping[str, Any]
    ) -> list[int | None]:
        if gesto != "controle.sai":
            em = self._o_lugar(chave, chegou=gesto == "controle.volta")
            if gesto == "controle.volta":
                self._na_mesa[chave] = _os_valores(evento).get("transporte")
                self._ausentes.pop(chave or "", None)
            return [em]
        sairam = [chave] if "uniq" in evento else list(self._na_mesa) or [None]
        lugares = [self._o_lugar(quem) for quem in sairam]
        for quem in sairam:
            self._na_mesa.pop(quem, None)
            if quem is not None and quem in self._lugares:
                self._ausentes.pop(quem, None)
                self._ausentes[quem] = None
        return sorted(lugares, key=lambda em: em or APARELHOS + 1)

    def _o_lugar(self, chave: str | None, *, chegou: bool = False) -> int | None:
        if chave is None:
            return None
        if chave not in self._lugares:
            tomados = set(self._lugares.values())
            livres = [n for n in range(1, APARELHOS + 1) if n not in tomados]
            if not livres and self._ausentes and chegou:
                velho = next(iter(self._ausentes))
                del self._ausentes[velho]
                livres = [self._lugares.pop(velho)]
            if not livres:
                return None
            self._lugares[chave] = livres[0]
        return self._lugares[chave]

    def _escrever(
        self, gesto: str, em: int | None, jogador: object, valores: dict[str, str],
        origem: str, nome: str,
    ) -> None:
        self._n += 1
        mono = self.mono()
        if not self._cabe_no_minuto(gesto, mono):
            self._passaram[gesto] = self._passaram.get(gesto, 0) + 1
            return
        linha: dict[str, Any] = {
            **self._carimbo("borda", mono),
            "estimulo": gesto,
            "em": em,
            "jogador": jogador if type(jogador) is int else None,
            "valores": valores,
            "origem": origem,
            "evento": nome,
        }
        if passaram := self._passaram.pop(gesto, 0):
            linha["passaram"] = passaram
        self.arquivo.enfileirar(json.dumps(linha, ensure_ascii=False).encode())

    def _cabe_no_minuto(self, gesto: str, mono: float) -> bool:
        inicio, conta = self._minutos.get(gesto, (mono, 0))
        if mono - inicio >= 60.0:
            inicio, conta = mono, 0
        if conta >= TETO_POR_MINUTO:
            return False
        self._minutos[gesto] = (inicio, conta + 1)
        return True

    def _carimbo(self, tipo: str, mono: float) -> dict[str, Any]:
        quando = datetime.datetime.fromtimestamp(self.relogio()).astimezone()
        return {"v": VERSAO_DO_FORMATO, "tipo": tipo, "n": self._n, "mono": round(mono, 3),
                "quando": quando.isoformat(timespec="milliseconds")}

    def _os_lugares(self) -> bytes:
        ate = self._lugares_ate
        return b"" if ate is None else self._a_foto(LUGARES, ate)

    def _a_foto(self, tipo: str = FOTO, ate: float = 0.0) -> bytes:
        if self.fotografo is None:
            return b""
        visto: Mapping[str, Any] = {}
        with contextlib.suppress(Exception):
            visto = self.fotografo()
        vistos = {_qual_controle(c): c for c in visto.get("controles") or ()}
        with self._trava:
            mono = self.mono()
            aparelhos = [self._o_aparelho(chave, fio, vistos.get(chave, {}))
                         for chave, fio in self._na_mesa.items()]
            sem_numero = any(a["jogador"] is None for a in aparelhos)
            if tipo == LUGARES:
                if sem_numero and mono < ate:
                    return b""
                self._lugares_ate = None
                if not self._cabe_no_minuto(LUGARES, mono):
                    return b""
            if sem_numero and self._lugares_ate is None and mono < self._numero_ate:
                self._lugares_ate = self._numero_ate
            self._n += 1
            linha = {
                **self._carimbo(tipo, mono),
                "aparelhos": sorted(aparelhos, key=lambda a: a["em"] or APARELHOS + 1),
                "jogo": self._jogo_aberto,
                **_o_que_se_viu(visto),
            }
        return json.dumps(linha, ensure_ascii=False).encode() + b"\n"

    def _o_aparelho(
        self, chave: str | None, fio: str | None, visto: Mapping[str, Any]
    ) -> dict[str, Any]:
        jogador = visto.get("jogador")
        return {
            "em": self._o_lugar(chave),
            "transporte": fio or _FIO_NO_ROTEIRO.get(str(visto.get("transporte")), NAO_LIDO),
            "modelo": _um_de(visto.get("modelo"), MODELOS),
            "jogador": jogador if type(jogador) is int else None,
        }


def geracoes_dos_estimulos(atual: Path) -> list[Path]:
    return [atual, *(atual.with_name(f"{atual.name}.{n}")
                     for n in range(1, GERACOES_DOS_ESTIMULOS + 1))]


def _a_idade_cabe(linha: bytes, corte: float) -> bool:
    try:
        quando = datetime.datetime.fromisoformat(json.loads(linha)["quando"]).timestamp()
    except (ValueError, KeyError, TypeError, OverflowError):
        return False
    return linha.endswith(b"\n") and quando >= corte


def tirar_o_vencido(atual: Path, agora: float) -> None:
    from hefesto_dualsense4unix.utils.escrita_inteira import escrever_inteiro

    corte = agora - PRAZO_DOS_ESTIMULOS_DIAS * 86400
    for caminho in geracoes_dos_estimulos(atual):
        try:
            guardado = caminho.read_bytes()
        except FileNotFoundError:
            continue
        ficam = b"".join(x for x in guardado.splitlines(keepends=True) if _a_idade_cabe(x, corte))
        if not ficam:
            caminho.unlink(missing_ok=True)
        elif ficam != guardado:
            escrever_inteiro(caminho, ficam)


REGISTRO = RegistroDeEstimulos()
atexit.register(REGISTRO.arquivo.escoar, ESPERA_DO_REGISTRO_NA_SAIDA_S)
