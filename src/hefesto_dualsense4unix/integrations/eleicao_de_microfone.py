from __future__ import annotations

import contextlib
import re
import shutil
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.integrations.fontes_de_captura import (
    CasamentoUSB,
    escolher_fonte,
    fontes_dualsense,
    fontes_nativas,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

_TIMEOUT_S = 3.0

TETO_DA_CONSULTA_S = 9.0
PASSO_DA_CONSULTA_S = 0.25

SETTLE_PASSOS = 20
SETTLE_PASSO_S = 0.25

_NADA_DO_PIPEWIRE = "auto_null"

ESPERA_DO_CANAL_PASSOS = 12
ESPERA_DO_CANAL_PASSO_S = 0.25

TETO_DA_ELEICAO_S = (
    ESPERA_DO_CANAL_PASSOS * ESPERA_DO_CANAL_PASSO_S
    + TETO_DA_CONSULTA_S
    + SETTLE_PASSOS * SETTLE_PASSO_S
)

_O_QUE_A_ESPERA_OUVE: tuple[str, ...] = ("sources",)

_QUEM_ESPERA_O_CANAL: set[str] = set()
_QUEM_ESPERA_A_TRAVA = threading.Lock()


def esperar_o_canal(uniq: str) -> None:
    with _QUEM_ESPERA_A_TRAVA:
        _QUEM_ESPERA_O_CANAL.add(uniq)


def ha_quem_espere_o_canal() -> bool:
    with _QUEM_ESPERA_A_TRAVA:
        return bool(_QUEM_ESPERA_O_CANAL)


def esquecer_a_espera_de_quem_saiu(presentes: frozenset[str]) -> None:
    with _QUEM_ESPERA_A_TRAVA:
        _QUEM_ESPERA_O_CANAL.difference_update(
            [u for u in _QUEM_ESPERA_O_CANAL if (norm_mac(u) or u) not in presentes]
        )


def consumir_quem_achou_o_canal() -> list[str]:
    with _QUEM_ESPERA_A_TRAVA:
        esperando = sorted(_QUEM_ESPERA_O_CANAL)
    if not esperando:
        return []
    fontes = fontes_de_captura_agora()
    acharam = [u for u in esperando if escolher_fonte(fontes, u, [], None) is not None]
    with _QUEM_ESPERA_A_TRAVA:
        _QUEM_ESPERA_O_CANAL.difference_update(acharam)
    return acharam


_PEDIDOR_DE_CANAL: Callable[[str], bool] | None = None


def registrar_pedidor_de_canal(
    pedidor: Callable[[str], bool] | None,
) -> Callable[[str], bool] | None:
    global _PEDIDOR_DE_CANAL
    anterior = _PEDIDOR_DE_CANAL
    _PEDIDOR_DE_CANAL = pedidor
    return anterior


def pedir_canal(uniq: str) -> bool:
    pedidor = _PEDIDOR_DE_CANAL
    if pedidor is None:
        return False
    try:
        return bool(pedidor(uniq))
    except Exception:
        logger.debug("eleicao_mic_pedido_de_canal_falhou", exc_info=True)
        return False


_DIZEDOR_DO_NO_AR: Callable[[str, bool], bool] | None = None

_ESQUECEDOR_DA_PALAVRA: Callable[[str], bool] | None = None

_LEITOR_DA_PALAVRA: Callable[[str], bool | None] | None = None

_GanchosDaPalavra = tuple[
    Callable[[str, bool], bool] | None,
    Callable[[str], bool] | None,
    Callable[[str], bool | None] | None,
]


def registrar_dizedor_do_no_ar(
    dizedor: Callable[[str, bool], bool] | None,
    esquecedor: Callable[[str], bool] | None = None,
    leitor: Callable[[str], bool | None] | None = None,
) -> _GanchosDaPalavra:
    global _DIZEDOR_DO_NO_AR, _ESQUECEDOR_DA_PALAVRA, _LEITOR_DA_PALAVRA
    anteriores = (_DIZEDOR_DO_NO_AR, _ESQUECEDOR_DA_PALAVRA, _LEITOR_DA_PALAVRA)
    _DIZEDOR_DO_NO_AR = dizedor
    _ESQUECEDOR_DA_PALAVRA = esquecedor
    _LEITOR_DA_PALAVRA = leitor
    return anteriores


def palavra_no_ar(uniq: str) -> bool | None:
    leitor = _LEITOR_DA_PALAVRA
    if leitor is None:
        return None
    try:
        resposta = leitor(uniq)
    except Exception:
        logger.debug("eleicao_mic_leitura_da_palavra_falhou", exc_info=True)
        return None
    return resposta if isinstance(resposta, bool) else None


def dizer_no_ar(uniq: str, ligado: bool) -> bool:
    dizedor = _DIZEDOR_DO_NO_AR
    if dizedor is None:
        return False
    try:
        return bool(dizedor(uniq, ligado))
    except Exception:
        logger.debug("eleicao_mic_palavra_do_usuario_falhou", exc_info=True)
        return False


def esquecer_a_palavra(uniq: str) -> bool:
    esquecedor = _ESQUECEDOR_DA_PALAVRA
    if esquecedor is None:
        return False
    try:
        return bool(esquecedor(uniq))
    except Exception:
        logger.debug("eleicao_mic_esquecer_a_palavra_falhou", exc_info=True)
        return False


def _rodar(argv: list[str], prazo: float = _TIMEOUT_S) -> tuple[int, str]:
    from hefesto_dualsense4unix.integrations import retrato_do_som
    from hefesto_dualsense4unix.integrations.porta_do_som import rodar_o_comando_do_som

    resposta = retrato_do_som.responder(argv)
    if resposta is not None:
        return (0, resposta.strip()) if isinstance(resposta, str) else (127, "")
    try:
        proc = rodar_o_comando_do_som(argv, prazo=prazo)
    except (OSError, subprocess.SubprocessError):
        return (127, "")
    if proc is None:
        return (127, "")
    return (proc.returncode, proc.stdout.strip())


_MEMORIA_DO_FIO = threading.local()


@contextlib.contextmanager
def uma_leitura_por_volta() -> Iterator[None]:
    antes = getattr(_MEMORIA_DO_FIO, "lidos", None)
    _MEMORIA_DO_FIO.lidos = {}
    try:
        yield
    finally:
        _MEMORIA_DO_FIO.lidos = antes


def _ler(argv: list[str]) -> tuple[int, str]:
    lidos: dict[tuple[str, ...], tuple[int, str]] | None = getattr(
        _MEMORIA_DO_FIO, "lidos", None)
    if lidos is None:
        return _rodar(argv)
    chave = tuple(argv)
    if chave not in lidos:
        lidos[chave] = _rodar(argv)
    return lidos[chave]


def _script_do_wireplumber() -> Path | None:
    from hefesto_dualsense4unix.utils.repo_files import encontrar_arquivo_do_repo

    nome = "fix_wireplumber_default_source.sh"
    achado_na_instalacao = encontrar_arquivo_do_repo(f"scripts/{nome}")
    if achado_na_instalacao is not None:
        return achado_na_instalacao
    achado = shutil.which(nome)
    return Path(achado) if achado else None


def _script_conhece(script: Path, flag: str) -> bool:
    try:
        texto = script.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return flag in texto


class EsperaDaConsulta:
    def __init__(self, vale: Callable[[str | None], bool] | None = None) -> None:
        self._vale = vale
        self._fim: float | None = None
        self.uniq: str | None = None

    def vale(self) -> bool:
        return self._vale is None or self._vale(self.uniq)

    def resta(self) -> float:
        agora = time.monotonic()
        if self._fim is None:
            self._fim = agora + TETO_DA_CONSULTA_S
        return max(0.0, self._fim - agora)


def _rodar_enquanto_vale(
    argv: list[str], prazo: float, espera: EsperaDaConsulta
) -> tuple[int, str]:
    respostas: list[tuple[int, str]] = []
    pronto = threading.Event()

    def _correr() -> None:
        try:
            respostas.append(_rodar(argv, prazo))
        finally:
            pronto.set()

    threading.Thread(target=_correr, name="hefesto-consulta-do-mic", daemon=True).start()
    while not pronto.wait(PASSO_DA_CONSULTA_S):
        if not espera.vale():
            break
    return respostas[0] if respostas else (127, "")


def _perguntar_ao_script(
    script: Path, *pergunta: str, espera: EsperaDaConsulta | None
) -> tuple[int, str]:
    espera = espera or EsperaDaConsulta()
    argv = ["bash", str(script), *pergunta]
    espera.resta()
    prazo = _TIMEOUT_S
    vezes = 1
    while True:
        rc, saida = _rodar_enquanto_vale(argv, prazo, espera)
        if rc == 0 or not espera.vale():
            break
        time.sleep(min(PASSO_DA_CONSULTA_S, espera.resta()))
        prazo = espera.resta()
        if prazo <= 0:
            break
        vezes += 1
    if vezes > 1 or rc != 0:
        logger.info("eleicao_mic_consulta_demorou", pergunta=pergunta[0], vezes=vezes, rc=rc)
    return rc, saida


def fonte_se_sustenta(nome: str, espera: EsperaDaConsulta | None = None) -> bool | None:
    script = _script_do_wireplumber()
    if script is None or not _script_conhece(script, "--fonte-se-sustenta"):
        return None
    rc, saida = _perguntar_ao_script(script, "--fonte-se-sustenta", nome, espera=espera)
    if rc != 0:
        return None
    return saida.strip() == nome


class ConsultaIndisponivelError(RuntimeError):
    ...


def outra_captura_elegivel(espera: EsperaDaConsulta | None = None) -> str | None:
    script = _script_do_wireplumber()
    if script is None:
        raise ConsultaIndisponivelError(
            "o script do WirePlumber não está nesta instalação"
        )
    if not _script_conhece(script, "--outra-captura-elegivel"):
        raise ConsultaIndisponivelError(
            f"{script} não conhece --outra-captura-elegivel (é mais velho que o pacote)"
        )
    rc, saida = _perguntar_ao_script(script, "--outra-captura-elegivel", espera=espera)
    if rc != 0:
        raise ConsultaIndisponivelError(
            f"--outra-captura-elegivel não respondeu (rc={rc})"
        )
    nome = saida.strip().splitlines()[-1].strip() if saida.strip() else ""
    return nome or None


def fonte_ativa() -> str | None:
    rc, saida = _rodar(["pactl", "get-default-source"])
    if rc != 0:
        return None
    nome = saida.strip()
    if not nome:
        return None
    baixa = nome.lower()
    if baixa.startswith(_NADA_DO_PIPEWIRE) or baixa.endswith(".monitor"):
        return None
    return nome


@dataclass
class ResultadoDaEleicao:
    ok: bool
    alvo: str | None = None
    ativo: str | None = None
    motivo: str = ""


@dataclass
class EleitorDeMicrofone:
    anterior: str | None = None

    eleito: str | None = None

    fonte_do_eleito: str | None = None

    ainda_vale: Callable[[str | None], bool] | None = None

    def guardar_anterior(self, alvo: str | None = None) -> str | None:
        ativo = fonte_ativa()
        if (
            ativo is not None
            and ativo not in (alvo, self.fonte_do_eleito)
            and not fontes_dualsense(f"0\t{ativo}\n")
        ):
            if ativo != self.anterior:
                logger.info("eleicao_mic_guardou_anterior", anterior=ativo)
            self.anterior = ativo
        return self.anterior


    def eleger_por_uniq(
        self,
        uniq: str,
        *,
        fontes: list[str],
        uniqs_com_audio: list[str],
        usb: CasamentoUSB | None = None,
        espera: EsperaDaConsulta | None = None,
    ) -> ResultadoDaEleicao:
        alvo = escolher_fonte(fontes, uniq, uniqs_com_audio, usb)
        if alvo is None:
            return ResultadoDaEleicao(
                ok=False,
                motivo=(
                    "não há canal de captura atribuível a este controle — no "
                    "rádio ele só aparece com a ponte de microfone de pé"
                ),
            )
        resultado = self._eleger_nome(alvo, espera)
        if resultado.ok:
            self.eleito = uniq
            self.fonte_do_eleito = alvo
        elif self._o_eleito_saiu_do_ar(resultado):
            logger.warning(
                "eleicao_mic_tirou_o_canal_de_quem_o_tinha",
                ex_dono=self.eleito,
                fonte_do_ex_dono=self.fonte_do_eleito,
                ativo=resultado.ativo,
                alvo=resultado.alvo,
            )
            self.eleito = None
            self.fonte_do_eleito = None
        return resultado

    def _o_eleito_saiu_do_ar(self, resultado: ResultadoDaEleicao) -> bool:
        if resultado.ok:
            return True
        if resultado.ativo is None or self.fonte_do_eleito is None:
            return False
        return resultado.ativo != self.fonte_do_eleito

    def _eleger_nome(
        self, alvo: str, espera: EsperaDaConsulta | None = None
    ) -> ResultadoDaEleicao:
        self.guardar_anterior(alvo)
        sustenta = fonte_se_sustenta(alvo, espera)
        if sustenta is None and espera is not None and not espera.vale():
            return ResultadoDaEleicao(
                ok=False,
                alvo=alvo,
                motivo="o controle saiu antes de o sistema de som responder",
            )
        if sustenta is None:
            return ResultadoDaEleicao(
                ok=False,
                alvo=alvo,
                motivo=(
                    "não deu para consultar quais fontes se sustentam — recuso "
                    "eleger às cegas em vez de inventar um segundo critério"
                ),
            )
        if not sustenta:
            return ResultadoDaEleicao(
                ok=False,
                alvo=alvo,
                motivo=(
                    f"{alvo} não tem porta de captura usável — eleger aqui é o "
                    "que o WirePlumber desfaz sozinho, sobrescrevendo a "
                    "preferência anterior"
                ),
            )
        rc, _ = _rodar(["pactl", "set-default-source", alvo])
        if rc != 0:
            return ResultadoDaEleicao(
                ok=False, alvo=alvo, motivo=f"'pactl set-default-source {alvo}' falhou"
            )
        ativo = self._assentar_e_reler(alvo)
        if ativo == alvo:
            logger.info("eleicao_mic_ok", alvo=alvo, anterior=self.anterior)
            return ResultadoDaEleicao(ok=True, alvo=alvo, ativo=alvo)
        logger.warning("eleicao_mic_nao_pegou", alvo=alvo, ativo=ativo)
        return ResultadoDaEleicao(
            ok=False,
            alvo=alvo,
            ativo=ativo,
            motivo=(
                "a escrita foi aceita mas o microfone ATIVO continua "
                f"{ativo or '<nenhum>'} — o WirePlumber reelegeu por cima"
            ),
        )

    def _assentar_e_reler(self, alvo: str) -> str | None:
        ativo: str | None = None
        for _ in range(SETTLE_PASSOS):
            ativo = fonte_ativa()
            if ativo == alvo:
                return ativo
            time.sleep(SETTLE_PASSO_S)
        return ativo

    def eleger_o_controle(
        self,
        uniq: str,
        uniqs_conectados: list[str],
        espera: EsperaDaConsulta | None = None,
    ) -> ResultadoDaEleicao:
        espera = espera or EsperaDaConsulta(self.ainda_vale)
        espera.uniq = uniq
        fontes, usb = self._canal_no_ar(uniq, list(uniqs_conectados))
        if not fontes:
            return ResultadoDaEleicao(
                ok=False,
                motivo=(
                    "o PipeWire não publica canal de captura nenhum para o "
                    "controle — no rádio isso precisa da ponte de microfone"
                ),
            )
        return self.eleger_por_uniq(
            uniq,
            fontes=fontes,
            uniqs_com_audio=list(uniqs_conectados),
            usb=usb,
            espera=espera,
        )

    def _canal_no_ar(
        self, uniq: str, conectados: list[str]
    ) -> tuple[list[str], CasamentoUSB | None]:
        fontes = fontes_de_captura_agora()
        usb = casamento_usb_agora(conectados) if fontes else None
        achada = escolher_fonte(fontes, uniq, conectados, usb) is not None
        if achada and not _a_voz_falta(uniq, fontes):
            return fontes, usb
        if not achada and not pedir_canal(uniq):
            return fontes, usb
        from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

        marca = RETRATO.marca(_O_QUE_A_ESPERA_OUVE)
        fim = time.monotonic() + ESPERA_DO_CANAL_PASSOS * ESPERA_DO_CANAL_PASSO_S
        while True:
            passo = min(ESPERA_DO_CANAL_PASSO_S, max(0.0, fim - time.monotonic()))
            marca = RETRATO.esperar(marca, passo, _O_QUE_A_ESPERA_OUVE)
            novas = fontes_de_captura_agora()
            if escolher_fonte(novas, uniq, [], None) is not None and not _a_voz_falta(
                uniq, novas
            ):
                logger.info("eleicao_mic_canal_no_ar", uniq=uniq)
                return novas, casamento_usb_agora(conectados)
            if time.monotonic() >= fim:
                break
        if achada:
            logger.info("eleicao_mic_voz_filtrada_nao_chegou", uniq=uniq)
            return fontes_de_captura_agora(), casamento_usb_agora(conectados)
        esperar_o_canal(uniq)
        logger.info("eleicao_mic_espera_o_canal", uniq=uniq)
        return fontes, usb


    def passar_o_padrao(
        self,
        no_ar: list[str],
        conectados: list[str],
        calou: str | None = None,
    ) -> ResultadoDaEleicao:
        espera = EsperaDaConsulta(self.ainda_vale)
        for candidato in no_ar:
            passado = self.eleger_o_controle(candidato, list(conectados), espera)
            logger.info(
                "mic_da_mesa_padrao_passado",
                de=calou,
                para=candidato,
                ok=bool(passado.ok),
                motivo=passado.motivo,
            )
            if passado.ok:
                return passado
        volta = self.devolver_o_microfone(espera)
        if volta.ok or volta.alvo is not None:
            return volta
        ativo = fonte_ativa()
        if calou is None:
            logger.info("eleicao_mic_padrao_fica", ativo=ativo, motivo=volta.motivo)
            return ResultadoDaEleicao(ok=False, ativo=ativo, motivo=volta.motivo)
        from hefesto_dualsense4unix.integrations.fontes_de_captura import so_hex

        quem = so_hex(calou)
        if quem and self.eleito is not None and so_hex(self.eleito) == quem:
            self.eleito = None
            self.fonte_do_eleito = None
        logger.info(
            "eleicao_mic_padrao_fica", calou=calou, ativo=ativo, motivo=volta.motivo
        )
        return ResultadoDaEleicao(ok=True, ativo=ativo)

    def devolver_o_microfone(
        self, espera: EsperaDaConsulta | None = None
    ) -> ResultadoDaEleicao:
        espera = espera or EsperaDaConsulta(self.ainda_vale)
        espera.uniq = None
        nome = self._o_anterior_que_ainda_serve(espera)
        if nome is not None:
            logger.info("eleicao_mic_volta_ao_anterior", anterior=nome)
        else:
            try:
                nome = outra_captura_elegivel(espera)
            except ConsultaIndisponivelError as exc:
                return ResultadoDaEleicao(ok=False, motivo=str(exc))
        if nome is None:
            return ResultadoDaEleicao(
                ok=False,
                motivo=(
                    "não há microfone para onde voltar: nenhuma fonte de "
                    "captura com porta usável que não seja um controle. Deixo o "
                    "padrão como está em vez de eleger o monitor da saída, que "
                    "gravaria o som do sistema no lugar da voz"
                ),
            )
        resultado = self._eleger_nome(nome, espera)
        if self._o_eleito_saiu_do_ar(resultado):
            self.eleito = None
            self.fonte_do_eleito = None
        return resultado

    def _o_anterior_que_ainda_serve(self, espera: EsperaDaConsulta) -> str | None:
        nome = self.anterior
        if nome is None or fonte_se_sustenta(nome, espera) is not True:
            return None
        return nome


def recusa_de_quem_nao_elegeu(eleito: str | None) -> ResultadoDaEleicao:
    if eleito is None:
        return ResultadoDaEleicao(
            ok=False,
            motivo=(
                "ninguém está com o microfone da mesa, então não há o que "
                "devolver — este botão só apagou a luz deste controle"
            ),
        )
    return ResultadoDaEleicao(
        ok=False,
        motivo=(
            "o microfone da mesa está com outro controle: só quem elegeu pode "
            "devolvê-lo. Este botão apagou a luz deste controle e não mexeu no "
            "canal de áudio de ninguém"
        ),
    )


def _a_voz_falta(uniq: str, fontes: list[str]) -> bool:
    from hefesto_dualsense4unix.integrations import microfone_filtrado

    voz = microfone_filtrado.voz_de(uniq)
    return bool(voz) and voz not in fontes


def fontes_de_captura_agora() -> list[str]:
    return _fontes_de_captura_ou_nada() or []


def _fontes_de_captura_ou_nada() -> list[str] | None:
    rc, saida = _rodar(["pactl", "list", "sources", "short"])
    if rc != 0:
        return None
    return fontes_dualsense(saida)


def canal_publicado(uniq: str, conectados: list[str]) -> bool | None:
    from hefesto_dualsense4unix.integrations.fontes_de_captura import identidade_no_nome

    fontes = _fontes_de_captura_ou_nada()
    if fontes is None:
        return None
    if not fontes:
        return False
    if escolher_fonte(fontes, uniq, [], None) is not None:
        return True
    usb = casamento_usb_agora(list(conectados))
    if usb is None:
        if all(identidade_no_nome(fonte) for fonte in fontes):
            return False
        return None
    return escolher_fonte(fontes, uniq, list(conectados), usb) is not None


def fonte_nativa_do_controle(uniq: str, conectados: list[str]) -> str | None:
    ha, no = _a_nativa_deste(uniq, conectados)
    return None if ha is None else no


def _a_nativa_deste(uniq: str, conectados: list[str]) -> tuple[bool | None, str]:
    rc, saida = _ler(["pactl", "list", "sources", "short"])
    if rc != 0:
        return (None, "")
    nativas = fontes_nativas(saida)
    if not nativas:
        return (False, "")
    no = escolher_fonte(nativas, uniq, [], None)
    if no is not None:
        return (True, no)
    usb = casamento_usb_agora(list(conectados))
    if usb is None:
        return (None, "")
    no = escolher_fonte(nativas, uniq, list(conectados), usb)
    return (no is not None, no or "")


def casamento_usb_agora(uniqs: list[str]) -> CasamentoUSB | None:
    from hefesto_dualsense4unix.integrations import porta_do_som
    from hefesto_dualsense4unix.integrations.usb_pai import (
        usb_pai_por_no,
        usb_pai_por_uniq,
    )

    if not uniqs:
        return None

    def _texto(argv: list[str]) -> str | None:
        rc, texto = _ler(argv)
        return texto if rc == 0 else None

    sysfs = porta_do_som.sysfs_por_no("sources", _texto)
    if not sysfs:
        return None
    try:
        return CasamentoUSB(
            por_uniq=usb_pai_por_uniq(uniqs),
            por_no=usb_pai_por_no(sysfs),
        )
    except OSError:
        logger.warning("eleicao_mic_censo_de_usb_nao_montou", exc_info=True)
        return None


CHAVE_DA_FONTE_GRAVADA = "default.configured.audio.source"
CHAVE_DA_SAIDA_GRAVADA = "default.configured.audio.sink"

_ESCOLHAS_JA_PASSADAS: set[tuple[str, str]] = set()
_TRAVA_DA_PASSAGEM = threading.Lock()


def passar_a_escolha_gravada_ao_nome_novo(
    uniq: str,
    novo: str,
    *,
    prefixo: str,
    saida: bool = False,
    ler: Callable[[str], str | None] | None = None,
    rodar: Callable[[list[str]], tuple[int, str]] | None = None,
) -> bool:
    from hefesto_dualsense4unix.core.system_check import (
        escolha_configurada_do_wireplumber,
    )
    from hefesto_dualsense4unix.integrations.fontes_de_captura import so_hex

    rabo = so_hex(uniq)[-6:]
    if len(rabo) < 6 or not novo:
        return False
    papel = "sink" if saida else "source"
    chave_da_vez = (f"{papel}:{prefixo}", rabo)
    with _TRAVA_DA_PASSAGEM:
        if chave_da_vez in _ESCOLHAS_JA_PASSADAS:
            return False
        _ESCOLHAS_JA_PASSADAS.add(chave_da_vez)
    ler_a_escolha = ler or escolha_configurada_do_wireplumber
    try:
        gravada = ler_a_escolha(CHAVE_DA_SAIDA_GRAVADA if saida else CHAVE_DA_FONTE_GRAVADA)
    except Exception:
        return False
    if not gravada or gravada.strip().lower() != f"{prefixo}{rabo}":
        return False
    escrever = rodar or _rodar
    try:
        rc, _ = escrever(["pactl", f"set-default-{papel}", novo])
    except Exception:
        rc = -1
    logger.info(
        "escolha_gravada_passou_ao_nome_novo", papel=papel, para=novo, ok=rc == 0
    )
    return rc == 0


def fonte_gravada_agora() -> str | None:
    rc, saida = _rodar(["pw-metadata", "-n", "default", "0", CHAVE_DA_FONTE_GRAVADA])
    if rc == 0:
        achado = re.search(r'"name"\s*:\s*"([^"]+)"', saida)
        return achado.group(1) if achado else None
    from hefesto_dualsense4unix.core.system_check import fonte_configurada_do_wireplumber

    try:
        return fonte_configurada_do_wireplumber()
    except Exception:
        logger.warning("eleicao_mic_leitura_do_padrao_falhou", exc_info=True)
        return None


def passar_o_padrao_de_um_no_ao_outro(
    uniq: str,
    de: str,
    para: str,
    *,
    rodar: Callable[[list[str]], tuple[int, str]] | None = None,
) -> bool:
    if not de or not para or de == para or fonte_gravada_agora() != de:
        return False
    escrever = rodar or _rodar
    try:
        rc, _ = escrever(["pactl", "set-default-source", para])
    except Exception:
        rc = -1
    logger.info("escolha_do_padrao_passou_de_no", uniq=uniq, de=de, para=para, ok=rc == 0)
    return rc == 0


__all__ = [
    "CHAVE_DA_FONTE_GRAVADA",
    "CHAVE_DA_SAIDA_GRAVADA",
    "ESPERA_DO_CANAL_PASSOS",
    "ESPERA_DO_CANAL_PASSO_S",
    "TETO_DA_ELEICAO_S",
    "ConsultaIndisponivelError",
    "EleitorDeMicrofone",
    "ResultadoDaEleicao",
    "_script_conhece",
    "canal_publicado",
    "casamento_usb_agora",
    "consumir_quem_achou_o_canal",
    "dizer_no_ar",
    "esperar_o_canal",
    "esquecer_a_espera_de_quem_saiu",
    "esquecer_a_palavra",
    "fonte_ativa",
    "fonte_gravada_agora",
    "fonte_se_sustenta",
    "fontes_de_captura_agora",
    "ha_quem_espere_o_canal",
    "outra_captura_elegivel",
    "palavra_no_ar",
    "passar_a_escolha_gravada_ao_nome_novo",
    "passar_o_padrao_de_um_no_ao_outro",
    "pedir_canal",
    "recusa_de_quem_nao_elegeu",
    "registrar_dizedor_do_no_ar",
    "registrar_pedidor_de_canal",
    "uma_leitura_por_volta",
]
