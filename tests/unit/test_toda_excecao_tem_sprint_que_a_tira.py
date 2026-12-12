"""Toda exceção tem dona (VERDE-NAO-E-PROVA-01, passo 2)."""
from __future__ import annotations

import ast
import io
import re
import subprocess
import tokenize
from dataclasses import dataclass
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
SPRINTS = RAIZ / "docs" / "process" / "sprints"
ESTE = "tests/unit/test_toda_excecao_tem_sprint_que_a_tira.py"

RAIZES = re.compile(
    r"ISENT|ISENC|EXCEC|ACEIT|PODEM|TOLERAD|DIVIDA|PENDENT|(?<!DES)CONHECID"
    r"|PERMITID|SEM_DONO|SEM_MAO|SEM_CAMINHO|APOSENTAD|FORA_DO|_HOJE\b|^HOJE"
    r"|IGNORAD|LIBERAD|PERDOAD|DISPENS"
)
_ATRIBUICAO = re.compile(r"^(_?[A-Z][A-Z0-9_]*)\s*(?::[^=\n]*)?=", re.M)
_MARCA = re.compile(r"#:?\s*(sai com|fica):\s*(\S.*)$")
_ID = re.compile(r"[A-Z0-9][A-Z0-9-]*[A-Z0-9]")
_FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)
ESTADOS_VIVOS = frozenset({"aberta", "espera-teste-no-aparelho"})
_RECIPIENTES = frozenset({"frozenset", "set", "tuple", "list", "dict"})
_NAO_E_RECIPIENTE = object()


@dataclass(frozen=True)
class Lista:
    """Uma lista achada pelo censo, com o endereço de cada entrada."""

    arquivo: str
    nome: str
    linha: int
    entradas: tuple[tuple[int, int], ...] | None
    marcas: tuple[tuple[int, str, str], ...]
    acima: frozenset[int]

    @property
    def chave(self) -> str:
        return f"{self.arquivo}::{self.nome}"


def _entradas(valor: ast.expr | None) -> object:
    if isinstance(valor, ast.Dict):
        return tuple(((k or v).lineno, v.end_lineno or v.lineno)
                     for k, v in zip(valor.keys, valor.values, strict=True))
    if isinstance(valor, (ast.List, ast.Tuple, ast.Set)):
        return tuple((e.lineno, e.end_lineno or e.lineno) for e in valor.elts)
    if (isinstance(valor, ast.Call) and isinstance(valor.func, ast.Name)
            and valor.func.id in _RECIPIENTES):
        return _entradas(valor.args[0]) if valor.args else ()
    if isinstance(valor, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
        return None
    return _NAO_E_RECIPIENTE


def _marcas(texto: str) -> tuple[tuple[int, str, str], ...]:
    achadas = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(texto).readline):
            if tok.type == tokenize.COMMENT and (m := _MARCA.search(tok.string)):
                achadas.append((tok.start[0], m.group(1), m.group(2).strip()))
    except (tokenize.TokenError, SyntaxError):
        pass
    return tuple(achadas)


def listas_do_arquivo(raiz: Path, relativo: str) -> list[Lista]:
    """As listas de exceção de UM arquivo, pelo nome."""
    texto = (raiz / relativo).read_text(encoding="utf-8")
    if not any(RAIZES.search(nome) for nome in _ATRIBUICAO.findall(texto)):
        return []
    try:
        arvore = ast.parse(texto)
    except SyntaxError:
        return []
    linhas = texto.splitlines()
    marcas = _marcas(texto)
    achadas = []
    for no in arvore.body:
        if isinstance(no, ast.Assign):
            nomes = [a.id for a in no.targets if isinstance(a, ast.Name)]
        elif isinstance(no, ast.AnnAssign) and isinstance(no.target, ast.Name):
            nomes = [no.target.id]
        else:
            continue
        entradas = _entradas(no.value)
        if entradas is _NAO_E_RECIPIENTE:
            continue
        k = no.lineno - 1
        while k > 0 and linhas[k - 1].lstrip().startswith("#"):
            k -= 1
        for nome in nomes:
            if nome == nome.upper() and RAIZES.search(nome):
                achadas.append(Lista(relativo, nome, no.lineno, entradas,  # type: ignore[arg-type]
                                     marcas, frozenset(range(k + 1, no.lineno))))
    return achadas


