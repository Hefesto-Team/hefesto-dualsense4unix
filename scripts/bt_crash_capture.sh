#!/bin/bash
if [[ "${EUID}" -eq 0 ]]; then
    PATH=/usr/sbin:/usr/bin:/sbin:/bin
    export PATH
fi
set -euo pipefail

if [[ -n "${SUDO_UID:-}" || -n "${SUDO_USER:-}" ]]; then
    unset HEFESTO_CAPTURA_RAIZ
fi
RAIZ="${HEFESTO_CAPTURA_RAIZ:-}"
RAIZ="${RAIZ%/}"

SYSCTL_FILE="${RAIZ}/etc/sysctl.d/99-hefesto-bt-coredump.conf"
DROPIN_DIR="${RAIZ}/etc/systemd/system/bluetooth.service.d"
DROPIN_FILE="${DROPIN_DIR}/90-hefesto-debug.conf"
AUTO_OFF_UNIT=hefesto-bt-crash-capture-off
COREDUMP_CAMINHO=/usr/lib/systemd/systemd-coredump
COREDUMP_BIN="${RAIZ}${COREDUMP_CAMINHO}"
CORE_PATTERN_FILE="${RAIZ}/proc/sys/kernel/core_pattern"
GUARDADO="${RAIZ}/var/lib/hefesto-dualsense4unix/core-pattern.anterior"

if [[ -z "${RAIZ}" && "$(id -u)" -ne 0 ]]; then
    printf 'bt_crash_capture.sh: requer root\n' >&2
    exit 1
fi

status() {
    printf 'sysctl coredump : %s\n' "$([[ -f "${SYSCTL_FILE}" ]] && echo LIGADO || echo desligado)"
    printf 'drop-in debug   : %s\n' "$([[ -f "${DROPIN_FILE}" ]] && echo LIGADO || echo desligado)"
    printf 'core_pattern    : %s\n' "$(cat "${CORE_PATTERN_FILE}" 2>/dev/null | head -c 80)"
    printf 'valor de antes  : %s\n' "$([[ -f "${GUARDADO}" ]] && head -c 80 "${GUARDADO}" || echo sem registro)"
}

guardar_o_core_pattern() {
    local atual
    [[ -f "${GUARDADO}" ]] && return 0
    atual="$(cat "${CORE_PATTERN_FILE}" 2>/dev/null || true)"
    [[ -n "${atual}" ]] || return 0
    [[ "${atual}" == "|${COREDUMP_CAMINHO}"* ]] && return 0
    install -d -m 700 "${GUARDADO%/*}"
    (umask 077; printf '%s\n' "${atual}" > "${GUARDADO}")
}

devolver_o_core_pattern() {
    local anterior atual
    if [[ ! -f "${GUARDADO}" || -L "${GUARDADO}" ]]; then
        printf 'AVISO: sem registro do core_pattern de antes — o do sistema volta no próximo boot (confira com --status).\n'
        return 0
    fi
    anterior="$(cat "${GUARDADO}")"
    atual="$(cat "${CORE_PATTERN_FILE}" 2>/dev/null || true)"
    if [[ "${atual}" == "|${COREDUMP_CAMINHO}"* ]]; then
        printf '%s\n' "${anterior}" > "${CORE_PATTERN_FILE}" 2>/dev/null \
            || sysctl -w "kernel.core_pattern=${anterior}" >/dev/null 2>&1 || true
        atual="$(cat "${CORE_PATTERN_FILE}" 2>/dev/null || true)"
    fi
    if [[ "${atual}" == "${anterior}" ]]; then
        rm -f -- "${GUARDADO}"
        printf 'core_pattern devolvido ao de antes: %s\n' "${anterior}"
    else
        printf 'AVISO: o core_pattern agora é outro (%s) e o de antes era %s — não mexi; o registro fica em %s\n' \
            "${atual}" "${anterior}" "${GUARDADO}" >&2
    fi
}

