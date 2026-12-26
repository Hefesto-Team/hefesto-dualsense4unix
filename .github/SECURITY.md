[Português](#política-de-segurança) · [English](#security-policy) · [Español](#política-de-seguridad)

<!-- lingua: pt -->

# Política de segurança

Achou uma falha de segurança no Hefesto? Conte para nós em particular. Assim a correção sai antes de a falha ser conhecida por todo mundo.

## Como relatar

**Não abra uma issue pública** para uma vulnerabilidade. Há dois caminhos, e o primeiro é o melhor:

1. **Pelo próprio GitHub**, em privado: na página do repositório, aba **Security**, botão **Report a vulnerability** (Relatar uma vulnerabilidade). Só quem mantém o projeto vê o relato, e a conversa e a correção acontecem ali.
2. **Por e-mail**, se você não tem conta no GitHub: `andre.dsbf@gmail.com`, com o assunto começando por `[Hefesto SEC]` e um resumo curto.

Ajuda muito o relato trazer:

- o que acontece e o que um atacante conseguiria fazer;
- os passos para reproduzir, a partir de uma instalação nova;
- a versão (`hefesto-dualsense4unix --version`), a distribuição e o kernel (`uname -a`);
- uma prova mínima do problema, se tiver, e a correção que você sugere, se tiver.

## O que acontece depois

1. Respondemos confirmando o recebimento em até 7 dias.
2. Em até 14 dias dizemos se o problema se confirmou e qual a gravidade.
3. A correção é feita em particular e sai numa versão nova, com o seu nome no aviso se você quiser.
4. Só então o aviso fica público, pela página de segurança do repositório e pelo `CHANGELOG.md`.

Não há programa de recompensa em dinheiro: o Hefesto é feito por pessoas e vive de doações.

## Versões que recebem correção

Só a versão mais recente. Não há correção para versões antigas.

| Versão | Recebe correção |
| ------ | --------------- |
| 0.9.x, a mais recente | Sim |
| anteriores | Não |

## O que conta como falha de segurança

- Escapar ou ganhar poder pelo socket local do Hefesto (`$XDG_RUNTIME_DIR/hefesto-dualsense4unix/hefesto-dualsense4unix.sock`).
- Mandar comandos de fora da máquina pela porta UDP dos mods (`127.0.0.1:6969`) ou pelas métricas (`127.0.0.1:9090`, quando ligadas).
- Derrubar o serviço, inchar a memória do serviço ou encher o diário pela porta dos mods. A porta é de toda a máquina: o protocolo UDP dos mods não autentica, e qualquer programa de qualquer conta do computador alcança a porta.
- Derrubar o serviço, inchar a memória do serviço ou encher o diário pela porta UDP do servidor DSU (`127.0.0.1:26760`, que leva o toque e o movimento do controle ao emulador). A porta nasce ligada, é de toda a máquina e o protocolo não autentica; só `"ligado": false` em `servidor_dsu`, no `maquina.json`, a desliga.
- Escapar da caixa (`bwrap`) de uma extensão, ou ganhar, com a extensão, mais poder do que as permissões declaradas no manifesto, pela porta das extensões (`$XDG_RUNTIME_DIR/hefesto-dualsense4unix/mods.sock`).
- Fazer o atualizador instalar código que não vem com a assinatura do projeto.
- Ganhar poder de administrador pelos programas que as regras de `/etc/sudoers.d/` (`49-hefesto-bt-ponte`, `49-hefesto-placa` e `49-hefesto-atualizador`) chamam, além do que cada regra diz.
- Ler ou escrever, sem permissão, arquivos de `~/.config/hefesto-dualsense4unix/`, ou sair da pasta por um nome de perfil montado de propósito.
- Regras do udev instaladas pelo Hefesto que deem acesso a mais do que o controle.
- Um controle virtual criado pelo Hefesto com efeito em outra conta do computador.

## O que não conta

- Falhas do kernel Linux, do GTK, do WebKit, do BlueZ ou de outras dependências: relate a quem mantém cada uma.
- Ataque que precisa de acesso físico ao computador além do controle, ou de outro programa já rodando como você.
- Derrubar o serviço entupindo o socket local, que só aceita quem já está na sua conta.
- Uma extensão que roda sem a caixa porque quem usa pediu (`hefesto-dualsense4unix mod sem-caixa <id>`, com o `bwrap` ausente): é escolha de quem usa, e a extensão pode o que a conta de quem usa pode. Sem o pedido, a extensão não abre sem a caixa.
- Um programa de outra conta do computador mudar pela porta dos mods o que o protocolo prevê (a cor, o gatilho, as luzes do jogador, o limiar do gatilho): é o contrato do protocolo, que não tem senha.
- A privacidade do protocolo Bluetooth do controle, que é da Sony.

## Chave PGP

Não há. Se o relato precisar de canal cifrado, peça pelo primeiro contato e combinamos o jeito sem mandar o conteúdo antes.

## Avisos publicados

Nenhum até agora. Cada aviso passa a constar na aba Security do repositório.

<!-- lingua: en 1af094d43b -->

# Security policy

Found a security flaw in Hefesto? Tell us in private. That way the fix comes out before everyone knows about the flaw.

## How to report

**Do not open a public issue** for a vulnerability. There are two ways, and the first is the better one:

1. **Through GitHub itself**, in private: on the repository page, the **Security** tab, the **Report a vulnerability** button. Only the maintainers see the report, and the conversation and the fix happen there.
2. **By email**, if you have no GitHub account: `andre.dsbf@gmail.com`, with a subject that starts with `[Hefesto SEC]` followed by a short summary.

It helps a lot if the report includes:

- what happens and what an attacker could do;
- the steps to reproduce it, starting from a fresh installation;
- the version (`hefesto-dualsense4unix --version`), the distribution and the kernel (`uname -a`);
- a minimal proof of the problem, if you have one, and the fix you suggest, if you have one.

## What happens next

1. We reply to confirm we received it within 7 days.
2. Within 14 days we say whether the problem was confirmed and how severe it is.
3. The fix is made in private and comes out in a new version, with your name in the advisory if you want.
4. Only then does the advisory become public, on the repository's security page and in `CHANGELOG.md`.

There is no cash reward program: Hefesto is made by people and lives on donations.

## Versions that receive fixes

Only the most recent version. There are no fixes for old versions.

| Version | Receives fixes |
| ------ | --------------- |
| 0.9.x, the most recent | Yes |
| earlier ones | No |

## What counts as a security flaw

- Escaping or gaining privileges through Hefesto's local socket (`$XDG_RUNTIME_DIR/hefesto-dualsense4unix/hefesto-dualsense4unix.sock`).
- Sending commands from outside the machine through the mods' UDP port (`127.0.0.1:6969`) or through the metrics (`127.0.0.1:9090`, when they are on).
- Crashing the service, bloating the service's memory or filling the journal through the mods' port. The port belongs to the whole machine: the mods' UDP protocol does not authenticate, and any program from any account on the computer can reach the port.
- Crashing the service, bloating the service's memory or filling the journal through the UDP port of the DSU server (`127.0.0.1:26760`, which carries the controller's touch and motion to the emulator). The port is on by default, belongs to the whole machine and the protocol does not authenticate; only `"ligado": false` under `servidor_dsu`, in `maquina.json`, turns it off.
- Escaping an extension's sandbox (`bwrap`), or gaining, with the extension, more privileges than the permissions declared in its manifest, through the extensions' socket (`$XDG_RUNTIME_DIR/hefesto-dualsense4unix/mods.sock`).
- Making the updater install code that does not carry the project's signature.
- Gaining administrator privileges through the programs called by the rules in `/etc/sudoers.d/` (`49-hefesto-bt-ponte`, `49-hefesto-placa` and `49-hefesto-atualizador`), beyond what each rule says.
- Reading or writing, without permission, files in `~/.config/hefesto-dualsense4unix/`, or leaving the folder through a deliberately crafted profile name.
- udev rules installed by Hefesto that give access to more than the controller.
- A virtual controller created by Hefesto that affects another account on the computer.

