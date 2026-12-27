# shellcheck shell=bash

TAMANHOS_DO_ICONE=(16 22 24 32 48 64 96 128 192 256 512)
REGISTRO_QUE_FICA="VERSOES-ANTERIORES.txt"
RECIBO_DESDE_A_VERSAO="0.9.6.1"
FICAM_COM_O_UDEV=(
    /etc/udev/rules.d/71-uhid.rules
    /etc/udev/rules.d/71-uinput.rules
    /etc/udev/rules.d/72-hefesto-touchpad-motion-uaccess.rules
    /etc/udev/rules.d/72-ps5-controller-autosuspend.rules
    /etc/udev/rules.d/73-hefesto-ps5-controller.rules
    /etc/udev/rules.d/75-ps5-controller-disable-usb-audio.rules
    /etc/udev/rules.d/76-dualsense-touchpad-libinput-ignore.rules
    /etc/udev/rules.d/77-dualsense-leds.rules
    /etc/udev/rules.d/78-dualsense-motion-not-joystick.rules
    /etc/udev/rules.d/79-external-controller-leds.rules
    /etc/udev/rules.d/80-motion-joydev-hide.rules
    /etc/udev/rules.d/81-hefesto-usb-host-power.rules
    /etc/udev/rules.d/81-hefesto-usb-power.rules
    /etc/udev/rules.d/82-nintendo-pro-nosniff.rules
    /etc/udev/rules.d/83-hefesto-bond-snapshot.rules
    /etc/udev/rules.d/84-nintendo-pro-variant.rules
    /etc/udev/rules.d/85-hefesto-o-cabo-assume.rules
    /etc/modules-load.d/hefesto-dualsense4unix.conf
    /etc/modprobe.d/hefesto-btusb-no-autosuspend.conf
    /usr/local/lib/hefesto-dualsense4unix/bt_nosniff_now.sh
    /usr/local/lib/hefesto-dualsense4unix/bt_bonds_snapshot.sh
    /etc/systemd/system/hefesto-bt-bonds-snapshot.service
    /var/lib/hefesto-dualsense4unix
)
ROOT_PELO_RECIBO=(
    "${FICAM_COM_O_UDEV[@]}"
    /etc/modprobe.d/hefesto-dualsense-storm.conf
    /etc/modprobe.d/hefesto-hid-nintendo.conf
    /etc/modprobe.d/hefesto-hid-playstation.conf
    /etc/modprobe.d/hefesto-uhid.conf
    /etc/modprobe.d/hefesto-desempenho-nvidia.conf
    /etc/modprobe.d/hefesto-desempenho-audio.conf
    /etc/tmpfiles.d/hefesto-desempenho-aspm.conf
    /etc/tmpfiles.d/hefesto-dualsense4unix-radio.conf
    /etc/bluetooth/main.conf.d/hefesto-fastconnectable.conf
    /etc/bluetooth/main.conf.d/hefesto-justworks.conf
    /etc/sudoers.d/49-hefesto-bt-ponte
    /etc/sudoers.d/49-hefesto-placa
    /etc/sudoers.d/49-hefesto-atualizador
    /etc/NetworkManager/dispatcher.d/90-hefesto-wifi-usb
    /usr/share/polkit-1/actions/org.hefesto.dualsense4unix.acionador.policy
    /usr/local/lib/hefesto-dualsense4unix/acionador-raiz
    /usr/local/lib/hefesto-dualsense4unix/atualizador-raiz
    /usr/local/lib/hefesto-dualsense4unix/sufixos-da-casa
    /usr/local/lib/hefesto-dualsense4unix/receitas
    /usr/local/lib/hefesto-dualsense4unix/hefesto-hidraw-broker
    /usr/local/lib/hefesto-dualsense4unix/hefesto_placa_acordada.sh
    /usr/local/lib/hefesto-dualsense4unix/wifi_usb.sh
    /usr/local/lib/hefesto-dualsense4unix/bt_ponte_privilegiada.sh
    /usr/local/lib/hefesto-dualsense4unix/bt_bonds_restore.sh
    /usr/local/lib/hefesto-dualsense4unix/bt_bonds_autorestore.sh
    /usr/local/lib/hefesto-dualsense4unix/bt_health_watchdog.sh
    /usr/local/lib/hefesto-dualsense4unix/bt_crash_capture.sh
    /usr/local/lib/hefesto-dualsense4unix/bt_active_mode.sh
    /usr/local/lib/hefesto-dualsense4unix/bt_rebind_orphans.sh
    /etc/systemd/system/bluetooth.service.d/10-hefesto-resilience.conf
    /etc/systemd/system/hefesto-bt-bonds-snapshot.timer
    /etc/systemd/system/hefesto-bt-health-watchdog.service
    /etc/systemd/system/hefesto-bt-health-watchdog.timer
    /etc/systemd/system/hefesto-bt-agent.service
    /etc/systemd/system/hefesto-hidraw-broker.service
    /etc/systemd/system/hefesto-hidraw-broker.socket
    /etc/systemd/system/hefesto-desempenho.service
    /etc/systemd/system/hefesto-wifi-usb-vigia.service
    /etc/systemd/system/hefesto-wifi-usb-vigia.timer
    /etc/systemd/system/multi-user.target.wants/hefesto-bt-agent.service
    /etc/systemd/system/multi-user.target.wants/hefesto-hidraw-broker.service
    /etc/systemd/system/multi-user.target.wants/hefesto-desempenho.service
    /etc/systemd/system/sockets.target.wants/hefesto-hidraw-broker.socket
    /etc/systemd/system/timers.target.wants/hefesto-bt-bonds-snapshot.timer
    /etc/systemd/system/timers.target.wants/hefesto-bt-health-watchdog.timer
    /etc/systemd/system/timers.target.wants/hefesto-wifi-usb-vigia.timer
    /var/lib/hefesto-dualsense4unix/bt-bonds
    /etc/NetworkManager/conf.d/hefesto-wifi-powersave.conf
    /etc/apt/preferences.d/hefesto-bluez
    /etc/apt/preferences.d/hefesto-pipewire
    /etc/apt/preferences.d/hefesto-portal-cosmic
    /etc/apt/keyrings/hefesto-pipewire.gpg
    /etc/apt/sources.list.d/hefesto-pipewire.sources
    /var/lib/hefesto-pipewire
)
declare -ga RECIBO_LIDO=()
declare -gA MUDARAM=()
declare -gA FICAM_A_PEDIDO=()
declare -gA _APAGA_DITOS=()

