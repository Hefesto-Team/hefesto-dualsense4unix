## RPM spec para o Hefesto - DualSense4Unix.
## v3.4.0 (FEAT-PACKAGING-FEDORA-01).
##
## Estrategia: empacotamento Python 3 padrao (pyproject.toml + hatchling
## PEP 517). pydualsense vem do PyPI durante build (sem RPM no Fedora 40
## ainda). Outras deps Python ficam em RPMs python3-* nativos onde
## disponiveis.

%global pypi_name hefesto-dualsense4unix
%global app_id    hefesto-dualsense4unix
%global debug_package %{nil}

Name:           %{pypi_name}
# PACKAGING-EPOCH-DOWNGRADE-01: a numeracao voltou de 4.0.0 para 0.1.0 em
# 2026-07-24. Para o rpm/dnf, 0.3.0 e DOWNGRADE de qualquer 3.x/4.0 ja
# instalado e o upgrade e RECUSADO. O Epoch vence a comparacao de Version e e
# o unico jeito de a serie 0.x suceder a 4.0. Mesmo valor do .deb e do PKGBUILD.
Epoch:          1
Version:        0.9.5.4
Release:        1%{?dist}
Summary:        Linux adaptive trigger daemon for the PS5 DualSense controller

License:        GPL-3.0-or-later
URL:            https://github.com/Hefesto-Team/%{pypi_name}
Source0:        %{url}/archive/v%{version}/%{pypi_name}-%{version}.tar.gz

BuildRequires:  python3-devel >= 3.10
BuildRequires:  python3-build
BuildRequires:  python3-wheel
BuildRequires:  python3-installer
BuildRequires:  python3-hatchling
BuildRequires:  python3-pip
BuildRequires:  python3-setuptools
BuildRequires:  python3-poetry-core
BuildRequires:  gcc
BuildRequires:  systemd-devel
BuildRequires:  gettext

# Runtime deps — packages no Fedora 40+.
Requires:       python3 >= 3.10
Requires:       python3-gobject
Requires:       gtk3
# O WEBKIT E A INTERFACE: interface/janela.py exige o WebKit2 4.1 (GTK 3) sem
# alternativa. No Fedora o typelib vem dentro do proprio webkit2gtk4.1.
Requires:       webkit2gtk4.1
Requires:       libayatana-appindicator-gtk3
Requires:       hidapi
Requires:       libnotify
# LOADER SVG DO GDK-PIXBUF (19/08/2026) — dependencia DURA, e nao Recommends.
# O icone da bandeja e um SVG simbolico (app/tray.py). Sem o loader o pixbuf
# sai None EM SILENCIO: o icone some da barra, sem erro no log
# (BUG-TRAY-ICONE-INVISIVEL-01, descrito em app/arranque.py). Nao remova por
# parecer superfluo — o sintoma nao aponta para a causa.
#
# ARMADILHA DE NOME: no Fedora quem entrega o modulo de execucao
# (libpixbufloader-svg.so) e o `librsvg2`; `librsvg2-tools` e o rsvg-convert,
# ferramenta de BUILD, e o errado aqui. Mesmo pacote que o install.sh nativo
# instala pelo dnf, e paridade com librsvg2-common (.deb) e librsvg (Arch).
Requires:       librsvg2
Requires:       python3-pydantic >= 2.0
Requires:       python3-typer
Requires:       python3-textual
Requires:       python3-rich
Requires:       python3-evdev
Requires:       python3-xlib
Requires:       python3-structlog
Requires:       python3-platformdirs
Requires:       python3-filelock
Requires:       python3-pyyaml
Requires:       python3-numpy
Requires:       python3-jeepney
Requires:       python3-cffi
Requires:       bubblewrap
Requires:       passt
Requires:       xdg-dbus-proxy
# pydualsense, hidapi-usb e python-uinput puxados via pip no %install (sem RPM
# no Fedora): o hidapi-usb e CFFI (o cffi vem do RPM) e o python-uinput liga
# na libudev (o rpm acha a dependencia pelo .so).

Recommends:     wlrctl
# Onda T: modulo hid-nintendo patchado via DKMS (cura de raiz do probe BT
# dos controles Nintendo/8BitDo) — o install-host-udev.sh roda o build.
Recommends:     dkms
# INSTALL-UNIVERSAL (18/09/2026): o UCM do sistema. O ucm.conf dele é quem lê
# o gancho do DualSense no cabo que o install.sh grava; sem ele a vibração dos
# jogos da Sony pelo cabo não chega. Dependência fraca pelo mesmo critério do
# censo do install.sh (importante, não obrigatória), e o nome é o do
# `_pkg_nome alsa-ucm dnf`.
Recommends:     alsa-ucm
# TECLADO-QUE-NAO-DIGITA-01: o teclado na tela que o L3 do controle abre.
# Sem ele nenhum atalho de fabrica digita LETRA (os nove sao Super,
# PrintScreen, Alt+Tab, Alt+Shift+Tab, Enter, Delete, Backspace e os dois
# tokens de OSK) — o unico caminho para ESCREVER TEXTO com o controle.
#
# wvkbd primeiro porque digita pelo zwp_virtual_keyboard_manager_v1 (Wayland
# nativo); onboard digita por XTEST, que em sessao Wayland so alcanca janelas
# XWayland. Weak dependency de proposito: o produto inteiro funciona sem, e
# `Recommends` do RPM e IGNORADO em silencio quando o pacote nao existe nos
# repositorios habilitados — nao trava a instalacao em nenhuma spin. Quem diz
# a verdade sobre a maquina depois e o scripts/doctor.sh.
Recommends:     wvkbd
Suggests:       onboard

%description
Hefesto - DualSense4Unix is a user-level Linux daemon that enables the
DualSense (PS5) adaptive triggers, with automatic per-window profile
switching, RGB lightbar, rumble, Xbox 360 controller emulation via
uinput, and a 9-tab GTK3 GUI (Status, Triggers, Lightbar, Rumble,
Profiles, Daemon, Emulation, Mouse, Keyboard).

It runs without root: udev rules and uinput module enable raw access
to /dev/hidraw* and /dev/uinput for the active user session.

After installation, start the daemon as user service:

    systemctl --user enable --now hefesto-dualsense4unix.service

Recommended optional packages:

    sudo dnf install wlrctl       # auto-switch in Wayland
    sudo dnf install wvkbd        # on-screen keyboard opened by L3 (Wayland)
    sudo dnf install onboard      # same, for X11 sessions

%prep
%autosetup -n %{pypi_name}-%{version}

%build
# Compila catalogos i18n (.mo) antes do wheel — o include do
# pyproject.toml.[tool.hatch.build.targets.wheel] pega os arquivos
# em src/hefesto_dualsense4unix/locale/.
bash scripts/i18n_compile.sh

