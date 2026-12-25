from __future__ import annotations

import contextlib
import json
import shutil
import time
import unicodedata
from dataclasses import replace
from pathlib import Path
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


def _dizer(texto: object, estilo: str | None = None, onde: Console | None = None) -> None:
    (onde or console).print(_t(texto), style=estilo, soft_wrap=True)


def _recusar(exc: InstalacaoRecusadaError) -> typer.Exit:
    _dizer(exc.frase, "red")
    return typer.Exit(code=1)


def _recusar_com(frase: str, onde: Console | None = None) -> typer.Exit:
    _dizer(frase, "red", onde)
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

    por_motivo: dict[str, list[str]] = {}
    for um in fixar_a_extensao_que_ligou(manifesto.id).fora:
        por_motivo.setdefault(um.porque, []).append(um.jogo)
    for porque, jogos in por_motivo.items():
        quem = f"{len(jogos)} jogos" if len(jogos) > 1 else jogos[0]
        onde = f" em {quem}" if quem else ""
        _dizer(f"Proton não fixado{onde}: {porque}.")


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
    if manifesto.processo is not None:
        _dizer(f"«{manifesto.nome}» ligada; o serviço abre em um segundo.")
    elif manifesto.lancador is not None:
        _dizer(f"«{manifesto.nome}» ligada; os jogos aparecem na aba Experimental.")
    else:
        _dizer(f"«{manifesto.nome}» ligada.")
    _fixar_o_proton_da_extensao(manifesto)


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


@app.command("validar")
def cmd_validar(
    pasta: Path = typer.Argument(  # noqa: B008
        Path(), help="A pasta da extensão (a de agora, por padrão)."),
    ler_os_jogos: bool = typer.Option(
        False, "--ler-os-jogos",
        help="Roda o leitor da extensão, na caixa, e diz os jogos que ficariam sem atalho."),
    casa: Path | None = typer.Option(  # noqa: B008
        None, "--casa", help="Com --ler-os-jogos: a pasta que o leitor vê como HOME."),
    como_json: bool = typer.Option(
        False, "--json", help="Com --ler-os-jogos: os jogos lidos, em JSON (scripts)."),
) -> None:
    """Confere a pasta como o instalador a confere, sem instalar nada nem rodar a extensão."""
    from hefesto_dualsense4unix.mods.instalador import (
        InstalacaoRecusadaError,
        os_defeitos_da_pasta,
    )
    from hefesto_dualsense4unix.mods.manifesto import ManifestoRecusadoError, pedidos_do_sim

    fala = Console(stderr=True, highlight=False, emoji=False) if como_json else console
    if (casa is not None or como_json) and not ler_os_jogos:
        raise _recusar_com("O --casa e o --json acompanham o --ler-os-jogos.", fala)
    pasta = pasta.resolve()
    try:
        manifesto, defeitos, avisos = os_defeitos_da_pasta(pasta)
    except ManifestoRecusadoError as exc:
        _dizer(exc.frase, "red", fala)
        raise typer.Exit(code=1) from exc
    for aviso in avisos:
        _dizer(aviso, "yellow", fala)
    for defeito in defeitos:
        _dizer(defeito, "red", fala)
    if defeitos:
        raise typer.Exit(code=1)
    if casa is not None or como_json:
        try:
            _dizer_os_jogos_da_casa(manifesto, pasta, casa, como_json)
        except InstalacaoRecusadaError as exc:
            _dizer(exc.frase, "red", fala)
            raise typer.Exit(code=1) from exc
        return
    _dizer(f"«{manifesto.nome}» {manifesto.versao} confere. Pede:")
    _mostrar_permissoes(pedidos_do_sim(manifesto), manifesto)
    _dizer_os_jogos_sem_atalho(manifesto, pasta, ler_os_jogos)


TETO_DOS_JOGOS_SEM_ATALHO = 20
CAMPOS_DO_JOGO_LIDO = (
    "chave", "nome", "janela", "titulo_do_jogo", "proton", "abrir", "instalado")


def _dizer_os_jogos_da_casa(manifesto: Any, pasta: Path, casa: Path | None,
                            como_json: bool) -> None:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo
    from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError, na_casa

    bloco = censo.lancador_da_modificacao(manifesto.id, manifesto.lancador, pasta) \
        if manifesto.lancador is not None else None
    if bloco is None or bloco.leitor is None:
        raise InstalacaoRecusadaError(f"«{manifesto.nome}» não tem leitor de jogos.")
    with na_casa(casa) if casa is not None else contextlib.nullcontext():
        biblioteca = censo.ler_por_processo(replace(bloco.leitor, sem_caixa=False), bwrap=True)
        lida = biblioteca.estado == censo.LIDO
        if como_json:
            typer.echo(json.dumps({
                "estado": biblioteca.estado, "erros": biblioteca.erros,
                "jogos": [{**{campo: getattr(jogo, campo) for campo in CAMPOS_DO_JOGO_LIDO},
                           "caminho": str(jogo.caminho or "")} for jogo in biblioteca.jogos]}))
        else:
            _dizer(biblioteca.resumo)
            if lida and bloco.atalhos_dos_jogos:
                _dizer_os_sem_atalho(bloco, biblioteca)
    if not lida:
        raise typer.Exit(code=1)


def _dizer_os_jogos_sem_atalho(manifesto: Any, pasta: Path, ler: bool) -> None:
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
    _dizer_os_sem_atalho(bloco, biblioteca)


def _dizer_os_sem_atalho(bloco: Any, biblioteca: Any) -> None:
    from hefesto_dualsense4unix.integrations import atalhos_dos_lancadores as atalhos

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


from hefesto_dualsense4unix.cli import ensaio_de_extensao  # noqa: E402, F401

__all__ = ["app"]
