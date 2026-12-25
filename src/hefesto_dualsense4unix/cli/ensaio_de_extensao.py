from __future__ import annotations

import asyncio
import contextlib
import itertools
import json
import os
import re
import signal
import socket as rede
import tempfile
import time
from collections import deque
from collections.abc import Iterator
from html import unescape
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import typer

from hefesto_dualsense4unix.cli.cmd_mod import _dizer, _recusar_com, app
from hefesto_dualsense4unix.utils.prazo import no_prazo


@contextlib.contextmanager
def _lar_provisorio() -> Iterator[None]:
    from hefesto_dualsense4unix.utils.xdg_paths import FAKE_ENV_VAR, IPC_SOCKET_ENV_VAR

    with tempfile.TemporaryDirectory(prefix="hm-") as pasta:
        trocas = {"HOME": pasta, FAKE_ENV_VAR: "1",
                  IPC_SOCKET_ENV_VAR: f"ensaio-{os.getpid()}.sock",
                  **{nome: os.path.join(pasta, nome.lower()) for nome in (
                      "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME",
                      "XDG_RUNTIME_DIR")}}
        antes = {nome: os.environ.get(nome) for nome in trocas}
        os.environ.update(trocas)
        try:
            yield
        finally:
            for nome, valor in antes.items():
                if valor is None:
                    os.environ.pop(nome, None)
                else:
                    os.environ[nome] = valor


def _por_no_lar(manifesto: Any, pasta: Path, *, ligada: bool) -> Any:
    from hefesto_dualsense4unix.mods.instalador import Entrada, Lugares, gravar_registro

    lg = Lugares.do_xdg()
    lg.codigo.mkdir(parents=True, exist_ok=True)
    (lg.codigo / manifesto.id).symlink_to(pasta.resolve(), target_is_directory=True)
    entrada = Entrada(id=manifesto.id, nome=manifesto.nome, versao=manifesto.versao, origem="local",
                      endereco=str(pasta.resolve()), permissoes_aceitas=list(manifesto.permissoes),
                      ligada=ligada)
    gravar_registro(lg.registro, {manifesto.id: entrada})
    return entrada


def _o_manifesto_da_pasta(pasta: Path) -> Any:
    from hefesto_dualsense4unix.mods.manifesto import ManifestoRecusadoError, ler_manifesto

    try:
        return ler_manifesto(pasta)
    except ManifestoRecusadoError as exc:
        raise _recusar_com(exc.frase) from exc


def _a_janela_da_pasta(manifesto: Any, pasta: Path, aba: str) -> str:
    from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as tela
    from hefesto_dualsense4unix.mods import tema
    from hefesto_dualsense4unix.mods.instalador import Lugares

    with _lar_provisorio():
        entrada = _por_no_lar(manifesto, pasta, ligada=False)
        nota = tema.css_da_extensao(manifesto, Lugares.do_xdg()).recusa_curta
        tela._MEXIDA.limpar()
        tela._MEXIDA.aba = aba
        try:
            tela._montar_a_janela_da_extensao(
                manifesto.id, tela._Instalada(entrada, manifesto, "", nota))
            return tela._MEXIDA.html_mod
        finally:
            tela._MEXIDA.limpar()


_ROTULO_DA_ABA = re.compile(r'<label for="mj-aba-\d+">([^<]*)')


@app.command("desenhar")
def cmd_desenhar(
    pasta: Path = typer.Argument(  # noqa: B008
        Path(), help="A pasta da extensão (a de agora, por padrão)."),
    aba: str = typer.Option("", "--aba", help="A aba da janela que nasce aberta."),
    saida: Path = typer.Option(  # noqa: B008
        ..., "--saida", help="O arquivo em que a janela é escrita."),
) -> None:
    """Escreve num arquivo a janela que a extensão ganha na tela, sem instalar nada."""
    manifesto = _o_manifesto_da_pasta(pasta)
    miolo = _a_janela_da_pasta(manifesto, pasta, aba)
    abas = [unescape(nome) for nome in _ROTULO_DA_ABA.findall(miolo)]
    if aba and aba not in abas:
        raise _recusar_com(f"A janela não tem a aba «{aba}». " + (
            f"Tem: {', '.join(abas)}." if abas else "Ela não se parte em abas."))
    try:
        saida.write_bytes(miolo.encode("utf-8"))
    except OSError as erro:
        raise _recusar_com(
            f"A janela não se gravou em {saida}: {erro.strerror or type(erro).__name__}.") from erro
    _dizer(f"A janela de «{manifesto.nome}» está em {saida}.")


