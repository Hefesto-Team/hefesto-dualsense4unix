#!/usr/bin/env bash
# build_deb.sh — Gera pacote .deb para o Hefesto - DualSense4Unix com venv bundlado.
#
# BUG-DEB-DEPS-VENV-BUNDLED-01: a estratégia anterior dependia de pacotes
# python3-* do apt que em Ubuntu 22.04 (Jammy) entregam versões antigas
# (pydantic 1.x, structlog 20.1, typer 0.3) e não tem `python3-pydualsense`.
# Resultado: `apt install` aceitava o .deb mas `hefesto-dualsense4unix --help`
# falhava por incompatibilidade. Solução: criar um venv pinado em
# `/opt/hefesto-dualsense4unix/venv/` com pip dentro do build, bundlar no
# .deb. Wrappers `/usr/bin/` apontam para o python desse venv. PyGObject
# (python3-gi) continua sendo herdado do sistema via --system-site-packages
# porque é caro recompilar com pip.
#
# Uso: bash scripts/build_deb.sh
# Saida: dist/hefesto-dualsense4unix_<version>_amd64.deb

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

# ---------------------------------------------------------------------------
# Le versão do pyproject.toml (Python 3.11+ tem tomllib nativo; fallback tomli)
# ---------------------------------------------------------------------------
VERSION=$(python3 - <<'EOF'
import sys
try:
    import tomllib
except ImportError:
    try:
        import tomli as tomllib
    except ImportError:
        sys.exit("Erro: tomllib (Python 3.11+) ou tomli não encontrado. Instale: pip install tomli")
with open("pyproject.toml", "rb") as f:
    data = tomllib.load(f)
print(data["project"]["version"])
EOF
)

echo "Versão detectada: ${VERSION}"

# ---------------------------------------------------------------------------
# Diretório de staging temporário
# ---------------------------------------------------------------------------
STAGING=$(mktemp -d /tmp/hefesto_deb_XXXXXX)
trap 'rm -rf "$STAGING"' EXIT

echo "Staging: ${STAGING}"

# Estrutura de diretórios dentro do pacote
mkdir -p \
    "${STAGING}/DEBIAN" \
    "${STAGING}/usr/bin" \
    "${STAGING}/usr/lib/udev/rules.d" \
    "${STAGING}/usr/lib/systemd/user" \
    "${STAGING}/usr/share/applications" \
    "${STAGING}/usr/share/hefesto-dualsense4unix/assets" \
    "${STAGING}/usr/share/icons/hicolor/256x256/apps" \
    "${STAGING}/usr/share/locale" \
    "${STAGING}/opt/hefesto-dualsense4unix"

# ---------------------------------------------------------------------------
# Criar venv bundlado em /opt/hefesto-dualsense4unix/venv/
# ---------------------------------------------------------------------------
VENV_DIR="${STAGING}/opt/hefesto-dualsense4unix/venv"

# Python target = o python3 DEFAULT da distro de build. O venv (--copies) linka
# contra libpython3.X.so.1.0 dessa versão exata; logo o .deb é especifico da
# versão de Python (= da distro). Por isso o CI builda UM .deb por distro
# (Jammy 22.04 -> 3.10, Noble 24.04 -> 3.12) e o filename + o Depends abaixo
# carregam a versão, para os dois coexistirem no release e o apt instalar só o
# compativel (BUG-DEB-VENV-CROSS-PYVER-01: venv 3.10 quebrava no 24.04 por
# falta de libpython3.10).
TARGET_PYTHON="/usr/bin/python3"
if [ ! -x "$TARGET_PYTHON" ]; then
    echo "Erro: /usr/bin/python3 não encontrado." >&2
    exit 1
fi
PYVER="$("$TARGET_PYTHON" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
PYTAG="py$(printf '%s' "$PYVER" | tr -d .)"
echo "Python target: ${TARGET_PYTHON} ($(${TARGET_PYTHON} --version 2>&1)) -> ${PYTAG}"

echo "Criando venv em ${VENV_DIR} ..."
# --copies (não symlink — venv autocontido sobrevive entre máquinas).
# NÃO usar --system-site-packages aqui: durante o build, o host pode ter
# python3-typer/python3-pydantic/etc. instalados e o pip "veria" como
# satisfeitas, pulando-as do venv. No target Jammy puro, faltariam.
# PyGObject (gi) é resolvido depois via .pth (abaixo).
"${TARGET_PYTHON}" -m venv --copies "${VENV_DIR}"

VENV_PY="${VENV_DIR}/bin/python"
VENV_PIP="${VENV_DIR}/bin/pip"

echo "Atualizando pip dentro do venv ..."
"${VENV_PY}" -m pip install --quiet --upgrade pip setuptools wheel

echo "Instalando hefesto-dualsense4unix + deps no venv (off-line para o usuário final) ..."
"${VENV_PIP}" install --quiet --no-cache-dir .