def _versionados(raiz: Path) -> list[str]:
    feito = subprocess.run(["git", "-C", str(raiz), "ls-files", "--", "tests", "scripts"],
                           capture_output=True, text=True, timeout=60, check=False)
    return sorted(r for r in feito.stdout.split("\n") if r.endswith(".py") and r != ESTE)


def censo(raiz: Path = RAIZ, arquivos: list[str] | None = None) -> dict[str, Lista]:
    """Toda lista de exceção dos arquivos versionados de `tests/` e `scripts/`."""
    achadas: dict[str, Lista] = {}
    for relativo in _versionados(raiz) if arquivos is None else arquivos:
        for lista in listas_do_arquivo(raiz, relativo):
            achadas[lista.chave] = lista
    return achadas


def dona(lista: Lista, ini: int, fim: int) -> tuple[str, str] | None:
    """A marca que vale para a entrada `[ini, fim]`, ou `None`."""
    spans = lista.entradas or ()
    propria = [(t, r) for n, t, r in lista.marcas if ini <= n <= fim]
    if propria:
        return propria[0]
    soltas = [(n, t, r) for n, t, r in lista.marcas
              if lista.linha <= n < ini and not any(a <= n <= b for a, b in spans)]
    if soltas:
        return max(soltas)[1:]
    acima = [(n, t, r) for n, t, r in lista.marcas if n in lista.acima]
    return max(acima)[1:] if acima else None


def entradas_sem_dona(lista: Lista) -> list[str]:
    """As entradas de uma lista de dívida que não dizem quem as tira."""
    faltas = []
    for ini, fim in lista.entradas or ():
        marca = dona(lista, ini, fim)
        if marca is None:
            faltas.append(f"{lista.arquivo}:{ini}: entrada de `{lista.nome}` sem `sai com:` "
                          "nem `fica:`")
        elif marca[0] == "sai com" and not _ID.match(marca[1]):
            faltas.append(f"{lista.arquivo}:{ini}: `sai com:` sem o nome da sprint")
        elif marca[0] == "fica" and len(marca[1]) < 20:
            faltas.append(f"{lista.arquivo}:{ini}: `fica:` sem a razão ({marca[1]!r})")
    return faltas


def sprints_citadas(lista: Lista) -> set[str]:
    citadas = set()
    for ini, fim in lista.entradas or ():
        marca = dona(lista, ini, fim)
        if marca and marca[0] == "sai com" and (m := _ID.match(marca[1])):
            citadas.add(m.group(0))
    return citadas


def estados_das_sprints(pasta: Path = SPRINTS) -> dict[str, str]:
    """`sprint -> estado`, do frontmatter; a pasta viva vence `arquivados/`."""
    estados: dict[str, str] = {}
    for arquivo in sorted(pasta.rglob("*.md"), key=lambda p: "arquivados" not in p.parts):
        m = _FRONTMATTER.match(arquivo.read_text(encoding="utf-8", errors="replace"))
        if not m:
            continue
        campos = dict(re.findall(r"^(sprint|estado):\s*(\S+)", m.group(1), re.M))
        if "sprint" in campos:
            estados[campos["sprint"]] = campos.get("estado", "aberta")
    return estados


def sprints_fechadas(citadas: dict[str, set[str]], estados: dict[str, str]) -> list[str]:
    """As entradas que apontam para sprint que não existe ou que não tem mais trabalho."""
    faltas = []
    for chave, ids in sorted(citadas.items()):
        for sprint in sorted(ids):
            estado = estados.get(sprint)
            if estado is None:
                faltas.append(f"{chave}: `sai com: {sprint}`, e essa sprint não existe")
            elif estado not in ESTADOS_VIVOS:
                faltas.append(f"{chave}: `sai com: {sprint}`, que está `{estado}` — a "
                              "entrada ficou depois da sprint que a tirava")
    return faltas


def catraca(achadas: dict[str, Lista], dividas: dict[str, int]) -> list[str]:
    faltas = []
    for chave, tamanho in sorted(dividas.items()):
        lista = achadas.get(chave)
        if lista is None or lista.entradas is None:
            continue
        hoje = len(lista.entradas)
        if hoje > tamanho:
            faltas.append(f"{chave} cresceu de {tamanho} para {hoje}: a entrada nova diz "
                          "a sprint que a tira, e a catraca sobe aqui, no mesmo commit")
        elif hoje < tamanho:
            faltas.append(f"{chave} encolheu de {tamanho} para {hoje}: baixe a catraca aqui")
    return faltas


