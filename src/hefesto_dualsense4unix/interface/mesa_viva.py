#!/usr/bin/env python3
"""A MESA VIVA — do daemon do usuário até o desenho aprovado, sem GTK e sem escrever.

Este módulo é a metade que NÃO tem tela: ele lê o `daemon.state_full`, ordena a
mesa como o produto ordena, junta a cor do plástico e devolve (a) os itens de
mesa que o gerador do mockup sabe desenhar e (b) o pacote de valores que a ponte
escreve na página a cada tique.

TRÊS DISCIPLINAS, e as três nasceram de defeito medido nesta casa:

1. **A ORDEM DA TELA NÃO É A ORDEM DO IPC.** Medido no daemon do usuário em 29/08:
   `controllers[0]` é o primário e é o **jogador 2**; `controllers[1]` é o
   jogador 1. Desenhar por índice inverte os dois controles do usuário na primeira
   execução. Quem ordena é a mesma regra do produto
   (`status_actions._por_numero_de_identidade`: por `player_slot`, sem slot vai
   para o fim), e o número que se escreve é o de `actions/base.numero_do_controle`.

2. **A CHAVE DO CARD É O `uniq`, NÃO A POSIÇÃO.** O `index` muda quando um
   controle cai. Foi casando `keys` ordenadas com `conectados` crus por posição
   que o card do Controle 1 passou a mostrar o registro do Controle 2, em 25/08.

3. **O MAPA DE CANAIS É PORTÃO, E ELE RESPONDE POR TRANSPORTE.**
   `docs/data/mapa-controles.csv` é lido aqui, não decorado: nenhuma linha deste
   arquivo escreve "no rádio não tem cor" — a resposta vem do mapa. A tela não
   pode mostrar como ativo o que aquele transporte não entrega.

NADA AQUI ESCREVE. O único método de IPC que este módulo conhece é
`daemon.state_full`, e ele é leitura.
"""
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
    """O socket do daemon, perguntado a quem já é dono dele."""
    return str(xdg_paths.ipc_socket_path())


METODO = "daemon.state_full"


class DaemonMudo(Exception):
    """O daemon não respondeu. NÃO é o mesmo que mesa vazia."""

class _Caiu(Exception):
    """A conexão que já existia caiu (o daemon reiniciou): vale uma volta nova."""


class CanalDoEstado:
    """Um soquete que fica até o daemon, de um fio só; a conexão velha que cai reconecta uma vez."""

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
    """O `state_full` de agora (com as partes de `params`), ou :class:`DaemonMudo`.

    Os DOIS estados são diferentes e a tela os separa: daemon calado ("não sei
    quem está na mesa") e daemon vivo com mesa vazia ("sei, e não há ninguém").
    Sem `canal`, uma conexão só para esta pergunta.
    """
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
    """`{chave: (cabo_aciona, radio_aciona)}` do DualSense; vazio, com aviso no diário, se a
    instalação não trouxe o `mapa-controles.csv`."""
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
    """O mapa de canais, lido do disco na primeira consulta e nunca no import do módulo."""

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
    """"sim" | "parcial" | "não" | "" — o que AQUELE transporte entrega.

    `transporte` é o do `state_full` ("usb"/"bt"). Chave sem linha no mapa
    devolve "" — que é "o mapa não responde por isto", e não "sim".
    """
    par = MAPA.get(chave)
    if par is None:
        return ""
    return par[0] if str(transporte).lower() == "usb" else par[1]


def _via_do_transporte(transporte: object) -> str:
    """A PALAVRA DA TELA para o transporte — da dona da frase, nunca redigitada."""
    from hefesto_dualsense4unix.app.actions.home_actions import (
        palavra_do_transporte,
    )

    return palavra_do_transporte(transporte)


def _codigo_para_colorway() -> dict[str, tuple[str, str]]:
    """`{código de fábrica: (slug do desenho, nome)}` do mapa das cores."""
    from hefesto_dualsense4unix.integrations.cor_do_plastico import TABELA

    return {codigo: (cor.id, cor.nome) for codigo, cor in TABELA.items()}


CORES = _codigo_para_colorway()

