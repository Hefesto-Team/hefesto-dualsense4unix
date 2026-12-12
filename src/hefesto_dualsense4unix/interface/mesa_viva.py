#!/usr/bin/env python3
from __future__ import annotations

import csv
import io
import json
import socket
import threading
from collections.abc import Iterator, MutableMapping
from typing import Any

from hefesto_dualsense4unix.app.actions.base import numero_do_controle
from hefesto_dualsense4unix.app.mesa import controles_conectados
from hefesto_dualsense4unix.core.formas_do_endereco import mascarar
from hefesto_dualsense4unix.core.modos import nomes_do_cartao
from hefesto_dualsense4unix.core.speaker_scale import percentual_do_volume
from hefesto_dualsense4unix.integrations.cor_do_plastico import (
    MODELO_GENERICO,
    AgendaDaPergunta,
    CorDoPlastico,
    IdentidadeDeFabrica,
    nome_do_aparelho,
)
from hefesto_dualsense4unix.integrations.virtual_pad import MODOS as MODOS_DO_PAD
from hefesto_dualsense4unix.utils import xdg_paths
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.repo_files import ler_arquivo_do_repo

logger = get_logger(__name__)


def socket_do_daemon() -> str:
    return str(xdg_paths.ipc_socket_path())


METODO = "daemon.state_full"


class DaemonMudo(Exception):
    ...

class _Caiu(Exception):
    ...


class CanalDoEstado:
    def __init__(self, *, timeout: float = 2.0) -> None:
        self._timeout = timeout
        self._sock: socket.socket | None = None
        self._id = 0

    def pedir(self, metodo: str, params: dict[str, Any] | None = None, *,
              timeout: float | None = None) -> Any:
        for _volta in range(2):
            nova = self._sock is None
            try:
                return self._viagem(metodo, params, timeout or self._timeout)
            except _Caiu as erro:
                self.fechar()
                if nova:
                    raise DaemonMudo(str(erro)) from erro
            except DaemonMudo:
                self.fechar()
                raise
        raise DaemonMudo("o daemon caiu duas vezes seguidas")

    def _viagem(self, metodo: str, params: dict[str, Any] | None, timeout: float) -> Any:
        if self._sock is None:
            try:
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                sock.settimeout(timeout)
                sock.connect(socket_do_daemon())
            except OSError as erro:
                raise DaemonMudo(str(erro)) from erro
            self._sock = sock
        self._sock.settimeout(timeout)
        self._id += 1
        pedido = {"jsonrpc": "2.0", "id": self._id, "method": metodo, "params": dict(params or {})}
        buf = b""
        try:
            self._sock.sendall((json.dumps(pedido) + "\n").encode())
            while not buf.endswith(b"\n"):
                pedaco = self._sock.recv(65536)
                if not pedaco:
                    raise _Caiu("o daemon fechou a conexão")
                buf += pedaco
        except TimeoutError as erro:
            raise DaemonMudo(f"sem resposta em {timeout} s") from erro
        except OSError as erro:
            raise _Caiu(str(erro)) from erro
        try:
            resposta = json.loads(buf.decode())
        except ValueError as erro:
            raise DaemonMudo(f"resposta ilegível: {erro}") from erro
        if resposta.get("id") != self._id:
            raise DaemonMudo(f"resposta de outro pedido: {resposta.get('id')}")
        if "result" not in resposta:
            raise DaemonMudo(str(resposta.get("error")))
        return resposta["result"]

    def fechar(self) -> None:
        sock, self._sock = self._sock, None
        if sock is not None:
            sock.close()


def estado_do_daemon(*, timeout: float = 2.0, params: dict[str, Any] | None = None,
                     canal: CanalDoEstado | None = None) -> dict[str, Any]:
    if canal is not None:
        resultado: dict[str, Any] = canal.pedir(METODO, params, timeout=timeout)
        return resultado
    avulso = CanalDoEstado(timeout=timeout)
    try:
        resultado = avulso.pedir(METODO, params)
    finally:
        avulso.fechar()
    return resultado


def _carregar_mapa() -> dict[str, tuple[str, str]]:
    fora: dict[str, tuple[str, str]] = {}
    texto = ler_arquivo_do_repo("docs/data/mapa-controles.csv")
    if texto is None:
        logger.warning("mapa_de_canais_ausente", arquivo="docs/data/mapa-controles.csv")
        return fora
    for linha in csv.DictReader(io.StringIO(texto)):
        if (linha.get("controle") or "").strip().lower() != "dualsense":
            continue
        fora[(linha.get("chave") or "").strip()] = (
            (linha.get("cabo_aciona") or "").strip(),
            (linha.get("radio_aciona") or "").strip(),
        )
    return fora