DIVIDAS: dict[str, int] = {
    "scripts/check_a_biblioteca_pessoal_fica_fora.py::DIVIDA": 0,
    "scripts/check_a_cor_vem_do_aparelho.py::ISENCOES": 0,
    "scripts/check_a_maiuscula_decorativa.py::DIVIDA": 0,
    "scripts/check_a_tela_nao_confessa.py::A_DIVIDA": 0,
    "scripts/check_cabo_bt_perfil_controle.py::A_DIVIDA_CONHECIDA": 0,
    "scripts/check_identidade_vem_de_cima.py::ISENCOES": 0,
    "scripts/check_so_a_primeira_letra.py::DIVIDA": 0,
    "scripts/validar-citacoes-de-linha.py::CSV_FORA_DO_PORTAO": 0,
    "scripts/validar-palavra-de-tela.py::DIVIDA_DA_PALAVRA_01": 0,
    "scripts/validar-palavra-de-tela.py::DIVIDA_DA_PALAVRA_01_PY": 0,
    "scripts/validar-palavra-de-tela.py::DIVIDA_DO_RECIBO": 0,
    "tests/unit/portao_a_casa_sabe_e_o_produto_nao_faz.py::_SEM_CAMINHO_HOJE": 2,
    "tests/unit/portao_a_casa_sabe_e_o_produto_nao_faz.py::_SEM_MAO_HOJE": 0,
    "tests/unit/test_a_base_comum_das_abas.py::ISENTOS": 0,
    "tests/unit/test_a_costura_da_onda_2.py::_OS_QUE_PODEM": 4,
    "tests/unit/test_a_janela_estreita_nao_engole_o_desenho.py::CORTE_CONHECIDO_NO_DESENHO": 1,
    "tests/unit/test_guarda_gi_falso_precisa_de_exigir_gi_real.py::DIVIDA_GI_FALSO": 0,
    "tests/unit/test_mic_volume_01_o_slider_que_faltava.py::_SEM_MIC_HOJE": 0,
    "tests/unit/test_os_efeitos_do_gatilho_mandam_o_que_o_nome_diz.py::ISENCOES": 2,
    "tests/unit/test_o_bluez_tem_um_dono.py::_ISENTOS_DO_CAMINHO": 0,
    "tests/unit/test_o_pacote_cabe_na_pagina_publicada.py::EXCECOES_DATADAS": 0,
    "tests/unit/test_o_pacote_leva_os_alvos_das_regras_82_e_83.py::LACUNA_HOJE": 0,
    "tests/unit/test_os_donos_de_fato.py::EXCECOES_DATADAS": 2,
    "tests/unit/test_portao_o_par_com_metade_ligada.py::_CITACOES_PENDENTES": 0,
    "tests/unit/test_portao_o_par_com_metade_ligada.py::_PAR_ACEITO": 0,
    "tests/unit/test_portao_todo_portao_tem_chamador.py::_SEM_CHAMADOR_HOJE": 2,
    "tests/unit/test_todo_campo_do_caderno_tem_consumidor.py::ISENTOS": 0,
    "tests/unit/test_todo_deslizante_aplica_ao_soltar.py::EXCECOES": 2,
    "tests/unit/test_todo_texto_que_abre_uma_linha_comeca_com_maiuscula.py::PENDENTES": 0,
}

_A_PROPRIA_REGUA = "o próprio arquivo da régua, a cura ou a mordida: escrevem o que a régua caça"
_DADO_DE_TESTE = "dado do teste (o que o desenho não tem, a resposta de mentira), não isenção"
_PASTAS_DE_MAQUINA = "pastas e binários de máquina (.git, venv, caches), que nenhuma régua lê"