# PEP 517 wheel build (sem isolacao para reusar deps BuildRequires).
python3 -m build --wheel --no-isolation

%install
# Instala o wheel via python-installer (canonico no Fedora).
python3 -m installer --destdir=%{buildroot} \
    --prefix=%{_prefix} \
    dist/*.whl

# pydualsense, o hidapi-usb que ele importa e o python-uinput via pip (sem RPM
# Fedora). --no-deps porque deps Python core ja vieram via RPM Requires.
pip3 install --root=%{buildroot} \
    --prefix=%{_prefix} \
    --no-deps \
    --no-build-isolation \
    --no-compile \
    "pydualsense>=0.7.5" \
    "hidapi-usb>=0.3.2,<0.4.0" \
    "python-uinput>=0.11"

# Desktop entry.
bash scripts/atalho_do_pacote.sh packaging/hefesto-dualsense4unix.desktop \
    %{buildroot}%{_datadir}/applications/%{app_id}.desktop \
    %{_bindir}/hefesto-dualsense4unix-gui > /dev/null

# Icone. PACKAGING-ICON-NAME-MISMATCH-01: o nome do arquivo TEM de casar o
# `Icon=hefesto` do packaging/hefesto-dualsense4unix.desktop (compartilhado por
# todos os formatos) — instalar como %{app_id}.png deixava o lancador sem
# icone. Paridade com o build_deb.sh, que ja usava hefesto.png.
# Os DOIS nomes: o .desktop pede Icon=hefesto e o codigo pede o nome longo
# (scripts/abrir_interface.py set_default_icon_name, app/tray.py
# TRAY_ICON_NAME). So um deles
# troca o lancador sem icone pela bandeja com joystick generico.
install -Dm644 assets/appimage/Hefesto-Dualsense4Unix.png \
    %{buildroot}%{_datadir}/icons/hicolor/256x256/apps/hefesto.png
install -Dm644 assets/appimage/Hefesto-Dualsense4Unix.png \
    %{buildroot}%{_datadir}/icons/hicolor/256x256/apps/hefesto-dualsense4unix.png

# APPLET-MONOCROMÁTICO-01 (07/08/2026): o ícone SIMBÓLICO da bandeja. O código
# pede `hefesto-dualsense4unix-symbolic` (app/tray.py), e esse nome NÃO se
# satisfaz com PNG: PNG nunca é recolorido pelo tema, e o ícone ficaria o único
# cromático do painel. Destino `symbolic/apps/`.
install -Dm644 assets/simbolico/hefesto-dualsense4unix-symbolic.svg \
    %{buildroot}%{_datadir}/icons/hicolor/symbolic/apps/hefesto-dualsense4unix-symbolic.svg

# Udev rules — conjunto canônico (paridade com scripts/install_udev.sh).
# 73/74 (hotplug-GUI) descontinuadas e removidas do repo em 2026-07-18.
# As 82/83/84 (no-sniff do Pro, snapshot de bond, variante do clone 8BitDo)
# faltavam aqui: o install-host-udev.sh exige TODAS as 14 no pre-flight.
#
# O-BROKER-SERVE-QUEM-ESTA-NA-FRENTE-01: a regra do no (a 73-hefesto) vai
# FECHADA (TAG-="uaccess", 0600 root) para o diretorio VIVO, porque este rpm
# leva o broker junto (mais abaixo, como unit de sistema sem uid nem grupo por
# maquina) e o %%post o liga. As duas metades da cura saem juntas. (Ate
# 13/10/2026 a variante era a ABERTA, por falta do broker.)
install -Dm644 -t %{buildroot}%{_udevrulesdir} \
    assets/73-hefesto-ps5-controller.rules \
    assets/71-uhid.rules \
    assets/71-uinput.rules \
    assets/72-ps5-controller-autosuspend.rules \
    assets/72-hefesto-touchpad-motion-uaccess.rules \
    assets/76-dualsense-touchpad-libinput-ignore.rules \
    assets/77-dualsense-leds.rules \
    assets/78-dualsense-motion-not-joystick.rules \
    assets/79-external-controller-leds.rules \
    assets/80-motion-joydev-hide.rules \
    assets/81-hefesto-usb-power.rules \
    assets/81-hefesto-usb-host-power.rules \
    assets/82-nintendo-pro-nosniff.rules \
    assets/83-hefesto-bond-snapshot.rules \
    assets/84-nintendo-pro-variant.rules \
    assets/85-hefesto-o-cabo-assume.rules
# Onda PLATAFORMA 2026-07-18: modprobe.d (cura do storm + btusb sem autosuspend).
install -Dm644 assets/modprobe/hefesto-dualsense-storm.conf \
    %{buildroot}/usr/lib/modprobe.d/hefesto-dualsense-storm.conf
install -Dm644 assets/modprobe.d/hefesto-btusb-no-autosuspend.conf \
    %{buildroot}/usr/lib/modprobe.d/hefesto-btusb-no-autosuspend.conf
# Onda T (2026-07-20): opções do hid-nintendo patchado (bt_probe_retries=3).
# Sem o módulo DKMS o in-tree ignora o parâmetro e sobe normal (fail-safe).
install -Dm644 assets/modprobe.d/hefesto-hid-nintendo.conf \
    %{buildroot}/usr/lib/modprobe.d/hefesto-hid-nintendo.conf
# Contencao BT (2026-07-25): opcoes do hid-playstation patchado
# (o feature_retries, no valor que a conf declara). Mesmo fail-safe: sem o modulo DKMS o in-tree ignora.
install -Dm644 assets/modprobe.d/hefesto-hid-playstation.conf \
    %{buildroot}/usr/lib/modprobe.d/hefesto-hid-playstation.conf
install -Dm644 scripts/dkms_lib.sh \
    %{buildroot}%{_datadir}/%{app_id}/scripts/dkms_lib.sh
install -Dm755 scripts/dkms_do_pacote.sh \
    %{buildroot}%{_datadir}/%{app_id}/scripts/dkms_do_pacote.sh
for _conf in assets/dkms/*/dkms.conf; do
    _modulo="$(basename "$(dirname "${_conf}")")"
    mkdir -p "%{buildroot}%{_datadir}/%{app_id}/dkms/${_modulo}"
    cp -a "assets/dkms/${_modulo}/." "%{buildroot}%{_datadir}/%{app_id}/dkms/${_modulo}/"
done
# CR-05 (07/08/2026): a GPL-2.0, secao 1, exige que a copia do texto da licenca
# viaje JUNTO com o fonte. Os diretorios acima sao GPL (o rtw88-usb e
# GPL-2.0 OR BSD-3-Clause, licenca dupla), e ate 07/08 nenhum texto os
# acompanhava. Procedencia em LICENSES/README.md.
mkdir -p %{buildroot}%{_datadir}/%{app_id}/dkms/LICENSES
cp -a LICENSES/. \
    %{buildroot}%{_datadir}/%{app_id}/dkms/LICENSES/
