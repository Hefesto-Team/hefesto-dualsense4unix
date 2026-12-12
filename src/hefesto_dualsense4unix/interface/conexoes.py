from __future__ import annotations

import html
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from hefesto_dualsense4unix.app.actions.home_actions import palavra_do_transporte
from hefesto_dualsense4unix.core.controller import transporte_canonico
from hefesto_dualsense4unix.core.modos import nomes_do_cartao
from hefesto_dualsense4unix.integrations.dicas_da_conexao import PALAVRA_DO_NIVEL
from hefesto_dualsense4unix.integrations.virtual_pad import MODOS as MODOS_DO_PAD

TRACO = "—"

FAMILIAS: frozenset[str] = frozenset(
    {"mesa", "controle", "exame", "ordem", "adaptador", "vizinho", "pista", "rodape"}
)


SEM_FONTE: tuple[tuple[str, str, str], ...] = (
    (
        "exame.quando",
        'A tela diz "Examinado há 3 minutos". O exame não guarda quando correu: '
        "`exame_da_mesa` devolve os cinco `Item` e nenhum carimbo de tempo.",
        "MIGRA-CONEXOES-07 — quem der o carimbo dá o texto.",
    ),
    (
        "controle.*.mascara",
        "A tela mostra uma máscara POR CONTROLE (o mockup pinta quatro "
        "diferentes). O produto guarda UMA por máquina, em "
        "`state['gamepad_emulation']['flavor']` — o item de `controllers` não "
        "tem o campo.",
        "Contradição NOVA, sem sprint: não está no §0 do índice desta onda.",
    ),
    (
        "controle.*.mic.escopo",
        "A tela oferece a escolha por controle. O produto guarda um valor por "
        "máquina, em `state['mic_button_toggles_system']`.",
        "MIGRA-CONEXOES-06 — §0.7 do índice, e é decisão do produto.",
    ),
    (
        "vizinho.*.qual",
        "O que cada rádio vizinho É ('Wi-Fi', 'Teclado'...) é declaração do usuário, "
        "guardada em `maquina.json`. Sem declaração o produto sabe o "
        "vid:pid e mais nada — e adivinhar pelo vid:pid seria inventar.",
        "Já responde: `ordens_da_mesa.Leitura.nomes_declarados` quando existe.",
    ),
)


class EnderecoInvalido(ValueError):  # noqa: N818
    ...


def familia_de(endereco: str) -> str:
    familia = endereco.split(".", 1)[0]
    if familia not in FAMILIAS:
        raise EnderecoInvalido(
            f"{endereco!r}: família {familia!r} não é uma das {sorted(FAMILIAS)}"
        )
    return familia


def endereco_por_posicao(endereco: str) -> bool:
    return any(
        pedaco[:1] == "p" and pedaco[1:].isdigit() for pedaco in endereco.split(".")
    )


def v(*partes: str) -> str:
    endereco = ".".join(str(p) for p in partes)
    familia_de(endereco)
    if endereco_por_posicao(endereco):
        raise EnderecoInvalido(
            f"{endereco!r}: endereço por POSIÇÃO. A chave de um controle é o "
            "uniq — p1..p4 é a mesa de exemplo do mockup."
        )
    return endereco


def _e(texto: object) -> str:
    return html.escape(str(texto), quote=True)


NOME_DA_MASCARA = nomes_do_cartao(MODOS_DO_PAD)