NAO_SAO_DIVIDA: dict[str, str] = {
    "tests/unit/test_a_atualizacao_da_extensao_espera_o_jogo_e_volta_se_cair.py"
    "::_ACEITE_DA_NOVA": (
        "o aceite que a versão nova da extensão pede no ensaio (ref, permissões, aparelhos, "
        "alcances, aviso e preparo): dado de entrada do teste, e nenhum caso fica de fora de "
        "regra nenhuma"),
    "tests/unit/test_os_dados_lidos_pelo_produto_viajam_nos_pacotes.py"
    "::EXCECOES_DOS_PAIS_DO_ARQUIVO": (
        "os três lugares que sobem ao clone por construção: as ferramentas do desenho e das fotos, "
        "que só rodam do clone, o listador de rastros, que não lê dado, e o resolvedor único, cuja "
        "primeira base é o clone; nenhum leitor de dado do produto instalado fica fora da regra"),
    "tests/unit/test_o_laco_do_daemon_nao_le_o_disco.py::_FORA_DO_EXT4": (
        "as leituras de /sys e /dev, que moram na memória do kernel e não no ext4: a régua "
        "pergunta pelo disco, e nenhum caso de disco fica fora da conta"),
    "scripts/reapontar-citacoes.py::_HOJE": (
        "o cache do texto de hoje e das definições de cada arquivo, para a leitura da história não "
        "reler o mesmo arquivo: nenhum caso fica de fora de regra nenhuma"),
    "tests/unit/test_sonda_nao_entra_no_pool_da_entrada.py::_PODEM_IR_A_ENTRADA": (
        "os nomes do trabalho que o pool da entrada aceita (o despacho, a escrita no pad e a cura "
        "do evdev): é o contrato que a régua cobra, e toda sonda fica de fora dele"),
    "tests/unit/test_o_laco_nao_grava_perfil_nem_espera_o_systemctl.py::_FORA_DO_LACO": (
        "o vocabulário das chamadas que tiram o trabalho do laço (to_thread, run_in_executor, "
        "Thread, submit): é o contrato que a régua cobra, não caso isento"),
    "tests/unit/test_a_saida_agendada_destroi_a_janela.py::PODEM_ENCERRAR_O_LACO": (
        "os dois donos da saída da interface (o `fechar` e o `_ao_destruir` que ele dispara): é o "
        "contrato que a régua cobra, não um caso isento"),
    "tests/unit/test_a_saida_agendada_destroi_a_janela.py::PODEM_ENCERRAR_UM_LACO_FORA_DA_JANELA": (
        "o laço aninhado que espera o WebKit começar e devolve o controle ao `main`: não é saída "
        "da interface, e a régua o nomeia para barrar qualquer outro"),
    "tests/unit/test_nenhuma_pasta_vazia_no_repositorio.py::EXCECOES": (
        "a casca de pasta que precisa existir vazia, com o motivo; nasce vazia e fica vazia "
        "enquanto nenhuma precisar"),
    "tests/unit/test_os_avulsos_do_vigia_rodam_sem_as_bibliotecas.py::ACEITOS": (
        "os dois códigos de saída que o avulso dá quando roda inteiro (0, feito; 3, adiado porque "
        "a Steam ou o jogo estão abertos): é o contrato que a régua cobra, não um caso isento"),
    "tests/unit/test_um_arquivo_de_teste_novo_nasce_rapido.py::EXCECOES": (
        "o arquivo de teste novo que precisa de espera acima do teto, com o porquê; nasce vazia e "
        "fica vazia enquanto nenhum precisar"),
    "scripts/reapontar-citacoes.py::DIVIDA": (
        "o acumulador da classificação das citações «à mão» (nova ou de antes, pelo merge-base), "
        "que a varredura limpa e preenche a cada corrida para o rc dizer o que falta; "
        "não isenta caso nenhum"),
    "scripts/recibo_da_medida.py::_IGNORADOS_QUE_ENTRAM": (
        "as pastas ignoradas pelo git que a chave da memória dos portões lê (medido por strace: "
        "quatro portões abrem arquivos de scripts/ que o git não leva); "
        "entra na chave, não isenta nada"),
    "scripts/github/aplicar.py::DONOS_PERMITIDOS": (
        "os donos em que o aplicador aceita escrever (a organização e a conta de quem mantém): "
        "é a guarda contra escrever no repositório errado, não um caso isento"),
    "scripts/github/aplicar.py::PAPEIS_DA_EXCECAO": (
        "os valores do campo do repositorio.yml que declara quem passa pela porta do ruleset "
        "(06/10: os administradores; 11/12/2026: no main, também os mantenedores), "
        "não uma isenção da régua"),
    "scripts/ensaios/quem_e_quem.py::CONHECIDOS": (
        "os endereços da mesa, lidos quando o ensaio roda, para o dono da máscara "
        "pegar toda forma deles; nasce vazia e não isenta nada"),
    "scripts/check_a_grafia_do_nome.py::ISENTOS": _A_PROPRIA_REGUA,
    "scripts/check_texto_sem_pessoa.py::ISENTOS": _A_PROPRIA_REGUA,
    "scripts/check_broadcast_proibido.py::_EXCECOES_DELIBERADAS": (
        "o broadcast deliberado, com a frase de verdade no docstring da função"),
    "scripts/check_faixa_sintetica.py::_ARVORE_IGNORADA": (
        "onde a faixa sintética é o próprio dado: fixture, documento e captura"),
    "scripts/check_nada_aponta_para_a_janela.py::_PASTAS_IGNORADAS": _PASTAS_DE_MAQUINA,
    "scripts/check_o_ignorado_fica_fora_do_indice.py::ISENTOS": (
        "o arquivo ignorado que mora no índice de propósito, com data e quem pediu; nasce vazia, "
        "e o teste da régua exige que continue assim até alguém escrever o porquê"),
    "scripts/check_paridade_gtk_html.py::APOSENTADOS": (
        "os arquivos da janela GTK, aposentada pela decisão D-0609-GTK-LEVA-INTEIRA"),
    "scripts/check_identidade_vem_de_cima.py::ISENCOES_DOS_GERADORES": (
        "os nomes de cor que um gerador escreve sem desenhar controle de exemplo (texto que "
        "explica a regra, o valor do gesto de teste e as cores que o lugar vazio da 10 pode "
        "ganhar), cada um com a razão escrita na régua"),
    "scripts/medir_decisoes_sem_prova.py::ESTADOS_CONHECIDOS": (
        "o vocabulário do campo `estado` do CSV das decisões"),
    "scripts/validar-glifos.py::EXCECOES_DO_USUARIO": (
        "os quatro glifos nomeados em 20/09/2026, um a um"),
    "scripts/validar-glifos.py::PADROES_IGNORADOS": _PASTAS_DE_MAQUINA,
    "scripts/validar-glifos.py::_IGNORADOS_RE": "a mesma lista de cima, compilada",
    "scripts/validar-referencias-docs.py::APOSENTADOS": (
        "arquivos apagados por decisão (GTK-3), citados como registro histórico"),
    "scripts/validar-referencias-docs.py::ARQUIVOS_FORA_DO_INDICE_DE_ENV": _A_PROPRIA_REGUA,
    "scripts/validar-referencias-docs.py::DIRS_IGNORADOS": _PASTAS_DE_MAQUINA,
    "scripts/validar-referencias-docs.py::FORA_DO_GIT": (
        "o `docs/process/`, fora do git pela decisão de 15/09/2026"),
    "scripts/validar-referencias-docs.py::PREFIXOS_IGNORADOS": (
        "arquivo morto por definição (história, pesquisa) e o que saiu do git"),
    "tests/conftest.py::_EXCECOES_DO_FILHO": (
        "o vocabulário das exceções que o processo filho devolve ao pai"),
    "tests/unit/portao_a_casa_sabe_e_o_produto_nao_faz.py::_MAO_FORA_DO_AMBIENTE": (
        "a mão de cada chave, declarada pelo nome e conferida pela própria régua"),
    "tests/unit/test_a_04_o_anel_do_dono_veste_o_aparelho.py::FORA_DO_DESENHO": _DADO_DE_TESTE,
    "tests/unit/test_a_aba05_publica_os_hexes_do_mapa.py::FORA_DO_DESENHO": _DADO_DE_TESTE,
    "tests/unit/test_a_aba_10_perfis_fecha_as_linhas.py::FORMAS_FORA_DO_DICIONARIO": (
        "o vocabulário das formas que `from_simple_choice` escreve fora do dicionário"),
    "tests/unit/test_a_frase_banida_nao_chega_a_tela.py::ISENTOS_INTEIROS": (
        "o dono da lista de frases banidas: os trechos são o dado"),
    "tests/unit/test_a_porta_que_a_casa_construiu_01.py::EXCECOES": (
        "arquivos que citam o nó e não o abrem, conferidos um a um"),
    "tests/unit/test_a_trava_do_jogo_aberto_tem_um_dono.py::ISENTOS": (
        "quem lê o sinal do jogo para o plano, e não para recriar o pad: cada linha diz por quê"),
    "tests/unit/test_aba02_a_borda_veste_o_controle_do_mapa.py::FORA_DO_DESENHO": _DADO_DE_TESTE,
    "tests/unit/test_guarda_gi_falso_precisa_de_exigir_gi_real.py::GUARDAS_ACEITAS": (
        "o vocabulário das duas guardas de GTK real"),
    "tests/unit/test_install_garante_deps_em_qualquer_familia.py::VAZIOS_ACEITOS": (
        "o pacote que não existe com esse nome na família: ausência decidida"),
    "tests/unit/test_nenhum_caminho_desta_maquina_no_codigo.py::ISENTOS": _A_PROPRIA_REGUA,
    "tests/unit/test_mic_em_todo_formato_01.py::_MODOS_FORA_DO_MIC": (
        "o modo que não é decisão sobre o microfone (o nó que não dorme)"),
    "tests/unit/test_nativo_rumble_01_a_recusa_chega_na_tela.py::RESPOSTA_DE_ACEITE": (
        _DADO_DE_TESTE),
    "tests/unit/test_nenhum_arquivo_manda_rodar_install_com_sudo.py::DISPENSAS": _A_PROPRIA_REGUA,
    "tests/unit/test_o_binding_do_webkit_entra_no_install.py::VAZIOS_ACEITOS_NO_CENSO": (
        "o pacote que não existe com esse nome na família: ausência decidida"),
    "tests/unit/test_o_controle_que_conecta_e_nao_vira_controle.py::CONHECIDOS": _DADO_DE_TESTE,
    "tests/unit/test_o_que_so_a_janela_ligava_tem_verbo_no_terminal.py::ISENTOS": (
        "os métodos que a janela chama e a linha de comando não, cada um com o porquê: "
        "o efeito que já viaja no perfil, o gesto que só tem sentido olhando a tela; "
        "é a decisão do que é verbo do terminal, não defeito a curar"),
    "tests/unit/test_o_vigia_de_zumbi_avisa_uma_vez_por_episodio.py::CONHECIDOS": _DADO_DE_TESTE,
    "tests/unit/test_o_flatpak_alcanca_o_broker.py::FORA_DO_SANDBOX": (
        "o broker é um serviço root do host e nunca roda no sandbox"),
    "tests/unit/test_os_portoes_declaram_o_que_importam.py::EXCECOES": (
        "o `gi` vem do pacote do sistema, e o install o garante no censo"),
    "tests/unit/test_paleta_unica.py::PERMITIDAS": (
        "as cores fora da paleta de propósito (alto contraste e os tingidos do hover)"),
    "tests/unit/test_paridade_quente_dos_instaladores.py::EXCECAO_INSTALL_SH": (
        "o quirk tem um dono só (`install_snd_quirk.sh`), e o install o chama"),
    ("tests/unit/test_portao_connected_nao_se_escreve_a_mao.py"
     "::_HANDLERS_QUE_PODEM_ESCREVER_CONNECTED"): (
        "os três handlers auditados, cada um com a derivação certa da sua fonte"),
    "tests/unit/test_release_workflow_nomes_e_portoes.py::PUBLICADORES_DE_HOJE": (
        "o piso dos publicadores que o detector tem de reconhecer"),
    "tests/unit/test_o_232_nao_volta_aos_textos.py::ISENCOES_DE_ARQUIVO": (
        "o texto bruto de 23/09 e as sprints que contam a troca do número: história, não "
        "afirmação, e cada isenção ainda contém o número (a régua reprova a isenção morta)"),
    "tests/unit/test_o_232_nao_volta_aos_textos.py::ISENCOES_DE_LINHA": (
        "a linha do desenho e da página publicada que NEGA o número («no lugar do 232%»)"),
    "tests/unit/test_o_bluez_nao_manda_apagar_o_cache.py::_ISENTOS": (
        "a ponte privilegiada é o único lugar que apaga o cache da origem em disco, dentro do "
        "`_apagar` que recusa tudo fora da forma esperada: é o que o BlueZ não expõe, não um "
        "conselho ao usuário"),
    "tests/unit/test_o_reconnect_da_linha_de_comando_saiu.py::APOSENTADOS": (
        "os dois campos que saíram do `DaemonConfig` com a opção --reconnect: a régua exige que "
        "eles NÃO existam, não isenta caso nenhum"),
    "tests/unit/test_t07_a_frase_derrubada_nao_volta.py::ARQUIVOS_ISENTOS": (
        "a nota datada que registra a morte da frase"),
    "tests/unit/test_todo_gesto_que_grava_esta_protegido.py::ISENTOS": (
        "gestos idempotentes, medidos por nome em 03/09/2026"),
    "tests/unit/test_todo_gesto_que_grava_esta_protegido.py::DE_FORA_DO_PRODUTO": (
        "os nomes de `ESCREVEM` que são método de biblioteca (a GTK), sem `def` no `src/`: "
        "a régua dos nomes mortos os conhece pelo dono, não os perdoa"),
    "scripts/tela/regua.py::DISPENSAS": (
        "os desalinhamentos que a régua de geometria não cobra, cada um com a data, a medida e o "
        "porquê: o acordeão fechado que mede zero, o padding da Navegação, as colunas que mudam de "
        "altura com o modo; é escolha justificada, não defeito a curar"),
    "tests/unit/test_o_codigo_nao_tem_comentario.py::DIRETIVAS_ACEITAS": (
        "os casos que o portão do código sem comentário tem de aceitar (o shebang, o `noqa`, o "
        "`type: ignore`, a marca da lista de exceção…): é o contrato que a régua prova, não um "
        "arquivo isento"),
    "tests/unit/test_o_codigo_de_src_tem_quem_o_chame.py::_FORA_DO_PRODUTO": (
        "os módulos de `src/` sem caminho do produto, cada um com o porquê e o endereço de quem o "
        "chama (o gerador do desenho, o retratista, o GERADO pelo portão): é o contrato que a "
        "régua cobra, e a entrada sem porquê reprova"),
    "tests/unit/test_o_fio_da_janela_nunca_espera.py::FIOS_FORA_DO_DONO": (
        "o dono dos fios (`pacotes/fios.py`) e os dois fios com o endereço mascarado no nome, que "
        "a régua 4 do registro copiado lê por `Thread(name=mascarar(…))`: contrato do nome, "
        "não fio solto"),
    "scripts/check_numeros_dos_reports.py::EXCECOES": (
        "o número do ioctl do gadget (`GADGET_HID_READ_GET_REPORT_ID`), que tem `REPORT_ID` no "
        "nome e não é ID de report: nenhum ID, tamanho ou offset de report fica fora da conta"),
    "tests/unit/test_os_scripts_de_tela_leem_o_total_das_recusas.py::CONHECIDAS": (
        "o piso das listas com teto que a descoberta tem de achar: a régua exige vê-las, não "
        "isenta nenhuma"),
}