# PyGObject é resolvido a partir de python3-gi do sistema (apt). Compilá-lo
# via pip exige libgirepository-1.0-dev e cairo, o que infla muito o build.
# Em vez disso, adicionar um .pth que injeta /usr/lib/python3/dist-packages
# no sys.path do venv quando ele é executado. python3-gi do apt do target
# (Jammy ou superior) coloca os módulos `gi`, `gi/repository`, `cairo` lá.
echo "Adicionando shim PyGObject -> dist-packages do sistema ..."
PY_SITE_DIR=$(find "${VENV_DIR}/lib" -mindepth 1 -maxdepth 1 -type d -name 'python*' | head -1)/site-packages
mkdir -p "${PY_SITE_DIR}"
cat > "${PY_SITE_DIR}/hefesto_pygobject_shim.pth" <<'PTH'
import sys; sys.path.append('/usr/lib/python3/dist-packages')
PTH

# Limpeza pós-install — encolher o venv removendo arquivos que não rodam.
echo "Limpando .pyc / __pycache__ / dist-info docs do venv ..."
find "${VENV_DIR}" -type d -name '__pycache__' -exec rm -rf {} + 2>/dev/null || true
find "${VENV_DIR}" -type f -name '*.pyc' -delete 2>/dev/null || true
find "${VENV_DIR}" -type d -path '*/dist-info' -name 'tests' -exec rm -rf {} + 2>/dev/null || true

# Reescrever shebangs para apontar para o caminho FINAL (/opt/...) — durante
# a criação o venv embarcou shebangs com o path do staging.
FINAL_VENV="/opt/hefesto-dualsense4unix/venv"
echo "Reescrevendo shebangs do venv: ${VENV_DIR} -> ${FINAL_VENV} ..."
grep -rIl --include='*' "${VENV_DIR}/bin/python" "${VENV_DIR}/bin" 2>/dev/null \
    | xargs -r sed -i "s|${VENV_DIR}|${FINAL_VENV}|g" || true
# Patch também o pyvenv.cfg — armazena o home original do interpretador.
if [ -f "${VENV_DIR}/pyvenv.cfg" ]; then
    sed -i "s|${VENV_DIR}|${FINAL_VENV}|g" "${VENV_DIR}/pyvenv.cfg" || true
fi

# ---------------------------------------------------------------------------
# Copiar assets
# ---------------------------------------------------------------------------
echo "Copiando assets/ ..."
cp -r assets/. "${STAGING}/usr/share/hefesto-dualsense4unix/assets/"

# Icone principal (usa o da pasta appimage que é o mais completo)
if [ -f "assets/appimage/Hefesto-Dualsense4Unix.png" ]; then
    # Os DOIS nomes, porque há DOIS consumidores e eles não concordam: o
    # .desktop pede Icon=hefesto, e o código pede o nome longo em
    # scripts/abrir_interface.py (set_default_icon_name) e app/tray.py
    # (TRAY_ICON_NAME).
    # Instalar só o curto deixa a bandeja com o joystick genérico.
    cp "assets/appimage/Hefesto-Dualsense4Unix.png" "${STAGING}/usr/share/icons/hicolor/256x256/apps/hefesto.png"
    cp "assets/appimage/Hefesto-Dualsense4Unix.png" "${STAGING}/usr/share/icons/hicolor/256x256/apps/hefesto-dualsense4unix.png"
fi

# APPLET-MONOCROMÁTICO-01 (07/08/2026): o ícone SIMBÓLICO da bandeja. O
# código pede `hefesto-dualsense4unix-symbolic` (app/tray.py), e esse nome
# NÃO se satisfaz com PNG: PNG nunca é recolorido pelo tema, e o ícone
# ficaria o único cromático do painel. Destino `symbolic/apps/`.
if [ -f "assets/simbolico/hefesto-dualsense4unix-symbolic.svg" ]; then
    mkdir -p "${STAGING}/usr/share/icons/hicolor/symbolic/apps"
    cp "assets/simbolico/hefesto-dualsense4unix-symbolic.svg" \
        "${STAGING}/usr/share/icons/hicolor/symbolic/apps/hefesto-dualsense4unix-symbolic.svg"
fi