@dataclass(frozen=True)
class Controle:
    uniq: str
    jogador: int
    via: str
    bateria: int | None
    plastico: str = ""
    cor_nome: str = ""
    fabricante: str = "Sony"
    mic_ligado: bool = True

    @property
    def nome(self) -> str:
        pedacos = [self.fabricante, f"Player {self.jogador}"]
        if self.cor_nome:
            pedacos.append(self.cor_nome)
        pedacos.append(palavra_do_transporte(self.via))
        return " • ".join(pedacos)

    @property
    def texto_da_bateria(self) -> str:
        return TRACO if self.bateria is None else f"{self.bateria}%"

    @property
    def pelo_radio(self) -> bool:
        return transporte_canonico(self.via) != "usb"

    @property
    def texto_do_microfone(self) -> str:
        estado = "Ligado" if self.mic_ligado else "Desligado"
        if self.pelo_radio:
            return f"{estado}, pelo {palavra_do_transporte('bt')} • Pela ponte"
        return f"{estado}, pelo {palavra_do_transporte('usb')} • Placa do controle"


def texto_da_contagem(controles: Sequence[Controle]) -> str:
    radio = sum(1 for c in controles if c.pelo_radio)
    usb = len(controles) - radio
    pedacos = [f"{len(controles)} {'controle' if len(controles) == 1 else 'controles'}"]
    if usb:
        pedacos.append(f"{usb} {palavra_do_transporte('usb')}")
    if radio:
        pedacos.append(f"{radio} {palavra_do_transporte('bt')}")
    return " • ".join(pedacos)


SEGUE_O_GLOBAL = "Segue o global"


def por_cento(fracao: float) -> str:
    return f"{round(fracao * 100)}% da força"


def fala_do_teto(chave: str | None) -> str:
    from hefesto_dualsense4unix.core.rumble import SEM_TETO, teto_do_orcamento

    teto = teto_do_orcamento(chave)
    return str(SEM_TETO) if teto is None else por_cento(teto)


CASA_DO_TETO_GLOBAL = "Perfil de bateria"
ABA_DO_TETO_GLOBAL = "Sistema"


def _o_botao_da_dica(acao: Any, classe: str) -> str:
    rotulo = _e(acao.rotulo)
    if acao.href:
        return f'<a class="btn {classe}" href="{_e(acao.href)}">{rotulo}</a>'
    dados = "".join(f' data-{_e(k)}="{_e(v)}"' for k, v in acao.dados)
    dica = f' title="{_e(acao.titulo)}"' if acao.titulo else ""
    return (f'<button class="btn {classe}" type="button" data-gesto="{_e(acao.gesto)}"'
            f'{dados}{dica}>{rotulo}</button>')


def _o_x_da_dica(acao: Any) -> str:
    dados = "".join(f' data-{_e(k)}="{_e(v)}"' for k, v in acao.dados)
    return (f'<button class="cd-x" type="button" data-gesto="{_e(acao.gesto)}"{dados} '
            f'aria-label="{_e(acao.rotulo)}" data-dica="{_e(acao.titulo or acao.rotulo)}">'
            "\u00d7</button>")


def _o_cartao_da_dica(dica: Any, n: int, icone: Callable[[str], str]) -> str:
    nome = ", ".join(t for t in (dica.titulo, dica.assunto) if t)
    detalhe = f'<p class="cd-detalhe">{_e(dica.detalhe)}</p>' if dica.detalhe else ""
    desenho = (
        f'<p class="cd-pic" aria-label="De {_e(dica.de)} para {_e(dica.para)}">'
        f'<span>{_e(dica.de)}</span><i aria-hidden="true">→</i><span>{_e(dica.para)}</span></p>'
        if dica.de and dica.para else "")
    x = _o_x_da_dica(dica.ignorar) if dica.ignorar is not None and not dica.calada else ""
    porque = " ".join(t for t in (dica.porque, dica.cura) if t)
    no_titulo = f' data-dica="{_e(porque)}"' if porque else ""
    return (
        f'<section class="cartao-dica nivel-{_e(dica.nivel)}{" calada" if dica.calada else ""}" '
        f'role="region" aria-label="{_e(PALAVRA_DO_NIVEL[dica.nivel])}: {_e(nome)}" '
        f'data-dica-id="{_e(dica.chave)}" style="--lt-i:{n}"><div class="cd-cab">'
        f'<span class="cd-ic">{icone(dica.icone)}</span><h4 id="dica-{n}-t"{no_titulo}>'
        f'<span class="t">{_e(dica.titulo)}</span></h4>{x}</div>'
        f"{detalhe}{desenho}"
        f'<div class="cd-acao">{_o_botao_da_dica(dica.acao, "cd-botao")}</div></section>')