PENDENTES: dict[str, tuple[str, str]] = {
}


@pytest.fixture(scope="module")
def achadas() -> dict[str, Lista]:
    return censo()


def test_toda_lista_achada_mora_numa_tabela(achadas: dict[str, Lista]) -> None:
    tabelas = [set(DIVIDAS), set(NAO_SAO_DIVIDA), set(PENDENTES)]
    for i, a in enumerate(tabelas):
        for b in tabelas[i + 1:]:
            assert not a & b, f"a mesma lista em duas tabelas: {sorted(a & b)}"
    soltas = sorted(set(achadas) - set().union(*tabelas))
    assert not soltas, (
        "lista de exceção nova, sem tabela: se é defeito aceito, vai para "
        "`DIVIDAS` com a dona de cada entrada; se não é, para `NAO_SAO_DIVIDA` "
        "com a razão:\n  " + "\n  ".join(soltas))


def test_toda_lista_das_tabelas_existe(achadas: dict[str, Lista]) -> None:
    mortas = sorted((set(DIVIDAS) | set(NAO_SAO_DIVIDA) | set(PENDENTES)) - set(achadas))
    assert not mortas, "declaração de lista que o censo não acha mais:\n  " + "\n  ".join(mortas)
    curtas = sorted(k for k, r in NAO_SAO_DIVIDA.items() if len(r) < 30)
    assert not curtas, f"`NAO_SAO_DIVIDA` sem a razão: {curtas}"


