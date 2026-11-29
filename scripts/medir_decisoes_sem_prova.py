#!/usr/bin/env python3
"""AS TRÊS MEDIÇÕES DA `DECISAO-SEM-DONO-01` — decidida não é feita."""
from __future__ import annotations

import argparse
import ast
import csv
import json
import pathlib
import re
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[1]
CSV_DAS_DECISOES = RAIZ / "docs" / "data" / "decisoes-de-produto.csv"

COLUNAS_QUE_A_MEDICAO_LE = ("id", "titulo", "estado", "decidida_em", "onde_mora")

ESTADOS_CONHECIDOS = ("aberta", "decidida", "implementada", "feita", "no ar", "caduca")

BALDE_DENTRO = "citada dentro de um teste"
BALDE_CABECALHO = "citada só no cabeçalho"
BALDE_SEM = "sem citação"

COM_REGUA_EM_20260920 = (
    "D-0609-A-FRASE-DO-CONTROLE-SEM-CRACHA",
    "D-0609-A-FRASE-DO-TECLADO-NA-TELA",
    "D-0609-GTK-LEVA-INTEIRA",
    "D-0609-O-MAPA-INFORMA-NUNCA-VETA",
    "D-0609-STEAM-DIVIDIDO",
    "D-0809-NO-CABO-O-PADRAO-DO-SOM-E-SFX",
    "D-0809-O-NO-DE-SOM-POR-CONTROLE-VIVE-SEMPRE",
    "D-0909-A-COR-DE-OUTRO-CONTROLE-SE-RECUSA-COM-X",
    "D-1409-A-TRAVA-MANUAL-SAI-O-PERFIL-APLICA-TUDO",
    "D-1409-FORA-DO-NATIVO-O-JOGO-VE-SO-O-VIRTUAL",
    "D-A-BORDA-E-A-IDENTIDADE-DA-PECA",
    "D-A-MASCARA-POR-CONTROLE-VALE-NO-APLICAR",
    "D-A-PALAVRA-ENTRADA",
    "D-AUDIO-E-GIRO-NASCEM-LIGADOS",
    "D-HCI1-BLOQUEADO",
    "D-LINHA-DO-GANHO-NAO-MEDIDO",
    "D-MAPA-SEM-RECEITA",
    "D-O-MIC-LIGADO-VALE-NO-RADIO",
    "D-O-PAR-DE-ENTRADAS-VEM-DO-SYSFS",
    "D-O-QUE-O-PRODUTO-DIZ-SEM-SABER",
    "D-ORDEM-DE-SERVICO",
    "D-ORDEM-IGNORADA-VOLTA",
    "D-OS-NUMEROS-DO-RADIO-TEM-UM-DONO-SO",
    "D-OS-PLUGINS-APARECEM-ONDE-AGEM",
    "D-PERFIL-DE-DESEMPENHO",
    "D-QUAL-REGUA-MANDA-NO-ARRANJO",
    "D-REDACAO-DAS-DUAS-PERGUNTAS-DE-RADIO",
    "D-STEAM-SAI-DA-NAVEGACAO",
    "D-TROCA-DE-PERFIL-CEGA",
)

PALAVRA_DE_PROCESSO = re.compile(
    r"\b(?:sprint|sprints|onda|ondas|leva|levas|release|releases|vers[ãa]o|"
    r"SPRINT_ORDER|backlog|agente|agentes|commit|commits|branch|worktree|"
    r"arquivad\w*|arquivar|caduc\w*|CHANGELOG|roadmap)\b",
    re.IGNORECASE,
)
PALAVRA_DE_PRODUTO = re.compile(
    r"\b(?:aba|abas|tela|cart[ãa]o|cards?|bot[ãa]o|bot[õo]es|chip|selo|fita|"
    r"tira|daemon|perfil|perfis|jogo|jogos|controle|controles|DualSense|"
    r"microfone|mic|alto-falante|girosc[óo]pio|sensor|sensores|vibra[çc][ãa]o|"
    r"gatilho|gatilhos|touchpad|barra de luz|LED|anal[óo]gico|volume|som|"
    r"[áa]udio|r[áa]dio|bluetooth|cabo|USB|m[áa]scara|atalho|gesto|dica|"
    r"coluna|usu[áa]ri\w*|clic\w*|salvar|aplicar)\b",
    re.IGNORECASE,
)
CAMPOS_DA_TRIAGEM = ("titulo", "a_pergunta", "escolha", "onde_mora",
                     "recomendacao", "caminhos")

