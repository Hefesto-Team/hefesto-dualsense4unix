from __future__ import annotations

import asyncio
import contextlib
import itertools
import json
import os
import re
import shutil
import signal
import socket as rede
import tempfile
import time
import unicodedata
from collections import deque
from collections.abc import Iterator
from dataclasses import replace
from html import unescape
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, NamedTuple

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table

if TYPE_CHECKING:
    from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError, Resultado

app = typer.Typer(
    name="mod",
    help="Instala e controla as modificações, que rodam fora do serviço.",
    no_args_is_help=True,
)

console = Console(highlight=False, emoji=False)

_ORIGENS = {
    "oficial": "[green]oficial[/green]",
    "comunidade": "[yellow]comunidade[/yellow]",
    "local": "[cyan]local[/cyan]",
}


class Situacao(NamedTuple):
    tag: str
    frase: str
    recusas: str = ""


FALA_DO_CODIGO_DA_PORTA = {
    -32010: "sem a permissão", -32011: "o jogo escreve no canal", -32013: "não chegou ao aparelho",
    -32014: "passou do teto da porta", -32015: "sem vaga pelo rádio",
}


def _a_conta_da_porta(vivo: dict[str, Any], agora: float) -> str:
    from hefesto_dualsense4unix.mods.porta import recusas_da_linha

    conta = recusas_da_linha(vivo.get("recusas"), agora)
    if conta is None:
        return ""
    motivos = ", ".join(f"{FALA_DO_CODIGO_DA_PORTA.get(c, f'código {c}')} {n}"
                        for c, n in sorted(conta.por_motivo.items()) if n)
    ultima = conta.ultima.strip().rstrip(".")
    return (f"a porta recusou {conta.total} pedidos no último minuto"
            + (f" ({motivos})" if motivos else "") + (f"; o último: {ultima}" if ultima else ""))


def situacao_da_extensao(entrada: Any, vivo: dict[str, Any], manifesto: Any, *,
                         lugares: Any, agora: float) -> Situacao:
    from hefesto_dualsense4unix.mods.instalador import (
        aceitos_de,
        aviso_por_ver,
        quando_foi_o_gesto,
    )
    from hefesto_dualsense4unix.mods.manifesto import pedidos_do_sim, permissoes_novas

    estado = str(vivo.get("estado") or "")
    porque = " ".join(x for x in (str(vivo.get("motivo") or "").strip(),
                                  str(vivo.get("ultima_linha") or "").strip()) if x)
    sufixo = f": {porque}" if porque else ""
    if not entrada.ligada:
        if entrada.motivo_do_preparo:
            return Situacao("[WARN]", f"desligada, o preparo falhou: {entrada.motivo_do_preparo}")
        pede_o_sim = entrada.espera_o_sim or (manifesto is not None and bool(
            aviso_por_ver(entrada, manifesto)
            or permissoes_novas(aceitos_de(entrada), list(pedidos_do_sim(manifesto)))))
        if pede_o_sim:
            return Situacao("[INFO]", "desligada, espera o sim (a chave diz «Aceitar e ligar»)")
        quando = quando_foi_o_gesto(entrada.id, "desligar", lugares=lugares)
        if quando:
            return Situacao("[INFO]", f"desligada por gesto em {quando}")
        return Situacao("[INFO]", "desligada, instalada e ainda não ligada"
                        if not entrada.ligada_em else "desligada")
    conta = _a_conta_da_porta(vivo, agora)
    por_estado = {
        "rodando": Situacao("[ OK ]", "ligada e viva", conta),
        "declarativa": Situacao("[ OK ]", "ligada (sem processo: o que declara já vale)", conta),
        "ligando": Situacao(
            "[INFO]", f"ligada, o serviço está abrindo o processo{sufixo}", conta),
        "atualizando": Situacao("[INFO]", "ligada, atualizando", conta),
        "sem_resposta": Situacao(
            "[WARN]", f"ligada, o processo vive mas não se apresentou à porta{sufixo}", conta),
        "voltando": Situacao(
            "[WARN]", f"ligada, o processo caiu e o serviço o reabre{sufixo}", conta),
        "parou": Situacao("[WARN]", f"ligada, mas o processo parou{sufixo}", conta),
        "recusada": Situacao("[WARN]", f"ligada, mas o serviço a recusou{sufixo}", conta),
        "desligada": Situacao("[INFO]", "ligada no registro; o serviço ainda não a subiu", conta),
    }
    return por_estado.get(estado) or Situacao(
        "[INFO]", "ligada; o serviço não diz como a extensão está (parado?)", conta)


