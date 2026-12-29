from __future__ import annotations

import asyncio
import getpass
import os
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import zip_longest
from math import isfinite
from pathlib import Path
from typing import Any

import typer
from rich.console import Console

from hefesto_dualsense4unix.app.fala_do_mapa import formata_pt_br
from hefesto_dualsense4unix.cli.ipc_client import IpcClient, IpcError
from hefesto_dualsense4unix.core.controller import palavra_do_transporte
from hefesto_dualsense4unix.core.formas_do_endereco import mascarar
from hefesto_dualsense4unix.daemon.subsystems.diario_do_corpo import (
    CHAVE_DO_SURDO,
    FALA_DA_RECUSA,
    PREFIXO_DO_CONTROLE,
)
from hefesto_dualsense4unix.utils.repo_files import (
    bases_de_instalacao,
    encontrar_arquivo_do_repo,
)
from hefesto_dualsense4unix.utils.systemctl_do_usuario import systemctl_do_usuario

console = Console()

_GRAVIDADE_WARN = 1
_GRAVIDADE_FAIL = 2


@dataclass
class _Saida:
    quiet: bool = False
    como_json: bool = False
    para_colar: bool = False
    contando: bool = True
    falhas: int = 0
    avisos: int = 0
    achados: list[dict[str, str]] = field(default_factory=list)


_SAIDA = _Saida()

_CONTAS_QUE_NAO_SE_ESCONDEM = {"root"}
_MENOS_LETRAS_QUE_ISSO_E_PALAVRA = 3


def _na_mascara(texto: str) -> str:
    if not _SAIDA.para_colar:
        return texto
    casa = str(Path.home())
    conta = getpass.getuser()
    if casa not in ("", "/"):
        texto = texto.replace(casa, "~")
    if conta not in _CONTAS_QUE_NAO_SE_ESCONDEM and len(conta) >= _MENOS_LETRAS_QUE_ISSO_E_PALAVRA:
        texto = re.sub(rf"(?<![\w.-]){re.escape(conta)}(?![\w-])", "<conta>", texto)
    return mascarar(texto)


def _executar(args: list[str], ambiente: dict[str, str] | None = None) -> int:
    env = {**os.environ, **ambiente} if ambiente else None
    if not _SAIDA.para_colar:
        return subprocess.run(args, check=False, env=env).returncode
    with subprocess.Popen(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        env=env,
    ) as processo:
        assert processo.stdout is not None
        for linha in processo.stdout:
            sys.stdout.write(_na_mascara(linha))
            sys.stdout.flush()
        return processo.wait()


def _bloco(
    titulo: str,
    linhas: Iterable[tuple[str, str]],
    casos: Iterable[str] = (),
    **como_imprimir: Any,
) -> None:
    linhas = [(tag, _na_mascara(mensagem)) for tag, mensagem in linhas]
    if _SAIDA.contando:
        _SAIDA.falhas += sum(_o_nome_da_tag(tag) == "FAIL" for tag, _m in linhas)
        _SAIDA.avisos += sum(_o_nome_da_tag(tag) == "WARN" for tag, _m in linhas)
    if _SAIDA.como_json:
        _SAIDA.achados.extend(
            {"bloco": titulo, "tag": _o_nome_da_tag(tag), "mensagem": mensagem,
             **({"id": caso} if caso else {})}
            for (tag, mensagem), caso in zip_longest(linhas, casos)
        )
        return
    visiveis = [(t, m) for t, m in linhas if not (_SAIDA.quiet and _o_nome_da_tag(t) == "OK")]
    if _SAIDA.quiet and not visiveis:
        return
    console.print(f"\n== {titulo} ==")
    for tag, mensagem in visiveis:
        console.print(f"{tag} {mensagem}", **como_imprimir)


def _o_nome_da_tag(tag: str) -> str:
    return tag.strip().strip("[]").strip().upper()


def _gravidade_das_linhas(linhas: list[tuple[str, str]]) -> int:
    pior = 0
    for tag, _mensagem in linhas:
        marca = _o_nome_da_tag(tag)
        if marca == "FAIL":
            pior = max(pior, _GRAVIDADE_FAIL)
        elif marca == "WARN":
            pior = max(pior, _GRAVIDADE_WARN)
    return pior


def _find_doctor_sh() -> Path | None:
    return encontrar_arquivo_do_repo("scripts/doctor.sh")


def _avisar_ausente(relpath: str, consequencia: str) -> None:
    console.print(f"[yellow]{relpath} não veio nesta instalação — {consequencia}[/yellow]")
    console.print("[dim]       procurei o share do Hefesto em:[/dim]")
    for base in bases_de_instalacao():
        onde = _na_mascara(str(base))
        console.print(f"[dim]         {onde}[/dim]", soft_wrap=True, highlight=False)


_PREFIXO_DO_RELOGIO = "poll.tique.relogio."
_TIQUE_PARADO_S = 2.0
_PARADAS_POR_MINUTO_QUE_AVISAM = 0.5
_VIDA_MINIMA_DA_TAXA_MIN = 10.0
_ESTOURO_DO_TIQUE_QUE_AVISA = 0.02
_TIQUES_PARA_JULGAR = 600
_O_QUE_CONFERIR = "confira janelas e bandejas abertas e as extensões"
_PREFIXO_DA_VOLTA = "poll.laco.lenta."
_PREFIXO_DO_OCUPANTE = "poll.pool.ocupante."
_SEM_AMOSTRA = "sem_amostra"
_SUFIXO_DOS_BLOCOS = ".blocos"