COLISOES_DECLARADAS = {
    "D-0610-SERIE-DA-VERSAO": (
        "É de PRODUTO: a decisão diz o número da versão que quem instala vê, e "
        "`test_a_release_sai_sozinha.py::test_o_changelog_explica_a_serie_anterior_das_tags_v1_a_v4` e "
        "`test_o_repositorio_diz_o_que_o_github_tem.py::test_os_marcos_da_serie_seguem_a_ultima_tag` medem "
        "o CHANGELOG e os marcos. A triagem a chama de processo porque «versão» e «série» são palavras de "
        "processo e nenhuma palavra de produto está no título (29/11/2026)."
    ),
    "D-3110-O-SDIST-SEM-A-SUITE": (
        "É de PRODUTO: a decisão diz o que o pacote de fonte publica, e `test_o_install_nasce_sem_"
        "perfil_pessoal.py::test_o_wheel_e_o_sdist_listam_a_fabrica_por_nome` mede o sdist montado. "
        "A triagem a chama de processo porque «leva» é o verbo da pergunta («o sdist leva a pasta "
        "tests/?»), e «sdist» e «pacote» não estão no vocabulário de produto (01/11/2026)."
    ),
    "D-2610-O-DESENHO-DA-ONDA-DO-DIRETO-E-DO-SUAVE": (
        "É de PRODUTO: a decisão diz o desenho que a janela da extensão mostra para as entradas "
        "contínuas Direto e Suave, e `test_o_efeito_direto_e_suave_tem_o_desenho_da_onda.py::"
        "test_o_direto_sobe_em_reta_e_o_suave_ao_quadrado` mede a curva desenhada. A triagem a "
        "chama de processo porque «onda» é o traço dos toques no desenho, não a onda de "
        "agentes (26/10/2026)."
    ),
    "D-2310-O-PACOTE-NAO-LEVA-LINK-QUE-NAO-RESOLVE": (
        "É de PRODUTO: a decisão diz o que o `.deb` instala, e `test_as_fontes_da_interface_moram_"
        "no_produto.py::test_o_deb_nao_leva_o_link_do_mockup_quebrado` mede o pacote montado. A "
        "triagem a chama de processo porque «leva» é o verbo do título e da pergunta («o .deb não "
        "leva»), e «pacote» não está no vocabulário de produto (23/10/2026)."
    ),
    "D-1910-A-EXTENSAO-DO-GIT-CONFERE-A-CADA-SEIS-HORAS": (
        "É de PRODUTO: a decisão diz de quanto em quanto tempo o serviço confere se a "
        "extensão instalada pelo git tem versão nova, e `test_a_extensao_instalada_pelo_git_"
        "se_atualiza_sozinha.py::test_o_intervalo_de_fabrica_e_de_seis_horas_e_o_piso_de_um_"
        "minuto` mede o intervalo no supervisor. A triagem a chama de processo porque «commit» "
        "e «versão» são o assunto da própria decisão (o que a extensão baixa), e «extensão» e "
        "«serviço» não estão no vocabulário de produto (20/10/2026)."
    ),
    "D-0211-O-PIPEWIRE-DA-CASA-E-FONTE-DO-APT": (
        "É de PRODUTO: a decisão diz como o PipeWire corrigido pela casa fica instalado, e "
        "`test_o_pipewire_da_casa_e_um_repositorio_do_apt.py::test_no_caminho_que_instala_a_fonte_"
        "entra_depois_do_apt_install` mede a ordem dentro do install. A triagem a chama de "
        "processo porque «versão» é o assunto da `recomendacao` (a distro passa da versão da "
        "casa), e «PipeWire», «apt» e «install» não estão no vocabulário de produto (03/11/2026)."
    ),
    "D-0609-GTK-LEVA-INTEIRA": (
        "É de PRODUTO: a decisão tira a janela GTK inteira do disco, e quinze "
        "funções de teste medem o que sobrou — entre as quinze "
        "`test_modo_que_nao_controla_01.py::"
        "test_a_descricao_do_desktop_aponta_para_uma_aba_que_existe`. A "
        "triagem a chama de processo porque a palavra «leva» está no id e na "
        "escolha, e nenhuma palavra de produto aparece: a decisão fala de "
        "ARQUIVOS, e o vocabulário de produto é de TELA e de APARELHO. Esta "
        "colisão fica porque é a prova do limite do classificador — ele lê "
        "palavra, não assunto."
    ),
    "D-REDACAO-DAS-DUAS-PERGUNTAS-DE-RADIO": (
        "É de PRODUTO: a decisão é a redação de duas perguntas da aba "
        "Configurações, e `test_o_lexico_da_aba_configuracoes.py::"
        "test_as_duas_perguntas_de_radio_nao_falam_antena_nem_visada` mede as "
        "duas frases na tela. A triagem a chama de processo porque a `escolha` "
        "menciona «sprints» ao registrar de onde a redação veio, e as palavras "
        "da própria decisão — «Altura da antena», «Linha de visada» — não "
        "estão em vocabulário nenhum. Alargar o de produto para caber nos dois "
        "seria ajustar a régua ao caso; a colisão fica declarada porque é o "
        "segundo caso a mostrar que o classificador não tem como decidir."
    ),
    "D-COSTURA-BLUEZ": (
        "É de PRODUTO desde 23/09/2026: a decisão diz quem escreve o `Alias` "
        "do adaptador, e `test_entrada_a_entrada_02_as_telas_aprovadas.py::"
        "test_o_motor_nao_escreve_no_bluez` mede que o motor das portas não "
        "importa escritor de BlueZ. A triagem a chama de processo porque a "
        "`escolha` diz «commit» duas vezes, e «BlueZ», «Alias» e «adaptador» "
        "não estão no vocabulário de produto. Até a ENTRADA-A-ENTRADA-02 era citada "
        "só no cabeçalho; ganhou régua de verdade, e a colisão é a prova."
    ),
    "D-0810-A-SUITE-PARTE-PELO-TEMPO-MEDIDO": (
        "É de PRODUTO pelo oráculo desde 08/10/2026: a decisão diz como o "
        "`scripts/rodar-a-suite.sh`, que é versionado e viaja com o código, "
        "parte a suíte, e `test_a_suite_parte_pelo_tempo.py::"
        "test_dez_arquivos_de_tempo_conhecido_dao_partes_com_diferenca_menor_"
        "que_o_maior` mede a partição. A triagem a chama de processo pela "
        "palavra «leva» na escolha («acima da leva»). A colisão fica declarada "
        "porque é mais um caso do limite: o classificador lê palavra, não assunto."
    ),
    "D-1510-O-PIPEWIRE-DA-CASA-LEVA-O-CVE-DO-DEBIAN": (
        "É de PRODUTO: a decisão põe o patch do Debian na série do PipeWire da casa, conferido "
        "pelo SHA-256, e `test_o_pipewire_da_casa_leva_a_cura_do_metadata.py::"
        "test_o_cve_do_debian_vai_na_serie` mede a série. A triagem a chama de processo pela "
        "palavra «leva» (no id e na recomendação, no sentido de «carrega»), e nenhuma palavra de "
        "produto aparece: a decisão fala de PACOTE, não de tela. Mais um caso do limite."
    ),
    "D-1610-O-CI-TEM-PRAZO-NO-APT-E-EM-CADA-JOB": (
        "É de PRODUTO: a decisão dá `timeout-minutes` a todo job do CI e três tentativas ao apt, "
        "e `test_o_ci_nao_trava_no_apt.py::test_o_ci_nao_trava_no_apt_nem_espera_seis_horas` lê o "
        "`ci.yml`. A triagem a chama de processo pela palavra «sprint» na recomendação (o vermelho "
        "de 13/10 tem sprint própria), dita de passagem. Mais um caso do limite."
    ),
    "D-1610-AS-EXTENSOES-NO-UNINSTALL-FICAM-E-PARAM": (
        "É de PRODUTO: o uninstall para as extensões vivas e guarda o código e os dados por "
        "padrão, e `test_as_modificacoes_marcam_o_gesto_e_saem_no_uninstall.py::"
        "test_por_padrao_o_codigo_os_dados_e_o_registro_ficam_e_o_uninstall_diz` mede o que fica. "
        "A triagem a chama de processo pela palavra «leva» na pergunta («leva junto»), e a decisão "
        "fala de ARQUIVOS e de PROCESSOS, não de tela. Mais um caso do limite."
    ),
    "D-1610-O-INSTALAR-RECUSA-SE-A-ANTERIOR-NAO-PAROU": (
        "É de PRODUTO: o instalar de uma extensão recusa quando a anterior não parou, e "
        "`test_as_modificacoes_marcam_o_gesto_e_saem_no_uninstall.py::"
        "test_a_versao_anterior_que_nao_parou_recusa_e_o_codigo_antigo_fica` mede a recusa. A "
        "triagem a chama de processo pela palavra «versão» na pergunta («a versão anterior»), que "
        "aqui é a da extensão instalada, não a do produto. Mais um caso do limite."
    ),
    "D-2110-AS-CITACOES-SEGUEM-A-PONTE-ATE-O-DEV": (
        "É de PRODUTO: a ponte por data de autor e assunto só troca a citação quando o par é "
        "único, e `test_as_citacoes_de_commit_seguem_o_mapa.py::test_a_ponte_liga_pela_data_e_"
        "pelo_assunto_e_so_quando_o_par_e_unico` mede a troca. A triagem a chama de processo "
        "pelas palavras «commit» (o assunto da própria decisão é a citação de commit) e «leva» (no sentido de «carrega»), "
        "e a decisão fala de ARQUIVO e de script, não de tela. Mais um caso do limite (22/10/2026)."
    ),
    "D-2110-O-REPOSITORIO-PESA-SO-O-QUE-SERVE": (
        "É de PRODUTO: o teto de 1 MB por arquivo e 400 KB por imagem, e "
        "`test_o_repositorio_pesa_so_o_que_serve.py::test_nada_versionado_passa_do_teto` mede o "
        "versionado. A triagem a chama de processo pela palavra «versão» (a versão que se lê sob "
        "demanda), e nenhuma palavra de produto aparece: a decisão fala de PESO e de import, não de tela. Mais "
        "um caso do limite (22/10/2026)."
    ),
    "D-1610-O-PROTON-NOVO-SO-ENTRA-COM-A-FICHA": (
        "É de PRODUTO: um Proton só vira o fixado com a linha «passou» da ficha, e "
        "`test_o_proton_novo_so_entra_se_passar.py::"
        "test_o_pino_com_versao_sem_a_linha_passou_reprova` mede o pino. A triagem a chama de "
        "processo pela palavra «versão» nos caminhos («troca pela versão mais nova»), e a decisão "
        "fala de PINO e de arquivo, não de tela. Mais um caso do limite."
    ),
    "D-2310-O-ATUALIZAR-QUE-PEDE-SIM-ABRE-A-LISTA": (
        "É de PRODUTO: o «Atualizar» do ⋮ que pede um sim novo deixa o ⋮ aberto com a lista, e "
        "`test_a_pareado_se_usa_sem_manual.py::test_atualizar_com_permissao_nova_mostra_a_lista_e_"
        "um_clique_liga` mede o clique. A triagem a chama de processo pela palavra «versão» na "
        "pergunta e na escolha, que aqui é a da extensão instalada, e «⋮», «lista», «chave» e "
        "«clique» não casam o vocabulário de produto. Tirar «versão» muda quinze decisões; mais "
        "um caso do limite (24/10/2026)."
    ),
    "D-2410-O-PREPARO-NOVO-ESPERA-O-ATUALIZAR": (
        "É de PRODUTO: a atualização sozinha que traz um preparar novo espera o «Atualizar», e "
        "`test_a_extensao_instalada_roda_o_preparo.py::test_o_preparo_novo_numa_atualizacao_"
        "sozinha_espera_o_atualizar` mede a espera. A triagem a chama de processo pela palavra "
        "«versão» na escolha (a versão da extensão que fica esperando), e a decisão fala de "
        "EXTENSÃO e de comando, não de tela. Mais um caso do limite (24/10/2026)."
    ),
    "D-2410-A-ENTRADA-MAE-DO-EXTENSOR-DIZ-COM-O-EXTENSOR": (
        "É de PRODUTO: o quadrado cheio da entrada-mãe do extensor diz «Com o extensor» na 08, e "
        "`test_arranjo_da_mesa_bate_com_o_mockup.py::test_o_quadrado_cheio_sem_aparelho_nao_diz_"
        "vazia` mede a frase. A triagem a chama de processo pela palavra «leva» na escolha («não "
        "leva a classe de vazio», no sentido de «carrega»), e «quadrado» e «entrada» não casam o "
        "vocabulário de produto. Estreitar «leva» ao substantivo muda cinquenta e oito decisões; "
        "mais um caso do limite (24/10/2026)."
    ),
    "D-2310-O-PISO-DA-SUITE-E-O-PYTEST-DAS-PARTES-EM-SERIE": (
        "É de PRODUTO pelo oráculo: a decisão diz o que o `scripts/o-tempo-da-casa.py`, que é "
        "versionado e viaja com o código, soma como piso da suíte, e `test_o_tempo_da_casa_so_"
        "desce.py::test_uma_parte_de_outra_corrida_deixa_a_suite_indisponivel` mede a soma. A "
        "triagem a chama de processo pela palavra «leva» na escolha («cada parte leva no "
        "cabeçalho a marca»), no sentido de «carrega», e nenhuma palavra de produto aparece. Mais "
        "um caso do limite, como a D-0810-A-SUITE-PARTE-PELO-TEMPO-MEDIDO (24/10/2026)."
    ),
    "D-2510-O-PACOTE-DECLARA-OS-TIPOS": (
        "É de PRODUTO pelo oráculo: a decisão diz o que o pacote instalado do Hefesto leva (o "
        "`py.typed`, no wheel e no sdist), e `test_o_pacote_do_hefesto_declara_os_tipos.py::test_o_"
        "marcador_mora_no_pacote_e_e_vazio` mede o marcador no pacote. A triagem a chama de processo "
        "pela palavra «leva» («o pacote leva o py.typed vazio»), no sentido de «carrega», e «pacote» "
        "e «extensão» não casam o vocabulário de produto. Mais um caso do limite (25/10/2026)."
    ),
    "D-0911-A-ORIGEM-DO-FONTE-SE-CONFERE-PELA-ASSINATURA": (
        "É de PRODUTO: a decisão diz o que o atualizador confere antes de construir o BlueZ, o "
        "PipeWire e o portal da casa, e "
        "`test_as_pecas_da_casa_sobem_pelo_atualizador.py::test_o_bluez_sem_a_assinatura_da_casa_nao_se_constroi` "
        "mede a recusa. A triagem a chama de processo pela palavra «versão» (a versão nova que "
        "se confere), que aqui é o pacote que a máquina instala (09/11/2026)."
    ),
    "D-0911-O-BLUEZ-DA-CASA-SOBE-PARA-O-5-88": (
        "É de PRODUTO: a decisão diz qual BlueZ a máquina roda e o teto do doctor, e "
        "`test_o_bluez_da_casa_sobe_para_o_5_88.py::test_o_5_88_de_qualquer_distro_passa_no_teto` "
        "mede o doctor. A triagem a chama de processo pela palavra «versão», que aqui é o pacote "
        "instalado (09/11/2026)."
    ),
    "D-0911-O-LOG-DE-UM-TESTE-NAO-PRENDE-O-DOS-OUTROS": (
        "É de PRODUTO: a decisão diz o que o dono do log (`utils/logging_config.py`) faz no "
        "reset e que o serviço segue com o cache, e "
        "`test_o_log_configurado_num_teste_nao_prende_o_logger.py::test_o_capture_logs_depois_do_reset_ve_o_logger_ja_usado` "
        "mede o dono. A triagem a chama de processo pela palavra «leva» na escolha (a leva em "
        "que o achado nasceu) (09/11/2026)."
    ),
    "D-0911-O-PIPEWIRE-DA-CASA-SOBE-PARA-O-ULTIMO-1-6": (
        "É de PRODUTO: a decisão diz qual PipeWire e WirePlumber a máquina roda, e "
        "`test_o_pipewire_da_casa_sobe_para_o_ultimo_1_6.py::test_a_maquina_de_hoje_pede_a_revisao_nova` "
        "mede a conferência. A triagem a chama de processo pela palavra «versão», que aqui é o "
        "pacote instalado (09/11/2026)."
    ),
    "D-1911-A-EXTENSAO-DE-FABRICA-SO-TROCA-POR-COMMIT-ASSINADO": (
        "É de PRODUTO: a decisão diz por qual código o serviço troca a extensão de fábrica, e "
        "`test_a_extensao_de_fabrica_so_troca_por_commit_assinado.py::"
        "test_a_de_fabrica_so_troca_pela_chave_da_lista_do_pacote` mede a troca. A triagem a chama "
        "de processo pela palavra «commit», que aqui é o commit assinado da extensão que o produto "
        "confere, e por «versão» (20/11/2026)."
    ),
    "D-1911-A-LINHA-QUE-REINSTALA-TEM-GLIFO-PROPRIO": (
        "É de PRODUTO: a decisão diz o que a linha da atualização mostra na tela, e "
        "`test_a_pergunta_da_atualizacao_na_tela.py::"
        "test_a_linha_que_reinstala_tem_glifo_proprio_e_a_que_sobe_diz_de_para` mede a linha. A "
        "triagem a chama de processo pela palavra «versão», que aqui é a versão da peça escrita na "
        "linha (20/11/2026)."
    ),
    "D-1911-A-VENV-DOENTE-SE-RECRIA-COM-O-MOTIVO": (
        "É de PRODUTO: a decisão diz o que o install faz com a venv que não serve, e "
        "`test_a_venv_doente_se_recria_com_o_motivo_dito.py::"
        "test_a_venv_doente_se_recria_com_o_motivo` mede o install. A triagem a chama de processo "
        "pela palavra «versão», que aqui é a versão do Python da venv (20/11/2026)."
    ),
    "D-1911-O-PYTHON-TROCA-LOGO-ANTES-DO-REINICIO": (
        "É de PRODUTO: a decisão diz quando o atualizador troca as bibliotecas na venv, e "
        "`test_o_python_sobe_sem_compilar_na_hora.py::"
        "test_a_troca_na_venv_vem_logo_antes_do_reinicio` mede a ordem. A triagem a chama de "
        "processo pelas palavras «versão» e «leva», esta no sentido de «demora» (20/11/2026)."
    ),
    "D-1911-O-SIM-COBRE-TUDO-O-QUE-ALARGA-O-ALCANCE": (
        "É de PRODUTO: a decisão diz o que o aceite de uma extensão cobre, e "
        "`test_o_sim_dos_aparelhos_guarda_o_que_aceitou.py::"
        "test_a_ligada_antes_dos_alcances_segue_ligada_sem_pedir_o_sim` mede o aceite. A triagem a "
        "chama de processo pela palavra «versão», que aqui é a versão nova da extensão que alarga "
        "o alcance (20/11/2026)."
    ),
    "D-2111-O-SANDBOX-DO-FLATPAK-VE-O-MARCADOR-DE-IMAGEM-SO-LEITURA": (
        "É de PRODUTO: a decisão diz o que o sandbox do Flatpak enxerga do host, e "
        "`test_o_flatpak_alcanca_o_broker.py::test_dentro_do_sandbox_o_os_release_e_o_do_host_"
        "e_o_marcador_decide_o_gesto` mede a resposta dentro do sandbox. A triagem a chama de "
        "processo porque «release» é o fim do nome do arquivo `os-release`, e «Flatpak» e "
        "«sandbox» não estão no vocabulário de produto (21/11/2026)."
    ),
    "D-2111-O-KERNEL-SEM-ASSINATURA-DE-MODULO-NAO-REFAZ": (
        "É de PRODUTO: a decisão diz o que o install faz com o módulo sem assinatura no kernel que "
        "não assina, e `test_a_chave_privada_do_dkms.py::test_o_kernel_que_nao_assina_nao_pede_a_"
        "chave_privada` mede o install. A triagem a chama de processo porque «versão» é o pedaço "
        "do caminho `/lib/modules/<versão>/build` (a do kernel), e «módulo», «kernel» e «install» "
        "não estão no vocabulário de produto (21/11/2026)."
    ),
    "D-2211-A-PAGINA-DE-INSTALACAO-LISTA-CADA-ESCRITA-DE-ROOT": (
        "É de PRODUTO: a decisão diz o que a página de instalação lista de cada escrita de root do "
        "instalador, e `test_a_pagina_de_instalacao_diz_o_que_o_install_faz_hoje.py::test_todo_"
        "destino_de_root_do_install_tem_linha_na_pagina` mede a página contra o dry-run. A triagem "
        "a chama de processo pela palavra «caducos» (o registro dos fatos trocados da página), e "
        "«instalador» e «página» não estão no vocabulário de produto (23/11/2026)."
    ),
    "D-2511-CADA-EXTENSAO-CONFERE-A-PROPRIA-VERSAO-NO-CI": (
        "É de PRODUTO: a decisão diz o que o conferidor do Hefesto reprova numa extensão (versão "
        "divergente, licença, README, manifesto e leitor), e `test_conferir_as_extensoes.py::"
        "test_o_pyproject_com_outra_versao_reprova` mede a recusa. A triagem a chama de processo "
        "pelas palavras «versão», «CHANGELOG» e «release», que aqui são os arquivos conferidos "
        "da extensão, não o envio do Hefesto (25/11/2026)."
    ),
    "D-2511-O-AVISO-DE-LICENCA-VIAJA-COM-A-PECA": (
        "É de PRODUTO: a decisão diz o que o install e o atualizador gravam junto da peça e o "
        "que cada pacote publica, e `test_cr05_licencas_de_terceiros_viajam.py::"
        "test_a_licenca_da_peca_gdk_viaja_com_a_release_o_install_e_o_atualizador` mede os três "
        "caminhos. A triagem a chama de processo pelas palavras «release» e «leva» («cada "
        "arquivo publicado leva o aviso»), que aqui são o arquivo publicado e o verbo da "
        "pergunta (25/11/2026)."
    ),
}