def _t(texto: object) -> str:
    limpo = "".join(
        "\ufffd" if unicodedata.category(c)[0] == "C" or c in "\u2028\u2029" else c
        for c in str(texto))
    return escape(limpo)


def _dizer(texto: object, estilo: str | None = None) -> None:
    console.print(_t(texto), style=estilo, soft_wrap=True)


def _recusar(exc: InstalacaoRecusadaError) -> typer.Exit:
    _dizer(exc.frase, "red")
    return typer.Exit(code=1)


def _mostrar_permissoes(permissoes: list[str], manifesto: Any = None) -> None:
    from hefesto_dualsense4unix.mods.manifesto import o_que_a_permissao_deixa
    from hefesto_dualsense4unix.mods.supervisor import frase_do_pedido

    if not permissoes:
        console.print("  [dim]nenhuma permissão[/dim]")
    for palavra in permissoes:
        frase = (frase_do_pedido(palavra, manifesto, ler_o_usb=True) if manifesto is not None
                 else o_que_a_permissao_deixa(palavra, manifesto))
        console.print(f"  [bold]{_t(palavra)}[/bold]: {_t(frase)}")


def _nomes_das_instaladas() -> dict[str, str]:
    from hefesto_dualsense4unix.mods.instalador import (
        InstalacaoRecusadaError,
        Lugares,
        ler_registro,
    )

    try:
        return {mod_id: e.nome for mod_id, e in ler_registro(Lugares.do_xdg().registro).items()}
    except InstalacaoRecusadaError:
        return {}


def frase_das_substituidas(ids: list[str], nomes: dict[str, str], entrou: str = "") -> str:
    from hefesto_dualsense4unix.mods.instalador import nome_na_frase

    if not ids:
        return ""
    citadas = [f"a «{nome_na_frase(mod_id, nomes.get(mod_id, ''), entrou)}»" for mod_id in ids]
    lista = citadas[0] if len(citadas) == 1 else f"{', '.join(citadas[:-1])} e {citadas[-1]}"
    return f"{'Saiu' if len(ids) == 1 else 'Saíram'} {lista}."


def _dizer_o_resultado(resultado: Resultado, verbo: str, nomes: dict[str, str]) -> None:
    entrada = resultado.entrada
    console.print(
        f"«{_t(entrada.nome)}» {_t(entrada.versao)} {verbo} "
        f"({_ORIGENS[entrada.origem]}, commit {_t(entrada.commit[:12] or 'sem git')}).",
        soft_wrap=True,
    )
    if resultado.substituidas:
        _dizer(frase_das_substituidas(resultado.substituidas, nomes, entrada.nome))
    if resultado.permissoes_novas:
        console.print("A extensão pede:")
        _mostrar_permissoes(resultado.permissoes_novas)
        console.print(f"Para ligar: [bold]hefesto-dualsense4unix mod ligar {_t(entrada.id)}[/bold]")
    elif not entrada.ligada:
        console.print(f"Para ligar: [bold]hefesto-dualsense4unix mod ligar {_t(entrada.id)}[/bold]")