ID_DO_ENSAIO = "ensaio"
MODOS_DO_ENSAIO = ("dualsense", "xbox", "navegacao", "nativo", "steam_input")
PASSO_DO_ENSAIO_S = 0.005
TAMANHO_DO_SOCKET = 107


def _dizer_no_diario(**campos: Any) -> None:
    print(json.dumps(campos, ensure_ascii=False), flush=True)


def _linha_do_pedido(cru: bytes, resposta: bytes | None) -> dict[str, Any]:
    try:
        pedido = json.loads(cru)
    except ValueError:
        pedido = None
    pedido = pedido if isinstance(pedido, dict) else {}
    dito = json.loads(resposta) if resposta else {}
    erro = dito.get("error")
    linha = {"diario": "pedido", "pedido": pedido.get("method"),
             "params": pedido.get("params") or {}, "aceito": erro is None}
    if erro is None:
        return {**linha, "resultado": dito.get("result")}
    return {**linha, "codigo": erro.get("code"), "frase": erro.get("message"),
            "dados": erro.get("data")}


def _tres_numeros(valor: Any) -> tuple[float, float, float] | None:
    if (not isinstance(valor, list) or len(valor) != 3
            or any(isinstance(v, bool) or not isinstance(v, int | float) for v in valor)):
        return None
    return float(valor[0]), float(valor[1]), float(valor[2])


class _EventosDoArquivo:
    def __init__(self, arquivo: Path | None) -> None:
        self._arquivo = arquivo
        self._lido = 0
        self.fila: deque[Any] = deque()

    def ha_um(self) -> bool:
        if not self.fila and self._arquivo is not None:
            with contextlib.suppress(OSError), open(self._arquivo, "rb") as aberto:
                aberto.seek(self._lido)
                self._por_na_fila(aberto.read())
        return bool(self.fila)

    def _por_na_fila(self, bruto: bytes) -> None:
        for linha in bruto.splitlines(keepends=True):
            try:
                dito = json.loads(linha) if linha.strip() else None
            except ValueError:
                if not linha.endswith(b"\n"):
                    return
                dito = None
            self._lido += len(linha)
            if linha.strip():
                self.fila.append(dito)