def _linhas(caminho: pathlib.Path | None = None):
    with (caminho or CSV_DAS_DECISOES).open(encoding="utf-8") as fp:
        return list(csv.DictReader(fp))


def problemas_de_forma(linhas) -> list[str]:
    """A medição conferindo o chão em que pisa, ANTES de contar qualquer coisa."""
    ruins: list[str] = []
    if not linhas:
        return [f"{CSV_DAS_DECISOES} não tem uma linha sequer"]
    faltando = [c for c in COLUNAS_QUE_A_MEDICAO_LE
                if c not in (linhas[0].keys() or ())]
    if faltando:
        ruins.append("coluna(s) que esta medição lê e o CSV não tem mais: "
                     + ", ".join(faltando))
    novos = sorted({linha.get("estado", "") for linha in linhas}
                   - set(ESTADOS_CONHECIDOS))
    if novos:
        ruins.append(
            "estado(s) fora da escada " + " -> ".join(ESTADOS_CONHECIDOS)
            + ": " + ", ".join(novos)
            + " — degrau novo entra em ESTADOS_CONHECIDOS junto com a régua "
              "que o cobra (scripts/check_a_decisao_tem_prova.py)")
    return ruins


NOME_DO_INSTRUMENTO = "medir_decisoes_sem_prova"