def test_toda_entrada_de_divida_diz_quem_a_tira(achadas: dict[str, Lista]) -> None:
    faltas = [f for chave in sorted(DIVIDAS) if chave in achadas
              for f in entradas_sem_dona(achadas[chave])]
    assert not faltas, "\n".join(faltas)


def test_a_catraca_das_dividas(achadas: dict[str, Lista]) -> None:
    faltas = catraca(achadas, DIVIDAS)
    assert not faltas, "\n".join(faltas)


@pytest.mark.insumo_fora_do_git("docs/process/sprints")
def test_a_sprint_que_tira_a_entrada_tem_trabalho(achadas: dict[str, Lista]) -> None:
    citadas = {chave: sprints_citadas(achadas[chave]) for chave in DIVIDAS if chave in achadas}
    for chave, (sprint, _razao) in PENDENTES.items():
        citadas.setdefault(chave, set()).add(sprint)
    faltas = sprints_fechadas(citadas, estados_das_sprints())
    assert not faltas, "\n".join(faltas)


_MODULO = '''\
#: sai com: A-SPRINT-DA-LISTA-01
DIVIDA_DE_MENTIRA = {
    "a": 1,
    # fica: esta entrada é o próprio dado da régua, não defeito
    "b": 2,
    "c": 3,  # sai com: OUTRA-SPRINT-01
}
ISENTOS_SEM_DONA = ("x", "y")
'''


