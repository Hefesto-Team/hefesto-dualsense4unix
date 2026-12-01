# As correções de vídeo que se reconhecem pelo motor, lendo só o disco (01/12/2026)

A pergunta: que jogo precisa de uma correção de vídeo conhecida no Proton, e qual, sabendo só o que está na pasta dele,
sem abri-lo. O caso que a abriu é um jogo Godot 4.4.1 que abre com a tela cinza no GE-Proton11-15 numa NVIDIA.

## O caso medido

- O executável diz `Godot Engine v4.4.1.stable.official`; o cabeçalho do `.pck` é `GDPC`, formato 2, motor 4.4.1.
- O `project.binary` dentro do `.pck` (bloco `ECFG`) grava `rendering/renderer/rendering_method = gl_compatibility` e
  `rendering/gl_compatibility/driver.windows = opengl3_angle`. Nenhuma das duas é o padrão do motor: o padrão do
  método é `forward_plus` e o do driver no Windows é `opengl3` (ProjectSettings da 4.4.1, fonte 2).
- O processo vivo tinha carregado o `d3d11.dll` do DXVK, o `dxgi`, o `opengl32`, o `wined3d` e o `winevulkan`. O
  ANGLE do Godot traduz OpenGL ES para Direct3D 11 (fonte 2); no Proton, o Direct3D 11 é o DXVK, que traduz para
  Vulkan. São três camadas onde o caminho nativo tem uma.
- O próprio estúdio pôs ao lado do jogo um lançador (`SisterFall_Launcher.exe`, .NET) com duas escolhas, lidas nas
  strings dele: «DirectX», a recomendada, que passa `--rendering-driver opengl3_angle`, e «OpenGL», o modo de
  compatibilidade, «se a tela fica preta ou errada», que passa `--rendering-driver opengl3`. A Steam lança o
  executável do jogo direto (o `appinfo.vdf` nomeia `SisterFall.exe`), então o lançador nunca aparece.
- O `godot.log` do prefixo ficou com 0 bytes depois da sessão cinza encerrada à força: o motor não chegou a gravar.

O que isso prova: o estúdio conhece um defeito de tela do caminho ANGLE já no Windows e publica o caminho nativo como a
saída. O que não prova: que o cinza no Proton seja o mesmo defeito. Nenhuma fonte pública descreve o ANGLE do Godot
sobre o DXVK desenhando cinza (busca nos rastreadores do DXVK, do Proton, do GE-Proton e do Godot em 01/12/2026).

## O que cada correção faz no motor

**`--rendering-driver opengl3`, depois do `%command%`.** O argumento troca o driver lido do projeto (`main.cpp`,
fonte 4); com `opengl3`, o Godot abre o OpenGL nativo pelo WGL, que no Wine vai direto ao OpenGL do sistema, sem ANGLE e
sem DXVK. Duas armadilhas do código do motor:

1. Só vale para o método `gl_compatibility`. Num projeto Forward+ ou Mobile, o argumento troca o renderizador inteiro
   e muda a imagem do jogo; a regra não se aplica a eles.
2. Antes de abrir o OpenGL nativo, o Godot no Windows confere a placa contra a lista
   `rendering/gl_compatibility/force_angle_on_devices` (o PCI id, ou o fabricante e o nome que o OpenGL dá) e, se
   casar, volta ao ANGLE mesmo com o argumento (`display_server_windows.cpp`, fonte 5; o mesmo relato na issue
   124592, fonte 6). Só com `fallback_to_angle` ligado, o padrão. A lista padrão tem as Intel das gerações 5 a 9
   (Ironlake a Skylake, com Valleyview e Cherryview: HD 2000 a 530, Iris 540 a P580, HD 400 a 505) e as Radeon
   antigas pelo nome (HD 2000 a 8000, R5 a R9 das séries 200 e 300, as APU R2 a R8) (`main.cpp`, fonte 4). No Mesa,
   o nome das Intel contém o nome da lista («Mesa Intel(R) HD Graphics 530 (SKL GT2)»), e nessas placas o argumento
   não muda nada, **do 4.2 ao 4.5**: o 4.6 em diante não confere a lista sob o Wine (fonte 11; nota da tarde, abaixo). O aviso do recuo («switching to ANGLE») vai ao `godot.log` na hora, porque aviso descarrega o
   arquivo, mesmo quando a sessão termina à força.