@app.command("instalar")
def cmd_instalar(
    origem: str = typer.Argument(..., help="Endereço git ou pasta com o hefesto-mod.json."),
    ref: str | None = typer.Option(None, "--ref", help="A tag (ou o ramo) a instalar."),
    sim: bool = typer.Option(False, "--sim", help="Aceita o aviso da extensão sem perguntar."),
    trocar_endereco: bool = typer.Option(
        False, "--trocar-endereco",
        help="A extensão já instalada passa a vir deste endereço, com as opções e as permissões."),
) -> None:
    """Instala sem ligar. «Oficial» só com tag assinada pelo time; o resto é «comunidade»."""
    from hefesto_dualsense4unix.mods.instalador import (
        AvisoParaVerError,
        InstalacaoRecusadaError,
        instalar,
    )

    nomes = _nomes_das_instaladas()
    try:
        try:
            resultado = instalar(origem, ref=ref, aviso_visto="",
                                  trocar_o_endereco=trocar_endereco)
        except AvisoParaVerError as aviso:
            _dizer(aviso.frase)
            if not sim and not typer.confirm("Instalar mesmo assim?", default=False):
                console.print("Não instalei.")
                raise typer.Exit(code=1) from aviso
            resultado = instalar(origem, ref=ref, aviso_visto=aviso.aviso,
                                  trocar_o_endereco=trocar_endereco)
    except InstalacaoRecusadaError as exc:
        raise _recusar(exc) from exc
    _dizer_o_resultado(resultado, "instalada", nomes)


@app.command("de-fabrica")
def cmd_de_fabrica(
    de_novo: list[str] | None = typer.Option(  # noqa: B008
        None, "--de-novo",
        help="Traz de novo a extensão de fábrica que foi removida (repita para mais de uma)."),
) -> None:
    """Traz as extensões que o install traz de um endereço; o que já está fica como está, e a que
    foi removida só volta com --de-novo <id>."""
    from hefesto_dualsense4unix.mods.de_fabrica_por_endereco import trazer
    from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError

    try:
        feitos = trazer(de_novo=de_novo or ())
    except InstalacaoRecusadaError as exc:
        raise _recusar(exc) from exc
    falhou = False
    for feito in feitos:
        _dizer(f"{feito.id}: {feito.o_que.replace('_', ' ')}. {feito.frase}".rstrip())
        falhou = falhou or feito.o_que == "recusada"
    if falhou:
        raise typer.Exit(code=1)


@app.command("atualizar")
def cmd_atualizar(
    mod_id: str = typer.Argument(..., help="O id da modificação."),
    ref: str | None = typer.Option(None, "--ref", help="A tag nova."),
) -> None:
    """Baixa de novo; se a versão nova pede permissão nova, a extensão desliga até o «sim»."""
    from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError, atualizar

    nomes = _nomes_das_instaladas()
    try:
        resultado = atualizar(mod_id, ref=ref)
    except InstalacaoRecusadaError as exc:
        raise _recusar(exc) from exc
    _dizer_o_resultado(resultado, "atualizada", nomes)


@app.command("voltar")
def cmd_voltar(mod_id: str = typer.Argument(..., help="O id da modificação.")) -> None:
    """Devolve a versão de antes da atualização, com as permissões e as opções de então."""
    from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError, voltar

    try:
        entrada = voltar(mod_id, por="comando")
    except InstalacaoRecusadaError as exc:
        raise _recusar(exc) from exc
    _dizer(f"«{entrada.nome}» voltou para a versão {entrada.versao}.")


@app.command("listar")
def cmd_listar() -> None:
    """As modificações instaladas e o estado de cada uma."""
    from hefesto_dualsense4unix.mods.instalador import (
        InstalacaoRecusadaError,
        Lugares,
        ler_estado,
        ler_registro,
    )

    try:
        lugares = Lugares.do_xdg()
        registro = ler_registro(lugares.registro)
    except InstalacaoRecusadaError as exc:
        raise _recusar(exc) from exc
    if not registro:
        console.print("[dim]Nenhuma modificação instalada.[/dim]")
        return
    estado = ler_estado(lugares.estado)
    tabela = Table(show_header=True)
    tabela.add_column("Id", style="cyan")
    tabela.add_column("Versão")
    tabela.add_column("Origem")
    tabela.add_column("Estado")
    tabela.add_column("Motivo")
    for mod_id, entrada in sorted(registro.items()):
        vivo = estado.get(mod_id, {})
        agora = str(vivo.get("estado") or ("ligada" if entrada.ligada else "desligada"))
        motivo = str(vivo.get("motivo") or "")
        if vivo.get("ultima_linha"):
            motivo = f"{motivo} {vivo['ultima_linha']}".strip()
        if not entrada.ligada and not motivo:
            motivo = situacao_da_extensao(
                entrada, vivo, _o_manifesto_ou_nada(lugares, mod_id), lugares=lugares,
                agora=time.time()).frase
        tabela.add_row(_t(mod_id), _t(entrada.versao), _ORIGENS[entrada.origem], _t(agora),
                       _t(motivo))
    console.print(tabela)