class _MapaDeCanais(MutableMapping[str, tuple[str, str]]):
    def __init__(self) -> None:
        self._lidos: dict[str, tuple[str, str]] | None = None

    def _dados(self) -> dict[str, tuple[str, str]]:
        if self._lidos is None:
            self._lidos = _carregar_mapa()
        return self._lidos

    def __getitem__(self, chave: str) -> tuple[str, str]:
        return self._dados()[chave]

    def __setitem__(self, chave: str, valor: tuple[str, str]) -> None:
        self._dados()[chave] = valor

    def __delitem__(self, chave: str) -> None:
        del self._dados()[chave]

    def __iter__(self) -> Iterator[str]:
        return iter(self._dados())

    def __len__(self) -> int:
        return len(self._dados())


MAPA = _MapaDeCanais()


def aciona(chave: str, transporte: str) -> str:
    par = MAPA.get(chave)
    if par is None:
        return ""
    return par[0] if str(transporte).lower() == "usb" else par[1]


def _via_do_transporte(transporte: object) -> str:
    from hefesto_dualsense4unix.app.actions.home_actions import (
        palavra_do_transporte,
    )

    return palavra_do_transporte(transporte)


def _codigo_para_colorway() -> dict[str, tuple[str, str]]:
    from hefesto_dualsense4unix.integrations.cor_do_plastico import TABELA

    return {codigo: (cor.id, cor.nome) for codigo, cor in TABELA.items()}


CORES = _codigo_para_colorway()

COR_DESCONHECIDA = "Não sei"


class LeitorDeCor:
    def __init__(
        self,
        *,
        ligado: bool = True,
        leitor: Any = None,
        agenda: AgendaDaPergunta | None = None,
    ) -> None:
        self.ligado = ligado
        self._leitor = leitor
        self._agenda = agenda if agenda is not None else AgendaDaPergunta()
        self._cache: dict[str, Any] = {}
        self._modelos: dict[str, str] = {}

    def conhecidos(self) -> dict[str, Any]:
        fora = dict(self._cache)
        for uniq, modelo in self._modelos.items():
            if fora.get(uniq) is None:
                fora[uniq] = CorDoPlastico(codigo="", nome=modelo)
        return fora

    def pendentes(self, entradas: list[dict[str, Any]]) -> list[str]:
        fora = []
        for entrada in entradas:
            uniq = str(entrada.get("uniq") or "")
            if not uniq:
                continue
            transporte = str(entrada.get("transport") or "")
            if aciona("identidade.cor_do_aparelho", transporte) != "sim":
                self._cache.setdefault(uniq, None)
                self._agenda.fechar(uniq)
                continue
            if self._agenda.reservar(uniq):
                fora.append(uniq)
        return fora

    def disparar(self, entradas: list[dict[str, Any]]) -> None:
        from hefesto_dualsense4unix.interface.registro_dos_fios import registrar
        for uniq in self.pendentes(entradas):
            registrar(threading.Thread(target=self.perguntar, args=(uniq,), daemon=True,
                                       name=mascarar(f"cor-{uniq}"))).start()

    def perguntar(self, uniq: str) -> Any:
        if not self.ligado:
            self._cache[uniq] = None
            self._agenda.registrar(
                uniq, IdentidadeDeFabrica(nao_pode=True, motivo="a leitura está desligada")
            )
            return None
        leitor = self._leitor
        if leitor is None:
            from hefesto_dualsense4unix.integrations.cor_do_plastico import (
                ler_identidade_pelo_cabo,
            )

            leitor = ler_identidade_pelo_cabo
        achado = IdentidadeDeFabrica(motivo="o leitor não devolveu")
        try:
            achado = leitor(uniq)
        except Exception as erro:
            achado = IdentidadeDeFabrica(motivo=f"o leitor levantou {type(erro).__name__}")
        finally:
            if achado.definitiva:
                self._cache[uniq] = achado.cor
            modelo = getattr(achado, "modelo", None)
            if isinstance(modelo, str) and modelo:
                self._modelos[uniq] = modelo
            self._agenda.registrar(uniq, achado)
        return achado.cor

    def esquecer_ausentes(self, vivos: set[str]) -> None:
        for uniq in list(self._cache):
            if uniq not in vivos:
                del self._cache[uniq]
        for uniq in list(self._modelos):
            if uniq not in vivos:
                del self._modelos[uniq]
        self._agenda.esquecer_ausentes(vivos)