class _Ensaio:
    def __init__(self, mod_id: str, controles: list[dict[str, Any]], modos: list[str],
                 eventos: Path | None) -> None:
        from hefesto_dualsense4unix.daemon.ipc_rumble_policy import EscalaDaVibracao
        from hefesto_dualsense4unix.daemon.subsystems import tato_vivo
        from hefesto_dualsense4unix.profiles.schema import MODO_AUTOMATICO

        self._chave = EscalaDaVibracao._chave
        self._tv = tato_vivo
        self.mod_id = mod_id
        self.controles = [{**c, "modo": modo}
                          for c, modo in zip(controles, itertools.cycle(modos), strict=False)]
        self._por_uniq = {self._chave(c["uniq"]): c for c in self.controles}
        self._secoes = {chave: dict.fromkeys(tato_vivo.SECOES_DO_MODO, MODO_AUTOMATICO)
                        for chave in self._por_uniq}
        self._apertados: dict[str | None, frozenset[str]] = {
            c["uniq"]: frozenset() for c in self.controles}
        self._movimentos: dict[str | None, dict[str, Any]] = {}
        self._eventos = _EventosDoArquivo(eventos)
        self._lidos = 0
        self._depois_de = 0.0
        self._esperando = ""
        self._fonte = tato_vivo.FonteDeFora(
            tato_vivo.Teto(), modo_de=self._modo_de, secao_cala=self._a_secao_cala,
            secao_e_dela=lambda origem, canal, uniq: self._pilula(canal, uniq) == origem,
            jogo_escreve=self._o_jogo_escreve,
            tocar_haptica=lambda _u, _a, _l: True, motores=lambda _u, _f, _g: True,
            tocar_lados=lambda _u, _e, _d: True, tocar_som=lambda _u, _r: True,
            levar_a_fonte=lambda _u, _f: True, levar_o_volume=lambda _u, _v: True)
        self._porta: Any = None

    def _modo_de(self, uniq: str) -> str | None:
        controle = self._por_uniq.get(self._chave(uniq))
        return None if controle is None else controle["modo"]

    def _o_jogo_escreve(self, uniq: str, _canal: str) -> bool:
        return self._tv.o_modo_cala_a_extensao(self._modo_de(uniq))

    def _pilula(self, canal: str, uniq: str) -> str | None:
        return self._secoes.get(self._chave(uniq), {}).get(self._tv.SECAO_DO_CANAL[canal])

    def _a_secao_cala(self, origem: str, canal: str, uniq: str) -> bool:
        return origem.startswith(self._tv.PREFIXO_DA_EXTENSAO) and self._tv.a_pilula_cala(
            origem, self._pilula(canal, uniq), self._porta.vivas())

    def _dizer_as_secoes(self, chave: str) -> None:
        from hefesto_dualsense4unix.core.events import EventTopic

        controle = self._por_uniq[chave]
        carga = {"uniq": controle["uniq"], "jogador": controle["jogador"],
                 "secoes": dict(self._secoes[chave])}
        self._tv._MODO_DA_ABA_DITO[controle["uniq"]] = carga
        self._porta.bus.publish(EventTopic.MODO_ABA, carga)

    def _abrir_a_porta(self, socket: Path) -> Any:
        from hefesto_dualsense4unix.core.events import EventBus
        from hefesto_dualsense4unix.daemon.lifecycle import DaemonConfig
        from hefesto_dualsense4unix.daemon.subsystems.mouse import ServicoAcessivel
        from hefesto_dualsense4unix.integrations.tela_do_jogo import FonteAusente
        from hefesto_dualsense4unix.mods.porta import Porta

        posto = self.controles[0]

        class PortaComDiario(Porta):
            async def _despachar(self, con: Any, writer: asyncio.StreamWriter, cru: bytes,
                                 par: tuple[int, int, int] | None) -> bytes | None:
                resposta = await super()._despachar(con, writer, cru, par)
                _dizer_no_diario(**_linha_do_pedido(cru, resposta))
                return resposta

        class AcessivelDoEnsaio(ServicoAcessivel):
            def modo(self) -> str:
                return str(posto["modo"])

            def abrir(self, pedido: Any) -> bool:
                return True

        async def escritor(_metodo: str, _pedido: dict[str, Any]) -> Any:
            return {"status": "ok"}

        acessivel = AcessivelDoEnsaio(SimpleNamespace(config=DaemonConfig()))
        return PortaComDiario(
            socket, EventBus(), escritor=escritor, o_jogo_escreve=self._o_jogo_escreve,
            uniq_do_posto=lambda: str(posto["uniq"]),
            pulsador=lambda _uniq, _pedido: {"aplicado": True},
            controles=lambda: [dict(c) for c in self.controles], arbitro=lambda: self._fonte,
            fonte_da_tela=FonteAusente, abrir_o_jogo=lambda _mod, _argv, _chave: ID_DO_ENSAIO,
            servico_acessivel=lambda: acessivel)

    async def servir(self, socket: Path, pid: int, permissoes: list[str], manifesto: Any,
                     mesa: str) -> None:
        from hefesto_dualsense4unix.mods.kit.hefesto_mod import PortaDeEnsaio
        from hefesto_dualsense4unix.mods.supervisor import (
            _acoes_dos_aparelhos,
            _comandos_do_lancador,
        )

        fim = asyncio.Event()
        for sinal in (signal.SIGTERM, signal.SIGINT):
            asyncio.get_running_loop().add_signal_handler(sinal, fim.set)
        pai = os.getppid()
        self._porta = self._abrir_a_porta(socket)
        await self._porta.iniciar()
        try:
            self._porta.registrar(
                PortaDeEnsaio.FICHA, self.mod_id, pid or pai, permissoes,
                comandos=_comandos_do_lancador(manifesto) if manifesto else (),
                acoes_dos_aparelhos=_acoes_dos_aparelhos(manifesto) if manifesto else ())
            for chave in self._por_uniq:
                self._dizer_as_secoes(chave)
            _dizer_no_diario(diario="pronta", id=self.mod_id, mesa=mesa, controles=self.controles,
                             permissoes=permissoes, socket=str(socket), ficha=PortaDeEnsaio.FICHA)
            while not fim.is_set() and os.getppid() == pai:
                self._andar(time.monotonic())
                with contextlib.suppress(TimeoutError, asyncio.TimeoutError):
                    await no_prazo(fim.wait(), PASSO_DO_ENSAIO_S)
        finally:
            await self._porta.parar()

    def _andar(self, agora: float) -> None:
        from hefesto_dualsense4unix.core import acessivel

        self._fonte.andar(agora)
        acessivel.ACESSIVEL.atender(True)
        self._mover_a_porta()
        if agora < self._depois_de or not self._eventos.ha_um():
            return
        evento = self._eventos.fila[0]
        if topico := self._falta_assinar(evento):
            if topico != self._esperando:
                _dizer_no_diario(diario="espera", topico=topico)
            self._esperando = topico
            return
        self._esperando = ""
        self._eventos.fila.popleft()
        self._lidos += 1
        recusa = self._aplicar(evento, agora)
        self._mover_a_porta()
        _dizer_no_diario(diario="evento", evento=self._lidos, dados=evento, recusa=recusa)

    def _mover_a_porta(self) -> None:
        jogador = {c["uniq"]: c["jogador"] for c in self.controles}
        self._porta.botoes_do_tique(dict(self._apertados), jogador.get)
        self._porta.movimento_do_tique(dict(self._movimentos))

    def _falta_assinar(self, evento: Any) -> str:
        if not isinstance(evento, dict):
            return ""
        if "botao" in evento and not self._porta.le_os_botoes():
            return "botoes"
        if ("giro" in evento or "acel" in evento) and not self._porta.le_o_movimento():
            return "movimento"
        return ""

    def _o_controle_do(self, evento: dict[str, Any]) -> dict[str, Any] | None:
        return next((c for c in self.controles if c["uniq"] == evento.get("uniq")
                     or ("uniq" not in evento and c["jogador"] == evento.get("jogador"))), None)

    def _aplicar(self, evento: Any, agora: float) -> str:
        from hefesto_dualsense4unix.core.nomes_dos_botoes import (
            DO_EIXO,
            PECA_DO_BOTAO,
            PECAS_DO_EDGE,
        )
        from hefesto_dualsense4unix.mods.porta import MOVIMENTO_POR_SEGUNDO

        if not isinstance(evento, dict):
            return "a linha não é um objeto JSON"
        controle = self._o_controle_do(evento)
        if controle is None:
            return "nenhum controle da mesa tem esse uniq ou jogador"
        uniq = controle["uniq"]
        if "botao" in evento:
            botao, apertado = evento["botao"], evento.get("apertado", True)
            conhecidos = {*PECA_DO_BOTAO, *PECAS_DO_EDGE, "mic_btn"} - DO_EIXO
            if not isinstance(botao, str) or botao not in conhecidos:
                return f"botão desconhecido: {botao}"
            if not isinstance(apertado, bool):
                return "apertado é true ou false"
            antes = self._apertados[uniq]
            self._apertados[uniq] = antes | {botao} if apertado else antes - {botao}
            return ""
        if "giro" in evento or "acel" in evento:
            giro = _tres_numeros(evento.get("giro", [0, 0, 0]))
            acel = _tres_numeros(evento.get("acel", [0, 0, 0]))
            if giro is None or acel is None:
                return "giro e acel são listas de três números"
            self._movimentos[uniq] = {"jogador": controle["jogador"],
                                      "transporte": controle["transporte"], "valores": (giro, acel)}
            self._depois_de = agora + 2.0 / MOVIMENTO_POR_SEGUNDO
            return ""
        if "secao" in evento:
            return self._entregar(uniq, evento["secao"], evento.get("modo"))
        return "o evento pede botao, giro, acel ou secao"

    def _entregar(self, uniq: str, secao: Any, modo: Any) -> str:
        from hefesto_dualsense4unix.profiles.schema import MODO_AUTOMATICO, MODO_PERSONALIZADO

        chave = self._chave(uniq)
        if not isinstance(secao, str) or secao not in self._secoes[chave]:
            return f"seção desconhecida: {secao}"
        if modo not in (MODO_AUTOMATICO, MODO_PERSONALIZADO) and not (
                isinstance(modo, str) and modo.startswith(self._tv.PREFIXO_DA_EXTENSAO)):
            return (f"o modo é {MODO_AUTOMATICO}, {MODO_PERSONALIZADO} ou "
                    f"{self._tv.PREFIXO_DA_EXTENSAO}<id>")
        self._secoes[chave][secao] = modo
        self._dizer_as_secoes(chave)
        self._fonte.soltar_fora_da_secao(uniq)
        return ""