def _mentira(tmp_path: Path, texto: str = _MODULO) -> dict[str, Lista]:
    (tmp_path / "scripts").mkdir(exist_ok=True)
    (tmp_path / "scripts" / "regua.py").write_text(texto, encoding="utf-8")
    return censo(tmp_path, ["scripts/regua.py"])


def test_a_mordida_a_marca_vale_para_o_grupo_e_a_propria_vence(tmp_path: Path) -> None:
    lista = _mentira(tmp_path)["scripts/regua.py::DIVIDA_DE_MENTIRA"]
    donas = [dona(lista, i, f) for i, f in lista.entradas or ()]
    assert donas == [("sai com", "A-SPRINT-DA-LISTA-01"),
                     ("fica", "esta entrada é o próprio dado da régua, não defeito"),
                     ("sai com", "OUTRA-SPRINT-01")]
    assert entradas_sem_dona(lista) == []


def test_a_mordida_entrada_sem_dona_reprova(tmp_path: Path) -> None:
    lista = _mentira(tmp_path)["scripts/regua.py::ISENTOS_SEM_DONA"]
    assert len(entradas_sem_dona(lista)) == 2


def test_a_mordida_lista_nova_fora_das_tabelas_e_achada(tmp_path: Path) -> None:
    achadas = _mentira(tmp_path)
    assert set(achadas) == {"scripts/regua.py::DIVIDA_DE_MENTIRA",
                            "scripts/regua.py::ISENTOS_SEM_DONA"}