NOME_DA_MASCARA = nomes_do_cartao(MODOS_DO_PAD)


LETRAS_DA_FACE: dict[str, dict[str, str]] = {
    "xbox": {"cross": "A", "circle": "B", "square": "X", "triangle": "Y"},
    "nintendo": {"cross": "B", "circle": "A", "square": "Y", "triangle": "X"},
}

FAMILIA_DO_MODO: dict[str, str] = {"xinput": "xbox", "switch": "nintendo"}

_DECLARACAO_DO_DISCO: tuple[tuple[int, int, int] | None, Any] | None = None


def _declaracao_do_disco() -> Any:
    global _DECLARACAO_DO_DISCO
    from hefesto_dualsense4unix.utils.maquina import (
        MaquinaConfig,
        caminho_da_maquina,
        carregar_maquina,
    )

    try:
        st = caminho_da_maquina().stat()
        selo: tuple[int, int, int] | None = (st.st_ino, st.st_mtime_ns, st.st_size)
    except OSError:
        selo = None
    if _DECLARACAO_DO_DISCO is None or _DECLARACAO_DO_DISCO[0] != selo:
        _DECLARACAO_DO_DISCO = (selo, carregar_maquina() if selo else MaquinaConfig())
    return _DECLARACAO_DO_DISCO[1]


def _declarado(uniq: str, declaracao: Any = None) -> Any:
    from hefesto_dualsense4unix.utils.maquina import chave_do_controle

    chave = chave_do_controle(uniq)
    if chave is None:
        return None
    base = declaracao if declaracao is not None else _declaracao_do_disco()
    return (getattr(base, "controles", None) or {}).get(chave)


def cor_declarada(uniq: str, declaracao: Any = None) -> CorDoPlastico | None:
    from hefesto_dualsense4unix.integrations.cor_do_plastico import cor_do_nome

    declarado = _declarado(uniq, declaracao)
    nome = getattr(declarado, "cor", None)
    return cor_do_nome(nome) if isinstance(nome, str) and nome.strip() else None


def familia_dos_botoes(uniq: str, declaracao: Any = None) -> str:
    declarado = _declarado(uniq, declaracao)
    botoes = getattr(declarado, "botoes", None)
    if botoes in LETRAS_DA_FACE:
        return str(botoes)
    return FAMILIA_DO_MODO.get(str(getattr(declarado, "modo", None) or ""), "")