def _linha_do_nascimento(counters: Any) -> tuple[str, str] | None:
    if not isinstance(counters, dict):
        return None
    nascidos = counters.get("vpad.nascimentos")
    total = counters.get("vpad.nascimento_ms_total", 0)
    if not isinstance(nascidos, int) or isinstance(nascidos, bool) or nascidos <= 0:
        return None
    if not isinstance(total, int) or isinstance(total, bool):
        return None
    return (
        "[ OK ]",
        f"nascimento do pad fora do tique: {nascidos}, média {formata_pt_br(total / nascidos)} ms",
    )


def _linhas_do_corpo(counters: Any) -> list[tuple[str, str]]:
    if not isinstance(counters, dict):
        return []
    contas: dict[str, tuple[int, dict[str, int]]] = {}
    for chave, valor in counters.items():
        if not isinstance(chave, str) or not chave.startswith(PREFIXO_DO_CONTROLE):
            continue
        if not isinstance(valor, int) or isinstance(valor, bool):
            continue
        rotulo, _ponto, conta = chave[len(PREFIXO_DO_CONTROLE):].partition(".recusa.")
        if conta:
            contas.setdefault(rotulo, (0, {}))[1][conta] = valor
        elif rotulo.endswith(_SUFIXO_DOS_BLOCOS):
            rotulo = rotulo[: -len(_SUFIXO_DOS_BLOCOS)]
            contas[rotulo] = (valor, contas.get(rotulo, (0, {}))[1])
    linhas = []
    for rotulo, (blocos, recusas) in sorted(contas.items()):
        ditas = ", ".join(
            f"{FALA_DA_RECUSA.get(motivo, motivo)} {n}"
            for motivo, n in sorted(recusas.items()) if n
        )
        tag = "[WARN]" if ditas and not blocos else "[ OK ]"
        ditas = ditas or "nenhuma"
        linhas.append((tag, f"Som no corpo, {rotulo}: {blocos} blocos com sinal; recusas: {ditas}"))
    surdos = counters.get(CHAVE_DO_SURDO)
    if isinstance(surdos, int) and not isinstance(surdos, bool) and surdos > 0:
        linhas.append(("[WARN]", f"ouvido do jogo ficou surdo {surdos} vez(es) com jogo aberto"))
    return linhas


def _linha_do_tique(counters: Any) -> tuple[str, str] | None:
    if not isinstance(counters, dict):
        return None
    medidos = counters.get("poll.tique.medidos")
    if not isinstance(medidos, int) or isinstance(medidos, bool) or medidos <= 0:
        return None

    def ms(chave: str) -> str:
        valor = counters.get(chave)
        quanto = valor if isinstance(valor, int) and not isinstance(valor, bool) else 0
        return formata_pt_br(quanto / 1000)

    estouros = counters.get("poll.tique.estouros", 0)
    if not isinstance(estouros, int) or isinstance(estouros, bool):
        estouros = 0
    contagem = f"tique do laço: {estouros} de {medidos} acima de 16,7 ms"
    parte = estouros / medidos
    pesado = medidos >= _TIQUES_PARA_JULGAR and parte >= _ESTOURO_DO_TIQUE_QUE_AVISA
    marca = "[WARN]" if pesado else "[ OK ]"
    cobranca = (
        f"; {formata_pt_br(parte * 100)} % dos tiques acima do orçamento: {_O_QUE_CONFERIR}"
        if pesado
        else ""
    )
    ultimo = counters.get("poll.tique.ultimo_ms")
    if isinstance(ultimo, int) and not isinstance(ultimo, bool):
        ha_s = max(time.time() - ultimo / 1000, 0.0)
        if ha_s > _TIQUE_PARADO_S:
            parado = formata_pt_br(ha_s)
            return ("[FAIL]", f"tique do laço parado há {parado} s: o controle não é lido")
        contagem = f"{contagem}, o último há {formata_pt_br(ha_s)} s"
    if "poll.tique.p99_us" not in counters:
        return (marca, f"{contagem}{cobranca}")
    relogio = _o_pior_nome(counters, _PREFIXO_DO_RELOGIO)
    onde = f", o pior com «{relogio[0].replace('_', ' ')}»" if relogio is not None else ""
    atraso = ""
    if "poll.tique.atraso_p99_us" in counters:
        atraso = (
            f"; atraso p99 {ms('poll.tique.atraso_p99_us')} ms, "
            f"pior {ms('poll.tique.atraso_pior_us')} ms"
        )
    return (
        marca,
        f"{contagem}; p99 {ms('poll.tique.p99_us')} ms, pior {ms('poll.tique.pior_us')} ms{onde}"
        f"{atraso}{cobranca}",
    )


def _o_pior_nome(counters: dict[str, Any], prefixo: str) -> tuple[str, int] | None:
    nomes = {
        chave[len(prefixo):]: valor
        for chave, valor in counters.items()
        if chave.startswith(prefixo)
        and isinstance(valor, int)
        and not isinstance(valor, bool)
        and valor > 0
    }
    if not nomes:
        return None
    pior = max(nomes, key=lambda nome: nomes[nome])
    return pior, nomes[pior]