def _o_manifesto_ou_nada(lugares: Any, mod_id: str) -> Any:
    from hefesto_dualsense4unix.mods.manifesto import ManifestoRecusadoError, ler_manifesto
    from hefesto_dualsense4unix.utils.logging_config import get_logger

    try:
        return ler_manifesto(lugares.codigo / mod_id, exigir_api=False)
    except (ManifestoRecusadoError, OSError) as exc:
        get_logger(__name__).debug("mods_manifesto_nao_le", mod=mod_id, erro=type(exc).__name__)
        return None


def _dizer_a_rede(manifesto: Any) -> None:
    from hefesto_dualsense4unix.mods.supervisor import frase_da_rede, frase_dos_aparelhos

    sem_aparelho = frase_dos_aparelhos(manifesto) if not manifesto.aparelhos else ""
    for frase in (frase_da_rede(manifesto), sem_aparelho):
        if manifesto.processo is not None and frase:
            _dizer(frase)
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import frase_do_fixador

    if "lancador" in manifesto.tipos and (frase := frase_do_fixador(manifesto.lancador)):
        _dizer(frase)


@app.command("permissoes")
def cmd_permissoes(mod_id: str = typer.Argument(..., help="O id da modificação.")) -> None:
    """O que a modificação instalada pede, uma linha por permissão."""
    from hefesto_dualsense4unix.mods.instalador import (
        InstalacaoRecusadaError,
        frase_do_preparo,
        manifesto_instalado,
    )
    from hefesto_dualsense4unix.mods.manifesto import pedidos_do_sim

    try:
        manifesto = manifesto_instalado(mod_id)
    except InstalacaoRecusadaError as exc:
        raise _recusar(exc) from exc
    _dizer(f"«{manifesto.nome}» pede:")
    _mostrar_permissoes(pedidos_do_sim(manifesto), manifesto)
    if manifesto.preparar:
        _dizer(frase_do_preparo(manifesto))
    _dizer_a_rede(manifesto)


def _fixar_o_proton_da_extensao(manifesto: Any) -> None:
    lancador = getattr(manifesto, "lancador", None)
    if not isinstance(lancador, dict) or not lancador.get("fixador"):
        return
    from hefesto_dualsense4unix.integrations.proton_pin import fixar_a_extensao_que_ligou

    fixar_a_extensao_que_ligou(manifesto.id)


