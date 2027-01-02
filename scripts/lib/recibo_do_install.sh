# shellcheck shell=bash

RECIBO_DO_INSTALL="${XDG_STATE_HOME:-${HOME}/.local/state}/hefesto-dualsense4unix/recibo-do-install.tsv"
RAIZES_DO_RECIBO=(bin aplicativos icones dados estado autostart unidades udev sistema)
declare -gA _RECIBO_DITOS=()
declare -gA _RECIBO_CONTAS=()
_RECIBO_INTEIRO=0

raiz_do_caminho() {
    case "$1/" in
        "${HOME}/.local/bin/"*) printf 'bin' ;;
        "${HOME}/.local/share/applications/"*) printf 'aplicativos' ;;
        "${HOME}/.local/share/icons/"* | "${HOME}/.local/share/pixmaps/"*) printf 'icones' ;;
        "${HOME}/.config/autostart/"*) printf 'autostart' ;;
        "${HOME}/.config/systemd/"*) printf 'unidades' ;;
        "${HOME}/.local/state/"* | "${RECIBO_DO_INSTALL%/*}/"*) printf 'estado' ;;
        "${HOME}/"*) printf 'dados' ;;
        /etc/udev/*) printf 'udev' ;;
        *) printf 'sistema' ;;
    esac
}

existe_no_disco() {
    [[ ! -e "$1" && ! -L "$1" ]] || return 0
    [[ -d "${1%/*}" && ! -x "${1%/*}" ]] && sudo -n test -e "$1" 2>/dev/null
}

sha_vale() { [[ "$1" == "-" || "$1" =~ ^[0-9a-f]{64}$ ]]; }

sha_do_recibo() {
    local sha="-"
    if [[ -L "$1" ]]; then
        sha="$(readlink "$1" | sha256sum)"
    elif existe_no_disco "$1" && [[ ! -d "$1" ]]; then
        sha="$(sha256sum "$1" 2>/dev/null || sudo -n sha256sum "$1" 2>/dev/null)" || sha="-"
    fi
    sha="${sha%% *}"
    sha_vale "${sha}" || sha="-"
    printf '%s' "${sha}"
}

_anotar_no_recibo() {
    local tipo="$1" caminho="$2" raiz sha="-"
    raiz="$(raiz_do_caminho "${caminho}")"
    if [[ "${DRY_RUN:-0}" -eq 1 ]]; then
        [[ -z "${_RECIBO_DITOS["${caminho}"]:-}" ]] || return 0
        _RECIBO_DITOS["${caminho}"]=1
        _RECIBO_CONTAS["${raiz}"]=$(( ${_RECIBO_CONTAS["${raiz}"]:-0} + 1 ))
        printf 'CRIA\t%s\t%s\t%s\n' "${raiz}" "${caminho}" "${tipo}"
        return 0
    fi
    [[ "${EUID}" -ne 0 || -z "${SUDO_USER:-}" ]] || return 0
    [[ "${tipo}" != arquivo && "${tipo}" != link ]] || sha="$(sha_do_recibo "${caminho}")"
    [[ -d "${RECIBO_DO_INSTALL%/*}" ]] || cria_pasta "${RECIBO_DO_INSTALL%/*}" 2>/dev/null || return 0
    if [[ "${_RECIBO_INTEIRO}" -eq 0 ]]; then
        _RECIBO_INTEIRO=1
        [[ -z "$(tail -c 1 "${RECIBO_DO_INSTALL}" 2>/dev/null)" ]] || printf '\n' >> "${RECIBO_DO_INSTALL}"
    fi
    { printf '%s\t%s\t%s\t%s\n' "${tipo}" "${raiz}" "${caminho}" "${sha}" >> "${RECIBO_DO_INSTALL}"; } 2>/dev/null || true
}

cria_pasta() {
    local caminho pasta modo
    local -a com=() nascem=()
    if [[ "$1" == sudo ]]; then com=(sudo); shift; fi
    caminho="${1%/}" modo="${2:-}"
    pasta="${caminho}"
    while [[ -n "${pasta}" && ! -d "${pasta}" ]]; do
        nascem=("${pasta}" ${nascem[@]+"${nascem[@]}"})
        pasta="${pasta%/*}"
    done
    [[ "${#nascem[@]}" -gt 0 || -n "${modo}" ]] || return 0
    if [[ "${DRY_RUN:-0}" -eq 1 ]]; then
        :
    elif [[ "${#com[@]}" -gt 0 || -n "${modo}" ]]; then
        if [[ "${#nascem[@]}" -gt 1 ]]; then
            ${com[@]+"${com[@]}"} install -d -m755 -- "${nascem[@]:0:${#nascem[@]}-1}" || return 1
        fi
        ${com[@]+"${com[@]}"} install -d -m"${modo:-755}" -- "${caminho}" || return 1
    else
        mkdir -p -- "${caminho}" || return 1
    fi
    for pasta in ${nascem[@]+"${nascem[@]}"}; do _anotar_no_recibo pasta "${pasta}"; done
}

cria_arquivo() {
    local origem destino modo novo
    local -a com=()
    if [[ "$1" == sudo ]]; then com=(sudo); shift; fi
    origem="$1" destino="$2" modo="$3" novo="$2.novo.$$"
    [[ -r "${origem}" ]] || return 1
    cria_pasta ${com[@]+"${com[@]}"} "${destino%/*}" || return 1
    if [[ "${DRY_RUN:-0}" -ne 1 ]]; then
        if [[ "${#com[@]}" -gt 0 ]]; then
            sudo install -Dm"${modo}" "${origem}" "${destino}" || return 1
        elif ! { install -m "${modo}" -- "${origem}" "${novo}" && mv -fT -- "${novo}" "${destino}"; }; then
            rm -f -- "${novo}"
            return 1
        fi
    fi
    _anotar_no_recibo arquivo "${destino}"
}

cria_conteudo() {
    local destino="$1" modo="$2" novo="$1.novo.$$"
    cria_pasta "${destino%/*}" || return 1
    if [[ "${DRY_RUN:-0}" -eq 1 ]]; then
        cat > /dev/null
    elif ! { cat > "${novo}" && chmod "${modo}" -- "${novo}" && mv -fT -- "${novo}" "${destino}"; }; then
        rm -f -- "${novo}"
        return 1
    fi
    _anotar_no_recibo arquivo "${destino}"
}

cria_link() {
    cria_pasta "${2%/*}" || return 1
    if [[ "${DRY_RUN:-0}" -ne 1 ]]; then
        ln -sfT -- "$1" "$2" || return 1
    fi
    _anotar_no_recibo link "$2"
}

anota_efeito() {
    if [[ "${DRY_RUN:-0}" -eq 1 ]] || existe_no_disco "$2"; then
        _anotar_no_recibo "$1" "$2"
    fi
}

anota_o_igual() { ! cmp -s "$1" "$2" || anota_efeito arquivo "$2"; }

anota_efeito_do_enable() {
    local fonte pasta="$1" alvo
    shift
    for fonte in "$@"; do
        while IFS= read -r alvo; do
            anota_efeito link "${pasta}/${alvo}.wants/${fonte##*/}"
        done < <(sed -n 's/^WantedBy=//p' "${fonte}" | tr -s ' ' '\n')
    done
}