**`PROTON_USE_WINED3D=1`, antes do `%command%`, sem o argumento.** O Proton troca o DXVK pelo wined3d, que implementa o
Direct3D 9, 10 e 11 sobre OpenGL (README do Proton, fonte 7; no `proton` do GE-Proton11-15, a variável liga o
`wined3d` e a lista `d3d12 d3d11 d3d10 d3d10core d3d10_1 d3d9`). O ANGLE continua, mas sobre outro Direct3D 11. Se o
ANGLE não abrir sobre o wined3d, o projeto que não desligou `fallback_to_native` (padrão ligado; o caso não o grava)
cai sozinho para o OpenGL nativo (fonte 5). Custa desempenho e vale para qualquer placa.

**Um terceiro caminho, não escolhido:** um `override.cfg` na pasta do jogo com o driver e `fallback_to_angle = false`
venceria até a lista de placas, mas escreve na pasta do jogo (a verificação de arquivos da Steam apaga, e o jogo
deixa de ser o que a loja instalou).

## A tabela

| regra | assinatura no disco | 1º degrau | 2º degrau | placa | confiança |
| --- | --- | --- | --- | --- | --- |
| Godot 4 sobre ANGLE | build Windows; `.pck` (ao lado ou embutido) com `GDPC` e motor 4.2 ou mais novo (o ANGLE chegou na 4.2); `rendering_method = gl_compatibility` e `gl_compatibility/driver.windows` (ou `driver`) `= opengl3_angle` | `%command% --rendering-driver opengl3` | `PROTON_USE_WINED3D=1 %command%` | todas; nas Intel da lista do motor, do 4.2 ao 4.5, e quando a Steam lança outro executável, começa no 2º | 1º: média-alta; 2º: média; a causa: média-baixa |
| Godot 4 sobre Direct3D 12 | build Windows; motor 4.x; método `forward_plus` ou `mobile`; `rendering_device/driver.windows = d3d12` | `%command% --rendering-driver vulkan` | nenhum | só AMD | média |
| Godot 4 do OpenGL nativo numa placa da lista (01/12, à tarde) | build Windows; motor 4.2 a 4.5; `rendering_method = gl_compatibility`; driver `opengl3` (gravado ou ausente); `fallback_to_angle` ligado | `PROTON_USE_WINED3D=1 %command%` | nenhum | só com placa da lista | média; a causa: média-baixa |

A segunda regra: o Godot 4.6 passou a criar projetos novos com `d3d12` no Windows (fonte 3), e o Forward+ sobre o
vkd3d-proton fecha ao abrir em placa AMD do Proton 6 ao 11.0-2, sem acontecer em NVIDIA nem Intel; trocar para Vulkan
resolve, e o Proton Experimental de outubro de 2026 já não reproduz (issue 122830, fonte 8). O Vulkan é o padrão e o
recuo do próprio motor.

## O que mais se lê no disco antes de abrir o jogo (01/12, à tarde)

A pergunta da tarde: o que, nos arquivos do jogo e da Steam, prediz o cinza e decide entre o primeiro e o segundo degrau,
já que a tela cinza não deixa rastro no disco nem no diário. Lido no código do Godot de cada versão (4.0, 4.1, 4.2,
4.3, 4.4.1, 4.5, 4.5.1, 4.6, 4.6.1, 4.6.2, 4.7 e master).

1. **A versão do motor muda a lista de placas.** O PR 110268 (fonte 11; commit 252329ce40, de 17/09/2025) faz o Godot
   detectar o Wine (`wine_get_version` no `ntdll`) e, sob ele, pular a conferência da lista e do OpenGL abaixo de 3.3:
   `if (fallback && !is_wine && rendering_driver == "opengl3")`. Está no 4.6-stable e depois; não está no 4.5.1. No
   Proton, então, do 4.6 em diante o `--rendering-driver opengl3` vale em toda placa, e a Intel da lista volta a
   começar no primeiro degrau. A versão sai do cabeçalho do `.pck`.