# ---------------------------------------------------------------------------
# Copiar regras udev
# ---------------------------------------------------------------------------
# PACKAGING-UDEV-DEB-PARITY-01: empacota o conjunto canônico 71/72/73-hefesto/76/77 —
# PARIDADE com scripts/install_udev.sh (native) e scripts/install-host-udev.sh.
# 76 (touchpad-libinput-ignore) e 77 (leds) NÃO são opt-in: sem a 76 o touchpad
# do DualSense briga com a emulação de mouse (feature-título point-and-click);
# sem a 77 a lightbar/player-LED via sysfs não grava. As 73/74 (hotplug-GUI)
# ficam de fora (alimentavam a re-enumeração do storm -71); a 75 (disable-usb-
# audio) é a genuinamente opt-in.
echo "Copiando regras udev ..."
# BUG-DEB-MIRROR-RULES-INCOMPLETO-01: as regras viajam para DOIS destinos (o
# diretório VIVO /usr/lib/udev/rules.d e o ESPELHO /usr/share/.../udev-rules,
# que o install-host-udev.sh PREFERE como origem). O espelho tinha um glob
# próprio, defasado, que parava na 81 — o pre-flight do helper exige TODAS as
# 14 regras e ABORTAVA com exit 1, derrubando a ativação inteira do .deb
# (sem grupo hefesto, sem broker, sem nenhum dos três módulos DKMS).
# Agora existe UMA fonte de verdade: esta lista, consumida pelos dois laços.
# Glob por prefixo, uma faixa por linha: acrescentar uma regra nova exige
# lembrar de vir aqui — o `check_packaging_parity.sh` cobra os DOIS destinos.
UDEV_RULES_GLOBS=(
    assets/71-*.rules assets/72-*.rules assets/73-hefesto-ps5-controller.rules
    assets/76-*.rules assets/77-*.rules assets/78-*.rules
    assets/79-*.rules assets/80-*.rules assets/81-*.rules
    assets/82-*.rules assets/83-*.rules assets/84-*.rules assets/85-*.rules
)
for rules_file in "${UDEV_RULES_GLOBS[@]}"; do
    [ -f "$rules_file" ] && cp "$rules_file" "${STAGING}/usr/lib/udev/rules.d/"
done
# O-NO-NASCE-FECHADO-01 (auditoria de 20/09/2026, bloqueante 3). O laço acima
# acabou de copiar a regra do nó FECHADA (a 73-hefesto, que era a 70 até
# 25/09/2026) para o diretório VIVO — e o .deb NÃO instala o
# broker (o `postinst` roda sem sessão e não pode renderizar o uid; quem
# instala o broker é o `install-host-udev.sh`, DEPOIS, à mão). Um `apt install`
# que fecha o nó sem pôr ninguém para abri-lo entrega um DualSense
# INUTILIZÁVEL, e o produto é para qualquer usuário (ordem, 11/09/2026).
#
# Então o diretório VIVO leva a variante ABERTA, sobrescrevendo o que o laço
# copiou. O ESPELHO de /usr/share (mais abaixo) continua com o asset FECHADO
# de propósito: ele não é lido pelo udev — é a FONTE do helper, que grava em
# /etc/udev/rules.d/ (que vence /usr/lib) quando o broker entra junto.
bash scripts/regra_do_no_aberta.sh assets/73-hefesto-ps5-controller.rules \
    "${STAGING}/usr/lib/udev/rules.d/73-hefesto-ps5-controller.rules"