def _e_o_proprio_instrumento(fonte: str) -> bool:
    """O arquivo que carrega ESTE instrumento não é régua de decisão nenhuma.

    O nome é uma constante, e não a prosa do cabeçalho: o corte dos comentários
    tirou o nome do arquivo de dentro dele, e o instrumento passou a se contar
    como prova de 30 decisões.
    """
    return NOME_DO_INSTRUMENTO in fonte


def _regex_dos_ids(ids):
    """Uma alternação só, com os ids longos primeiro."""
    alt = "|".join(re.escape(i) for i in sorted(ids, key=len, reverse=True))
    return re.compile(r"(?<![A-Za-z0-9_-])(" + alt + r")(?![A-Za-z0-9_-])")


def onde_cada_id_aparece(ids, raiz: pathlib.Path) -> tuple[dict, dict, dict]:
    """Devolve (dentro_de_teste, no_arquivo, no_corpo), varrendo ``tests/``."""
    padrao = _regex_dos_ids(ids)
    dentro: dict[str, list[str]] = {}
    no_arquivo: dict[str, list[str]] = {}
    no_corpo: dict[str, list[str]] = {}
    pasta = raiz / "tests"
    if not pasta.is_dir():
        return dentro, no_arquivo, no_corpo
    for caminho in sorted(pasta.rglob("*.py")):
        try:
            fonte = caminho.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if _e_o_proprio_instrumento(fonte):
            continue
        achados = set(padrao.findall(fonte))
        if not achados:
            continue
        rel = str(caminho.relative_to(raiz))
        for ident in achados:
            no_arquivo.setdefault(ident, []).append(rel)
        try:
            arvore = ast.parse(fonte)
        except SyntaxError:
            continue
        for no in ast.walk(arvore):
            if not isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if not no.name.startswith("test"):
                continue
            trecho = ast.get_source_segment(fonte, no) or ""
            for ident in set(padrao.findall(no.name + "\n" + trecho)):
                dentro.setdefault(ident, []).append(f"{rel}::{no.name}")
            doc = ast.get_docstring(no) or ""
            corpo = trecho.replace(doc, " ") if doc else trecho
            for ident in set(padrao.findall(no.name + "\n" + corpo)):
                no_corpo.setdefault(ident, []).append(f"{rel}::{no.name}")
    return dentro, no_arquivo, no_corpo


