# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/). A versão tem três números e, numa correção entre duas versões, quatro (0.9.5, 0.9.5.1); onde um formato exige três, a quarta casa vira metadado de build (`0.9.5+1`).

## [Unreleased]

## [0.9.6.0] — 2027-01-01

Com até quatro controles, cada um volta ao seu lugar: a luz mostra o mesmo jogador que o jogo recebe, e trocar de modo não inverte a ordem.
No Automático, a vibração e os gatilhos vêm só do jogo: uma escolha guardada ou uma extensão desligada não segue tocando por baixo.
Na aba Conexões, o controle vai ao adaptador Bluetooth escolhido, muda de um para outro com o arrastar, e o nome dado a ele aparece igual em toda a tela.
O som não trava mais com um controle no cabo e outro no Bluetooth, e um aparelho lento não para a tela nem os outros controles.
O README dá crédito a quem mapeou o DualSense antes, e cada pacote traz os avisos de licença do que inclui.

### A janela e as abas

- Na aba Conexões, a lista aberta do rádio volta à altura inteira quando a janela cresce de novo, sem ficar presa com barra de rolar.
- A janela da fila mostra só o que vai mudar, na ordem da fila, com a contagem igual às linhas.
- A janela Atualizações mostra a caixa só na peça com versão nova, e a peça em dia aparece só com a versão e o visto
- Na aba Jogar, o fim do botão Ligado do Touchpad sumia debaixo do cartão dos analógicos. Agora ele aparece inteiro.
- Quem escolhia um arranjo de Point and click para o perfil perdia a escolha ao clicar em Salvar, ao mudar a força da vibração ou ao acertar o som de um controle. Agora ela fica guardada.
- Na aba Conexões, a lista de quem perde canais para um aparelho mostra o desenho e o nome de cada um, do mais atrapalhado ao menos, sem barra e sem número
- Na aba Jogar, as barras do microfone aparecem também no tamanho em que a janela abre.
- A lista de perfis abre com as colunas na mesma largura que teriam depois de mexer na janela.
- Na aba Conexões, um adaptador sem aparelho mostrava só um aviso e uma lâmpada, sem dizer nada; agora ele diz que está vazio, o que a lâmpada faz e qual é o aviso.
- Na janela pequena, os textos de Equilibrar e Conectar ficam dentro do botão.
- Na janela pequena, os textos de Vibração, Navegação, Sistema e Perfis ficam dentro dos botões.
- O letreiro da Gestão de controles fica parado enquanto o mouse está sobre ele, mesmo quando a aba se atualiza
- Segurar o PS sozinho por dois segundos faz o que se escolhe na lista do PS, na aba Navegação, e nasce em Abrir o Hefesto.
- No mapa do ar, o controle ligado a um adaptador Bluetooth que divide o hub com um aparelho USB 3.0 mostra em laranja quanto do ritmo ele perde, e o painel «Conectar» marca esse adaptador antes da escolha.
- Com a janela aberta e controles ligados, a tela parada não pesa mais no computador nem tira quadros do jogo.

### Pareamento e Bluetooth

- Na aba Conexões, a balança Bluetooth com nome em sigla aparece com o desenho de balança, pelo serviço que ela anuncia
- Na aba Conexões, relógios, fones, aparelhos auditivos, televisões e aparelhos de saúde Bluetooth saem com o desenho certo.

### Microfone e alto-falante

- Quando o sistema de som demora a responder, o Hefesto pergunta de novo em vez de desistir
- Com um controle só, no modo Xbox, a vibração fina passa a funcionar cerca de seis segundos depois de o Hefesto subir, em vez de esperar um minuto ou mais
- com um controle no cabo e outro no rádio, trocar a saída de som não deixa mais o computador sem ligar som nenhum
- O som do computador no alto-falante do controle, pelo Bluetooth, mantém o volume do começo ao fim.
- Quando a TV some por uns segundos, o som espera e volta a ela, em vez de sair no controle.
- Em jogos do Proton com vibração fina, a vibração às vezes sumia no meio da partida e só o alto-falante seguia tocando. Agora ela volta sozinha.

### Steam, Heroic, Lutris e RetroArch

- Um controle que não abriu na primeira tentativa entra no jogo sozinho, sem precisar religar outro.
- Quando um jogo do Xbox abre sem conta, o diagnóstico só informa que o Hefesto não faz o login e que jogar no próprio computador não precisa de nada.

### Instalação e pacotes

- O ambiente do Hefesto passa a enxergar do sistema só a ligação com a interface gráfica; o resto vem nas versões que o Hefesto fixa, igual em todo PC.
- O install, o desinstalar, o doctor e o lançador do jogo rodavam trechos em Python que liam primeiro a pasta de onde eram chamados. Um arquivo com nome de módulo do Python posto ali rodava no lugar dele. Agora esses trechos rodam isolados.
- Se depois de uma atualização o serviço do Hefesto não sobe, reinicia sozinho ou trava, ele volta à versão anterior uma vez só e segura a versão ruim.
- Toda atualização automática espera 14 dias depois de publicada, seja qual for a peça.

### Outras mudanças