# v3.3.1: bundla install-host-udev.sh em /usr/share para re-aplicar regras
# manualmente fora do apt install (ex: usuário renomeou /etc/udev/rules.d/
# por engano, ou quer re-trigger após upgrade do kernel). O script resolve
# origem em 3 contextos (Flatpak /app/share, .deb /usr/share, source
# ../assets) — aqui só o .deb precisa do helper exposto.
echo "Copiando helper install-host-udev.sh ..."
mkdir -p "${STAGING}/usr/share/hefesto-dualsense4unix/scripts"
install -Dm755 scripts/install-host-udev.sh \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/install-host-udev.sh"
# O-NO-NASCE-FECHADO-01: o helper acima decide, em tempo de execução, se a
# regra do nó vai FECHADA (quando ele consegue instalar o broker junto) ou
# ABERTA (quando não consegue) — e quem gera a variante aberta é este script.
# Sem ele bundlado, o helper cai no fail-safe e não instala a regra do nó.
install -Dm755 scripts/regra_do_no_aberta.sh \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/regra_do_no_aberta.sh"
# Cura de raiz do storm: o usuário do .deb precisa poder consultar/reverter
# (`--status` / `--remove`) sem o repo. O script resolve o .conf em /usr/share.
install -Dm755 scripts/install_snd_quirk.sh \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/install_snd_quirk.sh"
# ALVOS DO `RUN+=` DAS REGRAS 82 E 83 (22/08/2026). As duas são REGRAS-COLA: sem
# o alvo no disco o `TEST==` as deixa INERTES, e o .deb levava as regras sem
# levar os alvos — o `install-host-udev.sh` caía em `BTRES_INSTALL_OK=0` e só
# avisava. Este é o diretório que ele procura (`/usr/share/.../scripts`).
install -Dm755 scripts/bt_nosniff_now.sh \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/bt_nosniff_now.sh"
# o `bt_active_mode.sh` é o ExecStartPost do drop-in do bluetooth.service e o `bt_ponte_privilegiada.sh` é o helper que a janela chama; sem eles no pacote, os dois caminhos apontam para arquivo que nunca existe (22/08/2026)
install -Dm755 scripts/bt_active_mode.sh \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/bt_active_mode.sh"
install -Dm755 scripts/bt_ponte_privilegiada.sh \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/bt_ponte_privilegiada.sh"
install -Dm755 scripts/bt_bonds_autorestore.sh \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/bt_bonds_autorestore.sh"
install -Dm755 scripts/bt_health_watchdog.sh \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/bt_health_watchdog.sh"
# O vigia do Wi-Fi USB invoca o wifi_usb.sh; todo script que uma unit invoca
# viaja em todo formato (O-QUE-E-DO-HEFESTO-SAI-DO-ZSH-01, 23/09/2026).
install -Dm755 scripts/wifi_usb.sh \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/wifi_usb.sh"
install -Dm755 scripts/bt_rebind_orphans.sh \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/bt_rebind_orphans.sh"
install -Dm755 scripts/bt_bonds_snapshot.sh \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/bt_bonds_snapshot.sh"
# M10 (auditoria): os scripts que a GUI/doctor executam (via _find_repo_file, que
# resolve /usr/share/.../scripts) precisam existir no .deb — senão o cartão
# anti-storm ("Reaplicar fixes seguros") e o doctor caem em no-op silencioso.
#
# O DOCTOR EMPACOTADO ERA CEGO (achado de 06/08/2026, MEDIDO): `bluez_config.sh`
# não estava nesta lista. Como `check_bluez_justworks_repairing` lê EXCLUSIVAMENTE
# pelo dono único em `${ROOT_DIR}/scripts/bluez_config.sh` — e no layout do .deb
# o ROOT_DIR do doctor é /usr/share/hefesto-dualsense4unix — a função caía no
# ramo `warn ... o dono único da config do BlueZ não está aqui` e NÃO VIA NADA,
# reproduzido contra o /etc real desta máquina, que tem `JustWorksRepairing=always`.
# A dívida registrada ("empacotar a config do BlueZ exige postinst próprio, e é
# entrega à parte") é verdadeira para APLICAR — reescreve conffile do dpkg — e
# FALSA para o DETECTOR, que é leitura pura e cabe nesta linha. O `verificar` não
# precisa de assets/bluetooth/: só o `aplicar` os exige.
# Portão: `tests/unit/test_doctor_justworks_comportamento.py`
# (`test_empacotamento_leva_o_dono_do_bluez`) e a seção de paridade do BlueZ em
# `scripts/check_packaging_parity.sh` — quem levar doctor.sh leva bluez_config.sh.
#
# O `usb_recover.sh` SAIU desta lista em 26/08/2026 (LEVA-4-E), e o motivo é o
# inverso do que trouxe os outros: ele viajava só aqui e NINGUÉM o executava.
# Medido: `grep -rn usb_recover src/` -> vazio; a unit que o rodava
# (`hefesto-usb-recover.service`) foi apagada em 31/07/2026 e há teste que a
# impede de voltar (`test_a_unit_usb_recover_nao_existe_em_lugar_nenhum`). Peso
# num formato só, sem consumidor em nenhum — e, se alguém ligar o consumidor um
# dia, ele funcionaria no `.deb` e falharia em SILÊNCIO nos outros seis. O
# arquivo continua no repositório como instrumento de bancada, que é o que ele
# é hoje; quem o ressuscitar como produto põe o consumidor E os sete formatos
# no mesmo commit, e aí `_PRODSCRIPTS` do `check_packaging_parity.sh` passa a
# cobrá-lo sozinho.
for _s in doctor.sh bluez_config.sh disable_steam_input.sh fix_wireplumber_default_source.sh; do
    [ -f "scripts/${_s}" ] && install -Dm755 "scripts/${_s}" \
        "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/${_s}"