2. **O ANGLE só existe do 4.2 em diante.** O `main.cpp` do 4.0 e do 4.1 não tem `opengl3_angle`, nem a lista, nem o
   `fallback_to_angle`. As regras do ANGLE passam a exigir 4.2.
3. **O projeto do OpenGL nativo também cai no ANGLE, na placa da lista, do 4.2 ao 4.5.** Com `rendering_method =
   gl_compatibility` e o driver `opengl3` (gravado ou ausente, que é o padrão), o motor confere a mesma lista e, se a
   placa casa e o `fallback_to_angle` está ligado, troca o driver para `opengl3_angle` (`display_server_windows.cpp`,
   fontes 5 e 11): o mesmo caminho ANGLE → Direct3D 11 → DXVK do caso medido. Ali o argumento não adianta (o motor o
   troca de novo), e o degrau que sobra é o `PROTON_USE_WINED3D=1`. Vira a regra `godot4-angle-pela-placa`, com a
   confiança do segundo degrau da regra irmã: o caminho é o mesmo, e a causa do cinza continua com confiança
   média-baixa.
4. **O executável que a Steam lança decide se o argumento chega.** O `%command%` é o executável da entrada
   `config/launch` do `appinfo.vdf`; o argumento depois dele vai a esse processo, e o Godot só lê a própria linha de
   comando (`main.cpp`, fonte 4). Um lançador do estúdio no meio recebe o argumento no lugar do jogo; o do caso medido
   passa ao jogo o driver que ele mesmo escolhe. A variável antes do `%command%` está no ambiente do Proton e passa a
   todo processo filho. Então: quando alguma entrada de Windows (sem `oslist` ou com `windows`, fora as de beta) não é
   o executável do `.pck`, o degrau do argumento é pulado. Sem o cache legível, «não sei», e o argumento vale.
5. **O `godot.log` depois de uma sessão** continua o único sinal posterior (já na regra): «switching to ANGLE» ou a
   linha `OpenGL API … ANGLE`.

O que se procurou e não virou regra, com o porquê:

- **A lista de placas gravada pelo projeto.** O `force_angle_on_devices` é configurável e o projeto pode trocar a lista
  do motor (até esvaziá-la). A lista vem no `ECFG` como `Array` de `Dictionary`, que o leitor não decodifica; na
  biblioteca medida nenhum projeto a grava. Fica como nota: o projeto que grava a própria lista pede a leitura do
  `Array` antes de virar regra.
- **Godot 4 Forward+ ou Mobile com Vulkan que falha:** o recuo ao `opengl3` (4.3 em diante) depende da placa e do
  driver na hora, não do disco.
- **Unity, GameMaker e RPG Maker MV/MZ (NW.js):** as buscas de 01/12 à tarde (tela preta no Proton por motor, com
  `-force-d3d11`, `PROTON_USE_WINED3D` e o NW.js) acham só relatos de jogo a jogo, no ProtonDB e em fóruns, em que o
  mesmo gesto ora tira, ora não tira a tela preta (`PROTON_USE_WINED3D`, `PROTON_NO_D3D11`, troca de Proton, prefixo
  novo). Nenhuma fonte liga um arquivo desses motores ao defeito; sem fonte, não é regra.

## O que não vira regra, e por quê

- **Godot 3.x e Godot 4 com `opengl3` (o padrão):** já abrem o OpenGL nativo pelo WGL; não há camada a tirar.
- **Godot 4 Forward+ com Vulkan:** o `winevulkan` vai direto ao Vulkan do sistema.
- **Unity, Unreal, GameMaker:** a correção de vídeo deles (`-force-d3d11`, `-force-vulkan`, `-dx11`) é por jogo, e
  o disco não diz qual jogo a pede. Das 320 correções por appid do `protonfixes` do GE-Proton11-15, nenhuma usa
  `--rendering-driver`, `-force-d3d11` ou `-force-vulkan`, e o detector de motor dele (`engine.py`, fonte 9) só reconhece
  Unity, RAGE e Dunia 2 para argumentos que não são de vídeo.