o_lar_do_install() {
    local tamanho
    printf '%s\n' \
        .local/bin/hefesto-dualsense4unix \
        .local/bin/hefesto-dualsense4unix-gui \
        .local/bin/hefesto-launch \
        .local/bin/hefesto-chave \
        .local/bin/hefesto-desinstalar \
        .local/share/applications/hefesto-dualsense4unix.desktop \
        .config/autostart/hefesto-dualsense4unix-tray.desktop \
        .local/share/icons/hicolor/scalable/apps/hefesto-dualsense4unix.svg \
        .local/share/icons/hicolor/symbolic/apps/hefesto-dualsense4unix-symbolic.svg \
        .local/share/pixmaps/hefesto-dualsense4unix.png \
        '.local/share/locale/*/LC_MESSAGES/hefesto-dualsense4unix.mo' \
        .local/share/fonts/hefesto-dualsense4unix/ \
        .local/share/wireplumber/scripts/hefesto-quem-ve-o-que.lua \
        .local/share/hefesto-dualsense4unix/bin/ \
        .local/share/hefesto-dualsense4unix/scripts/ \
        .local/share/hefesto-dualsense4unix/glyphs/ \
        .local/share/hefesto-dualsense4unix/partida/ \
        .local/share/hefesto-dualsense4unix/wine/ \
        .config/systemd/user/hefesto-dualsense4unix.service \
        .config/systemd/user/hefesto-dualsense4unix.service.d/ \
        .config/systemd/user/hefesto-dualsense4unix-presenca.service \
        .config/systemd/user/hefesto-dualsense4unix-storm-watch.service \
        .config/systemd/user/hefesto-dualsense4unix-gui-hotplug.service \
        .config/systemd/user/hefesto-steam-input-guard.path \
        .config/systemd/user/hefesto-steam-input-guard.path.d/ \
        .config/systemd/user/hefesto-steam-input-guard.timer \
        .config/systemd/user/hefesto-steam-input-guard.service \
        .config/systemd/user/hefesto-steam-input-guard.service.d/ \
        '.config/systemd/user/*.wants/hefesto-dualsense4unix*' \
        '.config/systemd/user/*.wants/hefesto-steam-input-guard.*' \
        .cache/hefesto-dualsense4unix/
    for tamanho in "${TAMANHOS_DO_ICONE[@]}"; do
        printf '.local/share/icons/hicolor/%sx%s/apps/hefesto-dualsense4unix.png\n' "${tamanho}" "${tamanho}"
    done
}

os_proton_que_ficam() {
    python3 -I - "$1" <<'PYEOF' 2>/dev/null || true
import os
import sys

sys.path.append(os.path.join(sys.argv[1], "src/hefesto_dualsense4unix/integrations"))
import proton_pin as pp

for marca in sorted(pp.default_compat_dir().glob(f"*/{pp.MANIFEST_BASENAME}")):
    print(marca.parent)
PYEOF
}