done
# O PROTOCOLO DO BÁSICO (O-BASICO-MEDIDO-01, 28/09/2026): o comando do básico
# (`hefesto-dualsense4unix basico`; noqa-acento: o nome do subcomando) acha o
# `scripts/o_basico.py` pelas mesmas bases do doctor, e ele roda os ensaios de `scripts/ensaios/` (e o que eles importam)
# e as sondas de `scripts/sondas/`. Um nome por linha, sem laço e sem guarda de
# existência: a régua 8 de `tests/unit/test_o_basico_o_contrato.py` lê cada um,
# e um arquivo que faltar no checkout tem de derrubar o build, não sumir calado.
install -Dm755 scripts/o_basico.py "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/o_basico.py"
install -Dm755 scripts/identidade_do_vpad.py "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/identidade_do_vpad.py"
install -Dm755 scripts/ensaios/a_entrada_que_nasce_sozinha.py \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/ensaios/a_entrada_que_nasce_sozinha.py"
install -Dm755 scripts/ensaios/audio_por_transporte.py \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/ensaios/audio_por_transporte.py"
install -Dm755 scripts/ensaios/comum.py \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/ensaios/comum.py"
install -Dm755 scripts/ensaios/entrada_em_repouso.py \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/ensaios/entrada_em_repouso.py"
install -Dm755 scripts/ensaios/escrita_pelo_broker.py \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/ensaios/escrita_pelo_broker.py"
install -Dm755 scripts/ensaios/giro_e_buraco.py \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/ensaios/giro_e_buraco.py"
install -Dm755 scripts/ensaios/imu_no_cabo.py \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/ensaios/imu_no_cabo.py"
install -Dm755 scripts/ensaios/microfone_no_cabo.py \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/ensaios/microfone_no_cabo.py"
install -Dm755 scripts/ensaios/o_caminho_do_mic_no_cabo.py \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/ensaios/o_caminho_do_mic_no_cabo.py"
install -Dm755 scripts/ensaios/o_jogo_para_de_ver_o_giro.py \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/ensaios/o_jogo_para_de_ver_o_giro.py"
install -Dm755 scripts/ensaios/os_endpoints_de_haptica.py \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/ensaios/os_endpoints_de_haptica.py"
install -Dm755 scripts/ensaios/os_nos_de_som_por_controle.py \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/ensaios/os_nos_de_som_por_controle.py"
install -Dm755 scripts/ensaios/quem_e_quem.py \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/ensaios/quem_e_quem.py"
install -Dm755 scripts/ensaios/taxa_no_hidraw.py \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/ensaios/taxa_no_hidraw.py"
install -Dm644 scripts/sondas/nucleo-por-processo.bt \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/sondas/nucleo-por-processo.bt"
install -Dm644 scripts/sondas/trava-por-pad.bt \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/sondas/trava-por-pad.bt"
install -Dm644 scripts/sondas/uhid-raw-request.bt \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/sondas/uhid-raw-request.bt"
# (O launcher standalone "DualSense Fix (udp)" e o dualsense_fix.sh foram REMOVIDOS — eram
# baseados na teoria de HW já refutada; a cura de raiz do storm está integrada.)
# Também copia o conf modules-load para o local que o helper procura
# em /usr/share/hefesto-dualsense4unix/modules-load/.
mkdir -p "${STAGING}/usr/share/hefesto-dualsense4unix/modules-load"
install -Dm644 assets/hefesto-dualsense4unix.conf \
    "${STAGING}/usr/share/hefesto-dualsense4unix/modules-load/hefesto-dualsense4unix.conf"
# SPRINT-GAME-RUMBLE-01: a cura de RAIZ do storm (quirk do snd_usb_audio).
# DOIS destinos, de propósito:
#   1. /usr/lib/modprobe.d/ — o path VIVO que o kmod lê de verdade (junto com
#      /etc/modprobe.d). É o que faz a cura PEGAR no .deb sem passo manual; o
#      dpkg o remove no purge. (BUG-DEB-MODPROBE-INERT-PATH-01: só empacotar em
#      /usr/share deixava a cura INERTE — o kernel nunca lê de lá.)
#   2. /usr/share/.../modprobe/ — cópia espelhada que o install-host-udev.sh e o
#      install_snd_quirk.sh procuram (mesma lógica das udev-rules acima).
install -Dm644 assets/modprobe/hefesto-dualsense-storm.conf \
    "${STAGING}/usr/lib/modprobe.d/hefesto-dualsense-storm.conf"
mkdir -p "${STAGING}/usr/share/hefesto-dualsense4unix/modprobe"
install -Dm644 assets/modprobe/hefesto-dualsense-storm.conf \
    "${STAGING}/usr/share/hefesto-dualsense4unix/modprobe/hefesto-dualsense-storm.conf"
# PLAT-04 (onda PLATAFORMA 2026-07-18): btusb sem autosuspend — o adaptador
# Bluetooth nunca dorme. Mesmos DOIS destinos da cura do storm (path vivo do
# kmod + espelho que o install-host-udev.sh resolve em modprobe.d/).
install -Dm644 assets/modprobe.d/hefesto-btusb-no-autosuspend.conf \
    "${STAGING}/usr/lib/modprobe.d/hefesto-btusb-no-autosuspend.conf"
mkdir -p "${STAGING}/usr/share/hefesto-dualsense4unix/modprobe.d"
install -Dm644 assets/modprobe.d/hefesto-btusb-no-autosuspend.conf \
    "${STAGING}/usr/share/hefesto-dualsense4unix/modprobe.d/hefesto-btusb-no-autosuspend.conf"
# Onda T (2026-07-20): opções do hid-nintendo patchado (bt_probe_retries=3).
# Mesmos DOIS destinos. Sem o módulo DKMS o in-tree só loga "unknown parameter
# ignored" e sobe normal (fail-safe do desenho da Onda T) — o conf pode (e
# deve, paridade) viajar em todo formato.
install -Dm644 assets/modprobe.d/hefesto-hid-nintendo.conf \
    "${STAGING}/usr/lib/modprobe.d/hefesto-hid-nintendo.conf"
install -Dm644 assets/modprobe.d/hefesto-hid-nintendo.conf \
    "${STAGING}/usr/share/hefesto-dualsense4unix/modprobe.d/hefesto-hid-nintendo.conf"
