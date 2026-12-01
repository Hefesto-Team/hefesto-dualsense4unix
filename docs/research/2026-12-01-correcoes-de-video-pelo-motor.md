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
   não muda nada. O aviso do recuo («switching to ANGLE») vai ao `godot.log` na hora, porque aviso descarrega o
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
| Godot 4 sobre ANGLE | build Windows; `.pck` (ao lado ou embutido) com `GDPC` e motor 4.x; `rendering_method = gl_compatibility` e `gl_compatibility/driver.windows` (ou `driver`) `= opengl3_angle` | `%command% --rendering-driver opengl3` | `PROTON_USE_WINED3D=1 %command%` | todas; nas Intel da lista do motor, começa no 2º | 1º: média-alta; 2º: média; a causa: média-baixa |
| Godot 4 sobre Direct3D 12 | build Windows; motor 4.x; método `forward_plus` ou `mobile`; `rendering_device/driver.windows = d3d12` | `%command% --rendering-driver vulkan` | nenhum | só AMD | média |

A segunda regra: o Godot 4.6 passou a criar projetos novos com `d3d12` no Windows (fonte 3), e o Forward+ sobre o
vkd3d-proton fecha ao abrir em placa AMD do Proton 6 ao 11.0-2, sem acontecer em NVIDIA nem Intel; trocar para Vulkan
resolve, e o Proton Experimental de outubro de 2026 já não reproduz (issue 122830, fonte 8). O Vulkan é o padrão e o
recuo do próprio motor.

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