case "${1:-}" in
    --on)
        if [[ ! -x "${COREDUMP_BIN}" ]]; then
            printf 'bt_crash_capture.sh: falta %s — instale o pacote que o traz (systemd-coredump no Debian e no Ubuntu). Nada foi escrito.\n' \
                "${COREDUMP_CAMINHO}" >&2
            exit 1
        fi
        guardar_o_core_pattern
        install -d -m 755 "${SYSCTL_FILE%/*}"
        cat > "${SYSCTL_FILE}" <<'EOF'
# hefesto-dualsense4unix — captura forense TEMPORÁRIA do crash do bluetoothd.
# core_pattern é global do kernel; desligar com: bt_crash_capture.sh --off
kernel.core_pattern=|/usr/lib/systemd/systemd-coredump %P %u %g %s %t %c %h
EOF
        sysctl --system >/dev/null 2>&1 || sysctl -p "${SYSCTL_FILE}" >/dev/null
        install -d -m 755 "${DROPIN_DIR}"
        cat > "${DROPIN_FILE}" <<'EOF'
# hefesto-dualsense4unix — janela de diagnóstico do crash de heap (TEMPORÁRIO).
# MALLOC_CHECK_=3 aborta limpo no ponto da corrupção; PERTURB_ suja memória
# liberada para transformar use-after-free silencioso em crash visível.
[Service]
LimitCORE=infinity
Environment=MALLOC_CHECK_=3
Environment=MALLOC_PERTURB_=165
EOF
        systemctl daemon-reload
        _HORAS="${HEFESTO_BT_CAPTURE_HORAS:-8}"
        if command -v systemd-run >/dev/null 2>&1; then
            systemctl stop "${AUTO_OFF_UNIT}.timer" >/dev/null 2>&1 || true
            if systemd-run --on-active="${_HORAS}h" --unit="${AUTO_OFF_UNIT}" \
                    --description="hefesto: fecha a janela de captura de core do bluetoothd" \
                    "$(readlink -f "$0")" --off >/dev/null 2>&1; then
                printf 'desligamento automático armado para daqui a %sh (unit %s).\n' \
                    "${_HORAS}" "${AUTO_OFF_UNIT}"
            else
                printf 'AVISO: não consegui armar o desligamento automático — anote para rodar --off.\n' >&2
            fi
        else
            printf 'AVISO: sem systemd-run; o --off depende de você lembrar.\n' >&2
        fi
        printf 'captura LIGADA. Arma no próximo restart do bluetoothd (faça quando os controles estiverem desconectados):\n'
        printf '  sudo systemctl restart bluetooth.service\n'
        printf 'depois do crash: coredumpctl list bluetoothd ; coredumpctl info bluetoothd\n'
        printf 'ao terminar a janela: sudo %s --off\n' "$0"
        printf '\n'
        printf 'POLÍTICA (RADIO-ABERTO-01/E7): o core do bluetoothd NUNCA sai desta máquina.\n'
        printf 'Ele contém todas as LinkKeys, LTKs e IRKs residentes, mais os MACs e nomes\n'
        printf 'de todos os aparelhos da casa. Para relatar upstream vai o BACKTRACE\n'
        printf '(coredumpctl info), nunca o core. Ver docs/method/POLITICA-core-nunca-sai-da-maquina.md\n'
        ;;
    --off)
        rm -f "${SYSCTL_FILE}" "${DROPIN_FILE}"
        sysctl --system >/dev/null 2>&1 || true
        systemctl stop "${AUTO_OFF_UNIT}.timer" >/dev/null 2>&1 || true
        systemctl reset-failed "${AUTO_OFF_UNIT}.service" >/dev/null 2>&1 || true
        systemctl daemon-reload
        devolver_o_core_pattern
        printf 'captura DESLIGADA.\n'
        printf 'o MALLOC_CHECK_ sai do bluetoothd no próximo restart do serviço.\n'
        ;;
    --status) status ;;
    *) printf 'uso: %s --on | --off | --status\n' "$0" >&2; exit 1 ;;
esac