o_que_o_filho_cria() {
    local marca raiz caminho tipo
    while IFS=$'\t' read -r marca raiz caminho tipo; do
        [[ "${marca}" != CRIA ]] || _anotar_no_recibo "${tipo}" "${caminho}"
    done < <(DRY_RUN=1 bash "$@" 2>/dev/null)
}

caminhos_por_raiz() {
    local raiz
    for raiz in "${RAIZES_DO_RECIBO[@]}"; do
        [[ -z "${_RECIBO_CONTAS["${raiz}"]:-}" ]] || printf '   %-12s %d\n' "${raiz}" "${_RECIBO_CONTAS["${raiz}"]}"
    done
}

fechar_o_recibo() {
    local tipo raiz caminho sha novo="${RECIBO_DO_INSTALL}.novo.$$"
    local -A vale=()
    [[ "${DRY_RUN:-0}" -ne 1 && -f "${RECIBO_DO_INSTALL}" ]] || return 0
    while IFS=$'\t' read -r tipo raiz caminho sha; do
        ! sha_vale "${sha}" || vale["${caminho}"]="${tipo}"$'\t'"${raiz}"$'\t'"${caminho}"$'\t'"${sha}"
    done < "${RECIBO_DO_INSTALL}"
    for caminho in "${!vale[@]}"; do
        if existe_no_disco "${caminho}"; then printf '%s\n' "${vale["${caminho}"]}"; fi
    done | LC_ALL=C sort -t $'\t' -k3,3 > "${novo}" \
        && mv -f -- "${novo}" "${RECIBO_DO_INSTALL}" || { rm -f -- "${novo}"; return 1; }
}
