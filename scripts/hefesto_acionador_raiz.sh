#!/bin/bash
if [[ "${EUID}" -eq 0 ]]; then
    _do_pacote=""
    while IFS= read -r -d : _pasta; do
        [[ "${_pasta}" == /* && -d "${_pasta}" && -O "${_pasta}" && ! -k "${_pasta}" ]] && _do_pacote+="${_pasta}:"
    done <<<"${HEFESTO_PATH_DO_PACOTE:-}:"
    PATH="${_do_pacote}/usr/sbin:/usr/bin:/sbin:/bin"
    export PATH
    unset _do_pacote _pasta
fi
set -u

if [[ "${EUID}" -eq 0 ]]; then
    PASTA=/var/lib/hefesto-dualsense4unix/acionadores
else
    PASTA="${HEFESTO_ACIONADOR_PASTA:-}"
fi
LISTA="${PASTA}/autorizados"
FORMA='^[0-9a-f]{4}:[0-9a-f]{4}:[0-9a-f]{8}$'
TECLAS='^[0-9]{1,3}(,[0-9]{1,3})*$'
MAXIMO=64
MAXIMO_DE_TECLAS=64
TECLA_MAXIMA=767
APRENDE_S=120

umask 022

_recusar() { printf '%s: %s\n' "${0##*/}" "$*" >&2; exit 2; }

declare -A TECLAS_DA CHAVE_APRENDE

_ler_a_lista() {
    local linha chave parte
    local -a partes
    [[ -f "${LISTA}" ]] || return 0
    while IFS= read -r linha; do
        read -r -a partes <<<"${linha}"
        chave="${partes[0]:-}"
        [[ "${chave}" =~ ${FORMA} ]] || continue
        TECLAS_DA["${chave}"]=""
        CHAVE_APRENDE["${chave}"]=""
        for parte in "${partes[@]:1}"; do
            if [[ "${parte}" =~ ${TECLAS} ]]; then
                TECLAS_DA["${chave}"]="${parte}"
            elif [[ "${parte}" =~ ^aprende=[0-9]{1,12}$ ]]; then
                CHAVE_APRENDE["${chave}"]="${parte#aprende=}"
            fi
        done
    done <"${LISTA}"
}

_unir_as_teclas() {
    printf '%s,%s\n' "$1" "$2" | tr ',' '\n' | grep -E '^[0-9]+$' | sort -nu \
        | head -n "${MAXIMO_DE_TECLAS}" | paste -sd, -
}

_gravar_a_lista() {
    local novo chave linha agora
    agora="$(date +%s)"
    if [[ -e "${PASTA}" && ( -L "${PASTA}" || ! -d "${PASTA}" ) ]]; then
        _recusar "${PASTA} não é uma pasta"
    fi
    mkdir -p "${PASTA}" && chmod 0755 "${PASTA}" || _recusar "não consegui criar ${PASTA}"
    if [[ -L "${LISTA}" || ( -e "${LISTA}" && ! -f "${LISTA}" ) ]]; then
        _recusar "${LISTA} não é um arquivo comum"
    fi
    novo="$(mktemp "${PASTA}/.autorizados.XXXXXX")" || _recusar "não consegui escrever em ${PASTA}"
    for chave in "${!TECLAS_DA[@]}"; do
        linha="${chave}"
        [[ -n "${TECLAS_DA[${chave}]}" ]] && linha+=" ${TECLAS_DA[${chave}]}"
        [[ -n "${CHAVE_APRENDE[${chave}]}" && "${CHAVE_APRENDE[${chave}]}" -gt "${agora}" ]] \
            && linha+=" aprende=${CHAVE_APRENDE[${chave}]}"
        printf '%s\n' "${linha}"
    done | sort | head -n "${MAXIMO}" >"${novo}"
    if ! chmod 0644 "${novo}" || ! mv -f "${novo}" "${LISTA}"; then
        rm -f "${novo}"
        _recusar "não consegui gravar ${LISTA}"
    fi
}

_autorizar() {
    local entrada="" chave resto tecla
    local -a teclas
    IFS= read -r -n 600 entrada
    read -r chave resto <<<"${entrada}"
    [[ "${chave}" =~ ${FORMA} ]] || _recusar "a chave do aparelho não tem a forma vvvv:pppp:hhhhhhhh"
    _ler_a_lista
    if [[ -z "${resto}" || "${resto}" == "aprender" ]]; then
        TECLAS_DA["${chave}"]="${TECLAS_DA[${chave}]:-}"
        CHAVE_APRENDE["${chave}"]="$(( $(date +%s) + APRENDE_S ))"
    else
        [[ "${resto}" =~ ${TECLAS} ]] || _recusar "as teclas chegam como códigos separados por vírgula"
        IFS=, read -r -a teclas <<<"${resto}"
        for tecla in "${teclas[@]}"; do
            (( 10#${tecla} <= TECLA_MAXIMA )) || _recusar "a tecla ${tecla} não existe"
        done
        TECLAS_DA["${chave}"]="$(_unir_as_teclas "${TECLAS_DA[${chave}]:-}" "${resto}")"
        CHAVE_APRENDE["${chave}"]="${CHAVE_APRENDE[${chave}]:-}"
    fi
    _gravar_a_lista
}

[[ -n "${PASTA}" ]] || _recusar "'${1:-}' requer root"
case "${1:-}" in
    autorizar) _autorizar ;;
    *) _recusar "uso: ${0##*/} autorizar (a chave do aparelho e, se houver, as teclas chegam pelo stdin)" ;;
esac