install -Dm644 assets/hefesto-dualsense4unix.conf \
    %{buildroot}%{_modulesloaddir}/hefesto-dualsense4unix.conf

# Systemd user units: o renderizador unico (utils/units_de_usuario.py) veste so as
# que funcionam num pacote (daemon, janela no hotplug e presenca), com o binario em
# /usr/bin e o Python do sistema. As demais de assets/ (storm-watch,
# steam-input-guard) dependem de scripts e marcadores que so o install.sh nativo
# resolve.
%{__python3} src/hefesto_dualsense4unix/utils/units_de_usuario.py \
    --assets assets --out "%{buildroot}%{_userunitdir}" \
    --bin-dir %{_bindir} --python %{__python3} > /dev/null

# Catalogos i18n compilados.
if [ -d locale ]; then
    for lang_dir in locale/*/; do
        [ -d "$lang_dir" ] || continue
        lang="$(basename "$lang_dir")"
        mo="${lang_dir}LC_MESSAGES/hefesto-dualsense4unix.mo"
        [ -f "$mo" ] && install -Dm644 "$mo" \
            "%{buildroot}%{_datadir}/locale/${lang}/LC_MESSAGES/hefesto-dualsense4unix.mo"
    done
fi

# Helper de re-aplicacao de regras udev (para usuario rodar manualmente).
install -Dm755 scripts/install-host-udev.sh \
    %{buildroot}%{_datadir}/%{app_id}/scripts/install-host-udev.sh
install -Dm755 scripts/disparo_do_udev.sh \
    %{buildroot}%{_datadir}/%{app_id}/scripts/disparo_do_udev.sh
install -Dm644 src/hefesto_dualsense4unix/integrations/quem_o_jogo_le.py \
    %{buildroot}%{_datadir}/%{app_id}/scripts/quem_o_jogo_le.py

# BROKER-01 (Onda S — fd-injection): o broker root hide-hidraw como unit de
# SISTEMA do rpm (O-BROKER-SERVE-QUEM-ESTA-NA-FRENTE-01). Ele atende quem esta
# na frente do seat, perguntando ao logind, entao a unit nao tem uid nem grupo
# por maquina e o %%post a liga. Os modelos em %{_datadir} seguem para o
# install-host-udev.sh (modulos DKMS e o resto).
install -Dm755 src/hefesto_dualsense4unix/broker/hidraw_broker.py \
    %{buildroot}/usr/lib/%{app_id}/hefesto-hidraw-broker
bash scripts/broker_do_pacote.sh %{buildroot}%{_unitdir} \
    /usr/lib/%{app_id}/hefesto-hidraw-broker
install -Dm755 scripts/hefesto_acionador_raiz.sh \
    %{buildroot}/usr/lib/%{app_id}/acionador-raiz
install -Dm644 assets/polkit/org.hefesto.dualsense4unix.acionador.policy \
    %{buildroot}%{_datadir}/polkit-1/actions/org.hefesto.dualsense4unix.acionador.policy
install -Dm644 src/hefesto_dualsense4unix/broker/hidraw_broker.py \
    %{buildroot}%{_datadir}/%{app_id}/broker/hidraw_broker.py
install -Dm644 -t %{buildroot}%{_datadir}/%{app_id}/systemd/ \
    assets/systemd/hefesto-hidraw-broker.service \
    assets/systemd/hefesto-hidraw-broker.socket

# ALVOS DO RUN+= DAS REGRAS 82 E 83 (22/08/2026). As duas sao REGRAS-COLA: sem o
# alvo no disco o TEST== as deixa INERTES, e o spec levava as regras (acima) sem
# levar os alvos — o install-host-udev.sh caia em BTRES_INSTALL_OK=0 e so
# avisava. Estes sao os dois diretorios que ele procura; a remocao fica no
# %preun, como a do broker.
install -Dm755 -t %{buildroot}%{_datadir}/%{app_id}/scripts/ \
    scripts/bt_nosniff_now.sh \
    scripts/bt_active_mode.sh \
    scripts/bt_ponte_privilegiada.sh \
    scripts/bt_bonds_autorestore.sh \
    scripts/bt_health_watchdog.sh \
    scripts/wifi_usb.sh \
    scripts/bt_rebind_orphans.sh \
    scripts/bt_bonds_snapshot.sh
install -Dm644 -t %{buildroot}%{_datadir}/%{app_id}/systemd/ \
    assets/systemd/hefesto-bt-bonds-snapshot.service

# OS CINCO SCRIPTS QUE O PRODUTO EXECUTA (25/08/2026, BG-04). Ate aqui so o
# .deb os levava (build_deb.sh:234): quem instalava por aqui apertava "Deixar
# tudo pronto" ou o botao do microfone e recebia "Script do WirePlumber nao
# encontrado", com um unico conselho — rodar um ./install.sh que nao existe na
# maquina de quem nao clonou o repositorio.
#
# O DESTINO NAO E ESCOLHA LIVRE: %{_datadir}/%{app_id} resolve para
# /usr/share/hefesto-dualsense4unix, uma das bases que BASES_DE_INSTALACAO
# (app/actions/daemon_actions.py) procura. Quem consome cada um esta escrito no
# manifesto do Flatpak, dono unico dessa lista. Os cinco tambem entram no
# %files logo abaixo — sem isso o rpmbuild ABORTA com "Installed (but
# unpackaged) file(s) found", a mesma cicatriz das fontes do hid-playstation.
install -Dm755 -t %{buildroot}%{_datadir}/%{app_id}/scripts/ \
    scripts/doctor.sh \
    scripts/bluez_config.sh \
    scripts/disable_steam_input.sh \
    scripts/fix_wireplumber_default_source.sh \
    scripts/install_snd_quirk.sh \
    scripts/install_ucm_dualsense.sh
install -Dm644 -t %{buildroot}%{_datadir}/%{app_id}/ucm/ \
    assets/ucm/DualSense-gancho.conf \
    assets/ucm/DualSense-HiFi.conf

# O PROTOCOLO DO BASICO (O-BASICO-MEDIDO-01, 28/09/2026): o comando do basico
# acha o scripts/o_basico.py pelas mesmas bases do doctor, e ele roda os
# ensaios de scripts/ensaios/ (e o que eles importam) e as sondas de
# scripts/sondas/. Um nome por linha, aqui e no %files: a regua 8 de
# tests/unit/test_o_basico_o_contrato.py le cada um nos dois lugares.
install -Dm755 -t %{buildroot}%{_datadir}/%{app_id}/scripts/ \
    scripts/o_basico.py \
    scripts/identidade_do_vpad.py
install -Dm755 -t %{buildroot}%{_datadir}/%{app_id}/scripts/ensaios/ \
    scripts/ensaios/a_entrada_que_nasce_sozinha.py \
    scripts/ensaios/audio_por_transporte.py \
    scripts/ensaios/comum.py \
    scripts/ensaios/entrada_em_repouso.py \
    scripts/ensaios/escrita_pelo_broker.py \
    scripts/ensaios/giro_e_buraco.py \
    scripts/ensaios/imu_no_cabo.py \
    scripts/ensaios/microfone_no_cabo.py \
    scripts/ensaios/o_caminho_do_mic_no_cabo.py \
    scripts/ensaios/o_jogo_para_de_ver_o_giro.py \
    scripts/ensaios/os_endpoints_de_haptica.py \
    scripts/ensaios/os_nos_de_som_por_controle.py \
    scripts/ensaios/quem_e_quem.py \
    scripts/ensaios/taxa_no_hidraw.py
install -Dm644 -t %{buildroot}%{_datadir}/%{app_id}/scripts/sondas/ \
    scripts/sondas/nucleo-por-processo.bt \
    scripts/sondas/trava-por-pad.bt \
    scripts/sondas/uhid-raw-request.bt

%post
# A REGRA DO NO TROCOU DE NOME em 25/09/2026 (70-ps5-controller ->
# 73-hefesto-ps5-controller). A copia em /etc e do install-host-udev.sh, fora
# do manifesto do rpm, e so sombreia a do pacote com o MESMO nome: a 70
# fechada que ficou em /etc deixava a 73 ABERTA deste pacote falar por ultimo,
# e o no do DualSense voltava a nascer aberto. O mv leva a escolha de quem
# instalou (fechada ou aberta) para o nome de hoje.
if [ -e /etc/udev/rules.d/70-ps5-controller.rules ]; then
    if [ -e /etc/udev/rules.d/73-hefesto-ps5-controller.rules ]; then
        rm -f /etc/udev/rules.d/70-ps5-controller.rules
    else
        mv -f /etc/udev/rules.d/70-ps5-controller.rules \
            /etc/udev/rules.d/73-hefesto-ps5-controller.rules
    fi
fi
# BROKER-01: a unit que o helper renderizava antes, com o uid GRAVADO, ficou em
# /etc e vence a do rpm: sai, porque o broker novo nao precisa dessa unit.
for _u in service socket; do
    if grep -qs -e '^Environment=HEFESTO_BROKER_ALLOWED_UID=' \
            -e '__[A-Z_]*__' \
            "/etc/systemd/system/hefesto-hidraw-broker.${_u}"; then
        rm -f "/etc/systemd/system/hefesto-hidraw-broker.${_u}"
    fi
done
/usr/bin/systemctl enable hefesto-hidraw-broker.socket \
    hefesto-hidraw-broker.service >/dev/null 2>&1 || :
# Sem systemd rodando (chroot, conteiner) o enable acima basta: o broker sobe no
# proximo boot.
if [ -d /run/systemd/system ]; then
    /usr/bin/systemctl daemon-reload >/dev/null 2>&1 || :
    /usr/bin/systemctl start hefesto-hidraw-broker.socket >/dev/null 2>&1 || :
fi
# Recarrega udev rules + carrega uinput. Idempotente.
/usr/sbin/udevadm control --reload-rules || :
%{_datadir}/%{app_id}/scripts/disparo_do_udev.sh || :
/usr/sbin/modprobe uinput 2>/dev/null || :
%{_datadir}/%{app_id}/scripts/dkms_do_pacote.sh || :

cat <<MSG
O broker root hide-hidraw (BROKER-01 — esconde o controle FISICO do jogo, cura
de raiz do duplicado) ja foi ligado: ele atende quem esta na frente do
computador. Os modulos DKMS patchados foram compilados agora para este kernel;
sem dkms e kernel-devel, o de fabrica continua. Instalados depois, rode:
  sudo %{_datadir}/%{app_id}/scripts/dkms_do_pacote.sh
As regras do udev se refazem com:
  sudo %{_datadir}/%{app_id}/scripts/install-host-udev.sh
MSG

%preun
if [ $1 -eq 0 ]; then
    %{_datadir}/%{app_id}/scripts/disparo_do_udev.sh --preparar-a-remocao || :
fi
# BROKER-01 (achado #21): purge nao pode deixar a unit ROOT do broker orfa
# habilitada. disable+stop dispara o ExecStopPost --restore-all-and-exit da
# propria unit (nenhum hidraw fisico fica 0600 orfao); o belt explicito roda
# o MESMO restore ANTES do rpm apagar o binario (arquivos saem DEPOIS do
# %preun). So na remocao final ($1 -eq 0), nunca em upgrade.
if [ $1 -eq 0 ]; then
    # Alvos do RUN+= das regras 82 e 83 (22/08/2026): o rpm passou a levar as
    # fontes, e quem as GRAVA e o install-host-udev.sh, FORA do manifesto do
    # rpm (/usr/local/lib + /etc/systemd/system). Sem este bloco eles
    # sobrevivem ao dnf remove — e como o helper tambem copia as regras para
    # /etc/udev/rules.d, a cura continuaria armada sem o pacote. Os snapshots
    # de bonds em /var/lib NAO sao apagados: sao o salva-vidas dos pareamentos.
    rm -f /usr/local/lib/hefesto-dualsense4unix/bt_nosniff_now.sh \
          /usr/local/lib/hefesto-dualsense4unix/bt_bonds_snapshot.sh \
          /etc/systemd/system/hefesto-bt-bonds-snapshot.service
    /usr/bin/systemctl disable --now hefesto-hidraw-broker.socket \
        hefesto-hidraw-broker.service >/dev/null 2>&1 || :
    if [ -x /usr/local/lib/hefesto-dualsense4unix/hefesto-hidraw-broker ]; then
        /usr/local/lib/hefesto-dualsense4unix/hefesto-hidraw-broker \
            --restore-all-and-exit >/dev/null 2>&1 || :
    fi
    # O broker do rpm: o rpm apaga o binario e as units depois do %%preun.
    if [ -x /usr/lib/%{app_id}/hefesto-hidraw-broker ]; then
        /usr/lib/%{app_id}/hefesto-hidraw-broker \
            --restore-all-and-exit >/dev/null 2>&1 || :
    fi
    rm -f /etc/systemd/system/hefesto-hidraw-broker.service \
          /etc/systemd/system/hefesto-hidraw-broker.socket
    /usr/bin/systemctl daemon-reload >/dev/null 2>&1 || :
    # A regra do no FECHADA que o helper gravou em /etc sai junto com o
    # broker (25/09/2026): sem quem o abra, o DualSense fisico nasceria
    # 0600 root para sempre. Os dois nomes: o de hoje e o de ate 25/09/2026.
    rm -f /etc/udev/rules.d/73-hefesto-ps5-controller.rules \
          /etc/udev/rules.d/70-ps5-controller.rules
    # Onda T (corretor, achado #9): o modulo DKMS hefesto-hid-nintendo e
    # construido FORA do manifesto do rpm (install-host-udev.sh) — sem este
    # bloco, dnf remove deixava o modulo patchado registrado vencendo o
    # in-tree para sempre. NUNCA descarrega modulo em uso; o in-tree volta
    # sozinho no proximo boot.
    if command -v dkms >/dev/null 2>&1 \
            && dkms status hefesto-hid-nintendo 2>/dev/null | grep -q .; then
        dkms status hefesto-hid-nintendo 2>/dev/null \
            | sed -n 's|^hefesto-hid-nintendo/\([^,: ]*\).*|\1|p' | sort -u \
            | while read -r _v; do
                [ -n "${_v}" ] || continue
                dkms remove "hefesto-hid-nintendo/${_v}" --all >/dev/null 2>&1 || :
                rm -rf "/usr/src/hefesto-hid-nintendo-${_v}"
            done
        depmod -a >/dev/null 2>&1 || :
    fi
    rm -f /etc/modprobe.d/hefesto-hid-nintendo.conf
    rm -f /etc/modprobe.d/hefesto-hid-playstation.conf
    # Onda W: o modulo DKMS hefesto-rtw88-usb tambem nasce FORA do manifesto
    # do rpm (install-host-udev.sh) — mesma simetria: sem este bloco, dnf
    # remove deixava o patchado registrado vencendo o in-tree para sempre.
    # NUNCA descarrega modulo em uso (o WiFi cairia); o in-tree volta
    # sozinho no proximo boot.
    if command -v dkms >/dev/null 2>&1 \
            && dkms status hefesto-rtw88-usb 2>/dev/null | grep -q .; then
        dkms status hefesto-rtw88-usb 2>/dev/null \
            | sed -n 's|^hefesto-rtw88-usb/\([^,: ]*\).*|\1|p' | sort -u \
            | while read -r _v; do
                [ -n "${_v}" ] || continue
                dkms remove "hefesto-rtw88-usb/${_v}" --all >/dev/null 2>&1 || :
                rm -rf "/usr/src/hefesto-rtw88-usb-${_v}"
            done
        depmod -a >/dev/null 2>&1 || :
        # belt (simetrico ao uninstall.sh nativo): desarma o reset agressivo a
        # quente se o patchado ainda estiver carregado (o modulo em uso nunca
        # e descarregado — o WiFi cairia).
        if [ -e /sys/module/rtw88_usb/parameters/hang_reset ]; then
            printf '0' > /sys/module/rtw88_usb/parameters/hang_reset 2>/dev/null || :
        fi
    fi
    # Contencao BT: o modulo DKMS hefesto-hid-playstation tambem nasce FORA do
    # manifesto do rpm (install-host-udev.sh) — mesma simetria. NUNCA
    # descarrega o modulo em uso: derrubaria TODOS os DualSense, inclusive os
    # por Bluetooth; o in-tree volta sozinho no proximo boot.
    if command -v dkms >/dev/null 2>&1 \
            && dkms status hefesto-hid-playstation 2>/dev/null | grep -q .; then
        dkms status hefesto-hid-playstation 2>/dev/null \
            | sed -n 's|^hefesto-hid-playstation/\([^,: ]*\).*|\1|p' | sort -u \
            | while read -r _v; do
                [ -n "${_v}" ] || continue
                dkms remove "hefesto-hid-playstation/${_v}" --all >/dev/null 2>&1 || :
                rm -rf "/usr/src/hefesto-hid-playstation-${_v}"
            done
        depmod -a >/dev/null 2>&1 || :
        # belt (simetrico ao uninstall.sh nativo): devolve o feature_retries a
        # 0 se o patchado ainda estiver carregado. E lido a cada probe, entao
        # a proxima conexao ja e vanilla — sem recarregar nada.
        if [ -e /sys/module/hid_playstation/parameters/feature_retries ]; then
            printf '0' > /sys/module/hid_playstation/parameters/feature_retries 2>/dev/null || :
        fi
    fi
    # O-F-HID-FECHA-A-RESPOSTA: o modulo DKMS hefesto-usb-f-hid tambem nasce
    # FORA do manifesto do pacote (install-host-udev.sh) — mesma simetria. Nao
    # descarrega o modulo em uso: o de fabrica volta no proximo carregamento.
    if command -v dkms >/dev/null 2>&1 \
            && dkms status hefesto-usb-f-hid 2>/dev/null | grep -q .; then
        dkms status hefesto-usb-f-hid 2>/dev/null \
            | sed -n 's|^hefesto-usb-f-hid/\([^,: ]*\).*|\1|p' | sort -u \
            | while read -r _v; do
                [ -n "${_v}" ] || continue
                dkms remove "hefesto-usb-f-hid/${_v}" --all >/dev/null 2>&1 || :
                rm -rf "/usr/src/hefesto-usb-f-hid-${_v}"
            done
        depmod -a >/dev/null 2>&1 || :
    fi
    if command -v dkms >/dev/null 2>&1 \
            && dkms status hefesto-uhid 2>/dev/null | grep -q .; then
        dkms status hefesto-uhid 2>/dev/null \
            | sed -n 's|^hefesto-uhid/\([^,: ]*\).*|\1|p' | sort -u \
            | while read -r _v; do
                [ -n "${_v}" ] || continue
                dkms remove "hefesto-uhid/${_v}" --all >/dev/null 2>&1 || :
                rm -rf "/usr/src/hefesto-uhid-${_v}"
            done
        depmod -a >/dev/null 2>&1 || :
    fi
    # INITRAMFS-01: os `dkms remove` acima limpam /lib/modules, mas o initramfs
    # guarda uma COPIA dos .ko e seguiria entregando os modulos do hefesto no
    # boot. Regenera uma vez, best-effort (nunca falha a transacao do rpm).
    if command -v dracut >/dev/null 2>&1; then
        dracut --force >/dev/null 2>&1 || :
    elif command -v update-initramfs >/dev/null 2>&1; then
        update-initramfs -u >/dev/null 2>&1 || :
    fi
fi

%postun
if [ $1 -eq 0 ]; then
    # Remocao final — recarrega udev sem nossas regras.
    /usr/sbin/udevadm control --reload-rules || :
    _remocao=/run/hefesto-dualsense4unix-remocao
    if [ ! -L "${_remocao}" ] && [ ! -L "${_remocao}/disparo_do_udev.sh" ] \
            && [ "$(stat -c '%%u %%a' "${_remocao}" 2>/dev/null)" = "0 700" ] \
            && [ "$(stat -c '%%u %%a' "${_remocao}/disparo_do_udev.sh" 2>/dev/null)" = "0 700" ]; then
        bash "${_remocao}/disparo_do_udev.sh" --apos-a-remocao || :
    fi
fi

%files
%license LICENSE
%doc README.md CHANGELOG.md
%{_bindir}/hefesto-dualsense4unix
%{_bindir}/hefesto-dualsense4unix-gui
%{python3_sitelib}/hefesto_dualsense4unix/
%{python3_sitelib}/hefesto_dualsense4unix-*.dist-info/
%{python3_sitelib}/pydualsense/
%{python3_sitelib}/pydualsense-*.dist-info/
%pycached %{python3_sitelib}/hidapi.py
%{python3_sitelib}/hidapi_usb-*.dist-info/
%{python3_sitearch}/uinput/
%{python3_sitearch}/_libsuinput*.so
%{python3_sitearch}/python_uinput-*.dist-info/
%{_datadir}/applications/%{app_id}.desktop
%{_datadir}/icons/hicolor/256x256/apps/hefesto.png
%{_datadir}/icons/hicolor/256x256/apps/hefesto-dualsense4unix.png
%{_datadir}/icons/hicolor/symbolic/apps/hefesto-dualsense4unix-symbolic.svg
%{_udevrulesdir}/73-hefesto-ps5-controller.rules
%{_udevrulesdir}/71-uhid.rules
%{_udevrulesdir}/71-uinput.rules
%{_udevrulesdir}/72-ps5-controller-autosuspend.rules
%{_udevrulesdir}/72-hefesto-touchpad-motion-uaccess.rules
%{_udevrulesdir}/76-dualsense-touchpad-libinput-ignore.rules
%{_udevrulesdir}/77-dualsense-leds.rules
%{_udevrulesdir}/78-dualsense-motion-not-joystick.rules
%{_udevrulesdir}/79-external-controller-leds.rules
%{_udevrulesdir}/80-motion-joydev-hide.rules
%{_udevrulesdir}/81-hefesto-usb-power.rules
%{_udevrulesdir}/81-hefesto-usb-host-power.rules
%{_udevrulesdir}/82-nintendo-pro-nosniff.rules
%{_udevrulesdir}/83-hefesto-bond-snapshot.rules
%{_udevrulesdir}/84-nintendo-pro-variant.rules
%{_udevrulesdir}/85-hefesto-o-cabo-assume.rules
/usr/lib/modprobe.d/hefesto-dualsense-storm.conf
/usr/lib/modprobe.d/hefesto-btusb-no-autosuspend.conf
/usr/lib/modprobe.d/hefesto-hid-nintendo.conf
/usr/lib/modprobe.d/hefesto-hid-playstation.conf
%{_modulesloaddir}/hefesto-dualsense4unix.conf
%{_userunitdir}/*.service
%{_datadir}/locale/*/LC_MESSAGES/hefesto-dualsense4unix.mo
%{_datadir}/%{app_id}/scripts/install-host-udev.sh
%{_datadir}/%{app_id}/scripts/dkms_lib.sh
%{_datadir}/%{app_id}/scripts/dkms_do_pacote.sh
%{_datadir}/%{app_id}/scripts/disparo_do_udev.sh
%{_datadir}/%{app_id}/scripts/quem_o_jogo_le.py
%{_datadir}/%{app_id}/dkms/
%{_datadir}/%{app_id}/broker/hidraw_broker.py
/usr/lib/%{app_id}/hefesto-hidraw-broker
/usr/lib/%{app_id}/acionador-raiz
%{_datadir}/polkit-1/actions/org.hefesto.dualsense4unix.acionador.policy
%{_unitdir}/hefesto-hidraw-broker.service
%{_unitdir}/hefesto-hidraw-broker.socket
%{_datadir}/%{app_id}/systemd/hefesto-hidraw-broker.service
%{_datadir}/%{app_id}/systemd/hefesto-hidraw-broker.socket
%{_datadir}/%{app_id}/scripts/bt_nosniff_now.sh
%{_datadir}/%{app_id}/scripts/bt_active_mode.sh
%{_datadir}/%{app_id}/scripts/bt_ponte_privilegiada.sh
%{_datadir}/%{app_id}/scripts/bt_bonds_autorestore.sh
%{_datadir}/%{app_id}/scripts/bt_health_watchdog.sh
%{_datadir}/%{app_id}/scripts/wifi_usb.sh
%{_datadir}/%{app_id}/scripts/bt_rebind_orphans.sh
%{_datadir}/%{app_id}/scripts/bt_bonds_snapshot.sh
%{_datadir}/%{app_id}/systemd/hefesto-bt-bonds-snapshot.service
# Os cinco scripts que o produto EXECUTA (25/08/2026, BG-04) — ver o bloco no
# %install. Um instalado e nao listado aqui aborta o rpmbuild inteiro.
%{_datadir}/%{app_id}/scripts/doctor.sh
%{_datadir}/%{app_id}/scripts/bluez_config.sh
%{_datadir}/%{app_id}/scripts/disable_steam_input.sh
%{_datadir}/%{app_id}/scripts/fix_wireplumber_default_source.sh
%{_datadir}/%{app_id}/scripts/install_snd_quirk.sh
%{_datadir}/%{app_id}/scripts/install_ucm_dualsense.sh
%{_datadir}/%{app_id}/ucm/DualSense-gancho.conf
%{_datadir}/%{app_id}/ucm/DualSense-HiFi.conf
# O protocolo do basico (O-BASICO-MEDIDO-01) — ver o bloco no %install.
%{_datadir}/%{app_id}/scripts/o_basico.py
%{_datadir}/%{app_id}/scripts/identidade_do_vpad.py
%{_datadir}/%{app_id}/scripts/ensaios/a_entrada_que_nasce_sozinha.py
%{_datadir}/%{app_id}/scripts/ensaios/audio_por_transporte.py
%{_datadir}/%{app_id}/scripts/ensaios/comum.py
%{_datadir}/%{app_id}/scripts/ensaios/entrada_em_repouso.py
%{_datadir}/%{app_id}/scripts/ensaios/escrita_pelo_broker.py
%{_datadir}/%{app_id}/scripts/ensaios/giro_e_buraco.py
%{_datadir}/%{app_id}/scripts/ensaios/imu_no_cabo.py
%{_datadir}/%{app_id}/scripts/ensaios/microfone_no_cabo.py
%{_datadir}/%{app_id}/scripts/ensaios/o_caminho_do_mic_no_cabo.py
%{_datadir}/%{app_id}/scripts/ensaios/o_jogo_para_de_ver_o_giro.py
%{_datadir}/%{app_id}/scripts/ensaios/os_endpoints_de_haptica.py
%{_datadir}/%{app_id}/scripts/ensaios/os_nos_de_som_por_controle.py
%{_datadir}/%{app_id}/scripts/ensaios/quem_e_quem.py
%{_datadir}/%{app_id}/scripts/ensaios/taxa_no_hidraw.py
%{_datadir}/%{app_id}/scripts/sondas/nucleo-por-processo.bt
%{_datadir}/%{app_id}/scripts/sondas/trava-por-pad.bt
%{_datadir}/%{app_id}/scripts/sondas/uhid-raw-request.bt
# O shared-data do wheel (pyproject.toml): a fabrica de perfis, os modelos das units,
# o pino do Proton e o recibo que o qualifica (o `hefesto doctor` os acha aqui). O
# installer os grava no %install junto com o wheel; um instalado e nao listado
# aborta o rpmbuild inteiro.
%{_datadir}/%{app_id}/assets/
%{_datadir}/%{app_id}/docs/