_dizer_que_apaga() {
    [[ "${DRY_RUN:-0}" -eq 1 && -z "${_APAGA_DITOS["$1"]:-}" ]] || return 0
    _APAGA_DITOS["$1"]=1
    printf 'APAGA\t%s\t%s\n' "$(raiz_do_caminho "$1")" "$1"
}

_tirar_a_pasta_do_lar() {
    local mudado
    local -a poupa=()
    for mudado in "${!MUDARAM[@]}"; do
        [[ "${mudado}" != "$1/"* ]] || poupa+=(! -samefile "${mudado}")
    done
    find "$1" -depth ! -type d ! -name "${REGISTRO_QUE_FICA}" ${poupa[@]+"${poupa[@]}"} -delete 2>/dev/null || true
    find "$1" -depth -type d -empty -delete 2>/dev/null || true
}

tirar_o_lar_do_install() {
    local relativo alvo prefixo pedido
    local -a achados
    while IFS= read -r relativo; do
        pedido=$(( $# == 0 ))
        for prefixo in "$@"; do
            if [[ "${relativo}" == "${prefixo}"* ]]; then pedido=1; fi
        done
        if (( ! pedido )); then continue; fi
        mapfile -t achados < <(compgen -G "${HOME}/${relativo%/}" || true)
        if [[ "${relativo}" == .cache/* && -n "${XDG_CACHE_HOME:-}" && "${XDG_CACHE_HOME%/}" != "${HOME}/.cache" ]]; then
            relativo="${relativo%/}"
            mapfile -t -O "${#achados[@]}" achados < <(compgen -G "${XDG_CACHE_HOME%/}/${relativo#.cache/}" || true)
        fi
        for alvo in "${achados[@]}"; do
            [[ -z "${MUDARAM["${alvo}"]:-}" ]] || continue
            _dizer_que_apaga "${alvo}"
            if declare -F log >/dev/null; then log "removendo ${alvo}"; fi
            if [[ -d "${alvo}" && ! -L "${alvo}" ]]; then
                _tirar_a_pasta_do_lar "${alvo}"
            else
                rm -f "${alvo}"
            fi
        done
    done < <(o_lar_do_install)
    rmdir "${HOME}/.local/share/hefesto-dualsense4unix"{/mods,} 2>/dev/null || true
}

ler_o_recibo() {
    local tipo raiz caminho sha agora
    local -A vale=()
    RECIBO_LIDO=()
    MUDARAM=()
    [[ -s "${RECIBO_DO_INSTALL}" ]] || return 1
    while IFS=$'\t' read -r tipo raiz caminho sha; do
        sha_vale "${sha}" && [[ "${caminho}" == /* && "${caminho}/" != */../* ]] || continue
        vale["${caminho}"]="${tipo}"$'\t'"$(raiz_do_caminho "${caminho}")"$'\t'"${caminho}"$'\t'"${sha}"
    done < "${RECIBO_DO_INSTALL}"
    [[ "${#vale[@]}" -gt 0 ]] || return 1
    mapfile -t RECIBO_LIDO < <(printf '%s\n' "${vale[@]}" | LC_ALL=C sort -t $'\t' -k3,3)
    [[ "${1:-}" != --forca ]] || return 0
    for caminho in "${!vale[@]}"; do
        IFS=$'\t' read -r tipo raiz _ sha <<< "${vale["${caminho}"]}"
        case "${raiz}:${caminho}" in estado:* | autostart:* | *hefesto-pipewire*) continue ;; esac
        [[ "${sha}" != "-" && ( -e "${caminho}" || -L "${caminho}" ) ]] || continue
        [[ "$(readlink "${caminho}")" != /dev/null ]] || continue
        agora="$(sha_do_recibo "${caminho}")"
        [[ -z "${agora}" || "${agora}" == "-" || "${agora}" == "${sha}" ]] || MUDARAM["${caminho}"]=1
    done
}

ficam_com_o_udev() {
    local caminho
    for caminho in "${FICAM_COM_O_UDEV[@]}"; do FICAM_A_PEDIDO["${caminho}"]=1; done
}

mudou_depois_do_install() { [[ -n "${MUDARAM["$1"]:-}" ]]; }

_o_root_conhece() {
    local caminho
    for caminho in "${ROOT_PELO_RECIBO[@]}"; do
        [[ "${caminho}" != "$1" && ( "${2:-}" != pasta || "${caminho}" != "$1/"* ) ]] || return 0
    done
    return 1
}

tirar_do_sistema() {
    local caminho
    local -a vao=()
    for caminho in "$@"; do
        mudou_depois_do_install "${caminho}" || vao+=("${caminho}")
    done
    [[ "${#vao[@]}" -eq 0 ]] || sudo rm -f "${vao[@]}"
}

tirar_pelo_recibo() {
    local i tipo raiz caminho
    for (( i = ${#RECIBO_LIDO[@]} - 1; i >= 0; i-- )); do
        IFS=$'\t' read -r tipo raiz caminho _ <<< "${RECIBO_LIDO[i]}"
        [[ ( "${tipo}" == arquivo || "${tipo}" == link ) && "${caminho##*/}" != "${REGISTRO_QUE_FICA}" ]] || continue
        [[ -z "${MUDARAM["${caminho}"]:-}${FICAM_A_PEDIDO["${caminho}"]:-}" ]] || continue
        if [[ "${raiz}" == udev || "${raiz}" == sistema ]]; then _o_root_conhece "${caminho}" || continue; fi
        _dizer_que_apaga "${caminho}"
        [[ "${DRY_RUN:-0}" -ne 1 ]] && existe_no_disco "${caminho}" || continue
        case "${raiz}:${caminho}" in
            udev:* | sistema:*) ! sudo -n true 2>/dev/null || sudo rm -f "${caminho}" || true ;;
            estado:*/cmdline-owners.conf) ;;
            unidades:*.wants/*)
                systemctl --user disable "${caminho##*/}" >/dev/null 2>&1 || true
                rm -f "${caminho}"
                rmdir "${caminho%/*}" 2>/dev/null || true
                ;;
            *) rm -f "${caminho}" ;;
        esac
    done
    _guardar_so_o_que_ficou
}