- **Chromium embutido (NW.js do RPG Maker MV e MZ, Electron do TyranoScript):** também desenham por ANGLE sobre
  Direct3D 11, mas é outro ANGLE, de outra versão e com outra configuração; não há relato de defeito comum a eles.
- **Ren'Py:** escolhe o renderizador sozinho e oferece a troca no próprio jogo (Shift+G).

O motivo de o Godot ser o caso: ele grava a escolha do renderizador num arquivo legível, e o argumento que a troca
é estável e documentado (fonte 1).

## A medida numa máquina

Duas bibliotecas no `libraryfolders.vdf`; a segunda não tinha manifesto. 59 manifestos, 51 jogos e 8 ferramentas
(Proton, runtimes, redistribuíveis). Por motor: Unity 26, RPG Maker MV 6, RPG Maker MZ 1, NW.js 2, Electron 3,
Ren'Py 2, Unreal 3, Godot 1 jogo (mais o editor do Godot, que não tem projeto), outros 6 (um com a pasta vazia). A primeira regra pega 1 jogo
(o caso); a segunda, nenhum. Só um `.pck` na biblioteca inteira. A leitura do cabeçalho `GDPC` e do bloco `ECFG` é
instantânea; a varredura das strings dos executáveis de todos os jogos levou 4,5 s com o disco em cache.

**Na mesma máquina, à tarde (01/12):** 51 jogos, todos com a entrada de lançamento lida do `appinfo.vdf` (49 com
executável de Windows, 4 com mais de um), uma placa NVIDIA. Só um projeto Godot 4 (o caso, motor 4.4.1, lançado
direto pelo próprio executável): continua na `godot4-angle`, degrau 1. A `godot4-angle-pela-placa` e o pulo do
argumento por lançador não pegam nenhum jogo aqui. Simulando uma Intel da lista, o caso começaria no degrau 2; numa
AMD, no 1. A leitura do `appinfo.vdf` para os 51 leva 7 ms.

## Fontes

1. Godot, a linha de comando: <https://docs.godotengine.org/en/stable/tutorials/editor/command_line_tutorial.html>
2. Godot 4.4.1, `doc/classes/ProjectSettings.xml` (`rendering/gl_compatibility/*`, `rendering/renderer/rendering_method`):
   <https://github.com/godotengine/godot/blob/4.4.1-stable/doc/classes/ProjectSettings.xml>
3. Godot master, o mesmo arquivo, nota do `rendering_device/driver.windows` sobre o `d3d12` desde a 4.6:
   <https://github.com/godotengine/godot/blob/master/doc/classes/ProjectSettings.xml>
4. Godot 4.4.1, `main/main.cpp` (o `--rendering-driver`, a lista de placas, o método escolhido pelo driver):
   <https://github.com/godotengine/godot/blob/4.4.1-stable/main/main.cpp>
5. Godot 4.4.1, `platform/windows/display_server_windows.cpp` (o recuo para o ANGLE e para o nativo):
   <https://github.com/godotengine/godot/blob/4.4.1-stable/platform/windows/display_server_windows.cpp>
6. Godot, issue 124592, o OpenGL recusado na placa da lista mesmo pedido na linha de comando:
   <https://github.com/godotengine/godot/issues/124592>
7. Proton, README, a variável `PROTON_USE_WINED3D`: <https://github.com/ValveSoftware/Proton/blob/proton_10.0/README.md>
8. Godot, issue 122830, o Direct3D 12 no Proton em placa AMD: <https://github.com/godotengine/godot/issues/122830>
9. umu-protonfixes, `engine.py`, lido no GE-Proton11-15 instalado:
   <https://github.com/Open-Wine-Components/umu-protonfixes/blob/master/engine.py>
10. Um jogo Godot 4 no Proton e no Steam Deck com a tela preta resolvida por `--rendering-driver opengl3` (o
    renderizador do jogo não foi lido): <https://steamcommunity.com/app/2868840/discussions/0/802341195824169699/>
11. Godot, PR 110268, «[Windows] Try reading GPU IDs directly from registry», que pula a lista e o recuo ao ANGLE sob
    o Wine (no 4.6-stable; ausente no 4.5.1-stable): <https://github.com/godotengine/godot/pull/110268>