%changelog
* Mon Nov 16 2026 Vitoria Maria <[REDACTED]> - 1:0.9.5.4-1
- Versão 0.9.5.4
* Sun Nov 15 2026 Vitoria Maria <[REDACTED]> - 1:0.9.5.3-1
- Na aba Conexões, um teclado ou um pedal pode virar botões de qualquer controle, também de um Pro Controller ou de outro controle de fora, e não só de um DualSense.
- Com o Modo automático ligado, o mesmo efeito de gatilho muda conforme o estilo do perfil, e cada gatilho tem o seu: num FPS o L2 mira leve e o R2 dispara; numa corrida o freio endurece com o curso.
- A extensão Modo imersão vem com o Hefesto: o controle reage ao que acontece no jogo, com o som, a vibração, a luz e os gatilhos, ao lado do Modo automático.
- Uma extensão pode trazer uma página própria, mostrada dentro da janela da extensão, isolada, sem rede e falando só com a própria extensão.
- Uma extensão com permissão recebe o estalo do som do jogo com o lado de onde veio, o nível do microfone de cada controle e a identidade do jogo aberto, sem nunca receber o áudio.
* Sun Nov 15 2026 Vitoria Maria <[REDACTED]> - 1:0.9.5.2-1
- Na aba Conexões, um teclado ou um pedal pode virar botões de qualquer controle, também de um Pro Controller ou de outro controle de fora, e não só de um DualSense.
- Com o Modo automático ligado, o mesmo efeito de gatilho muda conforme o estilo do perfil, e cada gatilho tem o seu: num FPS o L2 mira leve e o R2 dispara; numa corrida o freio endurece com o curso.
- A extensão Modo imersão vem com o Hefesto: o controle reage ao que acontece no jogo, com o som, a vibração, a luz e os gatilhos, ao lado do Modo automático.
- Uma extensão pode trazer uma página própria, mostrada dentro da janela da extensão, isolada, sem rede e falando só com a própria extensão.
- Uma extensão com permissão recebe o estalo do som do jogo com o lado de onde veio, o nível do microfone de cada controle e a identidade do jogo aberto, sem nunca receber o áudio.
* Thu Oct 29 2026 Vitoria Maria <[REDACTED]> - 1:0.9.5.1-1
- Com a modificação do KytyPS5 ligada, ele aparece entre os lançadores, os jogos dele entram na escolha do perfil e cada jogo pode ter o seu perfil.
- O prontuário mostra, para cada jogo, o que a Steam e os arquivos do jogo dizem sobre controle: se ele entende o DualSense, se conta com a tradução do Steam Input ou se só declara Xbox, e quais modelos de controle Sony o jogo conhece. Ele explica por que a capa da Steam pode dizer que o controle não é suportado.
- Antes de trocar o Proton que o Hefesto fixa, a versão nova passa por uma prova automática da vibração, do gatilho e do microfone; se alguma falha, o Proton fixado continua o mesmo.
- O Hefesto passa a servir o giroscópio, o acelerômetro e o touchpad de cada controle pelo protocolo DSU (cemuhook), e emuladores como Cemu, Dolphin e Azahar os recebem em qualquer máscara, inclusive a Xbox, pelo cabo e pelo rádio.
- A lista de navegação interna na aba Navegação não fazia nada. Agora o interruptor liga o tipo escolhido, interno ou do computador. Na interna, R1 e L1 trocam de aba em círculo, cada controle tem a sua seleção com moldura na cor do plástico, o direcional move, o X aciona e o Start salva no perfil.
* Tue Oct 06 2026 Vitoria Maria <[REDACTED]> - 1:0.9.5-1
- Uma janela nova, com dez abas: Jogar, Controles, Gatilhos, Iluminação, Vibração, Navegação, Lançadores, Conexões, Sistema e Perfis.
- Cada controle é um jogador, com gatilhos, luz, vibração, microfone, alto-falante e máscara próprios no perfil.
- Mira Virtual: o giroscópio de cada controle vira o analógico direito; no modo Navegação, ele move o cursor.
- Microfone e alto-falante de cada controle por cabo e por Bluetooth, com os quatro microfones ligados ao mesmo tempo.
- A vibração fina do DualSense, que o jogo manda como áudio, chega ao controle em jogos pelo Proton, no cabo e no Bluetooth.
* Tue Aug 19 2026 Vitoria Maria <[REDACTED]> - 1:0.9.4.5-1
- Lightbar: o controle pisca na cor do modo ao trocar de ponte, e volta a cor do jogador
- Gesto: PS + R3 troca de ponte sem sair do jogo
- Ponte: o perfil carimba qual ponte funcionou, e o lancamento a arma
- Install: garante libhidapi, loader SVG, gettext e libudev em apt/dnf/pacman
- Install: dois bloqueantes curados (bluetoothctl sem guarda; soname sem .so)
- Doctor: passa a cobrar as duas obrigatorias, medindo o EFEITO
- BlueZ: a migracao para btmgmt/bluetoothctl chegou ao uninstall
* Tue Aug 19 2026 Vitoria Maria <[REDACTED]> - 1:0.9.4.4-1
- Proton: o pin parou de trocar a ferramenta que a usuaria ja tinha escolhido
- Vpad: o retorno deixou de fundir tres desfechos num True, e o laco que
  destruia e recriava o gamepad virtual no meio da partida parou