def _linha_do_atraso(counters: Any, vida_s: float | None = None) -> tuple[str, str] | None:
    if not isinstance(counters, dict) or "poll.laco.lentas" not in counters:
        return None
    lentas = counters.get("poll.laco.lentas", 0)
    filas = counters.get("poll.pool.lentas", 0)
    if not lentas and not filas:
        return ("[ OK ]", "atraso do serviço: nenhuma parada acima de 100 ms")
    partes = []
    if lentas:
        pior = _o_pior_nome(counters, _PREFIXO_DA_VOLTA)
        detalhe = "" if pior is None else f", a pior {formata_pt_br(pior[1] / 1000)} ms"
        if pior is not None and pior[0] != _SEM_AMOSTRA:
            detalhe += f" em «{pior[0]}»"
        palavra = "parada" if lentas == 1 else "paradas"
        partes.append(f"{lentas} {palavra} acima de 100 ms{detalhe}")
    if filas:
        pior = _o_pior_nome(counters, _PREFIXO_DO_OCUPANTE)
        detalhe = "" if pior is None else (
            f", a pior {formata_pt_br(pior[1] / 1000)} ms atrás de «{pior[0]}»"
        )
        palavra = "espera" if filas == 1 else "esperas"
        partes.append(f"{filas} {palavra} na fila do controle{detalhe}")
    texto = "atraso do serviço: " + "; ".join(partes)
    if vida_s is None:
        return ("[INFO]", f"{texto}; sem a vida do serviço, sem taxa")
    taxa = (int(lentas) + int(filas)) / max(vida_s / 60, _VIDA_MINIMA_DA_TAXA_MIN)
    if taxa < _PARADAS_POR_MINUTO_QUE_AVISAM:
        return ("[ OK ]", texto)
    em = f"{formata_pt_br(taxa)} por minuto em {formata_pt_br(vida_s / 60)} min de serviço"
    return ("[WARN]", f"{texto}; {em}: {_O_QUE_CONFERIR}")


def _vida_do_servico_s() -> float | None:
    from hefesto_dualsense4unix.utils.identidade import HEFESTO

    feito = systemctl_do_usuario(
        ["show", HEFESTO.unit_daemon, "--property=ActiveEnterTimestampMonotonic", "--value"],
        prazo=_PRAZO_DO_SYSTEMCTL_S,
    )
    valor = feito.stdout.strip()
    if not valor.isdigit() or int(valor) <= 0:
        return None
    return max(time.monotonic() - int(valor) / 1e6, 0.0)


def _ha_parada(counters: Any) -> bool:
    return isinstance(counters, dict) and bool(
        counters.get("poll.laco.lentas") or counters.get("poll.pool.lentas")
    )


def _linha_da_mascara_pro(estado: Any) -> tuple[str, str] | None:
    from hefesto_dualsense4unix.integrations.virtual_pad import (
        LINHA_DA_PRO_NO_UINPUT,
        o_jogo_ve_a_pro,
    )

    emulacao = estado.get("gamepad_emulation") if isinstance(estado, dict) else None
    if not isinstance(emulacao, dict) or not emulacao.get("enabled"):
        return None
    por_aparelho = emulacao.get("por_aparelho")
    if isinstance(por_aparelho, dict) and por_aparelho:
        mascaras = list(por_aparelho.values())
    else:
        mascaras = [emulacao.get("flavor")]
    if not o_jogo_ve_a_pro(emulacao.get("caminho"), mascaras):
        return None
    return ("[INFO]", LINHA_DA_PRO_NO_UINPUT)


def _linhas_do_firmware(controles: Any) -> list[tuple[str, str]]:
    if not isinstance(controles, list):
        return []
    from hefesto_dualsense4unix.core.backend_pydualsense import conselho_do_firmware

    linhas: list[tuple[str, str]] = []
    for posicao, controle in enumerate(controles):
        if not isinstance(controle, dict) or not controle.get("connected"):
            continue
        numero = controle.get("numero")
        if not isinstance(numero, int) or isinstance(numero, bool):
            numero = posicao + 1
        via = palavra_do_transporte(controle.get("transport"))
        nome = f"controle {numero}" + (f" ({via})" if via else "")
        versao = controle.get("firmware")
        if not isinstance(versao, int) or isinstance(versao, bool):
            linhas.append(("[INFO]", f"{nome}: a versão do firmware ainda não foi lida"))
        elif conselho := conselho_do_firmware(versao, edge=bool(controle.get("edge"))):
            linhas.append(("[WARN]", f"{nome}: {conselho}"))
        else:
            linhas.append(("[ OK ]", f"{nome}: firmware 0x{versao:04x}"))
    return linhas


def _linhas_de_quem_segura_o_pad(
    estado: Any, *, raiz_proc: str | None = None
) -> list[tuple[str, str]]:
    from hefesto_dualsense4unix.integrations.quem_segura_o_pad import quem_segura

    rumble = estado.get("rumble_ff") if isinstance(estado, dict) else None
    pads = rumble.get("per_vpad") if isinstance(rumble, dict) else None
    if not isinstance(pads, list):
        return []
    linhas: list[tuple[str, str]] = []
    for pad in pads:
        if not isinstance(pad, dict):
            continue
        nome = f"controle {pad.get('player')}"
        nos: dict[str, int | None] = {}
        for chave_no, chave_ino in (("evdev", "ino"), ("hidraw", "hidraw_ino")):
            caminho, ino = pad.get(chave_no), pad.get(chave_ino)
            if isinstance(caminho, str) and caminho:
                nos[caminho] = ino if isinstance(ino, int) else None
        if not nos:
            linhas.append(("[INFO]", f"{nome}: o nó do pad virtual não se achou"))
            continue
        vereditos = quem_segura(nos, raiz_proc=raiz_proc)
        if not vereditos:
            linhas.append(("[INFO]", f"{nome}: ninguém segura o pad virtual"))
        for segurador, jogo, motivo in vereditos:
            conta = "conta como jogo" if jogo else "não conta como jogo"
            linhas.append((
                "[INFO]",
                f"{nome}: {segurador.nome} (pid {segurador.pid}) segura o pad; {conta}: {motivo}",
            ))
    return linhas