def citadas_fora_de_tests(ids, raiz: pathlib.Path) -> dict[str, list[str]]:
    """Onde mais o id aparece: ``scripts/`` e ``src/``."""
    padrao = _regex_dos_ids(ids)
    achado: dict[str, list[str]] = {}
    for sub in ("scripts", "src"):
        pasta = raiz / sub
        if not pasta.is_dir():
            continue
        for caminho in sorted(pasta.rglob("*")):
            if caminho.suffix not in (".py", ".sh") or not caminho.is_file():
                continue
            try:
                fonte = caminho.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if _e_o_proprio_instrumento(fonte):
                continue
            rel = str(caminho.relative_to(raiz))
            for ident in set(padrao.findall(fonte)):
                achado.setdefault(ident, []).append(rel)
    return achado


def triagem(linha) -> str:
    """A triagem da MEDIÇÃO 2 — e devolve «indecidível» de propósito."""
    texto = " \n ".join(linha.get(c, "") for c in CAMPOS_DA_TRIAGEM)
    processo = bool(PALAVRA_DE_PROCESSO.search(texto))
    produto = bool(PALAVRA_DE_PRODUTO.search(texto))
    if processo and produto:
        return "indecidível"
    if processo:
        return "processo"
    if produto:
        return "produto"
    return "sem vocabulário"