# Contenção BT (2026-07-25): opções do hid-playstation patchado (o feature_retries, no valor que a conf declara). Mesmos DOIS destinos e mesmo
# fail-safe da Onda T: sem o módulo DKMS o in-tree só loga "unknown parameter
# ignored" e sobe normal, então a conf viaja em todo formato (paridade).
install -Dm644 assets/modprobe.d/hefesto-hid-playstation.conf \
    "${STAGING}/usr/lib/modprobe.d/hefesto-hid-playstation.conf"
install -Dm644 assets/modprobe.d/hefesto-hid-playstation.conf \
    "${STAGING}/usr/share/hefesto-dualsense4unix/modprobe.d/hefesto-hid-playstation.conf"
# Onda T (corretor, achado #9): a conf acima é INERTE sem o MÓDULO DKMS — e o
# módulo só nasce do source + dkms_lib.sh. Empacota os dois para o
# install-host-udev.sh (o passo pós-instalação que o postinst documenta)
# rodar o dkms add/build/install no host. Sem isso a cura de raiz do probe
# BT nunca chegaria a quem instala por .deb (ficava só no checkout git).
echo "Copiando fontes DKMS do hid-nintendo patchado (Onda T) ..."
install -Dm644 scripts/dkms_lib.sh \
    "${STAGING}/usr/share/hefesto-dualsense4unix/scripts/dkms_lib.sh"
mkdir -p "${STAGING}/usr/share/hefesto-dualsense4unix/dkms/hid-nintendo"
cp -a assets/dkms/hid-nintendo/. \
    "${STAGING}/usr/share/hefesto-dualsense4unix/dkms/hid-nintendo/"
# Contenção BT (2026-07-25): fontes do hid-playstation patchado (retry de
# feature report na probe) — mesma paridade da Onda T/W.
mkdir -p "${STAGING}/usr/share/hefesto-dualsense4unix/dkms/hid-playstation"
cp -a assets/dkms/hid-playstation/. \
    "${STAGING}/usr/share/hefesto-dualsense4unix/dkms/hid-playstation/"
# Onda W (2026-07-20): fontes DKMS do rtw88_usb patchado (device-gone +
# port reset — cura de raiz do fantasma USB do dongle WiFi). Mesma rota da
# Onda T: as fontes viajam no pacote e o install-host-udev.sh (que o
# postinst documenta) roda o dkms add/build/install no host. Sem isto a
# cura ficava reservada a quem roda ./install.sh de um checkout git.
echo "Copiando fontes DKMS do rtw88-usb patchado (Onda W) ..."
mkdir -p "${STAGING}/usr/share/hefesto-dualsense4unix/dkms/rtw88-usb"
cp -a assets/dkms/rtw88-usb/. \
    "${STAGING}/usr/share/hefesto-dualsense4unix/dkms/rtw88-usb/"
# CR-05 (07/08/2026): a GPL-2.0, seção 1, exige que a cópia do texto da licença
# viaje JUNTO com o fonte. Os três diretórios acima são GPL (o rtw88-usb é
# GPL-2.0 OR BSD-3-Clause, licença dupla), e até 07/08 nenhum texto os
# acompanhava — só o cabeçalho SPDX, que é a outra metade da exigência.
# Procedência de cada texto em LICENSES/README.md.
mkdir -p "${STAGING}/usr/share/hefesto-dualsense4unix/dkms/LICENSES"
cp -a LICENSES/. \
    "${STAGING}/usr/share/hefesto-dualsense4unix/dkms/LICENSES/"
# Idem para udev-rules (cópia espelhada — o /usr/lib/udev/rules.d/ já tem
# as regras vivas, mas o helper procura em /usr/share/.../udev-rules/ E a
# PREFERE como origem: o espelho tem de carregar a lista INTEIRA, senão o
# pre-flight do install-host-udev.sh aborta. Mesma lista do laço vivo acima
# (UDEV_RULES_GLOBS) — uma fonte de verdade só.
mkdir -p "${STAGING}/usr/share/hefesto-dualsense4unix/udev-rules"
for rules_file in "${UDEV_RULES_GLOBS[@]}"; do
    [ -f "$rules_file" ] && install -Dm644 "$rules_file" \
        "${STAGING}/usr/share/hefesto-dualsense4unix/udev-rules/$(basename "$rules_file")"
done
# ---------------------------------------------------------------------------
# BROKER-01 (Onda S — fd-injection): binário standalone + units-template
# ---------------------------------------------------------------------------
# O binário (stdlib pura) e as units NÃO ativam sozinhos aqui — postinst do
# .deb roda sem sessão (SUDO_UID ausente ⇒ renderizaria uid 0, PROIBIDO —
# lição 6). Só empacota; a ATIVAÇÃO (render __SESSION_UID__/__SESSION_GROUP__
# + enable --now do .socket) é o mesmo helper install-host-udev.sh já
# bundlado acima — rode-o depois do apt install para ligar o broker.
echo "Copiando broker root hide-hidraw (hefesto-hidraw-broker) ..."
mkdir -p "${STAGING}/usr/share/hefesto-dualsense4unix/broker"
install -Dm644 src/hefesto_dualsense4unix/broker/hidraw_broker.py \
    "${STAGING}/usr/share/hefesto-dualsense4unix/broker/hidraw_broker.py"