async def _daemon_checks() -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    try:
        async with IpcClient.connect() as client:
            status = await client.call("daemon.status")
            rows.append(("[ OK ]", "IPC responde (daemon.status atendido)"))
            if isinstance(status, dict) and status.get("paused"):
                rows.append(
                    ("[WARN]", "daemon PAUSADO — input suspenso ('daemon resume' p/ retomar)")
                )
            profiles = await client.call("profile.list")
            lista = profiles.get("profiles") if isinstance(profiles, dict) else None
            if isinstance(lista, list):
                rows.append(("[ OK ]", f"perfis listáveis via IPC ({len(lista)})"))
            else:
                rows.append(("[WARN]", "o daemon não respondeu a lista de perfis"))
            try:
                estado = await client.call("daemon.state_full")
            except IpcError:
                estado = None
            linha_do_tique = _linha_do_tique(
                estado.get("counters") if isinstance(estado, dict) else None
            )
            if linha_do_tique is not None:
                rows.append(linha_do_tique)
            contadores = estado.get("counters") if isinstance(estado, dict) else None
            vida_s = None
            if _ha_parada(contadores):
                try:
                    vida_s = _vida_do_servico_s()
                except (OSError, subprocess.SubprocessError) as exc:
                    rows.append(("[INFO]", f"vida do serviço ilegível ({type(exc).__name__})"))
            linha_do_atraso = _linha_do_atraso(contadores, vida_s)
            if linha_do_atraso is not None:
                rows.append(linha_do_atraso)
            linha_do_nascimento = _linha_do_nascimento(
                estado.get("counters") if isinstance(estado, dict) else None
            )
            if linha_do_nascimento is not None:
                rows.append(linha_do_nascimento)
            rows.extend(
                _linhas_do_corpo(contadores) + _linhas_da_fonte_de_fora(contadores)
            )
            linha_da_pro = _linha_da_mascara_pro(estado)
            if linha_da_pro is not None:
                rows.append(linha_da_pro)
            rows.extend(_linhas_de_quem_segura_o_pad(estado))
            try:
                controles = await client.call("controller.list")
            except IpcError:
                controles = None
            rows.extend(
                _linhas_do_firmware(
                    controles.get("controllers") if isinstance(controles, dict) else None
                )
            )
    except IpcError as exc:
        from hefesto_dualsense4unix.app.ipc_bridge import prazo_vencido

        if prazo_vencido(exc):
            rows.append(("[FAIL]", f"{exc.message} — o serviço está parado ou travado"))
        else:
            rows.append(("[WARN]", "daemon offline — checks de runtime pulados"))
    except (FileNotFoundError, ConnectionError):
        rows.append(("[WARN]", "daemon offline — checks de runtime pulados"))
    return rows


def _run_script(relpath: str, *args: str, confirm: str | None = None) -> int:
    script = encontrar_arquivo_do_repo(relpath)
    if script is None:
        _avisar_ausente(relpath, "pulado")
        return 0
    if confirm is not None and not typer.confirm(confirm):
        console.print("[dim]cancelado.[/dim]")
        return 0
    return _executar(["bash", str(script), *args])


async def _state_full_ou_none() -> dict[str, Any] | None:
    try:
        async with IpcClient.connect() as client:
            estado = await client.call("daemon.state_full")
            return estado if isinstance(estado, dict) else None
    except (FileNotFoundError, ConnectionError, IpcError, OSError):
        return None


def _print_storm_block() -> int:
    from hefesto_dualsense4unix.integrations import storm_doctor

    no_cabo = storm_doctor.controles_no_cabo(asyncio.run(_state_full_ou_none()))
    linhas = storm_doctor.storm_report(controles_no_cabo=no_cabo)
    _bloco("anti-storm / sistema", linhas)
    return _gravidade_das_linhas(linhas)


def _linhas_perfis() -> tuple[list[tuple[str, str]], bool]:
    from hefesto_dualsense4unix.profiles import sanidade
    from hefesto_dualsense4unix.profiles.loader import load_all_profiles, perfis_ilegiveis

    try:
        perfis = load_all_profiles()
    except OSError as exc:
        return ([("[WARN]", f"não deu para ler os perfis: {exc}")], False)
    ilegiveis = [
        ("[FAIL]", f"{i.arquivo}: ilegível: {i.motivo}. Restaure uma versão guardada "
                   f"(profile restore {Path(i.arquivo).stem}) ou apague o arquivo "
                   f"(profile delete {Path(i.arquivo).stem})")
        for i in perfis_ilegiveis()
    ]
    achados = sanidade.verificar_perfis(perfis)
    linhas = ilegiveis + sanidade.linhas_de_relatorio(achados, total_perfis=len(perfis))
    houve_erro = bool(ilegiveis) or any(a.gravidade == "erro" for a in achados)
    return (linhas, houve_erro)


def _print_bloco_perfis() -> bool:
    linhas, houve_erro = _linhas_perfis()
    _bloco("perfis (coerência entre eles)", linhas)
    return houve_erro


def _print_bloco_contratos() -> int:
    from hefesto_dualsense4unix.integrations import contratos_de_fora

    linhas = contratos_de_fora.linhas_do_doctor()
    _bloco(
        "contratos de fora (o que o Hefesto assume dos outros)", linhas,
        soft_wrap=True, highlight=False,
    )
    return _gravidade_das_linhas(linhas)


def _print_bloco_proton_fixado() -> int:
    from hefesto_dualsense4unix.integrations import qualificar_proton

    linhas = qualificar_proton.linhas_do_doctor_desta_maquina()
    _bloco("Proton fixado (o recibo de cada versão)", linhas, soft_wrap=True, highlight=False)
    return _gravidade_das_linhas(linhas)