@app.command("ligar")
def cmd_ligar(
    mod_id: str = typer.Argument(..., help="O id da modificação."),
    sim: bool = typer.Option(False, "--sim", help="Aceita as permissões sem perguntar."),
) -> None:
    """Mostra as permissões, pede o «sim» e liga."""
    from hefesto_dualsense4unix.mods.instalador import (
        InstalacaoRecusadaError,
        Lugares,
        aviso_por_ver,
        frase_do_preparo,
        ler_registro,
        ligar,
        manifesto_instalado,
    )
    from hefesto_dualsense4unix.mods.manifesto import pedidos_do_sim

    try:
        manifesto = manifesto_instalado(mod_id)
        entrada = ler_registro(Lugares.do_xdg().registro).get(mod_id)
    except InstalacaoRecusadaError as exc:
        raise _recusar(exc) from exc
    aviso = aviso_por_ver(entrada, manifesto) if entrada is not None else ""
    if aviso:
        _dizer(f"«{manifesto.nome}» avisa: {aviso}")
    _dizer(f"«{manifesto.nome}» pede:")
    _mostrar_permissoes(pedidos_do_sim(manifesto), manifesto)
    if manifesto.preparar and (entrada is None or entrada.preparada_em != entrada.instalada_em):
        _dizer(frase_do_preparo(manifesto))
    _dizer_a_rede(manifesto)
    if manifesto.processo is not None and shutil.which("bwrap") is None:
        if entrada is not None and entrada.sem_caixa:
            console.print(
                "Sem o bwrap, a extensão roda sem caixa e pode mais do que estas permissões.")
        else:
            console.print("Sem o bwrap, a extensão não abre: instale o bubblewrap.")
    if not sim and not typer.confirm("Ligar com estas permissões?", default=False):
        console.print("Não liguei.")
        raise typer.Exit(code=1)
    try:
        ligar(mod_id, permissoes_vistas=pedidos_do_sim(manifesto), aviso_visto=aviso, por="comando")
    except InstalacaoRecusadaError as exc:
        raise _recusar(exc) from exc
    _fixar_o_proton_da_extensao(manifesto)
    if manifesto.processo is not None:
        _dizer(f"«{manifesto.nome}» ligada; o serviço abre em um segundo.")
    elif manifesto.lancador is not None:
        _dizer(f"«{manifesto.nome}» ligada; os jogos aparecem na aba Experimental.")
    else:
        _dizer(f"«{manifesto.nome}» ligada.")


@app.command("desligar")
def cmd_desligar(mod_id: str = typer.Argument(..., help="O id da modificação.")) -> None:
    """Desliga; o serviço para o processo da modificação."""
    from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError, desligar

    try:
        entrada = desligar(mod_id, por="comando")
    except InstalacaoRecusadaError as exc:
        raise _recusar(exc) from exc
    _dizer(f"«{entrada.nome}» desligada.")


@app.command("sem-caixa")
def cmd_sem_caixa(
    mod_id: str = typer.Argument(..., help="O id da modificação."),
    desfazer: bool = typer.Option(False, "--desfazer", help="Volta a exigir a caixa."),
) -> None:
    """Sem o bwrap, deixa esta extensão rodar sem caixa, com tudo o que você pode."""
    from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError, rodar_sem_caixa

    try:
        entrada = rodar_sem_caixa(mod_id, not desfazer)
    except InstalacaoRecusadaError as exc:
        raise _recusar(exc) from exc
    if entrada.sem_caixa:
        _dizer(f"«{entrada.nome}» roda sem caixa quando o bwrap faltar.")
    else:
        _dizer(f"«{entrada.nome}» só abre na caixa.")


@app.command("remover")
def cmd_remover(mod_id: str = typer.Argument(..., help="O id da modificação.")) -> None:
    """Para, apaga o código, os dados e a linha do registro, e confere os três. O ``meu.css``
    fica: é escrita da pessoa, e reinstalar a extensão o encontra."""
    from hefesto_dualsense4unix.mods.instalador import (
        InstalacaoRecusadaError,
        o_css_que_fica,
        remover,
    )

    try:
        restos = remover(mod_id, avisar=_dizer)
    except InstalacaoRecusadaError as exc:
        raise _recusar(exc) from exc
    if restos:
        _dizer(f"«{mod_id}» não saiu inteira; ficou:", "red")
        for resto in restos:
            _dizer(f"  {resto}")
        raise typer.Exit(code=1)
    fica = o_css_que_fica(mod_id)
    if fica is None:
        _dizer(f"«{mod_id}» removida: o código, os dados e o registro não existem mais.")
        return
    _dizer(f"«{mod_id}» removida: o código, os dados e o registro não existem mais. "
           f"O seu CSS ficou em {fica}, e volta se você instalar a extensão de novo.")


