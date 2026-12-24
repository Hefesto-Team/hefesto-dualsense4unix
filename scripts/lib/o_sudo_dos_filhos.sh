#!/usr/bin/env bash

SUDO_DOS_FILHOS=""
_so_quem_usa_escreve_em() {
    local modo
    [[ "$1" == /* && "$1" != *:* && -d "$1" && -O "$1" && -w "$1" ]] || return 1
    modo="$(stat -c '%a' -- "$1" 2>/dev/null)" || return 1
    (( (8#${modo} & 8#022) == 0 ))
}
_o_desvio_nasce_em() {
    local pasta
    _so_quem_usa_escreve_em "$1" || return 1
    pasta="$(mktemp -d "$1/.hefesto-sudo-dos-filhos.XXXXXX")" || return 1
    printf '#!/bin/sh\nexec %q -A "$@"\n' "$2" > "${pasta}/sudo"
    printf '#!/bin/sh\n' > "${pasta}/roda"
    chmod 700 "${pasta}/sudo" "${pasta}/roda"
    if "${pasta}/roda" 2>/dev/null; then
        command rm -f -- "${pasta}/roda"
        SUDO_DOS_FILHOS="${pasta}"
        return 0
    fi
    command rm -rf -- "${pasta}"
    return 1
}
_o_path_sem_o_desvio() {
    local resto=":${PATH}:"
    if [[ -n "${SUDO_DOS_FILHOS}" ]]; then
        while [[ "${resto}" == *":${SUDO_DOS_FILHOS}:"* ]]; do
            resto="${resto/":${SUDO_DOS_FILHOS}:"/:}"
        done
    fi
    resto="${resto#:}"
    printf '%s' "${resto%:}"
}
_os_filhos_pedem_pelo_askpass() {
    { : </dev/tty; } 2>/dev/null && return 0
    [[ -z "${SUDO_DOS_FILHOS}" ]] || return 0
    local real lugar
    real="$(command -v sudo)" || return 0
    for lugar in "${XDG_RUNTIME_DIR:-}" "${HOME:-}"; do
        if _o_desvio_nasce_em "${lugar}" "${real}"; then
            export PATH="${SUDO_DOS_FILHOS}:${PATH}"
            return 0
        fi
    done
}
_fora_do_desvio() {
    if [[ -z "${SUDO_DOS_FILHOS}" ]]; then
        "$@"
        return
    fi
    PATH="$(_o_path_sem_o_desvio)" "$@"
}
_os_filhos_soltam_o_askpass() {
    [[ -n "${SUDO_DOS_FILHOS}" ]] || return 0
    PATH="$(_o_path_sem_o_desvio)"
    command rm -rf -- "${SUDO_DOS_FILHOS}"
    SUDO_DOS_FILHOS=""
}
