# shellcheck shell=bash

TAMANHOS_DO_ICONE=(16 22 24 32 48 64 96 128 192 256 512)
REGISTRO_QUE_FICA="VERSOES-ANTERIORES.txt"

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

sys.path.insert(0, os.path.join(sys.argv[1], "src"))
from hefesto_dualsense4unix.integrations import proton_pin as pp

for marca in sorted(pp.default_compat_dir().glob(f"*/{pp.MANIFEST_BASENAME}")):
    print(marca.parent)
PYEOF
}

_tirar_a_pasta_do_lar() {
    find "$1" -depth ! -type d ! -name "${REGISTRO_QUE_FICA}" -delete 2>/dev/null || true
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
            if declare -F log >/dev/null; then log "removendo ${alvo}"; fi
            if [[ -d "${alvo}" && ! -L "${alvo}" ]]; then
                _tirar_a_pasta_do_lar "${alvo}"
            else
                rm -f "${alvo}"
            fi
        done
    done < <(o_lar_do_install)
    rmdir "${HOME}/.local/share/hefesto-dualsense4unix" 2>/dev/null || true
}