_ARQUIVOS_COMUNS = (
    ("molde", "LICENSE.molde", "LICENSE"),
    ("molde", "pytest.ini.molde", "pytest.ini"),
    ("molde", "gitignore.molde", ".gitignore"),
    ("molde", "ci.yml.molde", ".github/workflows/ci.yml"),
)
ARQUIVOS_DO_MOLDE = {
    "processo": (
        ("molde", "hefesto-mod.json.molde", "hefesto-mod.json"),
        ("molde", "servidor.py.molde", "servidor.py"),
        ("molde", "README.md.molde", "README.md"),
        ("molde", "testes/test_servidor.py.molde", "testes/test_servidor.py"),
        *_ARQUIVOS_COMUNS,
    ),
    "lancador": (
        ("molde-de-lancador", "hefesto-mod.json.molde", "hefesto-mod.json"),
        ("molde-de-lancador", "leitor.py.molde", "leitor.py"),
        ("molde-de-lancador", "README.md.molde", "README.md"),
        ("molde-de-lancador", "test_leitor.py.molde", "testes/test_leitor.py"),
        *_ARQUIVOS_COMUNS,
    ),
}

GUIA_DA_EXTENSAO = ("https://github.com/Hefesto-Team/hefesto-dualsense4unix/blob/main/"
                    "docs/usage/criar-extensao.md")
CONTRATO_DA_PORTA = ("https://github.com/Hefesto-Team/hefesto-dualsense4unix/blob/main/"
                     "docs/protocol/porta-das-modificacoes.md")


def _nome_do_molde(mod_id: str) -> str:
    return " ".join(parte.capitalize() for parte in mod_id.replace("_", "-").split("-") if parte)


def criar_a_pasta_da_extensao(mod_id: str, destino: Path, nome: str = "",
                              tipo: str = "processo") -> list[str]:
    from hefesto_dualsense4unix.mods.kit import ARQUIVO_DO_KIT, PASTA_DO_MOLDE
    from hefesto_dualsense4unix.mods.manifesto import Manifesto

    Manifesto.model_validate({
        "id": mod_id, "nome": "x", "versao": "0.1.0", "api": ">=2,<3",
        "licenca": "GPL-3.0-or-later", "tipos": ["tema"], "permissoes": ["tema"]})
    destino.mkdir(parents=True, exist_ok=True)
    feitos: list[str] = []
    troca = {"{{id}}": mod_id, "{{nome}}": nome or _nome_do_molde(mod_id),
             "{{guia}}": GUIA_DA_EXTENSAO, "{{contrato}}": CONTRATO_DA_PORTA}
    for molde, origem, alvo in ARQUIVOS_DO_MOLDE[tipo]:
        texto = (PASTA_DO_MOLDE.parent / molde / origem).read_text(encoding="utf-8")
        for de, para in troca.items():
            texto = texto.replace(de, para.replace('"', ""))
        arquivo = destino / alvo
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(texto, encoding="utf-8")
        feitos.append(alvo)
    shutil.copyfile(ARQUIVO_DO_KIT, destino / "hefesto_mod.py")
    feitos.append("hefesto_mod.py")
    return feitos


@app.command("novo")
def cmd_novo(
    mod_id: str = typer.Argument(..., help="O id da extensão: minúsculas, dígitos, - e _."),
    em: Path | None = typer.Option(  # noqa: B008
        None, "--em", help="A pasta a criar; por padrão hefesto-mod-<id> aqui."),
    nome: str = typer.Option("", "--nome", help="O nome que a extensão mostra."),
    tipo: str = typer.Option(
        "processo", "--tipo",
        help="processo (pisca a luz de cada controle) ou lancador (lê uma pasta de jogos)."),
) -> None:
    """Cria uma extensão que já abre: manifesto, o kit, o exemplo do tipo, os testes, a licença
    e o CI. A de processo pisca a luz de cada controle; a de lançador lê uma pasta de jogos."""
    if tipo not in ARQUIVOS_DO_MOLDE:
        _dizer(f"O tipo «{tipo}» não existe: {' ou '.join(ARQUIVOS_DO_MOLDE)}.", "red")
        raise typer.Exit(code=1)
    destino = em or Path(f"hefesto-mod-{mod_id}")
    if destino.exists() and any(destino.iterdir()):
        _dizer(f"A pasta {destino} já existe e não está vazia: nada foi escrito.", "red")
        raise typer.Exit(code=1)
    try:
        feitos = criar_a_pasta_da_extensao(mod_id, destino, nome, tipo)
    except ValueError as exc:
        _dizer(f"O id «{mod_id}» não serve: minúsculas, dígitos, - e _, até 32.", "red")
        raise typer.Exit(code=1) from exc
    _dizer(f"Extensão «{mod_id}» criada em {destino}: {', '.join(feitos)}.")
    _dizer(f"Para conferir: hefesto-dualsense4unix mod validar {destino}")
    _dizer(f"O guia: {GUIA_DA_EXTENSAO}")