## What does not count

- Flaws in the Linux kernel, GTK, WebKit, BlueZ or other dependencies: report them to whoever maintains each one.
- An attack that needs physical access to the computer beyond the controller, or another program already running as you.
- Crashing the service by flooding the local socket, which only accepts those already in your account.
- An extension that runs without the sandbox because the user asked for it (`hefesto-dualsense4unix mod sem-caixa <id>`, with `bwrap` missing): it is the user's choice, and the extension can do what the user's account can do. Without that request, the extension does not open outside the sandbox.
- A program from another account on the computer changing, through the mods' port, what the protocol provides for (the color, the trigger, the player lights, the trigger threshold): that is the protocol's contract, and it has no password.
- The privacy of the controller's Bluetooth protocol, which is Sony's.

## PGP key

There is none. If the report needs an encrypted channel, ask in your first contact and we will agree on how to do it without sending the content beforehand.

## Published advisories

None so far. Each advisory will be listed in the repository's Security tab.

<!-- lingua: es 1af094d43b -->

# Política de seguridad

¿Encontraste un fallo de seguridad en Hefesto? Cuéntanoslo en privado. Así la corrección sale antes de que todo el mundo conozca el fallo.

## Cómo informar

**No abras una issue pública** por una vulnerabilidad. Hay dos caminos, y el primero es el mejor:

1. **Por el propio GitHub**, en privado: en la página del repositorio, pestaña **Security**, botón **Report a vulnerability** (Informar de una vulnerabilidad). Solo quien mantiene el proyecto ve el informe, y la conversación y la corrección ocurren ahí.
2. **Por correo**, si no tienes cuenta en GitHub: `andre.dsbf@gmail.com`, con un asunto que empiece por `[Hefesto SEC]` y siga con un resumen corto.

Ayuda mucho que el informe traiga:

- qué pasa y qué podría hacer un atacante;
- los pasos para reproducirlo, a partir de una instalación nueva;
- la versión (`hefesto-dualsense4unix --version`), la distribución y el kernel (`uname -a`);
- una prueba mínima del problema, si la tienes, y la corrección que sugieres, si la tienes.

## Qué pasa después

1. Respondemos para confirmar que lo recibimos en un máximo de 7 días.
2. En un máximo de 14 días decimos si el problema se confirmó y qué gravedad tiene.
3. La corrección se hace en privado y sale en una versión nueva, con tu nombre en el aviso si quieres.
4. Solo entonces el aviso se hace público, en la página de seguridad del repositorio y en `CHANGELOG.md`.

No hay programa de recompensas en dinero: Hefesto lo hacen personas y vive de donaciones.

## Versiones que reciben correcciones

Solo la versión más reciente. No hay correcciones para versiones antiguas.

| Versión | Recibe correcciones |
| ------ | --------------- |
| 0.9.x, la más reciente | Sí |
| anteriores | No |

## Qué cuenta como fallo de seguridad

- Escapar o ganar privilegios por el socket local de Hefesto (`$XDG_RUNTIME_DIR/hefesto-dualsense4unix/hefesto-dualsense4unix.sock`).
- Enviar órdenes desde fuera de la máquina por el puerto UDP de los mods (`127.0.0.1:6969`) o por las métricas (`127.0.0.1:9090`, cuando están activadas).
- Tumbar el servicio, inflar la memoria del servicio o llenar el registro del sistema por el puerto de los mods. El puerto es de toda la máquina: el protocolo UDP de los mods no autentica, y cualquier programa de cualquier cuenta del ordenador llega al puerto.
- Tumbar el servicio, inflar la memoria del servicio o llenar el registro del sistema por el puerto UDP del servidor DSU (`127.0.0.1:26760`, que lleva el toque y el movimiento del mando al emulador). El puerto viene activado, es de toda la máquina y el protocolo no autentica; solo `"ligado": false` en `servidor_dsu`, en `maquina.json`, lo desactiva.
- Escapar del aislamiento (`bwrap`) de una extensión, o ganar, con la extensión, más privilegios que los permisos declarados en su manifiesto, por el socket de las extensiones (`$XDG_RUNTIME_DIR/hefesto-dualsense4unix/mods.sock`).
- Hacer que el actualizador instale código que no lleva la firma del proyecto.
- Ganar privilegios de administrador por los programas que llaman las reglas de `/etc/sudoers.d/` (`49-hefesto-bt-ponte`, `49-hefesto-placa` y `49-hefesto-atualizador`), más allá de lo que dice cada regla.
- Leer o escribir, sin permiso, archivos de `~/.config/hefesto-dualsense4unix/`, o salir de la carpeta con un nombre de perfil preparado a propósito.
- Reglas de udev instaladas por Hefesto que den acceso a algo más que el mando.
- Un mando virtual creado por Hefesto que tenga efecto en otra cuenta del ordenador.

## Qué no cuenta

- Los fallos del kernel Linux, de GTK, de WebKit, de BlueZ o de otras dependencias: informa a quien mantiene cada una.
- Un ataque que necesita acceso físico al ordenador más allá del mando, u otro programa que ya se ejecuta con tu cuenta.
- Tumbar el servicio saturando el socket local, que solo acepta a quien ya está en tu cuenta.
- Una extensión que se ejecuta sin aislamiento porque lo pidió quien la usa (`hefesto-dualsense4unix mod sem-caixa <id>`, cuando falta `bwrap`): es decisión de quien la usa, y la extensión puede hacer lo que puede hacer su cuenta. Sin esa petición, la extensión no se abre sin aislamiento.
- Que un programa de otra cuenta del ordenador cambie por el puerto de los mods lo que prevé el protocolo (el color, el gatillo, las luces del jugador, el umbral del gatillo): es el contrato del protocolo, que no tiene contraseña.
- La privacidad del protocolo Bluetooth del mando, que es de Sony.

## Clave PGP

No hay. Si el informe necesita un canal cifrado, pídelo en el primer contacto y acordamos la forma sin enviar el contenido antes.

## Avisos publicados

Ninguno hasta ahora. Cada aviso aparecerá en la pestaña Security del repositorio.