PIXELS_POR_SEGUNDO_DO_LETREIRO = 70
LARGURA_DE_REFERENCIA_DO_LETREIRO = 1150
SEGUNDOS_DE_CADA_AVISO_PARADO = 6


def _largura_do_aviso(dica: Any) -> int:
    letras = len(dica.titulo) + len(dica.detalhe or "") + len(dica.de) + len(dica.para)
    return 7 * letras + 7 * len(dica.acao.rotulo) + 150


def segundos_do_letreiro(visiveis: Sequence[Any]) -> int:
    trilho = LARGURA_DE_REFERENCIA_DO_LETREIRO + sum(_largura_do_aviso(d) for d in visiveis)
    return max(10, round(trilho / PIXELS_POR_SEGUNDO_DO_LETREIRO))


def html_das_dicas(painel: Any, icone: Callable[[str], str] = lambda _nome: "") -> str:
    if not painel.visiveis:
        return ""
    n = len(painel.visiveis)
    avisos = "".join(
        _o_cartao_da_dica(d, i, icone) for i, d in enumerate(painel.visiveis))
    return (f'<div class="dicas"><div class="letreiro lt-n{n}" data-hef-volta role="marquee" '
            f'aria-label="Avisos" style="--lt-dur:{segundos_do_letreiro(painel.visiveis)}s;'
            f'--lt-n:{n}"><div class="lt-trilho">{avisos}</div></div></div>')


RESPOSTAS_DO_VIZINHO = (
    "— O que é? —",
    "Wi-Fi",
    "Teclado",
    "Mouse",
    "Webcam",
    "Caixa de som",
    "Outro",
    "Não sei",
)


DICA_NOVA_ENTRADA = "Cria uma entrada nova nesta face, com o próximo número livre."


def _primeira_maiuscula(frase: str) -> str:
    return frase[:1].upper() + frase[1:]