- Steam Input: a lista de excecoes passou a LIGAR a ponte, nao so preservar
- Gesto: PS + seta direita cicla a ponte, com despacho por dicionario
- Microfone: janela de sossego de 1 s contra rajada de bordas do botao
- Interface: a aba Inicio diz qual ponte esta de pe e mostra a divergencia
- Tema: as cinco classes de cor voltaram a pintar (disputa de especificidade)
* Thu Aug 13 2026 Vitoria Maria <[REDACTED]> - 1:0.9.4.3-1
- Instrumentos: a guarda de arvore congelada parou de confundir bytecode com produto
- Instrumentos: o ensaio voltou a abrir (colunas cabo_/radio_ da migracao v2)
- Mapa: o --check compara CONTEUDO, nao mtime; e grau forte passou a exigir ensaio
- Portoes: quatro novos (portoes ligados no CI, artefato sem dono, os dois lados
  do install, e promessa sem caminho de producao)
- Audio: o LED do botao de mudo deixou de apagar a luz que o kernel acendeu
- Radio: cor e numero de jogador saem tambem pelo report 0x31

* Wed Aug 12 2026 Vitoria Maria <[REDACTED]> - 1:0.9.4-1
- Rumble: o keepalive parou de zerar a vibracao que um jogo manda por EV_FF
- Lightbar: gatilho que reescreve cor e numero quando a sequencia de eventos sossega
- Co-op: a cobertura de vpads passou a valer no ambiente por appid
- Instalador: o udevadm trigger de hidraw casava zero dispositivos

