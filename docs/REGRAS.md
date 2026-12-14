# As dez regras do Hefesto

- **Data:** 14/12/2026
- **Estado:** aceito

## Contexto

Os defeitos que mais custaram ao projeto tinham a mesma forma: uma correção certa para um controle, um modo ou uma
máquina, e errada para os outros. As regras que evitam isso estavam espalhadas em decisões, guias e conversas. Este
documento junta as dez que mais evitam defeito, na ordem de importância, para quem chega ler em dois minutos. Vale
para código, texto e revisão, de gente ou de IA. Os títulos são os mesmos no [README](../README.md) e no
[CONTRIBUTING](../.github/CONTRIBUTING.md); `tests/unit/test_as_dez_regras_tem_uma_fonte_so.py` reprova se divergirem.

## Decisão

### 1. Cure na origem

- **O que é:** o defeito se corrige onde nasce, para todos os chamadores, com a solução mais simples e bonita que
  explica também o que já funcionava; contorno se chama contorno.
- **Por quê:** o remendo no sintoma volta noutro caminho e esconde a causa.
- **Como se confere:** sem régua; é o que a revisão pergunta primeiro.

### 2. Decida para todo controle, toda conexão e todo modo

- **O que é:** toda decisão vale no cabo e no rádio, do P1 ao P4, em qualquer ordem de ligar, com o controle saindo e
  voltando, e nos modos DualSense, Xbox, mouse e teclado.
- **Por quê:** decidir pelo primeiro controle, por jogador fixo ou por um transporte só é a origem mais comum de defeito.
- **Como se confere:** `tests/unit/test_o_acionador_vale_em_todo_modo.py` e
  `tests/unit/test_a_saida_da_frente_tem_regua_do_p2_ao_p4_e_da_corrida.py` para os casos deles; a tabela
  `docs/data/mapa-controles.csv` diz o que cada transporte alcança, sem régua que a compare com os testes.

### 3. Faça o aparelho obedecer à tela

- **O que é:** o controle faz o que a janela mostra, acima do jogo, do lançador e da troca automática; grava-se só o
  que a tela mostra, e todo botão da tela tem gesto ligado.
- **Por quê:** quem usa confia no que vê; tela que diz uma coisa e aparelho que faz outra não se depura de fora.
- **Como se confere:** `tests/unit/test_os_botoes_tem_dono.py` e
  `tests/unit/test_o_editor_da_aba_perfis_so_grava_no_perfil_que_mostra.py`; a precedência sobre o jogo, sem régua geral.

### 4. Ponha e tire do sistema só pelo instalador

- **O que é:** tudo o que o produto põe no sistema entra pelo `install.sh` e sai pelo `uninstall.sh`, que desfaz o que
  o primeiro fez; nada se ajusta à mão fora deles.
- **Por quê:** o ajuste feito à mão funciona numa máquina só e fica para trás quando o produto sai.
- **Como se confere:** o portão `empacotamento` (`scripts/check_packaging_parity.sh`), `./install.sh --dry-run`,
  `tests/unit/test_service_install.py` e `tests/unit/test_as_solucoes_nos_lancadores.py`; o ajuste feito à mão, sem régua.

### 5. Ensine o sistema em vez de brigar com ele

- **O que é:** o produto configura o som, o udev, o Bluetooth e a Steam do jeito que cada um espera, e preserva o que
  a pessoa já tinha.
- **Por quê:** quem disputa com o sistema perde na atualização seguinte e quebra o que não é seu.
- **Como se confere:** `tests/unit/test_no_desligado_a_steam_nao_se_mete.py` e
  `tests/unit/test_steam_launch_options_vdf.py` para a Steam; para o som, o udev e o Bluetooth, sem régua geral.

### 6. Sirva a qualquer pessoa em qualquer PC

- **O que é:** o produto é de acessibilidade e vale em qualquer distribuição e com qualquer controle; não há correção
  por jogo, por lançador ou para uma máquina só.
- **Por quê:** a correção que só serve a uma máquina não chega a quem mais precisa.
- **Como se confere:** `scripts/ci/instalar_como_usuaria.sh` roda o instalador em cada distribuição no CI, o portão
  `biblioteca-pessoal` barra a biblioteca de quem desenvolve e `docs/usage/versoes-validadas.md` diz o que foi medido.

### 7. Mantenha uma fonte só

- **O que é:** o que aparece em vários lugares (modos, gestos, rótulos, telas irmãs, versão) sai de um lugar só.
- **Por quê:** duas cópias divergem, e o defeito aparece só na que ninguém olhou.
- **Como se confere:** os portões `versao`, `contrato-ipc` e `icones`, `tests/unit/test_o_modo_tem_um_dono.py` e o aviso
  de arquivo repetido do `scripts/enxuto.py`.

### 8. Faça o teste morder

- **O que é:** teste novo reprova quando a correção é arrancada e mede comportamento que quebra o uso de alguém.
- **Por quê:** teste que passa com e sem a correção não prova nada, e portão verde é condição, não prova.
- **Como se confere:** o `scripts/enxuto.py` avisa do teste que só confere texto; a mordida em si, sem régua: quem
  escreve arranca a correção, vê reprovar e a devolve.

### 9. Não pese o PC de quem usa

- **O que é:** o que o produto baixa ou cria tem dono e prazo, e a sobra sai sozinha.
- **Por quê:** disco e memória são de quem joga, não do Hefesto.
- **Como se confere:** `tests/unit/test_o_atualizar_pela_interface_troca_e_limpa.py`,
  `tests/unit/test_o_proton_que_sobra_conta_o_uso_de_todo_lancador.py` e
  `tests/unit/test_a_versao_recusada_nao_se_baixa_de_novo.py`.

### 10. Encolha sem perder função

- **O que é:** o código é curto e direto, sem comentário nem docstring, e nenhuma função some para ele caber.
- **Por quê:** projeto pequeno se lê inteiro, e quem lê inteiro erra menos.
- **Como se confere:** o `scripts/enxuto.py` em cada commit e pull request; o `scripts/rodar-a-suite.sh` diz o tempo
  de processamento da suíte, que cabe em 20 minutos, sem régua que barre o excesso.

## Consequências

- Mudança que fere uma regra não entra; se a regra estiver errada, muda-se a regra aqui, com data, antes do código.
- Onde está escrito «sem régua», a conferência é de quem revisa, e uma régua nova é bem-vinda.
- O que se põe na tela pede antes o desenho escolhido, e nenhum dado pessoal entra no repositório: os dois ficam fora
  das dez porque já têm portão próprio (`anonimato`, `endereco-de-radio`, `numero-de-serie`) ou fluxo próprio.