COR_DESCONHECIDA = "Não sei"


class LeitorDeCor:
    """Pergunta a cor do plástico por endereço, nos DOIS transportes.

    Não é um caminho novo: é `integrations/cor_do_plastico.ler_identidade_pelo_cabo`,
    o mesmo leitor que a aba Configurações e o daemon chamam. Fica atrás desta
    classe por três razões medidas:

    * o pedido é um `SET_FEATURE` da família `0x80` — a mesma em que um par
      errado RESETA o aparelho —, então ele NÃO pode entrar num tique de 10 Hz;
      a trava do módulo confere o pedido byte a byte antes do `ioctl`;
    * quem decide a quem perguntar é o MAPA (`identidade.cor_do_aparelho`,
      coluna `aciona` do lado daquele transporte), não um `if` decorado. **A
      célula do rádio virou `sim` em 02/09/2026**: o `EIO` de 15/08 era a
      semente do NOSSO CRC, e com a semente de escrita `0x53` o controle do usuário
      no rádio devolveu o serial em 13,6 ms;
    * QUANDO perguntar de novo é da `AgendaDaPergunta`, o dono que o daemon
      também chama. **SUBSTITUÍDO em 22/09/2026** o *"uma vez por endereço por
      sessão basta"*: a resposta não muda, mas a FALHA não é resposta, e
      guardá-la como `None` apagou modelo e cor dos dois controles do usuário
      (A-FITA-PERDEU-O-MODELO-E-A-COR-01).

    O `leitor` injetado fala o contrato da fonte: `uniq -> IdentidadeDeFabrica`.

    **O MODELO FICA MESMO QUANDO A COR NÃO VEM** — 25/09/2026. A resposta traz
    o nome do modelo pelo PID (`IdentidadeDeFabrica.modelo`), e ele é lido do
    sysfs, sem byte nenhum ao aparelho: por isso chega até numa falha. Ele é
    guardado à parte da cor (`_modelos`) e `conhecidos` o entrega como uma cor
    SEM código, sem tom e sem desenho — só o nome. É o que faz um Edge com
    código fora do mapa, ou com a pergunta falhando, se chamar «DualSense
    Edge» e não «DualSense».
    """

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
        """`{uniq: cor}` do que a tela sabe — a cor lida, ou só o nome do modelo.

        A cor lida vence. Sem cor lida, quem tem o modelo guardado recebe
        `CorDoPlastico(codigo="", nome=<modelo>)`: sem `id`, o desenho fica no
        neutro, e o nome é o do aparelho. Quem não tem nem uma coisa nem outra
        segue `None` (ou ausente), e `mesa_do_estado` escreve o nome da família.
        """
        fora = dict(self._cache)
        for uniq, modelo in self._modelos.items():
            if fora.get(uniq) is None:
                fora[uniq] = CorDoPlastico(codigo="", nome=modelo)
        return fora

    def pendentes(self, entradas: list[dict[str, Any]]) -> list[str]:
        """Quem perguntar AGORA — e cada um devolvido fica em voo até `perguntar`."""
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
        """`pendentes` + uma thread por pergunta. É o que o tique chama."""
        from hefesto_dualsense4unix.interface.registro_dos_fios import registrar
        for uniq in self.pendentes(entradas):
            registrar(threading.Thread(target=self.perguntar, args=(uniq,), daemon=True,
                                       name=mascarar(f"cor-{uniq}"))).start()

    def perguntar(self, uniq: str) -> Any:
        """Bloqueia. Quem chama põe numa thread — nunca na do GTK."""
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
    """O `maquina.json` validado, relido SÓ quando o arquivo muda (inode, mtime, tamanho).

    A mesa é montada a 10 Hz por três pilotos; um `stat` por volta é o que se
    paga, e a leitura inteira só acontece depois de um gesto do usuário.
    """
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
    """O `ControleDeclarado` deste controle, ou `None` quando nada foi declarado."""
    from hefesto_dualsense4unix.utils.maquina import chave_do_controle

    chave = chave_do_controle(uniq)
    if chave is None:
        return None
    base = declaracao if declaracao is not None else _declaracao_do_disco()
    return (getattr(base, "controles", None) or {}).get(chave)