def _o_socket_que_nao_serve(caminho: Path) -> str:
    from hefesto_dualsense4unix.utils.xdg_paths import runtime_dir

    alvo = caminho.absolute().resolve()
    do_servico = runtime_dir()
    if alvo.parent in {do_servico.resolve(),
                       Path(f"/run/user/{os.getuid()}/{do_servico.name}").resolve()}:
        return f"{caminho} é da pasta do serviço de quem usa este computador: escolha outra."
    if len(os.fsencode(caminho)) > TAMANHO_DO_SOCKET:
        return f"O caminho do socket passa de {TAMANHO_DO_SOCKET} bytes: escolha um mais curto."
    if not os.path.lexists(caminho):
        return ""
    if not caminho.is_socket():
        return f"Já há um arquivo em {caminho}."
    with rede.socket(rede.AF_UNIX) as sonda, contextlib.suppress(OSError):
        sonda.settimeout(1.0)
        sonda.connect(str(caminho))
        return f"Já há uma porta aberta em {caminho}."
    return ""


@app.command("ensaio")
def cmd_ensaio(
    pasta: Path = typer.Argument(  # noqa: B008
        Path(), help="A pasta da extensão (a de agora, por padrão)."),
    socket: Path = typer.Option(  # noqa: B008
        ..., "--socket", help="Onde a porta se abre: um caminho curto, fora da pasta do serviço."),
    mesa: str = typer.Option("quatro-mista", "--mesa", help="Os controles de mentira."),
    modos: str = typer.Option(
        "dualsense,xbox,navegacao", "--modos",
        help="O modo de cada controle, em rodízio: dualsense, xbox, navegacao (mouse e teclado), "
             "nativo ou steam_input."),
    eventos: Path | None = typer.Option(  # noqa: B008
        None, "--eventos", help="Um arquivo com um evento em JSON por linha, seguido ao vivo."),
    permissao: list[str] = typer.Option(  # noqa: B008
        [], "--permissao", help="Uma permissão, no lugar das que o manifesto pede."),
    pid: int = typer.Option(
        0, "--pid", help="O processo que abre a extensão (quem chamou este comando, por padrão)."),
) -> None:
    """Serve a porta de verdade a controles de mentira e escreve cada pedido na saída."""
    from hefesto_dualsense4unix.mods.kit.hefesto_mod import MESAS_DE_ENSAIO, controles_da_mesa
    from hefesto_dualsense4unix.mods.manifesto import NOME_DO_MANIFESTO

    if mesa not in MESAS_DE_ENSAIO:
        raise _recusar_com(f"Não há a mesa «{mesa}». Há: {', '.join(MESAS_DE_ENSAIO)}.")
    pedidos = [modo.strip() for modo in modos.split(",")]
    if tortos := [modo for modo in pedidos if modo not in MODOS_DO_ENSAIO]:
        raise _recusar_com(f"Não há o modo «{tortos[0]}». Há: {', '.join(MODOS_DO_ENSAIO)}.")
    if eventos is not None and not eventos.is_file():
        raise _recusar_com(f"Não há o arquivo {eventos}.")
    if frase := _o_socket_que_nao_serve(socket):
        raise _recusar_com(frase)
    manifesto = _o_manifesto_da_pasta(pasta) \
        if not permissao or (pasta / NOME_DO_MANIFESTO).is_file() else None
    permissoes = permissao or list(manifesto.permissoes if manifesto is not None else [])
    pasta, socket = pasta.resolve(), socket.absolute()
    eventos = eventos.absolute() if eventos is not None else None
    with _lar_provisorio():
        if manifesto is not None:
            _por_no_lar(manifesto, pasta, ligada=True)
        ensaio = _Ensaio(manifesto.id if manifesto is not None else ID_DO_ENSAIO,
                         controles_da_mesa(mesa), pedidos, eventos)
        asyncio.run(ensaio.servir(socket, pid, permissoes, manifesto, mesa))