* Sun Aug 02 2026 Vitoria Maria <[REDACTED]> - 1:0.9.3-1
- Sete presets de gatilho nao faziam nada: tres mandavam o modo que vale OFF
  no firmware e quatro mandavam modo oficial sem o bitmask de zonas ativas
- Aba Status passou a dizer o que CHEGA ao jogo, e nao so o que existe
- Cura do rumble preso: o report de parada do SDL vem com os flags zerados e
  era descartado pelo filtro de vibracao
- Alto-falante ganhou o pre-amplificador e a rota de saida (os 60% de curso
  que estavam inertes)
- Botao do microfone parou de mutar o microfone de outro aparelho no Bluetooth
- A mascara escolhida no perfil parou de virar Xbox sozinha ao salvar

* Sat Aug 01 2026 Vitoria Maria <[REDACTED]> - 1:0.7.0-1
- Aba Status alinhada: as duas linhas do card passam a dividir o mesmo
  desenho, o frame Estado cai para tres linhas e a bateria ocupa a largura
  inteira sem o numero boiando no meio da barra
- Botao da rota de som mudou para o bloco Alto-falante do card; "sem dado"
  saiu dos botoes de microfone e alto-falante
- Mascara Xbox passa a dizer o que custa: sem giroscopio e sem touchpad no
  jogo (a API do controle de Xbox nao tem os dois)
