[Português](CONTRIBUTING.md) · [English](CONTRIBUTING.en.md) · [Español](CONTRIBUTING.es.md) <!-- original: .github/CONTRIBUTING.md 03d4b6779d -->

# Cómo contribuir

Cómo ayudar a Hefesto, dónde está cada cosa y cómo se comunican las piezas. Hay tres maneras de ayudar, de la más
sencilla a la más profunda:

1. **Contar cómo te fue.** Un problema o una idea se convierte en una [issue](https://github.com/Hefesto-Team/hefesto-dualsense4unix/issues/new/choose); las dudas de uso van a las [Discusiones](https://github.com/Hefesto-Team/hefesto-dualsense4unix/discussions/categories/q-a).
2. **Medir.** Pega en la issue la salida de `hefesto-dualsense4unix doctor --para-colar`. No incluye la dirección del mando ni el nombre de tu cuenta.
3. **Tocar el código.** Acuérdalo antes en una issue; lo que ya está en marcha está en las [issues abiertas](https://github.com/Hefesto-Team/hefesto-dualsense4unix/issues). No hace falta cuenta de pago, clave ni inteligencia artificial: un solo comando lo revisa todo, y el robot del pull request arregla lo que sabe y te dice el resto.

Al enviar una contribución, declaras que el trabajo es tuyo, o que puedes enviarlo, y lo publicas bajo la GPL-3.0-or-later, la
licencia del proyecto. El nombre y el correo del commit y del `.mailmap` quedan públicos para siempre; para ocultar el tuyo, usa el
[correo noreply de GitHub](https://docs.github.com/es/account-and-profile/setting-up-and-managing-your-personal-account-on-github/managing-email-preferences/setting-your-commit-email-address).

## Empezar

```bash
bash scripts/dev_bootstrap.sh --with-tray   # la .venv, GTK y los hooks de git; sin contraseña, dice lo que le falta al sistema
python3 scripts/conferir.py                 # revisa lo que cambiaste, arregla lo que sabe y muestra el resto de una vez
HEFESTO_NA_TELA=1 ./run.sh --dev            # abre la ventana con un mando simulado, en una carpeta personal provisional
```

El trabajo diario entra en `dev`. `main` solo recibe versiones terminadas.

Si programas con una herramienta que escribe código, entrégale [esta guía](ROTEIRO.es.md): las mismas reglas, en un solo archivo.

## Dónde está cada cosa

Todo en `src/hefesto_dualsense4unix/`:

| quiero tocar | abro |
| --- | --- |
| el servicio, su bucle y lo que pone en marcha | `daemon/lifecycle.py`, `daemon/subsystems/` |
| el servicio que abre el nodo del mando para la sesión | `broker/hidraw_broker.py` |
| el socket que usan la ventana y la línea de comandos | `daemon/ipc_handlers.py` |
| hablar con el mando: luz, gatillos, vibración | `core/` |
| la radio, el sonido, Steam, Proton y el mando virtual | `integrations/` |
| los perfiles por juego | `profiles/` |
| lo que hace cada pestaña al hacer clic | `interface/pacotes/aNN_*.py` |
| el diseño de cada pestaña | `interface/abaNN.py` genera `interface/paginas/NN-*.html`, fuera de git: `python -m hefesto_dualsense4unix.interface.gerar` las rehace todas, y la instalación y las pruebas las rehacen solas |
| la ventana en sí | `interface/hefesto_vivo.py` |
| lo que hacen la ventana y la bandeja al abrirse y con cada acción | `app/`, `app/actions/` |
| la línea de comandos y la interfaz de terminal | `cli/`, `tui/` |
| las extensiones | `mods/`; el contrato está en `docs/protocol/porta-das-modificacoes.md` |
| rutas, registro, instancia única y todo lo demás que es común | `utils/` |
| el mando simulado de las pruebas y de `--dev` | `testing/fake_controller.py` |

Fuera de `src/`: `install.sh` y `packaging/` instalan, `assets/` guarda lo que va al sistema (udev, systemd, módulos del
kernel), `docs/usage/` es para quien usa Hefesto y `docs/protocol/` es el protocolo de los mandos.

Una quinta parte del repositorio no ayuda a entender el proyecto; déjala fuera de la lectura (el `.ignore` ya se lo dice a los buscadores): `interface/paginas/` (sale de los `abaNN.py`),
`assets/dkms/`, `assets/*-backport/`, `tests/fixtures/`, `locale/`, `po/` y los `.svg`.

## Cómo se comunican las piezas

El servicio es un único proceso de usuario (`hefesto-dualsense4unix.service`): el `Daemon` de `daemon/lifecycle.py` pone en marcha los
subsistemas de `daemon/subsystems/` y lee los mandos. No abre por su cuenta el nodo del mando: se lo pide al broker, un servicio
del sistema (`hefesto-hidraw-broker`, en `broker/hidraw_broker.py`), que comprueba que el nodo sea de un mando
(`validate_physical_node`) y que quien lo pide esté en la sesión, abre el nodo y devuelve el descriptor por el socket
`/run/hefesto-hidraw-broker/broker.sock`; el lado del servicio es `integrations/hidraw_broker_client.py`.

La ventana (`app/ipc_bridge.py`) y la línea de comandos (`IpcClient`, en `cli/ipc_client.py`) hablan con el servicio por un
socket de usuario, el `ipc_socket_path` de `utils/xdg_paths.py`, en `$XDG_RUNTIME_DIR/hefesto-dualsense4unix/`. Quien
atiende es el `IpcServer` de `daemon/ipc_server.py`; las peticiones están en `daemon/ipc_handlers.py` y se describen en
[el protocolo del socket](../docs/protocol/ipc-unix-socket.md).

El mando que ve el juego nace en el `make_virtual_pad` de `integrations/virtual_pad.py`, uno por cada mando físico: en el modo
DualSense es un DualSense por `uhid` (`integrations/uhid_gamepad.py`), y en el modo Xbox, un mando de Xbox por `uinput`
(`integrations/uinput_gamepad.py`); `quer_uhid` decide cuál.

Para profundizar: [el BlueZ corregido](../docs/usage/receita-backport-bluez.md),
[el PipeWire corregido](../docs/usage/receita-backport-pipewire.md),
[el portal de COSMIC corregido](../docs/usage/receita-backport-portal-cosmic.md),
[el cambio de la clave que firma](../docs/usage/troca-da-chave.md), [la aplicación del robot](../docs/usage/aplicativo-do-github.md), [las métricas](../docs/usage/metrics.md) y
[la primera extensión](../docs/usage/criar-extensao.md).

## Añadir o cambiar una biblioteca

Son tres archivos, y cada uno responde a una pregunta:

| archivo | lo que dice |
| --- | --- |
| `pyproject.toml` | lo que pide el proyecto, con la versión mínima y, cuando una nueva rompe algo, la máxima |
| `constraints.txt` | la versión mínima que exige la seguridad |
| `travas-python.txt` | la versión exacta que se instala; es el «requirements» del proyecto |

1. Escribe lo que pides en `pyproject.toml` y la versión exacta en `travas-python.txt`.
2. Una biblioteca que se compila en la máquina, como PyGObject, lleva un máximo: la versión nueva puede pedir un paquete que el
   sistema no tiene. Sube el máximo junto con el paquete que comprueba `scripts/dev_bootstrap.sh`.
3. Pruébalo en una carpeta limpia, porque tu `.venv` ya lo tiene todo y esconde lo que falta:
   `git clone . /tmp/limpo && bash /tmp/limpo/scripts/dev_bootstrap.sh --with-tray`.

`install.sh` y `scripts/dev_bootstrap.sh` instalan las versiones de `travas-python.txt`.

## Probar un cambio en cinco minutos

1. Busca la prueba del área: `grep -rl "<nombre del módulo>" tests/unit | head`.
2. Ejecuta solo esa: `bash scripts/rodar-a-suite.sh tests/unit/<archivo>` (`python3 scripts/conferir.py` elige por su cuenta las pruebas de lo que cambió).
3. Si tocaste la pantalla: `.venv/bin/python -m hefesto_dualsense4unix.interface.gerar` y `HEFESTO_NA_TELA=1 ./run.sh --dev`.

## El pull request

`python3 scripts/conferir.py` ejecuta en tu máquina la misma lista que ejecuta el equipo antes de la entrada, sacada de
`docs/data/conferencia.csv`: el formato, los tipos, las pruebas de lo que cambiaste y los datos personales. Arregla por su cuenta
lo que es de forma (acentos, comentarios, archivos generados) y muestra todo lo que falta de una vez, con el comando que lo resuelve.
Con `--conteiner`, se ejecuta en un Ubuntu limpio; con `--tudo`, sobre todo el árbol y con todas las pruebas. El hook del commit y el del envío
llaman al mismo comando.

La etiqueta de una versión ejecuta en GitHub más que el pull request. Lo que puedes ejecutar antes, en tu máquina:

| lo que GitHub ejecuta con la etiqueta | el comando |
| --- | --- |
| los comprobadores y todas las pruebas con el GTK del sistema | `python3 scripts/conferir.py --tudo` |
| todas las pruebas en cada versión de Python de `ci.yml` | `python3 scripts/conferir.py --matriz` |
| la preparación en un Ubuntu limpio | `python3 scripts/conferir.py --conteiner` |
| los paquetes y la instalación en las demás distribuciones | solo en GitHub |

`--matriz` ejecuta todas las pruebas una vez por versión y muestra una línea de cada una: `verde` (en verde), `vermelho` (en rojo) o `não rodou` (no se ejecutó). No
descarga el Python que falta: muestra el `uv python install` que lo instala, y la revisión no queda en verde sin él.

En GitHub:

1. El robot te da las gracias al momento y propone tu línea del `.mailmap` con la dirección `noreply` de GitHub, nunca con el correo personal.
2. El pull request solo ejecuta `enxuto`, que dice lo que pesa: comentarios, docstrings y archivos basura. La revisión completa se ejecuta
   en la máquina de quien mantiene el proyecto, y el comando de arriba te da la misma respuesta en la tuya. Una regla menor se queda en
   aviso y no rechaza a nadie: solo bloquean una prueba que falla, un paquete que no se instala, un fallo de seguridad, un secreto y un dato personal.
3. Con la revisión en verde y la aprobación de alguien del equipo que no sea quien lo envió, el pull request entra.
4. Tu nombre público entra en la [lista de quienes contribuyeron](../docs/CONTRIBUIDORES.md) y en las notas de la versión.

Una regla nueva entra con un [registro breve](../docs/ADR.md) y con el script que la hace cumplir; sin script, es solo un aviso.
En los demás repositorios del equipo, el hook de `enxuto` se activa una vez: `python3 scripts/enxuto.py ligar ../Forja ../hefesto-mod-itch`.

## Las diez reglas

Lo que vale para todo cambio, por orden de importancia; qué es cada una, por qué existe y cómo se comprueba está en [REGRAS.md](../docs/REGRAS.md).

1. Arregla en el origen
2. Decide para todos los mandos, todas las conexiones y todos los modos
3. Haz que el aparato obedezca a la pantalla
4. Pon y quita cosas del sistema solo con el instalador
5. Enséñale al sistema en vez de pelearte con él
6. Sirve a cualquier persona en cualquier PC
7. Mantén una sola fuente
8. Haz que la prueba muerda
9. No sobrecargues el PC de quien lo usa
10. Encoge sin perder funciones

## Al escribir

- Portugués de Brasil, con sus acentos, en código, texto y commits; `tipo(escopo): o que muda` (tipo, ámbito, qué cambia).
- Código sin comentarios ni docstrings: el nombre dice lo que hace.
- Las pruebas son para comportamientos que le rompen el uso a alguien, y fallan cuando se arranca la corrección. Una prueba que comprueba un texto,
  un nombre de archivo o dónde está una línea no entra.
- Una página, una tabla, un documento: nada duplicado.
- Nunca la dirección de un mando de verdad, un número de serie, el nombre de una persona ni una ruta de tu máquina. En las pruebas, solo los
  rangos ficticios `aa:bb:cc`, `02:fe:` y `e8:47:3a`.
- Nunca `sudo ./install.sh`: pide la contraseña cuando la necesita.