_guardar_so_o_que_ficou() {
    local linha tipo caminho mudado novo="${RECIBO_DO_INSTALL}.novo.$$"
    local -a ficam=()
    [[ "${#RECIBO_LIDO[@]}" -gt 0 ]] || return 0
    for linha in "${RECIBO_LIDO[@]}"; do
        IFS=$'\t' read -r tipo _ caminho _ <<< "${linha}"
        for mudado in "${!MUDARAM[@]}"; do
            if [[ "${mudado}" == "${caminho}" || ( "${tipo}" == pasta && "${mudado}" == "${caminho}/"* ) ]]; then
                ficam+=("${linha}")
                break
            fi
        done
    done
    [[ "${#ficam[@]}" -gt 0 ]] || _dizer_que_apaga "${RECIBO_DO_INSTALL}"
    if [[ "${DRY_RUN:-0}" -eq 1 ]]; then
        return 0
    elif [[ "${#ficam[@]}" -eq 0 ]]; then
        rm -f "${RECIBO_DO_INSTALL}"
    else
        printf '%s\n' "${ficam[@]}" > "${novo}" && mv -f "${novo}" "${RECIBO_DO_INSTALL}"
    fi
}

tirar_as_pastas_do_recibo() {
    local i tipo raiz caminho cache
    local -A cache_da_pasta=()
    for (( i = ${#RECIBO_LIDO[@]} - 1; i >= 0; i-- )); do
        IFS=$'\t' read -r tipo _ caminho _ <<< "${RECIBO_LIDO[i]}"
        [[ "${tipo}" == cache ]] || continue
        cache_da_pasta["${caminho%/*}"]="${caminho}"
        _dizer_que_apaga "${caminho}"
    done
    for (( i = ${#RECIBO_LIDO[@]} - 1; i >= 0; i-- )); do
        IFS=$'\t' read -r tipo raiz caminho _ <<< "${RECIBO_LIDO[i]}"
        [[ "${tipo}" == pasta && -z "${FICAM_A_PEDIDO["${caminho}"]:-}" ]] || continue
        if [[ "${raiz}" == udev || "${raiz}" == sistema ]]; then
            _o_root_conhece "${caminho}" pasta || continue
            _dizer_que_apaga "${caminho}"
            if [[ "${DRY_RUN:-0}" -ne 1 && -d "${caminho}" ]] && sudo -n true 2>/dev/null; then
                sudo rmdir "${caminho}" 2>/dev/null || true
            fi
            continue
        fi
        _dizer_que_apaga "${caminho}"
        [[ "${DRY_RUN:-0}" -ne 1 ]] || continue
        cache="${cache_da_pasta["${caminho}"]:-}"
        if [[ -n "${cache}" && "$(ls -A "${caminho}" 2>/dev/null)" == "${cache##*/}" ]]; then rm -f "${cache}"; fi
        rmdir "${caminho}" 2>/dev/null || true
    done
}

os_que_mudaram() {
    local caminho
    for caminho in "${!MUDARAM[@]}"; do
        if [[ -e "${caminho}" || -L "${caminho}" ]]; then printf '%s\n' "${caminho}"; fi
    done | LC_ALL=C sort
}