def cor_declarada(uniq: str, declaracao: Any = None) -> CorDoPlastico | None:
    """A cor do plástico que o usuário declarou para este controle (`controles.cor`).

    É o fio que faltava: o campo existia no `maquina.json` e nenhuma tela o lia.
    Vale onde o aparelho não responde a cor (o rádio, o controle de outra marca),
    e a cor LIDA do aparelho vence sempre: ver :func:`mesa_do_estado`. Nome que o
    mapa não conhece (o campo «Outra») não pinta nada: `None`.
    """
    from hefesto_dualsense4unix.integrations.cor_do_plastico import cor_do_nome

    declarado = _declarado(uniq, declaracao)
    nome = getattr(declarado, "cor", None)
    return cor_do_nome(nome) if isinstance(nome, str) and nome.strip() else None


def familia_dos_botoes(uniq: str, declaracao: Any = None) -> str:
    """`"xbox"`, `"nintendo"` ou `""` (o desenho do DualSense) para este controle.

    O que o usuário declarou manda: `controles.botoes` (só o desenho da tela) vence o
    `controles.modo` (a chave física do controle). Sem nenhum dos dois, `""`.
    """
    declarado = _declarado(uniq, declaracao)
    botoes = getattr(declarado, "botoes", None)
    if botoes in LETRAS_DA_FACE:
        return str(botoes)
    return FAMILIA_DO_MODO.get(str(getattr(declarado, "modo", None) or ""), "")