def html_do_mapa(
    faces: Sequence[Mapping[str, Any]],
    *,
    quem_esta: Mapping[str, tuple[str, str]],
    extensoes: Mapping[str, str],
    veredito_de: Any,
    rotulos: Mapping[str, str],
    dicas: Mapping[str, str],
    nomes: Mapping[str, str] | None = None,
    nomes_das_entradas: Mapping[str, str] | None = None,
    pergunta: Mapping[str, Any] | None = None,
) -> str:
    def quadrado(numero: str, esticada: bool = False) -> str:
        classe, texto, porque = veredito_de(numero, esticada)
        dentro = quem_esta.get(numero)
        texto, porque = _primeira_maiuscula(texto), _primeira_maiuscula(porque)
        tomada = not dentro and classe == "cheia" and bool(porque)
        corpo = _primeira_maiuscula(
            dentro[0] if dentro else porque if tomada else rotulos["vazia"])
        linhas = [f'<span class="mm-n">{_e(numero)}</span>',
                  f'<span class="mm-c{"" if dentro or tomada else " mm-vazia"}">{_e(corpo)}</span>']
        if esticada:
            por_extensao = _primeira_maiuscula(rotulos["por_extensao"])
            linhas.append(f'<span class="mm-ext">{_e(por_extensao)}</span>')
        linhas.append(f'<span class="mm-v">{_e(texto)}</span>')
        return (f'<button class="mm-sq" data-v="{_e(classe)}" '
                f'data-gesto="escolher-entrada" data-entrada="{_e(numero)}" '
                f'title="{_e(porque)}">' + "".join(linhas) + "</button>")

    face_da_entrada = {n: str(f.get("nome", "")) for f in faces for n in f.get("portas", [])}

    if not faces:
        from hefesto_dualsense4unix.interface.logica_do_mapa import (
            DICA_SEM_FACE,
            ROTULO_SEM_FACE,
        )

        return (f'            <div class="tn-frase" title="{_e(DICA_SEM_FACE)}">'
                f'{_e(ROTULO_SEM_FACE)}</div>')

    blocos = []
    for indice, face in enumerate(faces):
        grade = "".join(f'<div class="mm-cel">{quadrado(str(n))}</div>'
                        for n in face.get("portas", []))
        blocos.append(
            f'''            <div class="mm-face" data-face="{indice}">
              <div class="mm-face-cab"><span class="mm-face-nome">{_e(face.get("nome", ""))}</span>
                <button class="btn mini" data-gesto="nova-entrada" data-face="{indice}" '''
            f'''title="{_e(dicas["nova_entrada"])}">{_e(rotulos["nova_entrada"])}</button></div>
              <div class="mm-grade">{grade}</div>
            </div>''')

    from hefesto_dualsense4unix.interface import logica_do_mapa as _mm
    from hefesto_dualsense4unix.utils.rotulo_da_entrada import (
        MAXIMO_DO_NOME_DA_ENTRADA,
        com_artigo,
        na_frase,
        rotulo,
    )

    nomes = nomes or {}
    nomes_das_entradas = nomes_das_entradas or {}
    aberta = bool(pergunta and pergunta.get("aberta"))
    celulas = "".join(
        f'<div class="mm-cel">{quadrado(filha, esticada=True)}'
        + (f'<span class="mm-hub-nome">{_e(nomes[filha])}</span>' if nomes.get(filha) else "")
        + f'<span class="mm-ligado">{_e(_mm.ROTULO_LIGADO)} '
        + com_artigo(f'<b>{_e(na_frase(mae, nomes_das_entradas.get(mae)))}</b>', em=True)
        + f' <span class="mudo">· {_e(face_da_entrada.get(mae, ""))}</span></span></div>'
        for mae, filha in extensoes.items())
    pergunta_html = ""
    if aberta:
        gravar = 'data-gesto="novo-hub-gravar" data-hef-forma="hub-pergunta"'
        cancelar = 'data-gesto="novo-hub-cancelar"'
        opcoes = "".join(
            f'<option value="{_e(n)}">'
            f'{_e(_primeira_maiuscula(rotulo(n, nomes_das_entradas.get(n))))}</option>'
            for n in (pergunta or {}).get("entradas", ()))
        pergunta_html = (
            f'''
              <div class="hub-pergunta" id="hub-pergunta">
                <label class="hub-rot">{_e(_mm.ROTULO_LIGADO)}
                  <select class="hub-sel" data-linha="hub-entrada">{opcoes}</select></label>
                <input class="mm-campo hub-nome" type="text" data-linha="hub-nome"
                  maxlength="{MAXIMO_DO_NOME_DA_ENTRADA}"
                  placeholder="{_e(_mm.NOME_DO_HUB_EM_BRANCO)}">
                <button class="btn" {gravar}>{_e(_mm.ROTULO_ACRESCENTAR)}</button>
                <button class="btn" {cancelar}>{_e(_mm.ROTULO_CANCELAR)}</button>
              </div>''')
    expandido = "true" if aberta else "false"
    blocos.append(
        f'''            <div class="mm-face" data-face="hubs">
              <div class="mm-face-cab"><span class="mm-face-nome">Hubs e extensões</span>
                <button class="btn mini" data-gesto="novo-hub" aria-expanded="{expandido}" '''
        f'''title="{_e(_mm.DICA_NOVO_HUB)}">{_e(_mm.ROTULO_NOVO_HUB)}</button></div>{pergunta_html}
              <div class="mm-grade mm-grade-hubs">{celulas}</div>
            </div>''')
    return "\n".join(blocos)