def test_a_mordida_a_catraca_pega_o_que_cresce_e_o_que_encolhe(tmp_path: Path) -> None:
    achadas = _mentira(tmp_path)
    chave = "scripts/regua.py::DIVIDA_DE_MENTIRA"
    assert catraca(achadas, {chave: 3}) == []
    assert "cresceu" in catraca(achadas, {chave: 2})[0]
    assert "encolheu" in catraca(achadas, {chave: 4})[0]


def test_a_mordida_sprint_fechada_ou_inexistente_reprova(tmp_path: Path) -> None:
    pasta = tmp_path / "sprints"
    (pasta / "arquivados").mkdir(parents=True)
    (pasta / "arquivados" / "a.md").write_text(
        "---\nsprint: A-SPRINT-DA-LISTA-01\nestado: feita\n---\n", encoding="utf-8")
    (pasta / "b.md").write_text(
        "---\nsprint: OUTRA-SPRINT-01\nestado: aberta\n---\n", encoding="utf-8")
    lista = _mentira(tmp_path)["scripts/regua.py::DIVIDA_DE_MENTIRA"]
    faltas = sprints_fechadas({lista.chave: sprints_citadas(lista) | {"NENHUMA-01"}},
                              estados_das_sprints(pasta))
    assert len(faltas) == 2
    assert "`feita`" in faltas[0] and "não existe" in faltas[1]
