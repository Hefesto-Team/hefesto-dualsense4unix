# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/). A versão tem três números e, numa correção entre duas versões, quatro (0.9.5, 0.9.5.1); onde um formato exige três, a quarta casa vira metadado de build (`0.9.5+1`).

## [Unreleased]

Pelo Bluetooth, o botão passa na frente da vibração. O Hefesto manda metade do que mandava, e o controle fica fora do modo de economia.

### Mudado

- Pelo Bluetooth, só viaja o som que se ouve e a vibração que se sente. O que sobra de espaço no ar fica para os botões.
- Quando os botões atrasam, a vibração espera até eles ficarem em dia por 2 segundos.
- O DualSense pelo Bluetooth não entra mais no modo de economia de energia.
- Cada falha do controle entra no registro com a força do sinal e com a resposta a uma pergunta: o controle calou ou o computador perdeu o que chegou?

### Corrigido

- Na aba Conexões, a faixa dos avisos já abre com o aviso dentro, ao entrar na aba e ao reabrir a Gestão de controles. Antes, ela abria vazia, só com a ponta de um ícone na borda direita, e o texto entrava aos poucos.
- O pré-cache de shaders da Steam que a versão 0.9.5.7 desligou volta a ligar na instalação, com a Steam fechada. Com a Steam aberta, volta quando ela fechar. O que você desligou na Steam fica como está.
- O som do computador ou da TV não sai mais pelo controle quando a fonte do som do jogo é recriada.
- O serviço não cai mais ao registrar uma parada longa.
- O microfone do controle só viaja pelo Bluetooth quando algum programa ouve. Antes, bastava um jogo tirar o mudo.
- O controle sai do modo de economia de energia assim que conecta pelo Bluetooth. Antes, isso levava até 2 minutos.
- O controle que fica 1 minuto calado pelo Bluetooth, com a ligação de pé, é solto pelo Hefesto, e o botão PS conecta de novo. Antes, ele podia ficar mudo por meia hora.
- O giro do carregamento aparece direto sobre a tela, sem um quadrado cinza atrás.
- Na aba Conexões, um clique escolhe qualquer adaptador, mesmo vazio ou com outra tentativa em curso. Antes, um pedido preso deixava só um adaptador disponível.
- A gaveta Conectar não cobre mais os adaptadores e mostra o que segurar no controle.
- A aba Conexões para de redesenhar a janela sem pausa e pesa menos no processador.
- Cada aba aparece assim que os dados dela ficam prontos. Antes, a primeira visita e alguns cliques esperavam até 1 segundo a mais.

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
- O controle virtual pelo cabo descarta a entrada atrasada em vez de acumular, e o jogo responde na hora (contribuição de Haktakai).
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