def _o_kit_da_pasta(pasta: Path) -> int | None:
    import re

    arquivo = pasta / "hefesto_mod.py"
    if not arquivo.is_file():
        return None
    texto = arquivo.read_text(encoding="utf-8", errors="replace")
    achou = re.search(r"^VERSAO_DO_KIT = (\d+)$", texto, re.MULTILINE)
    return int(achou.group(1)) if achou else 0


PASTAS_DE_PROVA = frozenset({"testes", "tests", "test", "mockup", "ferramentas"})


def _e_de_prova(arquivo: str) -> bool:
    partes = arquivo.split("/")
    nome = partes[-1]
    return bool(PASTAS_DE_PROVA.intersection(partes[:-1])) or nome == "conftest.py" or (
        nome.startswith("test_") or nome.endswith("_test.py"))


def as_importacoes_de_dentro(pasta: Path) -> tuple[list[str], list[str]]:
    from hefesto_dualsense4unix.mods.kit.hefesto_mod import importacoes_de_dentro

    defeitos: list[str] = []
    avisos: list[str] = []
    for achada in importacoes_de_dentro(pasta):
        if _e_de_prova(achada.arquivo):
            avisos.append(f"{achada.arquivo}:{achada.linha} importa {achada.modulo} por dentro; "
                          "o teste e a ferramenta alcançam o Hefesto pela porta.")
        else:
            defeitos.append(f"{achada.arquivo}:{achada.linha} importa {achada.modulo}: o código "
                            "da extensão alcança o Hefesto só pela porta.")
    return defeitos, avisos


def os_defeitos_da_pasta(pasta: Path) -> tuple[Any, list[str], list[str]]:
    from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError, _conferir_o_lancador
    from hefesto_dualsense4unix.mods.kit import ARQUIVO_DO_KIT
    from hefesto_dualsense4unix.mods.manifesto import ler_manifesto

    manifesto = ler_manifesto(pasta)
    defeitos, avisos = as_importacoes_de_dentro(pasta)
    try:
        _conferir_o_lancador(manifesto, pasta)
    except InstalacaoRecusadaError as recusa:
        defeitos.append(recusa.frase)
    if manifesto.processo is not None:
        for argumento in manifesto.processo.executar[1:]:
            if not argumento.startswith("-") and not (pasta / argumento).is_file():
                defeitos.append(f"o processo abre {argumento}, que não está na pasta.")
                break
    do_pacote = _o_kit_da_pasta(ARQUIVO_DO_KIT.parent)
    try:
        da_pasta = _o_kit_da_pasta(pasta)
    except OSError as erro:
        defeitos.append(
            f"o hefesto_mod.py da pasta não se lê: {erro.strerror or type(erro).__name__}.")
        da_pasta = None
    if da_pasta is not None and do_pacote is not None and da_pasta < do_pacote:
        defeitos.append(
            f"o hefesto_mod.py da pasta é o kit {da_pasta} e este Hefesto traz o {do_pacote}: "
            "copie o arquivo de novo.")
    return manifesto, defeitos, avisos