mkdir -p "${STAGING}/usr/share/hefesto-dualsense4unix/systemd"
# A hefesto-bt-bonds-snapshot.service entra na MESMA lista pelo mesmo motivo do
# broker: unit de SISTEMA não se ativa do postinst (sem sessão), quem a instala
# é o install-host-udev.sh, e ele a procura em `/usr/share/.../systemd`. É o
# alvo do `RUN+=` da regra 83 — sem ela a regra fica inerte pelo `TEST==`.
for _unit in hefesto-hidraw-broker.service hefesto-hidraw-broker.socket \
             hefesto-bt-bonds-snapshot.service; do
    [ -f "assets/systemd/${_unit}" ] && install -Dm644 "assets/systemd/${_unit}" \
        "${STAGING}/usr/share/hefesto-dualsense4unix/systemd/${_unit}"
done
# ---------------------------------------------------------------------------
# Copiar catalogos i18n (.mo) — FEAT-I18N-CATALOGS-01 (v3.4.0)
# ---------------------------------------------------------------------------
# Os .mo precisam estar em /usr/share/locale/<lang>/LC_MESSAGES/<domain>.mo
# para o gettext encontrar (candidate path #3 do utils/i18n.py).
if [ -d "locale" ]; then
    echo "Copiando catalogos i18n (.mo) ..."
    for lang_dir in locale/*/; do
        [ -d "$lang_dir" ] || continue
        lang="$(basename "$lang_dir")"
        src_mo="${lang_dir}LC_MESSAGES/hefesto-dualsense4unix.mo"
        [ -f "$src_mo" ] || continue
        install -Dm644 "$src_mo" \
            "${STAGING}/usr/share/locale/${lang}/LC_MESSAGES/hefesto-dualsense4unix.mo"
    done
else
    echo "aviso: locale/ ausente — rode 'bash scripts/i18n_compile.sh' antes do build se quiser i18n"
fi

# ---------------------------------------------------------------------------
# Copiar units systemd user
# ---------------------------------------------------------------------------
echo "Copiando units systemd ..."
# PACKAGING-DEB-SERVICES-EXPLICIT-01: só as units que FUNCIONAM no contexto .deb
# (binários em /usr/bin, resolvidos pelo sed abaixo). As demais de assets/
# (storm-watch, steam-input-guard, usb-recover) dependem de scripts que o .deb
# não instala ou de placeholders (__SCRIPT__) que só o install.sh nativo resolve
# — empacotá-las deixaria units quebradas visíveis em list-unit-files.
for base in hefesto-dualsense4unix.service hefesto-dualsense4unix-gui-hotplug.service hefesto-dualsense4unix-presenca.service; do
    service_file="assets/${base}"
    [ -f "$service_file" ] || continue
    cp "$service_file" "${STAGING}/usr/lib/systemd/user/${base}"
    # ExecStart no source usa %h/.local/bin/... (path do install.sh nativo
    # que cria symlink). No .deb o binário fica em /usr/bin/. O sed cobre tanto
    # o CLI quanto o -gui (o -gui casa pelo prefixo). Substituir in-place.
    sed -i 's|%h/\.local/bin/hefesto-dualsense4unix|/usr/bin/hefesto-dualsense4unix|g' \
        "${STAGING}/usr/lib/systemd/user/${base}"
    # A presença roda o cliente do broker pelo Python da venv do pacote.
    sed -i "s|__PYTHON__|${FINAL_VENV}/bin/python|g" "${STAGING}/usr/lib/systemd/user/${base}"
done

# ---------------------------------------------------------------------------
# Copiar .desktop
# ---------------------------------------------------------------------------
cp packaging/hefesto-dualsense4unix.desktop "${STAGING}/usr/share/applications/hefesto-dualsense4unix.desktop"

# ---------------------------------------------------------------------------
# Criar wrappers /usr/bin/ apontando para o venv bundlado
# ---------------------------------------------------------------------------
# O venv carrega todas as deps Python pinadas no build; PyGObject vem do
# sistema (python3-gi) via --system-site-packages do venv. Os wrappers
# usam o python do venv explicitamente.
cat > "${STAGING}/usr/bin/hefesto-dualsense4unix" <<WRAPPER
#!/bin/sh
exec ${FINAL_VENV}/bin/hefesto-dualsense4unix "\$@"
WRAPPER
chmod 755 "${STAGING}/usr/bin/hefesto-dualsense4unix"

cat > "${STAGING}/usr/bin/hefesto-dualsense4unix-gui" <<WRAPPER
#!/bin/sh
exec ${FINAL_VENV}/bin/hefesto-dualsense4unix-gui "\$@"
WRAPPER
chmod 755 "${STAGING}/usr/bin/hefesto-dualsense4unix-gui"

# ---------------------------------------------------------------------------
# Copiar e ajustar arquivos DEBIAN/
# ---------------------------------------------------------------------------
echo "Preparando metadados DEBIAN/ ..."
cp packaging/debian/control "${STAGING}/DEBIAN/control"

# PACKAGING-EPOCH-DOWNGRADE-01: a numeração voltou de 4.0.0 para 0.1.0 em
# 2026-07-24, então para o apt qualquer 0.x é DOWNGRADE de um 3.x/4.0 já
# instalado e o upgrade é RECUSADO. A cura no mundo Debian é o EPOCH, que vive
# dentro do próprio campo Version (`1:0.3.0`) — e não pode ficar hardcoded no
# packaging/debian/control porque o scripts/check_version_consistency.py cobra
# `Version:` == versão canônica do pyproject.toml. Por isso o epoch é declarado
# no control em campo próprio (X-Hefesto-Deb-Epoch) e COMPOSTO aqui; o campo
# auxiliar é retirado do control final (o dpkg não o conhece).
DEB_EPOCH="$(sed -n 's/^X-Hefesto-Deb-Epoch:[[:space:]]*//p' \
    "${STAGING}/DEBIAN/control" | head -1)"
