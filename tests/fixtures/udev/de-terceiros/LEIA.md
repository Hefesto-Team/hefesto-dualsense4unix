# Regras udev de terceiros, copiadas como dublê

Cópias byte a byte de arquivos que vêm de pacotes do sistema, tiradas da
máquina de teste em 25/09/2026 (Pop!_OS 24.04, systemd/udev 255.4). Servem ao
udev de bolso de
`tests/unit/apoio_o_fisico_nasce_escondido_em_qualquer_maquina.py` (usado por
`tests/unit/test_pads_virtuais.py`), que ordena a
cadeia pelo nome do arquivo, como o udev ordena, e roda o evento de um hidraw
de DualSense pela cadeia.

| arquivo | pacote | licença |
| --- | --- | --- |
| `60-steam-input.rules` | `steam-devices` 1:1.0.0.85 (Valve) | Expat (MIT) |
| `71-sony-controllers.rules` | `game-devices-udev` 0.25 (codeberg.org/fabiscafe/game-devices-udev, dependência do `pop-desktop`) | MIT |
| `70-uaccess.rules`, `71-seat.rules`, `73-seat-late.rules` | `udev` 255.4 (systemd) | LGPL-2.1-or-later |

Não edite: o valor das cópias é serem as de verdade. Para atualizar, copie de novo
de `/usr/lib/udev/rules.d/` e diga a versão aqui.

## Os avisos de licença

- `60-steam-input.rules`: Copyright (c) 2018-2019 Valve Corporation, licença MIT, abaixo.
- `71-sony-controllers.rules`: Copyright (c) Fabian Bornschein, licença MIT, abaixo.
- As três do systemd: Copyright dos autores do systemd (<https://github.com/systemd/systemd>, versão 255.4). O texto da
  LGPL-2.1 está em `LICENSES/LGPL-2.1.txt`, na raiz do repositório.

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit
persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the
Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