@app.command("validar")
def cmd_validar(
    pasta: Path = typer.Argument(  # noqa: B008
        Path(), help="A pasta da extensão (a de agora, por padrão)."),
    ler_os_jogos: bool = typer.Option(
        False, "--ler-os-jogos",
        help="Roda o leitor da extensão, na caixa, e diz os jogos que ficariam sem atalho."),
) -> None:
    """Confere a pasta como o instalador a confere, sem instalar nada nem rodar a extensão."""
    from hefesto_dualsense4unix.mods.manifesto import ManifestoRecusadoError, pedidos_do_sim

    try:
        manifesto, defeitos, avisos = os_defeitos_da_pasta(pasta)
    except ManifestoRecusadoError as exc:
        _dizer(exc.frase, "red")
        raise typer.Exit(code=1) from exc
    for aviso in avisos:
        _dizer(aviso, "yellow")
    for defeito in defeitos:
        _dizer(defeito, "red")
    if defeitos:
        raise typer.Exit(code=1)
    _dizer(f"«{manifesto.nome}» {manifesto.versao} confere. Pede:")
    _mostrar_permissoes(pedidos_do_sim(manifesto), manifesto)
    _dizer_os_jogos_sem_atalho(manifesto, pasta, ler_os_jogos)


TETO_DOS_JOGOS_SEM_ATALHO = 20


def _dizer_os_jogos_sem_atalho(manifesto: Any, pasta: Path, ler: bool) -> None:
    from hefesto_dualsense4unix.integrations import atalhos_dos_lancadores as atalhos
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    bloco = censo.lancador_da_modificacao(manifesto.id, manifesto.lancador, pasta) \
        if manifesto.lancador is not None else None
    if bloco is None or not bloco.atalhos_dos_jogos or bloco.leitor is None:
        return
    if not ler:
        _dizer("Os jogos sem atalho de menu se dizem com --ler-os-jogos, que roda o leitor da "
               "extensão na caixa.")
        return
    biblioteca = censo.ler_por_processo(replace(bloco.leitor, sem_caixa=False), bwrap=True)
    if biblioteca.estado != censo.LIDO:
        motivo = "; ".join(biblioteca.erros) or biblioteca.estado
        _dizer(f"A leitura dos jogos não se fez: {motivo}.")
        return
    fora = atalhos.os_sem_atalho(bloco, biblioteca)
    instalados = len(biblioteca.instalados)
    if not fora:
        _dizer(f"Os {instalados} jogos instalados da leitura ganham o atalho de menu.")
        return
    _dizer(f"{len(fora)} de {instalados} jogos instalados da leitura não ganhariam o atalho "
           "de menu:")
    for nome, motivo in fora[:TETO_DOS_JOGOS_SEM_ATALHO]:
        _dizer(f"  {nome}: {motivo}.")
    if len(fora) > TETO_DOS_JOGOS_SEM_ATALHO:
        _dizer(f"  e mais {len(fora) - TETO_DOS_JOGOS_SEM_ATALHO}.")


@app.command("diario")
def cmd_diario(
    mod_id: str = typer.Argument(..., help="O id da extensão."),
    linhas: int = typer.Option(40, "--linhas", min=1, max=500, help="Quantas linhas."),
) -> None:
    """O que a extensão registrou: a saída do processo e os gestos que a tocaram."""
    from hefesto_dualsense4unix.mods.instalador import (
        InstalacaoRecusadaError,
        ler_o_diario_da_extensao,
    )

    try:
        achadas = ler_o_diario_da_extensao(mod_id, linhas=linhas)
    except InstalacaoRecusadaError as exc:
        raise _recusar(exc) from exc
    if not achadas:
        _dizer(f"O diário de «{mod_id}» está vazio.")
        return
    for linha in achadas:
        _dizer(f"{linha.hora}  {linha.texto}")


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


def _recusar_com(frase: str) -> typer.Exit:
    _dizer(frase, "red")
    return typer.Exit(code=1)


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
        from hefesto_dualsense4unix.daemon.subsystems import tato_vivo
        from hefesto_dualsense4unix.profiles.schema import MODO_AUTOMATICO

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

    def _chave(self, uniq: str) -> str:
        from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

        return norm_mac(uniq) or uniq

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
                    await asyncio.wait_for(fim.wait(), PASSO_DO_ENSAIO_S)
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


__all__ = ["app"]