def medir(raiz: pathlib.Path | None = None,
          csv_path: pathlib.Path | None = None) -> dict:
    raiz = raiz or RAIZ
    linhas = _linhas(csv_path)
    forma = problemas_de_forma(linhas)
    decididas = [ln for ln in linhas if ln.get("estado") == "decidida"]
    ids = [ln["id"] for ln in decididas]

    dentro, no_arquivo, no_corpo = onde_cada_id_aparece(ids, raiz)
    fora = citadas_fora_de_tests(ids, raiz)

    so_cabecalho = sorted(set(no_arquivo) - set(dentro))
    sem_citacao_nenhuma = sorted(
        i for i in ids if i not in no_arquivo and i not in fora)

    baldes = {}
    for ident in ids:
        if ident in dentro:
            baldes[ident] = BALDE_DENTRO
        elif ident in no_arquivo:
            baldes[ident] = BALDE_CABECALHO
        else:
            baldes[ident] = BALDE_SEM

    por_triagem: dict[str, list[str]] = {}
    for linha in decididas:
        por_triagem.setdefault(triagem(linha), []).append(linha["id"])

    oraculo = set(dentro)
    colisoes = sorted(oraculo & set(por_triagem.get("processo", [])))

    vivas = set(ids)
    sumidas = sorted(i for i in COM_REGUA_EM_20260920 if i not in vivas)
    perdidas = sorted(i for i in COM_REGUA_EM_20260920
                      if i in vivas and i not in dentro)

    return {
        "problemas_de_forma": forma,
        "linhas": len(linhas),
        "decididas": len(decididas),
        "com_regua_dentro_de_teste": sorted(dentro),
        "com_regua_no_corpo_da_funcao": sorted(no_corpo),
        "citadas_so_no_cabecalho": so_cabecalho,
        "citadas_em_tests": sorted(no_arquivo),
        "citadas_fora_de_tests": sorted(fora),
        "sem_citacao_nenhuma": sem_citacao_nenhuma,
        "baldes": baldes,
        "triagem": {k: sorted(v) for k, v in por_triagem.items()},
        "oraculo": sorted(oraculo),
        "colisoes": colisoes,
        "colisoes_nao_declaradas": [c for c in colisoes
                                    if c not in COLISOES_DECLARADAS],
        "declaracoes_orfas": sorted(set(COLISOES_DECLARADAS) - set(colisoes)),
        "regua_perdida": perdidas,
        "piso_que_sumiu_do_csv": sumidas,
        "onde": {i: sorted(v) for i, v in dentro.items()},
    }