def _por_numero_de_identidade(conectados: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def chave(entrada: dict[str, Any]) -> tuple[int, int]:
        slot = entrada.get("player_slot")
        if isinstance(slot, int) and not isinstance(slot, bool):
            return (0, slot)
        return (1, 0)

    return sorted(conectados, key=chave)


def _quantos_lugares() -> int:
    from hefesto_dualsense4unix.interface.pacotes import TODOS_OS_LUGARES

    return len(TODOS_OS_LUGARES)


def _lugares_da_mesa(numeros: list[int]) -> list[str]:
    teto = _quantos_lugares()
    cabem = all(1 <= n <= teto for n in numeros)
    if cabem and len(set(numeros)) == len(numeros):
        return [f"p{n}" for n in numeros]
    return [f"p{posicao}" for posicao, _ in enumerate(numeros, start=1)]


def mesa_do_estado(
    state: dict[str, Any],
    cores: dict[str, Any],
    *,
    alvo: str | None = None,
    declaracao: Any = None,
) -> list[dict[str, Any]]:
    conectados = _por_numero_de_identidade(controles_conectados(state))
    emulacao = state.get("gamepad_emulation") or {}
    sabor = str(emulacao.get("flavor") or "")
    mascara = NOME_DA_MASCARA.get(sabor, sabor or "—")
    por_aparelho = emulacao.get("por_aparelho") or {}

    numeros = [numero_do_controle(entrada) for entrada in conectados]
    prefs = _lugares_da_mesa(numeros)
    fora: list[dict[str, Any]] = []
    for posicao, entrada in enumerate(conectados, start=1):
        uniq = str(entrada.get("uniq") or "")
        transporte = str(entrada.get("transport") or "").lower()
        cor = cores.get(uniq)
        if cor is None or not getattr(cor, "codigo", ""):
            cor = cor_declarada(uniq, declaracao) or cor
        slug, nome = "", MODELO_GENERICO
        if cor is not None:
            de_fabrica = str(getattr(cor, "codigo", "") or "")
            slug, nome = CORES.get(de_fabrica, (str(getattr(cor, "id", "") or ""), ""))
            nome = nome or nome_do_aparelho(cor)
        declarado = entrada.get("nome_declarado")
        fora.append(
            {
                **({"nome_declarado": declarado.strip()}
                   if isinstance(declarado, str) and declarado.strip() else {}),
                "pref": prefs[posicao - 1],
                "uniq": uniq,
                "jogador": numeros[posicao - 1],
                "cor": slug,
                "nome": nome,
                "botoes": familia_dos_botoes(uniq, declaracao),
                "via": _via_do_transporte(transporte),
                "transporte": transporte,
                "alvo": (uniq == alvo) if alvo else (posicao == 1),
                "mascara": NOME_DA_MASCARA.get(
                    str(por_aparelho.get(uniq) or ""),
                    str(por_aparelho.get(uniq) or "") or mascara),
            }
        )
    return fora


def texto_da_contagem(mesa: list[dict[str, Any]]) -> tuple[str, str]:
    n = len(mesa)
    usb = sum(1 for c in mesa if str(c.get("transporte") or "").strip().lower() == "usb")
    bt = n - usb
    palavra = "controle" if n == 1 else "controles"
    return (f"● {n} {palavra}: ", frase_dos_transportes(usb, bt))


def frase_dos_transportes(usb: int, bt: int) -> str:
    pedacos = []
    if usb:
        pedacos.append(f"{usb} USB")
    if bt:
        pedacos.append(f"{bt} BT")
    return " · ".join(pedacos)


from hefesto_dualsense4unix.interface.cartao_do_controle import (  # noqa: E402
    LIMIAR_DO_GATILHO,
    accel_do_inputs,
    gyro_do_inputs,
    speaker_do_entry,
)
from hefesto_dualsense4unix.interface.sensores import (  # noqa: E402
    ESCALA_GYRO_GRAUS_S,
    texto_eixo,
)

PISO_DA_ONDA = 16
QUADROS_DA_ONDA = 14

TRADUZ_GLIFO = {"create": "share"}

SEM_LEITOR = "—"


def _barra_bipolar(valor: float | None, escala: float) -> dict[str, str]:
    if valor is None:
        return {"left": "50%", "width": "0%", "background": "var(--border-forte)"}
    fracao = max(-1.0, min(1.0, float(valor) / escala))
    largura = abs(fracao) * 50.0
    esquerda = 50.0 + (fracao * 50.0 if fracao < 0 else 0.0)
    cor = "var(--border-forte)" if abs(fracao) < 0.01 else (
        "var(--green)" if fracao > 0 else "var(--red)"
    )
    return {
        "left": f"{esquerda:.1f}%",
        "width": f"{max(largura, 0.4):.1f}%",
        "background": cor,
    }


def _eixo_do_analogico(inputs: dict[str, Any], nome: str) -> int:
    valor = inputs.get(nome)
    return 128 if valor is None else int(valor)


def selo_do_mic(mudo: bool, sabemos: bool) -> str:
    if not sabemos:
        return SEM_LEITOR
    return DESLIGADO if mudo else ATIVO


ATIVO = "ATIVO"
DESLIGADO = "DESLIGADO"
MUDO_PELO_VOLUME = "MUDO"


def selo_do_alto_falante(mudo: bool, sabemos: bool, sem_volume: bool = False) -> str:
    if not sabemos:
        return SEM_LEITOR
    if mudo:
        return DESLIGADO
    return MUDO_PELO_VOLUME if sem_volume else ATIVO


def alto_falante_calado(selo: str) -> bool:
    return selo in (DESLIGADO, MUDO_PELO_VOLUME)



BOTAO_MIC_RETORNO = "retorno"

NINGUEM_TE_OUVE = ""

LIMITE_DA_LINHA_DE_QUEM_OUVE = 46


def frase_de_quem_te_ouve(ouvintes: object) -> str:
    if not isinstance(ouvintes, (list, tuple)):
        return ""
    nomes = [t for t in (str(x).strip() for x in ouvintes) if t]
    if not nomes:
        return NINGUEM_TE_OUVE
    if len(nomes) == 1:
        frase = f"{nomes[0]} está te ouvindo."
    else:
        frase = f"{' e '.join((', '.join(nomes[:-1]), nomes[-1]))} estão te ouvindo."
    if len(frase) <= LIMITE_DA_LINHA_DE_QUEM_OUVE:
        return frase
    if len(nomes) == 1:
        return "Um programa está te ouvindo."
    return f"{len(nomes)} programas estão te ouvindo."


def estado_do_card(
    entrada: dict[str, Any],
    *,
    mic: Any = None,
    mic_vol: int | None = None,
    rota_nada: bool | None = None,
    onda_mic: list[int] | None = None,
) -> dict[str, Any]:
    lido = entrada.get("inputs")
    inputs: dict[str, Any] = lido if isinstance(lido, dict) else {}
    transporte = str(entrada.get("transport") or "").lower()

    bateria = entrada.get("battery_pct")
    bateria = bateria if isinstance(bateria, int) and not isinstance(bateria, bool) else None

    apertados = {TRADUZ_GLIFO.get(str(nome), str(nome)) for nome in inputs.get("buttons") or []}
    l2 = int(inputs.get("l2_raw") or 0)
    r2 = int(inputs.get("r2_raw") or 0)
    apertados -= {"l2", "r2"}
    if l2 >= LIMIAR_DO_GATILHO:
        apertados.add("l2")
    if r2 >= LIMIAR_DO_GATILHO:
        apertados.add("r2")

    toque = inputs.get("touchpad") or {}
    largura = float(toque.get("width") or 1920) or 1920
    altura = float(toque.get("height") or 1080) or 1080
    touch = (
        round(float(toque.get("x") or 0) / largura * 100, 1),
        round(float(toque.get("y") or 0) / altura * 100, 1),
    )
    tocando = bool(toque.get("touching"))

    giro_lido = (
        gyro_do_inputs(inputs) if aciona("movimento.giroscopio", transporte) != "não" else None
    )
    accel_lido = accel_do_inputs(inputs)
    giro_linhas = []
    for indice, eixo in enumerate(("x", "y", "z")):
        valor = giro_lido[indice] if giro_lido is not None else None
        estilo = _barra_bipolar(valor, ESCALA_GYRO_GRAUS_S)
        giro_linhas.append(
            (
                eixo.upper(),
                texto_eixo(valor) if valor is not None else SEM_LEITOR,
                ";".join(f"{k}:{v}" for k, v in estilo.items()),
            )
        )

    audio = entrada.get("audio") or {}
    mic_sabemos = isinstance(audio.get("mic_mudo"), bool)
    mic_mudo = bool(audio.get("mic_mudo"))
    mic_posse = audio.get("mic_mudo_desejado") is not None
    onda = list(onda_mic or [])
    if len(onda) < QUADROS_DA_ONDA:
        onda = [PISO_DA_ONDA] * (QUADROS_DA_ONDA - len(onda)) + onda

    alto = speaker_do_entry(entrada)
    alto_pct = percentual_do_volume(alto[0]) if alto is not None else None
    if aciona("audio.alto_falante", transporte) == "não":
        alto_pct = None
    alto_mudo = bool(alto and alto[1])
    alto_pode = alto_pct is not None

    return {
        "bat": bateria if bateria is not None else 0,
        "glifos_on": apertados,
        "l2": l2,
        "r2": r2,
        "touch": touch,
        "tocando": tocando,
        "sticks": (
            _eixo_do_analogico(inputs, "lx"),
            _eixo_do_analogico(inputs, "ly"),
            _eixo_do_analogico(inputs, "rx"),
            _eixo_do_analogico(inputs, "ry"),
        ),
        "giro": giro_linhas,
        "giro_lido": giro_lido,
        "accel_lido": accel_lido,
        "mic_v": onda[-QUADROS_DA_ONDA:],
        "mic_mudo": mic_mudo,
        "mic_sabemos": mic_sabemos,
        "mic_posse": mic_posse,
        "alto_mudo": alto_mudo,
        "alto_pode": alto_pode,
        "mic_vol": mic_vol if mic_vol is not None else 0,
        "alto_v": [alto_pct if alto_pct is not None else 0] + [PISO_DA_ONDA] * (QUADROS_DA_ONDA - 1),
        "rota_nada": bool(rota_nada),
        "alto_pct": alto_pct,
    }