- Metricas ganham chave de usuario (`hefesto-dualsense4unix metrics ligar`
  e HEFESTO_DUALSENSE4UNIX_METRICS_PORT), cumprindo a decisao registrada na ADR-016
- Quadrado vermelho ao lado dos interruptores curado (icone quebrado do GTK)

* Sat Aug 01 2026 Vitoria Maria <[REDACTED]> - 1:0.6.0-1
- A leva do alto-falante: o bloco da aba Status ganhou controle deslizante,
  botao de mudo e devolucao da posse, com o preco escrito na propria interface.
- O controle deslizante percorre a faixa que o registrador de fato usa: medido
  no hardware, os primeiros 15 por cento do curso emudecem e os ultimos 60 nao
  mudam nada, entao a escala passou a ser remapeada para a faixa util.
- O botao de mudo nasce insensivel enquanto nao ha volume conhecido: um mudo
  como primeira escrita trancaria o alto-falante em zero sem o proprio botao
  poder solta-lo.
- Um selo avisa quando quem esta mudo e o sistema, e nao o registrador do
  controle: sao duas verdades diferentes, e a que decide se sai som e a do
  PipeWire.
- O perfil ganhou secao propria de alto-falante, que fica de fora do arquivo
  quando nao ha opiniao.
- O clique do touchpad passou a chegar ao jogo: o leitor tinha o byte na mao e
  o descartava.