def _linha_do_precache(vdf: Path, estado: str, motivo: str, estourados: int) -> tuple[str, str]:
    from hefesto_dualsense4unix.integrations import shaders_da_steam as sds

    if estado == sds.DESLIGADO_POR_FORA:
        return ("[WARN]", f"desligado fora do Hefesto em {vdf}: a Steam recompila os shaders a "
                          "cada abertura do jogo; religa-se nas configurações da Steam, em "
                          "Pré-cache de shaders")
    if estado == sds.DESLIGADO_PELO_HEFESTO:
        return ("[INFO]", f"desligado pelo Hefesto em {vdf}: volta quando a Steam fechar")
    if estado == sds.ILEGIVEL:
        return ("[WARN]", f"não consegui ler {vdf}: {motivo}")
    acima = f"; {estourados} índice(s) juntado(s) da NVIDIA acima de 4 GiB" if estourados else ""
    return ("[ OK ]", f"ligado em {vdf}{acima}")


def _print_bloco_precache() -> int:
    from hefesto_dualsense4unix.integrations import shaders_da_steam as sds

    agora = sds.como_esta()
    if not agora.arquivos:
        return 0
    linhas = [_linha_do_precache(*arquivo, agora.estourados) for arquivo in agora.arquivos]
    _bloco("pré-cache de shaders da Steam", linhas, soft_wrap=True, highlight=False, markup=False)
    return _gravidade_das_linhas(linhas)


def _print_bloco_steam_em_caixa() -> int:
    from hefesto_dualsense4unix.integrations import steam_em_caixa

    linhas = steam_em_caixa.linhas_do_doctor()
    if not linhas:
        return 0
    _bloco("Steam em caixa (Flatpak ou Snap)", linhas, soft_wrap=True, highlight=False)
    return _gravidade_das_linhas(linhas)


def _print_bloco_janela_nativa() -> int:
    from hefesto_dualsense4unix.integrations import window_detect

    frase = window_detect.sem_leitor_de_janela_nativa()
    if not frase:
        return 0
    _bloco("Janela nativa (perfil por janela)", [("[INFO]", frase)],
           soft_wrap=True, highlight=False)
    return 0


def _print_bloco_receitas() -> int:
    from hefesto_dualsense4unix.integrations import receitas_de_ambiente

    linhas = receitas_de_ambiente.linhas_do_doctor()
    _bloco("receitas de ambiente dos jogos", linhas, soft_wrap=True, highlight=False)
    return _gravidade_das_linhas(linhas)


def _print_bloco_entrada() -> int:
    from hefesto_dualsense4unix.core.system_check import permissao_de_ler_a_entrada

    linhas = [permissao_de_ler_a_entrada()]
    _bloco(
        "teclado e pedal (o acionador da aba Conexões)", linhas, soft_wrap=True, highlight=False
    )
    return _gravidade_das_linhas(linhas)


_AVISOS_DO_REGISTRO = 5
_PRAZO_DO_SYSTEMCTL_S = 5
_LARGURA_DA_LINHA_DO_REGISTRO = 200
_LINHA_DE_AVISO = re.compile(
    r"\[(?:warning|error|critical)\s*\]|\"level\": \"(?:warning|error|critical)\""
)


def _linhas_do_registro(atual: Path) -> list[tuple[str, str]]:
    from hefesto_dualsense4unix.utils.logging_config import geracoes_do_registro

    try:
        geracoes = [c for c in geracoes_do_registro(atual) if c.is_file()]
        if not geracoes:
            return [("[INFO]", "registro do serviço: o arquivo nasce quando o serviço sobe")]
        tamanho = sum(c.stat().st_size for c in geracoes)
        with geracoes[-1].open(encoding="utf-8", errors="replace") as mais_velho:
            comeco = mais_velho.readline()[:16].replace("T", " ")
        avisos: list[str] = []
        for caminho in geracoes:
            texto = caminho.read_text(encoding="utf-8", errors="replace")
            achadas = [linha for linha in texto.splitlines() if _LINHA_DE_AVISO.search(linha)]
            avisos = [*achadas[-(_AVISOS_DO_REGISTRO - len(avisos)):], *avisos]
            if len(avisos) >= _AVISOS_DO_REGISTRO:
                break
    except OSError as exc:
        return [("[WARN]", f"registro do serviço: não deu para ler {atual} ({exc.strerror})")]
    desde = f"desde {comeco}, " if comeco else ""
    linhas = [("[ OK ]", f"registro do serviço: {formata_pt_br(tamanho / (1 << 20))} MB "
                         f"{desde}em {atual}")]
    linhas.extend(("[INFO]", aviso[:_LARGURA_DA_LINHA_DO_REGISTRO]) for aviso in avisos)
    return linhas