def _por_numero_de_identidade(conectados: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A MESMA regra do produto (`status_actions._por_numero_de_identidade`)."""

    def chave(entrada: dict[str, Any]) -> tuple[int, int]:
        slot = entrada.get("player_slot")
        if isinstance(slot, int) and not isinstance(slot, bool):
            return (0, slot)
        return (1, 0)

    return sorted(conectados, key=chave)


def _quantos_lugares() -> int:
    """Quantos cartões o desenho tem. O dono é `pacotes.TODOS_OS_LUGARES`."""
    from hefesto_dualsense4unix.interface.pacotes import TODOS_OS_LUGARES

    return len(TODOS_OS_LUGARES)


def _lugares_da_mesa(numeros: list[int]) -> list[str]:
    """O `pref` de cada um — e ele SEGUE O NÚMERO, não a ordem da lista.

    APARELHO-NAO-SE-CONTRADIZ-01, PARTE 2. Decisão, 20/09/2026:
    **«Curar — renomear junto com mover»**.

    **O QUE FOI MEDIDO**, lido pela ponte JS no WebKit vivo, a 400 ms, com o
    daemon e os quatro controles no ensaio:

    ======================  =================================  ================
    ..                      ``23:56:17.998``                   ``23:56:19.604``
    ======================  =================================  ================
    cartão ``p3``           **«Player 4»** Galactic Purple     «Player 3» …
    chip da fita            **«P4 • Galactic Purple»**         «P3 • …»
    ======================  =================================  ================

    Por **1,6 segundo** o endereço do cartão e o texto dentro dele se
    contradiziam — medido duas vezes na mesma noite, 1,60 s e 1,61 s. A tela
    REPOSICIONAVA antes de RENOMEAR, e o vão era interno à tela: a mesma
    leitura do daemon dava as duas respostas.

    **A CAUSA é de forma.** O ``pref`` era a POSIÇÃO na lista — que
    compacta no instante em que alguém sai — e o ``jogador`` é o
    ``player_slot``, que é do daemon e leva um batimento para se refazer. Dois
    donos para o mesmo fato, em cadências diferentes.

    **A CURA É A POSIÇÃO CEDER, e não o número.** Quem manda no número é o
    daemon (``actions/base.numero_do_controle``, fonte única desde a COR-01):
    deixar a tela compactar o número por conta própria seria duas verdades
    sobre qual é o Player 3 — o defeito que aquela função existe para matar. O
    cartão fica onde está até o daemon renomear, e aí ele move e renomeia no
    mesmo tique. É literalmente a decisão de produto.

    **DOIS CASOS CAEM FORA, e os dois voltam à contagem por posição:** número
    acima do último cartão (um externo na mesa empurra os DualSense para
    cima — ver ``_external_present_ranks_locked``) e número repetido (só
    possível por daemon velho, sem ``player_slot``, em que
    ``numero_do_controle`` cai na posição). Em qualquer dos dois a mesa inteira
    volta a contar 1..N, que é o comportamento anterior a esta sprint.
    """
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
    """Os itens de mesa que `monta`/`aba02` sabem desenhar, na ordem da tela.

    `declaracao` é o `maquina.json` já lido (os testes); sem o documento, o disco, relido
    só quando o arquivo muda. A cor e a família dos botões que o usuário declarou saem
    daqui para as dez abas de uma vez: é a mesa que todas leem.
    """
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
        if cor is None or not getattr(cor, "codigo", ""):  # (noqa-acento)
            cor = cor_declarada(uniq, declaracao) or cor
        slug, nome = "", MODELO_GENERICO
        if cor is not None:
            de_fabrica = str(getattr(cor, "codigo", "") or "")  # (noqa-acento)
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
    """O cabeçalho: `("● N controles: ", "X USB · Y BT")`.

    Devolve as duas metades porque o desenho as separa (a segunda é `<b>`), e
    porque escrever a frase inteira num `textContent` apagaria o `<b>`.

    A FRASE FICA EM `USB`/`BT` POR GRAMÁTICA — decisão de 06/09/2026. A
    palavra que nomeia UM controle virou `cabo`/`rádio` (D-05), e a contagem
    não acompanha porque *"2 cabo · 0 rádio"* não é português. Ver
    `docs/A-LINGUA-DESTA-CASA-…`, §1: esta é a única exceção declarada.

    **QUEM CONTA LÊ O TRANSPORTE, NUNCA A PALAVRA** — ONDA4-S10, 06/09/2026.
    Esta linha somava `c["via"] == "USB"`, e assim a conta ficava presa à
    palavra: o dia em que a `via` passasse a dizer `cabo`, a tela mostraria
    `● 2 controles: 0 USB · 2 BT` com os dois no cabo — o número errado, sem
    erro, sem log e sem uma linha vermelha. `transporte` é a chave CRUA do
    daemon que `mesa_do_estado` já publica ao lado da palavra; contar pela chave
    é o que faz a palavra poder mudar sem que uma única conta se mexa.
    """
    n = len(mesa)
    usb = sum(1 for c in mesa if str(c.get("transporte") or "").strip().lower() == "usb")
    bt = n - usb
    palavra = "controle" if n == 1 else "controles"
    return (f"● {n} {palavra}: ", frase_dos_transportes(usb, bt))


def frase_dos_transportes(usb: int, bt: int) -> str:
    """`1 BT` · `2 USB` · `2 USB · 1 BT` — o transporte VAZIO não aparece."""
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
    """O `style` da barrinha de um eixo — a mesma gramática do desenho."""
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
    """O valor cru de um eixo de analógico. Repouso é 128; **ausência é `None`**.

    DEFEITO MEDIDO E CURADO EM 29/08/2026. Estas quatro linhas eram
    `int(inputs.get(nome) or 128)`, e `0 or 128` é `128`: o zero — que num
    analógico é o EXTREMO, o talo à esquerda ou para cima — virava o CENTRO.
    Erro de 128 unidades, o máximo possível, e exatamente no fim do curso.

    Medido antes da cura, alimentando esta função pela faixa inteira:
    `0 → 128` (MENTIU), `1 → 1`, `64 → 64`, `128 → 128`, `255 → 255`. Só o zero
    mentia, e mentia sozinho. O zero é alcançável no ensaio: o `absinfo` dos
    dois DualSense dá `ABS_X/ABS_Y/ABS_RX/ABS_RY min=0 max=255`, e
    `core/evdev_reader.py` já escreve que "num stick o mínimo é um EXTREMO".

    É REGRESSÃO SÓ DAQUI: o produto em uso há meses faz
    `int(inputs.get("lx", 128))` (`interface/cartao_do_controle.py`), a forma com
    default, imune ao falsy. Os outros `or` deste arquivo NÃO têm o defeito —
    `l2_raw`/`r2_raw` caem em `or 0`, e ali o zero É o repouso.
    """
    valor = inputs.get(nome)
    return 128 if valor is None else int(valor)


def selo_do_mic(mudo: bool, sabemos: bool) -> str:
    """O selo do microfone no card: `MUDO`, `ATIVO`, ou `—` quando não se leu.

    UM DONO PARA OS DOIS PINTORES (auditoria de 02/09/2026). O mesmo ternário
    vivia escrito duas vezes — em `pacotes/a02_controles.py` e no
    `Janela._pacote_do_card` do piloto antigo da 02 (aposentado em 29/11/2026). O commit da
    MIC-DA-MESA-ELEICAO-01 diz com todas as letras que *"curar só um deixaria
    as duas versões vivas, que é o defeito que a regra da casa existe para
    matar"* — e curou os dois. O que ficou aberto é o outro lado da mesma
    regra: **guardou um só**. A régua do segundo pintor era
    `inspect.getsource` + `assert '<literal>' in fonte`, que mede o TEXTO:
    medido em 02/09, trocar `mic_sabemos` por `True` deixa o controle caído
    voltando a pintar ATIVO com a régua VERDE.

    Com uma função só, a régua passa a ser sobre COMPORTAMENTO, e vale para os
    dois pintores de uma vez.

    O terceiro estado não é enfeite: `mic_sabemos` é falso quando o
    `state_full` não trouxe a chave `audio` — o byte é atributo de INSTÂNCIA do
    handle, e o handle novo do hotplug-out ainda não leu nada. Num contrato em
    que aceso = "estou no ar", pintar ATIVO ali é o controle que acabou de cair
    anunciando que está capturando, na frente de quatro pessoas.
    """
    if not sabemos:
        return SEM_LEITOR
    return DESLIGADO if mudo else ATIVO


ATIVO = "ATIVO"
DESLIGADO = "DESLIGADO"
MUDO_PELO_VOLUME = "MUDO"


def selo_do_alto_falante(mudo: bool, sabemos: bool, sem_volume: bool = False) -> str:
    """O selo do alto-falante: `DESLIGADO`, `MUDO`, `ATIVO`, ou `—` quando não se leu.

    D-2811-A-PILULA-DIZ-MUDO-NO-VOLUME-ZERO. `mudo` é o do firmware e vence: `DESLIGADO`.
    Com o firmware aceso e o volume em 0 (`sem_volume`) nada sai do controle e o selo diz
    `MUDO`. A rota não entra (D-2409-A-PILULA-FALA-DO-CANAL): o selo fala do canal.
    """
    if not sabemos:
        return SEM_LEITOR
    if mudo:
        return DESLIGADO
    return MUDO_PELO_VOLUME if sem_volume else ATIVO


def alto_falante_calado(selo: str) -> bool:
    """O selo é um dos dois cinzas, o do firmware ou o do volume em 0: o glifo vai cortado."""
    return selo in (DESLIGADO, MUDO_PELO_VOLUME)



BOTAO_MIC_RETORNO = "retorno"

NINGUEM_TE_OUVE = ""

LIMITE_DA_LINHA_DE_QUEM_OUVE = 46


def frase_de_quem_te_ouve(ouvintes: object) -> str:
    """Quem está com o microfone deste controle aberto, em uma linha."""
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
    """O que o card LÊ de UM `entry` do IPC: o dono desses fatos.

    Bateria, botões, gatilhos, analógicos, giroscópio, acelerômetro e volume do
    alto-falante saem daqui e de mais lugar nenhum: `pacotes/a02_controles.pacote`
    (a tela do produto) pergunta a esta função (o piloto antigo da 02, aposentado
    em 29/11/2026, era a segunda tela que perguntava), e a leitura de cada fato é a dos leitores do cartão
    (`cartao_do_controle`), a mesma de antes de a tela virar página. O que o
    pacote compõe sozinho e não passa por aqui: o selo do microfone pelas quatro
    faces, os dois dedos do touchpad e a cor.
    """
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