- O emblema de testes deixou de declarar contagem exata, que envelhecia a cada
  leva, e o portao de anonimato deixou de aprovar quando nao conseguia auditar.

* Fri Jul 31 2026 Vitoria Maria <[REDACTED]> - 1:0.5.0-1
- A leva da auditoria: treze medicoes cobriram o projeto e uma verificacao
  independente reenquadrou tres dos oito achados graves.
- O instalador voltou a rearmar as curas de modulo: quatro portoes testavam
  permissao de escrita num arquivo de root, davam sempre falso, e o ciclo de
  desinstalar e instalar desligava seis curas em silencio ate o proximo boot.
- A aba Status passou a ocupar o vao lateral (desenhos de 180 para 360px) e o
  teto elastico chegou as seis abas que faltavam.
- A janela parou de perder a reconciliacao, o Restaurar Padrao deixou de morrer
  em instalacao empacotada, e salvar perfil passou a comparar por slug.
- O NOTICE declarou os tres drivers de kernel GPL-2.0 embarcados.
* Thu Jul 30 2026 Vitoria Maria <[REDACTED]> - 1:0.4.0-1
- Os tres automatismos: o R1 parou de virar Alt+Tab dentro do jogo, o perfil
  passou a guardar as outras abas, e a fonte de captura padrao voltou a ser um
  microfone de verdade em vez do monitor do alto-falante do proprio controle.
- O caminho de ativacao do .deb estava morto (espelho de regras udev parava na
  81 e o helper abortava exigindo as 14); hefesto-hid-playstation passou a ser
  desregistrado na remocao; e o %files deixou de omitir o que o %install grava.

* Wed Jul 29 2026 Vitoria Maria <[REDACTED]> - 1:0.3.0-1
- Epoch 1: a numeracao voltou de 4.0.0 para 0.1.0 em 2026-07-24 e, sem epoch,
  o dnf tratava 0.3.0 como downgrade de 3.4.0 e RECUSAVA o upgrade. O topo
  deste changelog tambem estava em 3.4.0-1, acima do proprio Version do spec.
- Regras udev 82/83/84 (no-sniff do Pro, snapshot de bond, variante do clone
  8BitDo) empacotadas: o install-host-udev.sh exige todas as 14 no pre-flight.
- dkms/hid-playstation listado na secao files — ele era instalado e nao
  empacotado, e o rpmbuild abortava com "Installed (but unpackaged) file(s)".
- Icone instalado como hefesto.png, casando o Icon= do .desktop compartilhado.

* Sat May 16 2026 Vitoria Maria <[REDACTED]> - 3.4.0-1
- v3.4.0: i18n EN baseline + a11y ATK + packaging multi-distro + CI matrix.
- Initial RPM spec (FEAT-PACKAGING-FEDORA-01).