def _linha_das_voltas_sozinho() -> tuple[str, str] | None:
    from hefesto_dualsense4unix.utils.identidade import HEFESTO

    try:
        feito = systemctl_do_usuario(
            ["show", HEFESTO.unit_daemon, "--property=NRestarts", "--value"],
            prazo=_PRAZO_DO_SYSTEMCTL_S,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return ("[INFO]", f"as voltas sozinho do serviço não se leem ({type(exc).__name__})")
    valor = feito.stdout.strip()
    if not valor.isdigit():
        return None
    voltas = int(valor)
    if voltas == 0:
        return ("[ OK ]", "o serviço não reiniciou sozinho")
    return ("[INFO]", f"o serviço reiniciou sozinho {voltas} {'vez' if voltas == 1 else 'vezes'}")


def _print_bloco_registro() -> int:
    from hefesto_dualsense4unix.utils.logging_config import caminho_do_registro

    linhas = _linhas_do_registro(caminho_do_registro())
    voltas = _linha_das_voltas_sozinho()
    if voltas is not None:
        linhas.append(voltas)
    _bloco("registro do serviço", linhas, soft_wrap=True, highlight=False, markup=False)
    return _gravidade_das_linhas(linhas)


def _a_hora_do_registro(quando: str) -> str:
    return quando[:16].replace("T", " ")


def _linhas_dos_casos(diario: Path, tabela: Path | None = None) -> list[tuple[str, str, str]]:
    from hefesto_dualsense4unix.integrations import casos_conhecidos as casos
    from hefesto_dualsense4unix.utils.leitura_do_diario import ler_o_diario

    try:
        respostas = casos.responder(lambda: ler_o_diario(diario), casos.ler_as_fichas(tabela))
    except OSError as exc:
        return [("[WARN]", f"casos conhecidos: não deu para ler {exc.filename} ({exc.strerror})",
                 "")]
    linhas = []
    for resposta in respostas:
        ficha = resposta.ficha
        if resposta.estado == casos.APARECEU:
            janela = f" em {ficha.janela_s / 60:.0f} min" if isfinite(ficha.janela_s) else ""
            curado = f" Curado na versão {ficha.curado_em}." if ficha.curado_em else ""
            linhas.append((
                "[WARN]",
                f"{ficha.id}: {ficha.frase} Foram {resposta.vezes} "
                f"{'vez' if resposta.vezes == 1 else 'vezes'}{janela}, até "
                f"{_a_hora_do_registro(resposta.quando)}.{curado} O que fazer: {ficha.o_que_fazer}",
                ficha.id,
            ))
        elif resposta.estado == casos.NINGUEM_MEDIU:
            desde = f"desde {_a_hora_do_registro(resposta.desde)}" if resposta.desde else "ainda"
            linhas.append(("[INFO]", f"{ficha.id}: ninguém mediu {desde}", ""))
    medidas = [r.desde for r in respostas if r.estado != casos.NINGUEM_MEDIU]
    if medidas and all(r.estado != casos.APARECEU for r in respostas):
        linhas.insert(0, (
            "[ OK ]",
            f"nenhum caso conhecido apareceu; medindo desde {_a_hora_do_registro(min(medidas))}",
            "",
        ))
    return linhas


def _print_bloco_casos() -> int:
    from hefesto_dualsense4unix.utils.logging_config import caminho_do_registro

    achados = _linhas_dos_casos(caminho_do_registro())
    linhas = [(tag, mensagem) for tag, mensagem, _caso in achados]
    _bloco("casos conhecidos", linhas, [caso for *_linha, caso in achados],
           soft_wrap=True, highlight=False, markup=False)
    return _gravidade_das_linhas(linhas)


JANELA_DOS_FIOS_S = 1.0
FIOS_QUE_SE_MOSTRAM = 8


def _pid_do_servico() -> int | None:
    from hefesto_dualsense4unix.daemon.main import single_instance_name
    from hefesto_dualsense4unix.utils import single_instance

    pid = single_instance._read_existing_pid(single_instance._pid_file(single_instance_name()))
    if pid is None or not single_instance.is_alive(pid):
        return None
    if not single_instance._is_hefesto_dualsense4unix_process(pid):
        return None
    return pid


def _quantos_controles() -> int | None:
    async def _perguntar() -> Any:
        async with IpcClient.connect() as client:
            return (await client.call("controller.list")).get("controllers")

    try:
        controles = asyncio.run(_perguntar())
    except (FileNotFoundError, ConnectionError, IpcError, OSError, AttributeError):
        return None
    if not isinstance(controles, list):
        return None
    return sum(1 for c in controles if isinstance(c, dict) and c.get("connected"))


def _linhas_dos_fios(pid: int | None, janela_s: float = JANELA_DOS_FIOS_S,
                     controles: int | None = None) -> list[tuple[str, str]]:
    from hefesto_dualsense4unix.daemon.lifecycle import fios_sem_dono, linha_do_teto_de_fios
    from hefesto_dualsense4unix.utils.nome_do_fio import custo_dos_fios

    if pid is None:
        return [("[INFO]", "fios do serviço: o serviço não está de pé")]
    try:
        custos = custo_dos_fios(pid, janela_s)
    except OSError as exc:
        return [("[INFO]", f"fios do serviço: não deu para ler /proc/{pid}/task ({exc.strerror})")]
    nucleo, acordadas = sum(c.nucleo for c in custos), sum(c.acordadas_s for c in custos)
    linhas = [("[INFO]", (
        f"{len(custos)} fios em {formata_pt_br(janela_s)} s: "
        f"{formata_pt_br(round(nucleo * 100, 1))}% de um núcleo, "
        f"{round(acordadas)} acordadas/s"
    )), linha_do_teto_de_fios(fios := {c.tid: c.nome for c in custos}, pid, controles),
        *fios_sem_dono(fios, pid)]
    linhas.extend(
        ("[INFO]", (
            f"fio {c.nome}: {formata_pt_br(round(c.nucleo * 100, 1))}% de um núcleo, "
            f"{round(c.acordadas_s)} acordadas/s"
        ))
        for c in custos[:FIOS_QUE_SE_MOSTRAM]
        if c.nucleo or c.acordadas_s
    )
    return linhas


def _print_bloco_fios() -> int:
    pid = _pid_do_servico()
    linhas = _linhas_dos_fios(pid, controles=None if pid is None else _quantos_controles())
    _bloco("fios do serviço (custo em 1 s)", linhas, soft_wrap=True, highlight=False, markup=False)
    return _gravidade_das_linhas(linhas)


def _print_bloco_install() -> int:
    from hefesto_dualsense4unix.app.actions.versao_ao_abrir import pendencia_do_install

    linha = pendencia_do_install()
    if linha is None:
        return 0
    _bloco("versão nova (o install do fecho da janela)", [linha], soft_wrap=True, highlight=False)
    return _gravidade_das_linhas([linha])


def _entregar_o_json() -> None:
    if _SAIDA.como_json:
        console.print_json(data=_SAIDA.achados)


def _rodar_o_doctor_sh(fix: bool, quiet: bool) -> int:
    sh = _find_doctor_sh()
    if sh is None:
        _avisar_ausente("scripts/doctor.sh", "só os checks do daemon")
        return 0
    args = ["bash", str(sh)]
    if fix:
        args.append("--fix")
    if quiet:
        args.append("--quiet")
    with tempfile.TemporaryDirectory() as pasta:
        contagem = Path(pasta) / "contagem"
        rc = _executar(args, {"HEFESTO_DOCTOR_CONTAGEM": str(contagem)})
        falhas, avisos = _a_contagem_do_script(contagem)
    falhas = max(falhas, 1 if rc else 0)
    _SAIDA.falhas += falhas
    _SAIDA.avisos += avisos
    return _GRAVIDADE_FAIL if rc else 0


def _a_contagem_do_script(arquivo: Path) -> tuple[int, int]:
    try:
        falhas, avisos = arquivo.read_text(encoding="utf-8").split()
        return int(falhas), int(avisos)
    except (OSError, ValueError):
        return 0, 0


def _o_veredito(codigo: int) -> str:
    avisos = _SAIDA.avisos
    falhas = max(_SAIDA.falhas, 1 if codigo == _GRAVIDADE_FAIL else 0)
    ha = f"{avisos} {'aviso' if avisos == 1 else 'avisos'}"
    if codigo == _GRAVIDADE_FAIL:
        quebra = f"{falhas} {'falha' if falhas == 1 else 'falhas'}"
        return f"Diagnóstico: {quebra} e {ha}. Código de saída 2: há falha."
    if codigo == _GRAVIDADE_WARN:
        return f"Diagnóstico: {ha}, nenhuma falha. Código de saída 1: só avisos."
    if avisos:
        return (
            f"Diagnóstico: {ha}, nenhuma falha. "
            "Código de saída 0: esses avisos não mudam o código."
        )
    return "Diagnóstico: nenhum aviso e nenhuma falha. Código de saída 0."


_DEPENDENCIAS_DA_CAIXA = (
    ("bwrap", "bubblewrap", "a extensão com processo não abre, ou abre sem caixa"),
    ("pasta", "passt", "a caixa com rede cai na rede do serviço"),
    ("xdg-dbus-proxy", "xdg-dbus-proxy", "a extensão com Bluetooth não abre"),
)


def _limpo(texto: object) -> str:
    import unicodedata

    return "".join(
        "\ufffd" if unicodedata.category(c)[0] == "C" or c in "\u2028\u2029" else c
        for c in str(texto))


def _linhas_da_caixa() -> list[tuple[str, str]]:
    import shutil

    from hefesto_dualsense4unix.integrations.storm_doctor import gesto_de_instalar
    from hefesto_dualsense4unix.mods.supervisor import rede_propria_da_caixa

    linhas = []
    for programa, pacote, consequencia in _DEPENDENCIAS_DA_CAIXA:
        achado = rede_propria_da_caixa() if programa == "pasta" else shutil.which(programa)
        if achado:
            linhas.append(("[ OK ]", f"caixa das extensões: {programa} em {achado}"))
        else:
            linhas.append(("[WARN]", f"caixa das extensões: falta o {programa}; {consequencia}; "
                                     f"{gesto_de_instalar(pacote)}"))
    return linhas


def _linhas_das_extensoes(agora: float | None = None) -> list[tuple[str, str]]:
    from hefesto_dualsense4unix.cli.cmd_mod import _o_manifesto_ou_nada, situacao_da_extensao
    from hefesto_dualsense4unix.mods.instalador import (
        InstalacaoRecusadaError,
        Lugares,
        ler_estado,
        ler_registro,
    )

    try:
        lugares = Lugares.do_xdg()
        registro = ler_registro(lugares.registro)
    except (InstalacaoRecusadaError, OSError) as exc:
        return [("[WARN]", f"extensões: o registro não se lê ({type(exc).__name__})")]
    if not registro:
        return [("[INFO]", "extensões: nenhuma instalada")]
    estado = ler_estado(lugares.estado)
    agora = time.time() if agora is None else agora
    linhas: list[tuple[str, str]] = []
    for mod_id, entrada in sorted(registro.items()):
        situacao = situacao_da_extensao(
            entrada, estado.get(mod_id, {}), _o_manifesto_ou_nada(lugares, mod_id),
            lugares=lugares, agora=agora)
        quem = f"extensão {entrada.nome} ({mod_id})"
        linhas.append((situacao.tag, _limpo(mascarar(f"{quem}: {situacao.frase}"))))
        if situacao.recusas:
            linhas.append(("[WARN]", _limpo(mascarar(f"{quem}: {situacao.recusas}"))))
    return linhas


def _linhas_da_fonte_de_fora(counters: Any) -> list[tuple[str, str]]:
    from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import PREFIXO_DA_FONTE_DE_FORA

    if not isinstance(counters, dict):
        return []

    def conta(nome: str) -> int:
        valor = counters.get(f"{PREFIXO_DA_FONTE_DE_FORA}{nome}", 0)
        return valor if isinstance(valor, int) and not isinstance(valor, bool) else 0

    if not conta("pedidos"):
        return []
    return [("[ OK ]", (
        f"extensões, pedidos ao serviço: {conta('pedidos')} pedidos, "
        f"{conta('escritas')} escritas; seguraram: o modo do controle "
        f"{conta('recusas_do_modo')}, o teto {conta('recusas_do_teto')}, "
        f"um pedido mais forte {conta('mais_fracos')}"))]


def _print_bloco_extensoes() -> int:
    linhas = [*_linhas_das_extensoes(), *_linhas_da_caixa()]
    _bloco("extensões", linhas, soft_wrap=True, highlight=False, markup=False)
    return _gravidade_das_linhas(linhas)


def _linhas_do_grafo_do_som(
    grafo: str | None,
    modulos: Any,
    historico: list[str],
) -> list[tuple[str, str]]:
    from hefesto_dualsense4unix.integrations.alto_falante_bt import (
        e_no_do_hefesto,
        julgar_o_grafo,
        modulos_pedidos_no_servidor,
    )

    veredito = julgar_o_grafo(grafo, modulos_pedidos_no_servidor(modulos))
    if veredito is None:
        return []
    linhas: list[tuple[str, str]] = [
        ("[WARN]", f"som: {sobra.de} toca em {sobra.ate} sem ninguém ter pedido")
        for sobra in sorted(veredito.sobras, key=lambda s: (s.ate, s.de))
    ]
    if not linhas:
        quantas = len(veredito.ligacoes)
        contagem = "1 ligação" if quantas == 1 else f"{quantas} ligações"
        linhas.append(("[ OK ]", f"som: {contagem} até os nós do Hefesto, todas pedidas"))
    if veredito.padrao_eleito_sozinho:
        linhas.append((
            "[WARN]",
            f"som: a saída padrão é {veredito.padrao} sem ninguém a ter escolhido "
            f"(a escolhida é {veredito.escolhido or 'nenhuma'}); o serviço a devolve",
        ))
    antigos = [nome for nome in historico[1:] if e_no_do_hefesto(nome)]
    if antigos:
        linhas.append((
            "[INFO]",
            "som: o WirePlumber guarda como saída escolhida antes "
            f"{', '.join(antigos)}; o serviço não o deixa virar a saída padrão sozinho",
        ))
    return linhas


def _print_bloco_grafo_do_som() -> int:
    from hefesto_dualsense4unix.integrations.alto_falante_bt import (
        historico_das_saidas,
        modulos_do_servidor,
    )
    from hefesto_dualsense4unix.integrations.retrato_do_som import ler_o_pw_dump

    grafo = ler_o_pw_dump()
    if grafo is None:
        return 0
    linhas = _linhas_do_grafo_do_som(grafo, modulos_do_servidor(), historico_das_saidas())
    if not linhas:
        return 0
    _bloco("grafo do som (quem toca nos nós do Hefesto)", linhas,
           soft_wrap=True, highlight=False, markup=False)
    return _gravidade_das_linhas(linhas)


def _rodar_o_doctor(
    fix: bool,
    quiet: bool,
    fix_safe: bool,
    perfis: bool,
    como_json: bool,
) -> None:
    if perfis:
        rc_perfis = 1 if _print_bloco_perfis() else 0
        _entregar_o_json()
        raise typer.Exit(code=rc_perfis)

    rc = 0 if como_json else _rodar_o_doctor_sh(fix, quiet)

    rc = max(rc, _print_storm_block())

    if _print_bloco_perfis():
        rc = _GRAVIDADE_FAIL

    rc = max(rc, _print_bloco_contratos())

    rc = max(rc, _print_bloco_proton_fixado())
    rc = max(rc, _print_bloco_precache())

    rc = max(rc, _print_bloco_steam_em_caixa())

    rc = max(rc, _print_bloco_janela_nativa())

    rc = max(rc, _print_bloco_receitas())

    rc = max(rc, _print_bloco_entrada())

    rc = max(rc, _print_bloco_registro())
    rc = max(rc, _print_bloco_casos())
    rc = max(rc, _print_bloco_extensoes())
    rc = max(rc, _print_bloco_install())
    rc = max(rc, _print_bloco_grafo_do_som())

    linhas_do_daemon = asyncio.run(_daemon_checks())
    _bloco("daemon (via IPC)", linhas_do_daemon)
    rc = max(rc, _gravidade_das_linhas(linhas_do_daemon))
    rc = max(rc, _print_bloco_fios())
    _entregar_o_json()

    if fix_safe and not como_json:
        console.print("\n== fix-safe (sem sudo) ==")
        _run_script("scripts/disable_steam_input.sh", "--apply-quiet")
        _run_script("scripts/fix_wireplumber_default_source.sh", "--install")
        _run_script("scripts/install_snd_quirk.sh", "--runtime")
        _SAIDA.contando = False
        rc = max(rc, _print_storm_block())

    if _SAIDA.falhas:
        rc = _GRAVIDADE_FAIL
    if not como_json:
        console.print(f"\n{_o_veredito(rc)}", markup=False, highlight=False, soft_wrap=True)
    raise typer.Exit(code=rc)


def doctor_cmd(
    fix: bool = False,
    quiet: bool = False,
    fix_safe: bool = False,
    perfis: bool = False,
    como_json: bool = False,
    para_colar: bool = False,
) -> None:
    _SAIDA.quiet, _SAIDA.como_json, _SAIDA.achados = quiet, como_json, []
    _SAIDA.para_colar = para_colar
    _SAIDA.contando, _SAIDA.falhas, _SAIDA.avisos = True, 0, 0
    try:
        _rodar_o_doctor(fix, quiet, fix_safe, perfis, como_json)
    finally:
        _SAIDA.quiet, _SAIDA.como_json, _SAIDA.achados = False, False, []
        _SAIDA.para_colar = False
        _SAIDA.contando, _SAIDA.falhas, _SAIDA.avisos = True, 0, 0


__all__ = ["doctor_cmd"]
