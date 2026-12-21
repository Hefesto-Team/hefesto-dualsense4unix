#!/usr/bin/env bash

SUDO_DOS_FILHOS=""
_os_filhos_pedem_pelo_askpass() {
    { : </dev/tty; } 2>/dev/null && return 0
    local real
    real="$(command -v sudo)" || return 0
    SUDO_DOS_FILHOS="$(mktemp -d "${TMPDIR:-/tmp}/hefesto-sudo-dos-filhos.XXXXXX")" || return 0
    printf '#!/bin/sh\nexec %q -A "$@"\n' "${real}" > "${SUDO_DOS_FILHOS}/sudo"
    chmod 700 "${SUDO_DOS_FILHOS}/sudo"
    export PATH="${SUDO_DOS_FILHOS}:${PATH}"
}
_os_filhos_soltam_o_askpass() {
    [[ -z "${SUDO_DOS_FILHOS}" ]] || command rm -rf -- "${SUDO_DOS_FILHOS}"
}