def _laudo(m: dict, nominal: bool) -> None:
    dec = m["decididas"]
    dentro = len(m["com_regua_dentro_de_teste"])
    cab = len(m["citadas_so_no_cabecalho"])
    print("AS TRÊS MEDIÇÕES DA DECISAO-SEM-DONO-01")
    print("=" * 72)
    print(f"{m['linhas']} decisões no CSV · {dec} com estado «decidida»")
    print()
    print("MEDIÇÃO 1 — o piso real, casando por texto")
    print(f"  citadas em tests/ + scripts/ + src/ : "
          f"{len(set(m['citadas_em_tests']) | set(m['citadas_fora_de_tests']))}")
    print(f"  citadas em tests/                   : {len(m['citadas_em_tests'])}")
    print(f"  DENTRO de uma função test_*         : {dentro}   <- o piso")
    print(f"    dessas, no CORPO (fora da docstring): "
          f"{len(m['com_regua_no_corpo_da_funcao'])}")
    print(f"  sem citação em lugar nenhum         : "
          f"{len(m['sem_citacao_nenhuma'])}")
    print(f"  faltam para as {dec}                 : {dec - dentro}"
          f"  ({100 * (dec - dentro) // dec}%)")
    print()
    print("MEDIÇÃO 2 — processo x produto: a triagem NÃO decide sozinha")
    for balde in ("produto", "processo", "indecidível", "sem vocabulário"):
        print(f"  {balde:16s}: {len(m['triagem'].get(balde, []))}")
    print(f"  oráculo (têm régua, logo são de produto): {len(m['oraculo'])}")
    print(f"  colisões oráculo x triagem              : {len(m['colisoes'])}"
          f"  (declaradas: {len(COLISOES_DECLARADAS)})")
    indec = len(m["triagem"].get("indecidível", []))
    print(f"  {100 * indec / dec:.1f}% das decididas caem em «indecidível». O "
          f"portão não pode")
    print("  classificar sozinho: a marca de processo é declarada uma a uma.")
    print()
    print("MEDIÇÃO 3 — o furo: citação NÃO é prova")
    print(f"  citadas em tests/ mas SÓ no cabeçalho: {cab}")
    for ident in m["citadas_so_no_cabecalho"]:
        print(f"    {ident}")
    print("  e o furo maior, medido no caso que a sprint escolheu:")
    print("    D-AUDIO-E-GIRO-NASCEM-LIGADOS tinha citação dentro de tests/")
    print("    desde 2026-09-04 (608bafc17) — e em 2026-09-17 quem usa abriu o")
    print("    produto e o microfone estava mudo. Treze dias de verde sobre")
    print("    um defeito já pedido três vezes.")
    print(f"  por isso os baldes são «{BALDE_DENTRO}», «{BALDE_CABECALHO}» e")
    print(f"  «{BALDE_SEM}». Nenhum deles diz «implementada».")
    print()
    print("O CUSTO DE CADA DEGRAU")
    print(f"  do texto à prova : {dec - dentro} decisões sem função de teste "
          f"que as mencione")
    print(f"  da citação à medição: {cab} já em tests/, falta mover o id para "
          f"dentro da função")
    print(f"  da triagem       : {len(m['triagem'].get('indecidível', []))} "
          f"que nenhum classificador separa")
    if nominal:
        print()
        print("AS SEM CITAÇÃO NENHUMA")
        for ident in m["sem_citacao_nenhuma"]:
            print(f"  {ident}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__ and __doc__.splitlines()[0])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--nominal", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)

    m = medir()

    if args.json:
        print(json.dumps(m, ensure_ascii=False, indent=2, sort_keys=True))
        return 0

    if m["problemas_de_forma"]:
        print("VERMELHO: o CSV mudou de forma por baixo da medição:")
        for p in m["problemas_de_forma"]:
            print(f"  {p}")
        print()
        print("A contagem não foi feita. Uma coluna que some faz esta medição "
              "devolver zero em silêncio, e zero lê-se como «nenhuma decisão "
              "sem prova» — o contrário do que esta sprint mediu.")
        return 1

    if not args.check:
        _laudo(m, args.nominal)
        return 0

    if m["piso_que_sumiu_do_csv"]:
        print(f"VERMELHO: {len(m['piso_que_sumiu_do_csv'])} decisão(ões) do "
              f"piso não estão mais «decidida» no CSV:")
        for ident in m["piso_que_sumiu_do_csv"]:
            print(f"  {ident}")
        print()
        print("Se a decisão caducou, tire-a de COM_REGUA_EM_20260920 no mesmo "
              "commit e diga por quê. Piso que aponta para linha que não "
              "existe deixa de ser catraca.")
        return 1

    if m["regua_perdida"]:
        print(f"VERMELHO: {len(m['regua_perdida'])} decisão(ões) do piso "
              f"perderam a régua que apontava para cada uma:")
        for ident in m["regua_perdida"]:
            print(f"  {ident}")
        print()
        print("O id saiu de dentro de toda função test_*: teste apagado, "
              "renomeado, ou id que escorregou para o cabeçalho. Isto é "
              "REGRESSÃO — o piso só desce quando uma decisão GANHA régua.")
        return 1

    if m["colisoes_nao_declaradas"]:
        print(f"VERMELHO: {len(m['colisoes_nao_declaradas'])} decisão(ões) "
              f"que a triagem chama de «processo» e que TÊM régua:")
        for ident in m["colisoes_nao_declaradas"]:
            print(f"  {ident} -> {m['onde'].get(ident, [])[:2]}")
        print()
        print("Régua apontada para a decisão é prova de que é de PRODUTO. Ou o "
              "vocabulário de processo está largo demais, ou a colisão entra "
              "em COLISOES_DECLARADAS com a razão escrita.")
        return 1

    if m["declaracoes_orfas"]:
        print(f"VERMELHO: {len(m['declaracoes_orfas'])} colisão(ões) "
              f"declarada(s) que já não acontecem:")
        for ident in m["declaracoes_orfas"]:
            print(f"  {ident} — tire a linha de COLISOES_DECLARADAS")
        print()
        print("Declaração que sobrevive ao próprio caso vira propaganda: "
              "isenta uma colisão futura que ninguém olhou.")
        return 1

    print(f"VERDE: {m['decididas']} decisões decididas · "
          f"{len(m['com_regua_dentro_de_teste'])} com régua dentro de um "
          f"test_* · {len(m['citadas_so_no_cabecalho'])} citadas só no "
          f"cabeçalho · {len(m['triagem'].get('indecidível', []))} que a "
          f"triagem não separa")
    print()
    print("E VERDE AQUI NÃO QUER DIZER FEITO. Este instrumento mede onde o id "
          "APARECE. A medição 3 tem a data: D-AUDIO-E-GIRO-NASCEM-LIGADOS "
          "esteve citada em tests/ por treze dias com o microfone mudo no "
          "produto de quem usa.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