- As páginas da Wiki também saem no site do projeto, com mapa do site, para que os buscadores possam achá-las.
- O README diz quem criou e quem faz o projeto, e o GitHub mostra o botão de citar.
- A página inicial diz o que é o Hefesto, como instalar e como parear o controle; os detalhes do instalador foram para o guia de instalação.
- O comando que confere uma extensão recusa a que importa o Hefesto por dentro no código que roda, aponta com arquivo e linha a importação nos testes, e a extensão nova já nasce com essa conferência no teste dela.
- A borda do controle nas telas ganha um contorno fino no tom do texto quando a cor do plástico some contra o fundo do tema
- Quando o receptor demora a voltar, a janela diz o que fazer, e no prazo fica aberta com o motivo e o «Tentar de novo»; o painel «O que é este rádio?» tem 16 tipos, com um desenho cada, e o «Não sei», e a lista de quem perde canais mostra cada aparelho pelo desenho e pelo nome, do mais atrapalhado ao menos.
- Na guia de tons da Iluminação, a linha que mostra o dono de um tom aparece também com um controle de cor clara no tema Claro
- Atualizar instala só as versões novas; a peça que ficou em dia antes da fila não se reinstala, a peça preparada não conta como feita antes da troca, e a contagem do andamento bate com a lista.
- Quando o receptor tirado não volta à USB, ou não sai, o Hefesto para no prazo com o motivo e anota cada passo no diário, em vez de esperar calado
- O serviço do controle deixa de poder cair sozinho quando lê os aparelhos do computador ao mesmo tempo em que recebe as variáveis da sessão.
- O desenho do controle ganha um contorno fino no tom do texto quando a cor do plástico some contra o fundo do tema
- Ao desligar o controle escolhido como saída de som, o som volta para a saída usada antes dele, mesmo quando a troca foi feita no painel do sistema
- Com o computador gravando muita coisa no disco, trocar o modo (DualSense, Xbox, mouse e teclado) não para mais os controles nem deixa a janela esperando
- Ao fechar ou reabrir a janela, o processo que desenha a tela termina junto, sem deixar registro de falha no sistema
- O controle que não é DualSense, ligado depois do primeiro, ganha o seu lugar de jogador mesmo quando o sistema demora a liberá-lo
- O controle que não é DualSense é, no jogo, o mesmo jogador que a luz dele mostra, e dois controles não acendem mais o mesmo número
- Com vários controles já ligados quando o Hefesto abre, a ordem dos jogadores segue a ordem em que eles foram ligados, no cabo e sem fio, e não muda de uma vez para outra.
- Na aba Perfis, a tabela Controle e Status não mostra mais nomes de controles que não estão ligados
- Em jogos que usam a biblioteca SDL sem acesso direto ao controle, cruz, quadrado, R2 e o analógico direito do controle virtual passam a responder no lugar certo
- Trocar entre os modos DualSense e Xbox com dois ou mais controles não inverte mais os jogadores nos jogos que numeram pela ordem dos controles
- Com o computador gravando muita coisa no disco, guardar o perfil ou ligar a navegação pelo controle não trava mais os controles
- Ao ligar o controle com o jogo aberto, o som que o jogo manda para o alto-falante do controle continua nele, e o som do computador não passa pelo controle
- Na aba Jogar, o cartão do Touchpad mostra a cor da luz no desenho, sem o código embaixo
- Os botões Parar, Confirmar e Remover ficam em cor neutra, com o desenho do que cada um faz
- Um tropeço curto do Bluetooth fazia o Hefesto fechar o som do controle por até meio minuto; agora ele testa a conexão e devolve o som em cerca de um segundo.
- Desligar ou atualizar uma extensão no instante em que ela está abrindo vale na hora, e ela não abre mais duas vezes.
- Em alguns computadores, medir uma entrada com um pendrive rápido trocava ou apagava a entrada vizinha no mapa das conexões; agora cada uma fica com a sua.
- Em notebooks com a USB-C partida em dois controladores USB, um pendrive rápido ligado nela aparecia fora do mapa, e a entrada, vazia; agora ele aparece na entrada.
- O controle que perde a conexão e volta logo em seguida continua funcionando no jogo.
- O .deb passa a trazer o arquivo copyright com a origem e a licença de tudo o que vai dentro, e os pacotes dizem também a licença dos módulos de kernel
- Às vezes a instalação terminava dizendo que o serviço estava no ar, e ele estava parado; agora ela confere, tenta de novo e, se não ligar, diz o que viu.
- Ao reiniciar o Hefesto com um jogo aberto, a saída de som do controle podia ficar sem o número do jogador até o som parar; agora ela já aparece com o número.
- Ao tocar o primeiro som no alto-falante do controle sem fio, ele sai desde o começo
- O receptor de teclado ou mouse que você liga na entrada USB com o Hefesto aberto já aparece em Outras conexões.
- O aviso de teclado ou mouse errando continua valendo depois que você tira o receptor da entrada USB e põe de volta.
- Se as saídas de som do computador sumiam e voltavam, o som que tocava no controle ia para o computador; agora ele volta ao controle.
- Se o computador reiniciava com os barramentos USB em outra ordem, um pendrive rápido saía da entrada já medida; agora ele continua nela.
- O AppImage deixa de levar bibliotecas que o Hefesto não usa, e cada versão traz a lista das peças de terceiros com a licença e o endereço do código de cada uma
- A amostra da cor da luz do dano, na janela do Modo imersão, deixa de nascer vermelha; a cor que o controle acende no dano segue a que a tela mostra.
- Com dois jogos abertos ao mesmo tempo, cada controle usa o perfil do jogo que o está usando
- A janela do Hefesto abre no tamanho que cabe na tela e não encolhe a interface quando a letra do sistema é maior.
- A lista que se abre ao clicar numa escolha e a dica que aparece ao parar o mouse deixam de sair nas cores do tema do sistema.
- Com a força da vibração acima da metade, a vibração forte que o próprio jogo manda deixava de ser cortada só no topo pelo Bluetooth; agora ela se dobra suave e não chia, e a vibração fraca continua ganhando a mesma força.
- A página inicial e a barra lateral levam direto a instalar, parear pelo Bluetooth e à solução de problemas; o mapa dos controles explica cada valor e mostra o teste que prova cada recurso; páginas longas têm sumário.
- Com o tema Claro, o botão Voltar do mapa das portas volta a ser lido, e as cores escritas à mão nas outras telas passam a seguir o tema.
- A ajuda de pareamento mostra a aba Conexões e o gesto de cada controle, a solução de problemas acha também o Pro Controller pelo cabo, os comandos dizem de onde se rodam e a lista de comandos traz todos.
- Com a janela ou o ícone da bandeja abertos, o serviço deixava de responder ao controle por até quase um segundo quando o disco estava ocupado; agora o que a janela mostra vem pronto e o controle segue sem pausa.
- As páginas técnicas do DualSense e dos gatilhos trazem o fato atual no lugar do texto vencido, citam o código pelo nome e abrem pelo que se procura.
- O serviço abria uma thread por núcleo do processador para cálculos que não precisam disso, e mais uma reserva que crescia com o PC. Agora o número de threads do serviço parado é fixo e não depende do processador, e o doctor avisa se ele passar do teto.
- Ao ligar o controle, o alto-falante e o microfone dele nunca nascem acima de 100 %, e a vibração pelo cabo nasce na força escolhida na tela, não na de outro dia. Um volume mais baixo escolhido no sistema continua valendo.
- Quem usa o alto contraste do sistema passa a ver a lista das escolhas, as dicas e o diálogo de arquivo em alto contraste escuro, e não brancos nem no tema comum.
- Nos jogos em que o Steam Input fica ligado de propósito, o giroscópio deixava de chegar ao jogo; agora a Steam recebe o giroscópio e o repassa como antes.
- Se o servidor de som do sistema deixa de responder, o registro do Hefesto passa a dizer qual pedido esperou, por quanto tempo e quantos esperavam junto.
- Com quatro controles ligados e a janela aberta, os quatro paravam juntos por até um décimo de segundo de vez em quando; agora cada controle chega ao jogo sem esperar a janela.
- Quando o pré-cache de shaders da Steam está desligado, a Steam recompila os shaders a cada abertura do jogo. O doctor agora diz se ele está ligado, desligado pelo Hefesto (e volta sozinho com a Steam fechada) ou desligado fora do Hefesto, e onde se religa.
- O desinstalar completo tira o serviço que esconde o controle, o modo desempenho e o ajuste do som, também quando roda sem terminal
- Reduz TTL da fila para 8 ms e limita log de fila a 60 s
- HOTFIX-3 EvdevReader auto-reconnect + modo guiado de gravacao
- INFRA.1 benchmark polling real contra DualSense USB
- W7.2 AppImage bundle opcional
- W5.4 Tray GTK3 AppIndicator (opcional)
- W5.2 preview widgets TriggerBar + BatteryMeter + StickPreview
- W5.1 TUI base Textual + proof visual SVG
- W6.3 gamepad virtual Xbox360 via uinput
- INFRA.2 pipeline de captura HID + fixture idle baseline
- HOTFIX-2 backend hibrido evdev (input) + pydualsense (output)
- HOTFIX-1 corrigir leitura de state no PyDualSenseController
- W8.1 HotkeyManager combo sagrado com buffer 150ms
- W6.2 autoswitch de perfil por janela ativa
- W6.1 deteccao de janela ativa X11
- W5.3 CLI completo (status, battery, led, test trigger/rumble)
- W4.3 UDP server compat protocolo UDP dos mods + RateLimiter com sweep
- W4.2 IPC Unix socket JSON-RPC 2.0
- W4.1 systemd user service install + gestao
- W3.2 ProfileManager + CLI profile subcommands
- W3.1 schema de perfil pydantic + loader JSON com filelock
- W2.2 LED control + rumble com throttle
- W2.1 19 trigger effect factories + registry por nome
- W1.3 daemon loop asyncio basico com FakeController runtime
- W1.2 event bus + state store thread-safe
- W1.1 interface IController + backend pydualsense + FakeController
- O comando de diagnóstico lê o registro do serviço e, quando reconhece um defeito conhecido, diz o número dele, o que ele é e o que fazer.
- Defeitos conhecidos nesta versão: ligar um segundo controle pode cortar por um instante o som do controle que está no cabo (#153); num computador sem microfone, o do controle pode virar o microfone do sistema sozinho; num computador lento, a vibração e o som do jogo podem falhar ao começar.

## [0.9.5.9] — 2026-12-21

Cada jogo abre no modo de conexão salvo no perfil dele: trocar para Xbox num jogo não muda mais o modo do jogo seguinte.
O modo escolhido com um jogo aberto grava só nesse jogo; o padrão do computador muda só quando nenhum jogo está aberto.
Com o PC carregado, a recusa do serviço dos controles sempre faz o cliente esperar, em vez de abrir dezenas de conexões.
A aparência escolhida para a largada do jogo não se aplica antes da hora, e os pacotes voltam a ser montados e conferidos a cada versão.

### A janela e as abas

- A janela de configurar uma extensão tinha uma lista para escolher o jogo. Agora ela vale para o jogo do perfil em uso, mostra o nome dele no alto e, sem jogo, vale para todos.
- Uma extensão pode dizer se está agindo pelo próprio jogo, pela memória do jogo ou pelo modo universal, e oferecer uma chave para desligar a ajuda ao suporte próprio do jogo.
- Importar uma receita no Modo imersão não muda mais o Ajuste. A linha da receita mostra o nome do arquivo e avisa «Fora de uso» até o Ajuste ir para «Sua receita».
- O letreiro da Gestão de controles fica parado enquanto o mouse está sobre ele, mesmo quando a aba se atualiza.
- O menu de três pontos de uma extensão podia cobrir o próprio botão e não fechava. Agora ele fecha com um clique fora dele ou com o Esc.
- Com o jogo aberto, o «Reconectar controles» não mexia nos controles virtuais, e um coop em que dois controles moviam o mesmo personagem só se consertava fechando o jogo. Agora o gesto recria os controles virtuais um a um, na ordem dos jogadores, sem mudar o número de ninguém.
- Na janela do Modo imersão, cada cartão do que ele escuta e do que o controle sente liga e desliga pelo próprio nome, e acende enquanto toca. Ver a tela virou um desses cartões.
- Na janela do Modo imersão, cada controle aparece num cartão com a borda na cor do plástico dele, e a Força e o Volume viraram deslizantes no lugar das fileiras de botões.
- Os efeitos do Modo imersão ficam em cartões do mesmo tamanho, em dois grupos: os que valem para todo estilo e os do terror. O teste virou um ícone no canto, e o que é raro fica atrás de uma seta.
- A janela do Modo imersão ganhou três selos no alto, Jogo, Memória e Universal, que mostram qual deles está agindo. As chaves do jogo e da memória ficam no próprio selo, e a Intensidade fica ao lado.
- O botão Captura do Pro Controller e do SN30 não era lido. Agora ele chega ao jogo como o botão do microfone do DualSense, o mesmo par que o SDL usa.
- Em Primeiros passos, cada entrada USB mostra o lado do computador, e a USB-C ganha o desenho da porta e um raio quando carrega o notebook.
- O Pro Controller e o SN30 sentados como jogador acendem o número de jogador que a tela mostra, e a luz acompanha quando o número muda.
- Em Primeiros passos, uma entrada de nome longo cortava o selo do lado. Agora o selo aparece inteiro e quem cede é o nome.
- Uma régua do parar curto do modo imersão reprovava quando a máquina estava cheia. Agora ela confere só o que o Hefesto decide.

### Pareamento e Bluetooth

- Uma régua do rádio às vezes falhava com o computador ocupado. Agora ela passa sempre.
- A recusa do broker que chega atrasada também faz o cliente esperar antes de tentar de novo, e o PC carregado não vira uma enxurrada de conexões.

### Microfone e alto-falante

- Com a saída de som escolhida desligada, o sistema podia passar a tocar tudo no alto-falante do controle ligado pelo cabo, que estalava. Agora o som volta à saída do computador, a menos que o controle tenha sido escolhido.
- No Bluetooth, o som do jogo no alto-falante do controle saía com estalos e saturado. Agora sai limpo, sem estalo e sem distorção.
- O microfone de cada controle passa a gravar no volume escolhido, no cabo e no Bluetooth, sem um controle sair quase mudo.

### Vibração

- Num jogo que já fala direto com o DualSense, uma extensão ficava parada. Agora a vibração e os gatilhos seguem do jogo, e a extensão usa a barra de luz, as luzes de jogador e o alto-falante enquanto o jogo não usar.
- A vibração fina dos jogos sai com a mesma força pelo cabo e pelo Bluetooth também nos tons agudos, onde o controle sem fio vibrava mais.
- Quando um controle para de responder, o Hefesto espera ele voltar a falar antes de mandar luz ou vibração de novo, e os outros controles seguem sem engasgo.

### Steam, Heroic, Lutris e RetroArch

- O Hefesto ajuda cada jogo a achar o próprio suporte ao DualSense. Agora essa ajuda pode ser desligada num jogo só, e volta de onde parou quando é religada.
- Com dois ou mais controles num jogo aberto, um reinício do serviço ou o fim de outro jogo podia fazer o Hefesto recriar um controle virtual no meio da partida, e o jogo passava a ler os dois controles como o primeiro jogador. Agora os controles virtuais ficam como estão até o jogo fechar, e fora do jogo vestem o DualSense comum.
- Quando a Steam reescrevia a configuração, o Hefesto deixava de devolver o Steam Input desligado. Agora ele volta a devolver.
- O modo escolhido com um jogo aberto fica só naquele jogo; o próximo jogo abre no modo salvo nele, e o padrão do computador muda só quando o modo se escolhe sem jogo aberto.

### Instalação e pacotes

- A régua que vigia o disco durante os testes reprovava quando o serviço em uso escrevia a própria pasta. Agora só reprova o que o teste escreveu.
- A instalação deixa o computador no modo desempenho para jogar, também no notebook, sem perguntar. Quem não quiser instala com --sem-desempenho.
- O limite de tempo de cada lote de testes media o relógio e cortava lotes sãos numa máquina ocupada. Agora mede o trabalho, e chamar sem arquivo não roda mais todos os testes por engano.

### Outras mudanças

- O teste que dizia que a saída e a volta de um controle não contam como troca de número passava sempre; agora reprova se outro caminho passar a avisar a troca.
- O movimento do controle só é repassado ao controle virtual quando o jogo lê o sensor de movimento.

## [0.9.5.8] — 2026-12-21

O número do jogador sai só da aba Iluminação e leva junto a luz, o som e a vibração de cada controle, em todo modo.
No cabo, a vibração sai com a força inteira e toca em passo com os controles do rádio.
O aperto curto não se perde mais, e o controle deixa de parar por dezenas de milissegundos no meio do jogo.
Pelo Bluetooth, o botão passa na frente da vibração, e a aba Sentir do Modo imersão mostra o que chega ao controle.

### Adicionado

- A aba Sentir do Modo imersão mostra o que o controle recebe: um círculo por motor, um arco por gatilho, a barra e as luzes de jogador na cor e no brilho que foram ao controle.
- No Som do jogo, o «Vibra com» deixa cada controle vibrar só com os efeitos do jogo, sem a música. O padrão segue o som inteiro.
- No modo DualSense, o Hefesto experimenta, jogo a jogo, no cabo e no rádio, o caminho do Proton até o gatilho adaptativo ou a háptica do jogo acenderem, e guarda o que deu certo. Desligado para um jogo, ele abre como antes.
- O Hefesto reconhece o jogo que usa os recursos do DualSense: o kit da Sony, o gatilho pelo Steam Input ou a háptica pelo áudio.
- No Modo Nativo, a extensão pode acender a luz, as luzes de jogador e o alto-falante enquanto o jogo não os usa.
- O controle de fora sentado no co-op mostra o próprio número na luz, e a luz acompanha a troca do número.
- O botão Captura do Nintendo Pro e do 8BitDo SN30 chega ao jogo pelo controle virtual Nintendo.
- Nos Primeiros passos, a lista das entradas USB desenha a USB-C, o raio da entrada que carrega o computador e o lado do gabinete numa palavra.
- Na aba Conexões, o mapa das entradas mostra o extensor com o cabo tracejado e as entradas mapeadas como casas numeradas. Sem nenhuma mapeada, mostra o contorno delas e leva ao Mapear.
- O cartão do controle na aba Conexões mostra o percentual da bateria, a bateria cheia na proporção do valor e o selo da háptica quando ela está ligada.
- Os rádios de fora dos adaptadores ganham a seção Outras conexões.
- O comando `hefesto-dualsense4unix limpar` mostra e apaga o que o Hefesto baixou e não usa mais, como sobras de compilação e Proton fora de uso. Com `--seco`, só mostra. A pasta que uma compilação está usando fica.
- O diário diz, por controle, quanto cada aperto esperou até chegar ao jogo. Diz também quanto o serviço esperou memória, disco e processador numa parada, e todo trabalho de fundo que passa de um décimo de segundo.
- A instalação grava quanto tempo levou cada passo, e a primeira instalação usa as versões travadas das bibliotecas. A lista do que o Hefesto usa sai em CycloneDX.
- Para quem escreve extensão: o contrato lista os métodos, os modos do gatilho e o prazo do preparo. A extensão declara a chave do jogo nativo, acende a luz do microfone por controle e recebe o perfil que saiu e o valor de cada escrita que foi ao controle. O guia cobre o contrato inteiro.
- Para quem contribui: o `run.sh --dev` sobe o serviço simulado e a janela num lar provisório, sem senha e sem tocar em aparelho de verdade. O desenho vai ao Figma e volta por uma ferramenta só.

### Mudado

- O número do jogador é o da aba Iluminação em todo modo, também no Automático da luz. O número que o jogo acende vai só ao diário. Trocar o número na tela leva na hora o som e a vibração do controle, mesmo com o jogo aberto.
- A barra de luz segue o modo da Iluminação: só o Automático deixa o jogo e os mods por UDP pintarem. Sem modo escrito, a cor de um controle vira o Personalizado que a tela mostra.
- Pelo Bluetooth, só viaja o som que se ouve e a vibração que se sente. O que sobra de espaço no ar fica para os botões.
- Pelo Bluetooth, quando os botões atrasam, a vibração espera até eles ficarem em dia por 2 segundos.
- O DualSense pelo Bluetooth sai do modo de economia de energia assim que conecta e não volta a ele. Antes, isso levava até 2 minutos.
- Cada falha do controle entra no registro com a força do sinal e com a resposta a uma pergunta: o controle calou ou o computador perdeu o que chegou?
- O modo desempenho vale em todo computador, notebook ou desktop, sem pergunta. O `--sem-desempenho` só deixa de ligar, e o `desempenho.sh remover` desfaz.
- Sem jogo aberto, o movimento não vai ao controle virtual, e o sensor só se lê quando algum programa pede. Os botões, o toque, o microfone, a bateria e o fone seguem sempre.
- Com os controles parados, o serviço refaz menos trabalho a cada relato e gasta menos processador.
- O ajuste do USB do DualSense no cabo segue ligado desde a partida, e o controle virtual nasce sem o atraso dele. A aba Sistema diz «ausente» ou «ativo».
- A janela de uma extensão segue o jogo do perfil em uso e diz «nome · jogo» no topo. O seletor «Para» sai.
- Na janela de uma extensão, a Força e o Volume viram deslizantes, os efeitos ficam em cartões iguais por grupo e cada cartão liga pela pílula do nome e acende enquanto toca. Os três selos dizem o que age, e a receita importada mostra o nome e «Fora de uso» até valer.
- Na aba Conexões, os adaptadores viram sanfona: só o clicado fica aberto, e o Conectar procura nele. A sanfona abre no primeiro adaptador com controle ligado, e cada seta fecha e reabre só a própria seção.
- Na aba Conexões, o cabeçalho do adaptador fica só com o nome, a legenda do mapa do ar vai ao lado do Equilibrar e o painel de procura cabe numa linha. Um adaptador com até quatro controles cabe sem rolar.
- O controle à espera do jogo aparece na vaga tracejada de som e vibração. O motivo da espera vai ao registro, não à tela.
- O mapa das conexões usa laranja no aviso, amarelo no que falta e rosa no Wi-Fi. A linha do Wi-Fi mostra só a rede conectada, na faixa dela, e o aviso de Wi-Fi caindo diz há quanto tempo foi a última queda.
- O pacote do Proton anterior sai do cache depois do prazo, e o Voltar o baixa de novo.
- Os plugins em Python de antes saem do serviço. A extensão é o caminho, e a pasta de quem usa fica.
- A Wiki volta a nascer do repositório, só com imagem rastreada e passada pelos filtros.

### Corrigido

- Com o jogo aberto, o Reconectar recria os controles virtuais na ordem de P1 a P4, sem trocar números.
- Com o jogo aberto, o tipo do controle virtual espera o jogo fechar para mudar. Ele sobrevive ao reinício do serviço, e o controle que chega depois veste o que o jogo pediu.
- O jogo não vê mais dois jogadores com o mesmo número quando o controle virtual troca de tipo ou de caminho.
- O serviço que volta dá a cada jogador o número guardado já no primeiro instante, e o controle virtual fica com o lugar quando o número troca com o jogo aberto.
- Quem volta depois do prazo pega o menor número livre e não empurra quem ficou. A luz do jogador acende na hora, no cabo e no rádio.
- Uma recusa passageira volta a pedir o controle virtual pelo USB, com espera crescente até um minuto. Ao fechar o jogo, ele é pedido de novo.
- Depois que o serviço volta, o jogo que tinha aberto o controle real perde esse acesso e fica só com o virtual, também pelo joystick antigo.
- O aperto mais curto que uma volta do leitor chega ao jogo, também nas pás do Edge, no botão do microfone e no touchpad pelo rádio. O aperto que ninguém colheu não vira toque fantasma depois.
- O ritmo de leitura de cada controle conta só quem divide o adaptador com ele.
- O controle que volta recebe o movimento na hora e não fica com o giroscópio mudo. Quando a Steam lê o controle pelo Steam Input, o giroscópio chega a ela.
- O controle no cabo que ainda não aceita escrita espera calado e volta a escrever assim que responde.
- O controle sem número de série chega e sai como os outros.
- O controle não para mais de 30 a 50 ms na limpeza de memória do serviço, nem de 6 a 12 ms a cada programa de som aberto. A memória do serviço não vai mais para a troca.
- Conferir o som, perguntar pelo jogo aberto ou um controle sair não seguram mais a leitura dos outros controles.
- O serviço não cai mais ao registrar uma parada longa.
- O ícone da bandeja não abre mais os sensores do controle a cada minuto.
- A cor nova da barra aparece no estado já na pergunta seguinte, no cabo e no rádio.
- Ferramenta que roda no Proton sem a placa de vídeo, programa declarado por uma extensão de lançador e monitor de atividade não contam mais como jogo aberto.
- No cabo, a vibração deixa de sair com metade da força: 100 % na tela é 100 % no controle, e a força nova vale na hora.
- O mesmo som toca em passo nos controles do cabo e do rádio, e o atraso que uma parada do serviço deixa no cabo se desfaz.
- O volume acima de 100 % e a soma do som com a vibração pelo rádio são suavizados em vez de cortados.
- Pelo rádio, o alto-falante não perde o primeiro som depois de um silêncio, e o atraso não encolhe a cada pausa curta.
- A chegada ou a saída de um controle não recria o som e a vibração de quem ficou, nem salta o volume dele.
- No cabo, a placa de som do DualSense não toma mais o lugar do primeiro controle no jogo, e o cabo religado noutra porta leva a vibração junto.
- A voz de cada controle nasce no volume da fonte dela, sem herdar o de outro.
- O som do controle na TV e cada laço de som esperam a própria fonte e não caem na saída padrão. O som do computador ou da TV não sai mais pelo controle quando a fonte do som do jogo é recriada.
- O alto-falante do controle eleito sem escolha devolve a saída padrão ao computador.
- O jogo que manda a própria háptica no controle fica com ela, e a vibração tirada do som e a da extensão cedem só nesse controle.
- O som funciona com o PipeWire que não aceita a opção `--raw`.
- O microfone virtual roda em processo próprio e não derruba o servidor de som.
- O microfone do controle que acaba de ligar não vira o padrão do computador: só o botão do controle escolhe.
- O microfone do controle só viaja pelo Bluetooth quando algum programa ouve. Antes, bastava um jogo tirar o mudo.
- A escolha do microfone roda no fundo e não segura a luz nem o mudo dos controles. A luz do microfone não liga o filtro de voz.
- O adaptador cujo firmware trava na busca LE é reconhecido pelo sintoma, sem lista de fabricante. Enquanto carrega um controle, ele não busca, e a busca de outro programa não o derruba. A desinstalação devolve a busca.
- Mover um controle para outro adaptador abre a busca no destino antes de soltar a origem.
- O vigia do Bluetooth não prende mais o Conectar.
- Quem joga sozinho não perde a vibração por dois minutos quando o Hefesto ajusta o limite do adaptador.
- O controle que cai com outros ligados volta na hora.
- O controle que fica 1 minuto calado pelo Bluetooth, com a ligação de pé, é solto pelo Hefesto, e o botão PS conecta de novo. Antes, ele podia ficar mudo por meia hora.
- Na aba Conexões, um clique escolhe qualquer adaptador, mesmo vazio ou com outra tentativa em curso. Antes, um pedido preso deixava só um adaptador disponível.
- A gaveta Conectar não cobre mais os adaptadores e mostra o que segurar no controle.
- A aba Conexões para de redesenhar a janela sem pausa e pesa menos no processador.
- Na aba Conexões, a faixa dos avisos já abre com o aviso dentro, ao entrar na aba e ao reabrir a Gestão de controles. Ela fica parada sob o mouse e no mesmo ponto quando a aba se repinta.
- Cada aba aparece assim que os dados dela ficam prontos. Antes, a primeira visita e alguns cliques esperavam até 1 segundo a mais.
- Sem foco, a janela repinta quando um controle sai, volta, muda de número ou de bateria.
- O giro do carregamento aparece direto sobre a tela, sem um quadrado cinza atrás.
- A parte da tela que o jogo governa esmaece sem prender memória de vídeo.
- Importar ou guardar um arquivo não derruba mais a janela.
- Na janela das extensões, o menu de três pontos fecha pelo clique fora e pelo Esc e não cobre o próprio botão. O «Confirmar remoção» fica longe do «Remover», e o Esc com o Diário aberto fecha o Diário.
- Na janela do Modo imersão, os seis canais cabem numa linha, o clique alterna só a pílula que é botão e o selo sem chave não acende sozinho.
- A extensão só escreve na parte do controle que foi entregue a ela. A luz do microfone que ela pede fica até ela soltar, sem apagar a luz com o microfone aberto.
- O atalho do jogo de fora, a janela da extensão e a troca de perfil dizem o mesmo jogo.
- A extensão esquece o aparelho que saiu do hub, e o que entra na mesma porta fica protegido.
- O gesto de vibração e de sensores feito num jogo vence o padrão do computador, mesmo pedindo o valor de fábrica.
- O jogo tirado da tabela de opções por jogo volta ao que era no próximo aplicar.
- A versão do GE-Proton que o autor marca como «não use» não sobe, e a já fixada volta à anterior. O Proton escolhido na Steam depois do pino fica até sair um pino mais novo.
- A instalação deixa de desligar o pré-cache de shaders da Steam e o liga de novo onde a 0.9.5.7 o desligou, com a Steam fechada. Com a Steam aberta, volta quando ela fechar. O que você desligou na Steam fica como está.
- A instalação espera também o jogo que está abrindo antes de trocar o serviço, e uma queda de rede nas dependências de construção diz que é rede.
- A instalação apaga a árvore de compilação do BlueZ ao terminar e gera as páginas da janela também por cima de uma instalação existente. Uma medida que falha não escreve erro na tela.
- A desinstalação tira todo arquivo de instalação da pasta de estado, não leva os downloads ao backup e apaga o catálogo da Vitrine no `--purge-config`.
- O erro dos comandos com `--json` vai ao stderr, e a saída se lê limpa.

## [0.9.5.7] — 2026-12-13

Esta versão acaba com a espera de minutos que alguns jogos tinham a cada abertura, em placa NVIDIA.
Cada jogo de emulador pode ter o próprio perfil, e a janela de uma extensão mostra o controle aceso ao vivo.
Sem controle ligado, o Hefesto quase não gasta o processador.
O Bluetooth recebe 27 correções, várias de segurança, e a aba Conexões mostra o que disputa o sinal.

### Adicionado

- Cada jogo de emulador pode ter o próprio perfil, e a aba Lançadores segue oferecendo o perfil «todos os jogos».
- A janela de uma extensão mostra os botões que viram ação, a curva dos cliques e o controle aceso ao vivo. Um atalho no controle liga e desliga a extensão.
- A aba Conexões mostra toda onda que disputa o Bluetooth, com o impacto de cada uma, e o limite do adaptador se ajusta pela medida ao vivo.

### Mudado

- Pelo Bluetooth, quem desliga o controle com o PS segurado é o próprio controle, em uns 5 segundos. O Hefesto não conta mais 10 segundos por conta própria.
- Sem controle ligado, o serviço dorme e quase não gasta o processador.
- Só a conta que está na frente cria o mouse, o teclado e o controle virtuais.

### Corrigido

- No modo Xbox, a «Bateria longa» deixa ao menos metade da vibração do jogo.
- O toque curto do pedal ou do teclado declarado chega ao jogo, do P1 ao P4.
- Na Navegação, o Big Picture ouve os quatro controles.
- O som do computador que perdeu o dono volta à saída escolhida.
- O BlueZ que o Hefesto instala recebe 27 correções feitas depois do 5.88, várias de segurança.
- Com placa NVIDIA, o jogo com mais de 4 GB de shaders não espera mais minutos a cada abertura. O Hefesto desliga o pré-cache da Steam, que refazia tudo, e a desinstalação devolve.
- Com o Bottles instalado em dois lugares e um deles sem permissão de leitura, o outro recebe o Proton fixado do mesmo jeito.

## [0.9.5.6] — 2026-12-12

Esta versão traz uma tela nova em todas as abas, a navegação do computador pelo controle e o controle segurado com uma mão só.
As extensões ganharam vitrine, permissões lidas por inteiro e volta à versão anterior.
A vibração que o jogo já parou não volta mais, e os controles virtuais sobrevivem ao reinício do serviço.
A instalação foi provada em Arch, Debian, Fedora, openSUSE Tumbleweed e Pop!_OS.

### Adicionado

- Os Primeiros passos abrem a aba Jogar até as entradas USB serem medidas, e aceitam qualquer controle da Sony.
- O PS + Triângulo trava e destrava a navegação, e todo controle move o mesmo cursor, rola e clica.
- A janela Acessibilidade joga com uma mão: acorde, toque, clique preso, clique automático e aceleração pela força. O PS segurado por 2 segundos é a saída de emergência.
- Um segundo controle pode apoiar o mesmo jogador.
- O DualShock 4 ganha controle virtual, no cabo e no Bluetooth.
- O Diagnóstico da aba Conexões testa o repouso, os gatilhos, os botões e o firmware, e corrige a zona morta.
- A Vitrine lista as extensões e instala com um clique. Cada extensão mostra o que pede, tem diário próprio, volta à versão de antes e roda com limite de memória.
- O perfil exportado para compartilhar sai sem o endereço dos controles, e o Importar traz perfis da comunidade, da Steam e do DS4Windows.
- A voz do microfone do controle sai limpa pelo filtro do PipeWire.
- A instalação em openSUSE Tumbleweed, e um `.deb` provado para cada distribuição em suporte.

### Mudado

- A tela diz «Xbox» em todo lugar, e o modo escolhido na aba Jogar vale acima do modo do jogo.
- A mira pelo giroscópio suaviza o tremor em vez de cortar, com sensibilidade separada na horizontal e na vertical.
- O jogo que abria cinza no Proton recebe a correção de vídeo antes de abrir.
- O clone segue a versão publicada mais nova, e a atualização que pede reinício oferece «Reiniciar depois» e «Reiniciar agora».
- O repositório ficou com um terço do tamanho para quem lê. O guia em `.github/CONTRIBUTING.md` diz onde está cada coisa.

### Corrigido

- A vibração que o jogo já parou não volta quando a háptica fina troca de caminho no meio da partida.
- O controle virtual pelo cabo descarta a entrada atrasada em vez de acumular, e o jogo responde na hora (contribuição de Johnathan).
- Na aba Jogar, o botão da rota do alto-falante acende sempre a rota que o controle está usando.
- A janela de Atualizações e o ícone da bandeja funcionam no Python 3.10.
- O pacote do Nix volta a compilar, e o do Fedora instala no 44 e no 45.
- O diagnóstico deixa de acusar o broker quando ele recusa, como deve, um pedido de outra conta do computador.

## [0.9.5.4] — 2026-11-16

### Mudado

- A janela de configurar uma extensão mostra o controle com o mesmo desenho do Mapa dos controles, na cor do plástico de cada controle, e acende as peças que a extensão está mexendo naquele momento. A do Modo imersão ficou em quatro abas: Jogo, Sentidos, Efeitos e Ensinar este jogo.
- A permissão «aparelhos» de uma extensão mostra cada aparelho numa linha, com o nome dado pela extensão, o tipo, o fabricante e o modelo (VID:PID) e o nome do aparelho ligado. O «sim» vale só para os aparelhos aceitos: se uma atualização pedir outro, a extensão desliga e pede o «sim» de novo.

### Corrigido

- Nenhuma extensão abre controle, teclado ou mouse: o manifesto que declara um controle é recusado, e um aparelho que se apresenta como teclado, mouse ou controle nunca é entregue.

As versões anteriores estão nas [publicações](https://github.com/Hefesto-Team/hefesto-dualsense4unix/releases) e no histórico do git.