if [ -z "${DEB_EPOCH}" ]; then
    echo "Erro: packaging/debian/control sem X-Hefesto-Deb-Epoch." >&2
    echo "      Sem epoch o apt RECUSA o upgrade de qualquer 3.x/4.0 instalado" >&2
    echo "      (0.3.0 é downgrade). Declare o epoch no control." >&2
    exit 1
fi
sed -i "/^X-Hefesto-Deb-Epoch:/d" "${STAGING}/DEBIAN/control"

# Injeta versão correta no control (caso difira do hardcoded), com o epoch
# na frente — `Version: <epoch>:<versão>`.
if command -v sed >/dev/null 2>&1; then
    sed -i "s/^Version: .*/Version: ${DEB_EPOCH}:${VERSION}/" \
        "${STAGING}/DEBIAN/control"
fi

# Exigir a versão EXATA do Python contra a qual o venv foi linkado. Sem isto,
# `python3 (>= 3.10)` também casa o 3.12 do Noble e o apt instalaria o .deb
# py310 num sistema sem libpython3.10 -> venv quebrado. Com `python${PYVER}`,
# o apt recusa o pacote na distro errada (o py310 não instala no 24.04, que
# não tem 3.10) e o usuário pega o .deb correto da sua distro.
sed -i "s/^Depends: /Depends: python${PYVER}, /" "${STAGING}/DEBIAN/control"

for script in postinst prerm postrm; do
    if [ -f "packaging/debian/${script}" ]; then
        cp "packaging/debian/${script}" "${STAGING}/DEBIAN/${script}"
        chmod 755 "${STAGING}/DEBIAN/${script}"
    fi
done

# ---------------------------------------------------------------------------
# Calcular tamanho instalado (em KB, como exige o formato Debian)
# ---------------------------------------------------------------------------
INSTALLED_SIZE=$(du -sk "${STAGING}" | awk '{print $1}')
# Adiciona campo Installed-Size ao control se não existir
if ! grep -q '^Installed-Size:' "${STAGING}/DEBIAN/control"; then
    # Insere apos a linha Architecture
    sed -i "/^Architecture:/a Installed-Size: ${INSTALLED_SIZE}" "${STAGING}/DEBIAN/control"
fi

# ---------------------------------------------------------------------------
# Build do .deb
# ---------------------------------------------------------------------------
mkdir -p dist

# Filename carrega a tag de Python (ex.: _py310 / _py312) para os .debs das
# duas distros coexistirem no mesmo release sem colisão.
OUTPUT_DEB="dist/hefesto-dualsense4unix_${VERSION}_amd64_${PYTAG}.deb"

echo "Construindo ${OUTPUT_DEB} ..."
dpkg-deb --build --root-owner-group "${STAGING}" "${OUTPUT_DEB}"

# ---------------------------------------------------------------------------
# Relatorio final
# ---------------------------------------------------------------------------
SIZE=$(du -sh "$OUTPUT_DEB" | awk '{print $1}')
SHA=$(sha256sum "$OUTPUT_DEB" | awk '{print $1}')

echo ""
echo "Pacote gerado com sucesso:"
echo "  Arquivo : ${OUTPUT_DEB}"
echo "  Tamanho : ${SIZE}"
echo "  SHA-256 : ${SHA}"
echo ""
echo "Para instalar localmente:"
echo "  sudo apt install ./${OUTPUT_DEB}"
echo ""
echo "Broker root hide-hidraw (BROKER-01) — ative depois do apt install:"
echo "  sudo /usr/share/hefesto-dualsense4unix/scripts/install-host-udev.sh"
echo ""
echo "Para verificar conteúdo:"
echo "  dpkg-deb -c ${OUTPUT_DEB}"
