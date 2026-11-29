#!/bin/bash
if [[ "${EUID}" -eq 0 ]]; then
    PATH=/usr/sbin:/usr/bin:/sbin:/bin
    export PATH
fi
set -u

ALVO_INSTALADO=/usr/local/lib/hefesto-dualsense4unix/hefesto_placa_acordada.sh

if [[ "${EUID}" -eq 0 ]]; then
    ESTADO=/run/hefesto-dualsense4unix/placa
    SYS=/sys
    NVSMI="nvidia-smi"
    DONO="${SUDO_UID:-0}"
    TETO_S=43200
else
    ESTADO="${HEFESTO_PLACA_ESTADO:-}"
    SYS="${HEFESTO_PLACA_SYS:-/sys}"
    NVSMI="${HEFESTO_PLACA_NVSMI:-nvidia-smi}"
    DONO="${HEFESTO_PLACA_SUDO_UID:-${EUID}}"
    TETO_S="${HEFESTO_PLACA_TETO_S:-43200}"
fi
[[ "${DONO}" =~ ^[0-9]{1,10}$ ]] || { printf '%s: uid de quem pediu inválido: %s\n' "${0##*/}" "${DONO}" >&2; exit 2; }
[[ "${TETO_S}" =~ ^[0-9]{1,9}$ ]] || { printf '%s: teto de idade inválido: %s\n' "${0##*/}" "${TETO_S}" >&2; exit 2; }

_erro() { printf '%s: %s\n' "${0##*/}" "$*" >&2; }
_recusar() { _erro "$*"; exit 2; }

_exige_estado() {
    [[ -n "${ESTADO}" ]] || { _erro "'$1' requer root"; exit 1; }
    mkdir -p "${ESTADO}/pedidos" 2>/dev/null || { _erro "não consegui criar ${ESTADO}"; exit 1; }
    chmod 700 "${ESTADO}" 2>/dev/null || true
}

_pid_do_stdin() {
    local linha=""
    IFS= read -r -t 5 linha || true
    [[ "${linha}" =~ ^[0-9]{1,9}$ ]] || _recusar "PID inválido no stdin: '${linha}'"
    PID="$((10#${linha}))"
}

_vivo() { [[ -d "/proc/$1" ]]; }

_inicio_do_processo() {
    local stat resto
    local -a campos
    stat="$(cat "/proc/$1/stat" 2>/dev/null)" || return 1
    resto="${stat##*) }"
    read -r -a campos <<<"${resto}"
    [[ "${campos[19]:-}" =~ ^[0-9]+$ ]] || return 1
    printf '%s\n' "${campos[19]}"
}

_uid_do_processo() {
    local chave uid _resto
    while read -r chave uid _resto; do
        [[ "${chave}" == "Uid:" ]] && { printf '%s\n' "${uid}"; return 0; }
    done <"/proc/$1/status" 2>/dev/null
    return 1
}

_pedido_vale() {
    local f="$1" pid="${1##*/}" gravado="" mtime idade
    _vivo "${pid}" || return 1
    mtime="$(stat -c %Y "${f}" 2>/dev/null)" || return 1
    idade="$(( $(date +%s) - mtime ))"
    (( idade <= TETO_S )) || return 1
    read -r gravado _ <"${f}" || true
    [[ -n "${gravado}" ]] || return 0
    [[ "$(_inicio_do_processo "${pid}")" == "${gravado}" ]]
}

_podar() {
    local f
    for f in "${ESTADO}"/pedidos/*; do
        [[ -e "${f}" ]] || continue
        _pedido_vale "${f}" || rm -f "${f}"
    done
}

_devolver_se_ninguem_pede() {
    _podar
    _ha_pedido && return 0
    [[ -e "${ESTADO}/acordada" ]] && _devolver_a_placa
    return 0
}

_tirar_o_pedido_de_quem_pediu() {
    local f="${ESTADO}/pedidos/$1" _inicio uid=""
    [[ -e "${f}" ]] || return 0
    read -r _inicio uid <"${f}" || true
    [[ -z "${uid}" || "${uid}" == "${DONO}" ]] && rm -f "${f}"
    return 0
}

_ha_pedido() {
    local f
    for f in "${ESTADO}"/pedidos/*; do
        [[ -e "${f}" ]] && return 0
    done
    return 1
}

_placas() {
    local c v
    for c in "${SYS}"/class/drm/card*; do
        [[ "${c##*/}" =~ ^card[0-9]+$ ]] || continue
        v="$(cat "${c}/device/vendor" 2>/dev/null)" || continue
        printf '%s\t%s\n' "${c}" "${v}"
    done
}

_dois_tercos() { printf '%s\n' "$(( $1 * 2 / 3 ))"; }

_acordar_nvidia() {
    command -v "${NVSMI}" >/dev/null 2>&1 || return 0
    local idx teto
    while IFS=', ' read -r idx teto; do
        [[ "${idx}" =~ ^[0-9]+$ && "${teto}" =~ ^[0-9]+$ ]] || continue
        "${NVSMI}" -i "${idx}" -lgc "$(_dois_tercos "${teto}"),${teto}" >/dev/null 2>&1 \
            && printf 'nvidia\t%s\n' "${idx}" >>"${ESTADO}/devolver"
    done < <("${NVSMI}" --query-gpu=index,clocks.max.graphics --format=csv,noheader,nounits 2>/dev/null)
}

_acordar_amd() {
    local arq="$1/device/power_dpm_force_performance_level" antes
    [[ -w "${arq}" ]] || return 0
    antes="$(cat "${arq}" 2>/dev/null)" || return 0
    [[ "${antes}" =~ ^[a-z_]+$ ]] || return 0
    printf 'high\n' >"${arq}" 2>/dev/null \
        && printf 'arquivo\t%s\t%s\n' "${arq}" "${antes}" >>"${ESTADO}/devolver"
}

_acordar_intel() {
    local c="$1" piso rp0 antes alvo
    for piso in "${c}/gt_min_freq_mhz" "${c}"/device/tile*/gt*/freq0/min_freq; do
        [[ -w "${piso}" ]] || continue
        rp0="${piso%min_freq_mhz}RP0_freq_mhz"
        [[ "${piso}" == */min_freq ]] && rp0="${piso%min_freq}rp0_freq"
        antes="$(cat "${piso}" 2>/dev/null)" || continue
        alvo="$(cat "${rp0}" 2>/dev/null)" || continue
        [[ "${antes}" =~ ^[0-9]+$ && "${alvo}" =~ ^[0-9]+$ ]] || continue
        alvo="$(_dois_tercos "${alvo}")"
        (( alvo > antes )) || continue
        printf '%s\n' "${alvo}" >"${piso}" 2>/dev/null \
            && printf 'arquivo\t%s\t%s\n' "${piso}" "${antes}" >>"${ESTADO}/devolver"
    done
}

_acordar_a_placa() {
    : >"${ESTADO}/devolver"
    local c v nvidia=0
    while IFS=$'\t' read -r c v; do
        case "${v}" in
            0x10de) nvidia=1 ;;
            0x1002) _acordar_amd "${c}" ;;
            0x8086) _acordar_intel "${c}" ;;
        esac
    done < <(_placas)
    [[ "${nvidia}" -eq 1 ]] && _acordar_nvidia
    : >"${ESTADO}/acordada"
}

_devolver_a_placa() {
    local tipo a b
    while IFS=$'\t' read -r tipo a b; do
        case "${tipo}" in
            nvidia) "${NVSMI}" -i "${a}" -rgc >/dev/null 2>&1 || true ;;
            arquivo)
                case "${a}" in
                    *..*) ;;
                    "${SYS}"/class/drm/card*) printf '%s\n' "${b}" >"${a}" 2>/dev/null || true ;;
                esac
                ;;
        esac
    done <"${ESTADO}/devolver"
    rm -f "${ESTADO}/devolver" "${ESTADO}/acordada"
}

verbo_acordar() {
    _exige_estado acordar
    _pid_do_stdin
    _vivo "${PID}" || _recusar "o processo ${PID} não existe"
    local uid inicio
    uid="$(_uid_do_processo "${PID}")" || _recusar "não li o dono do processo ${PID}"
    [[ "${uid}" == "${DONO}" ]] || _recusar "o processo ${PID} não é de quem pediu"
    inicio="$(_inicio_do_processo "${PID}")" || _recusar "não li o início do processo ${PID}"
    _podar
    printf '%s %s\n' "${inicio}" "${uid}" >"${ESTADO}/pedidos/${PID}"
    [[ -e "${ESTADO}/acordada" ]] || _acordar_a_placa
}

verbo_devolver() {
    _exige_estado devolver
    _pid_do_stdin
    _tirar_o_pedido_de_quem_pediu "${PID}"
    _devolver_se_ninguem_pede
}

verbo_estado() {
    _exige_estado estado
    _devolver_se_ninguem_pede
    if [[ -e "${ESTADO}/acordada" ]]; then printf 'acordada'; else printf 'livre'; fi
    local f
    for f in "${ESTADO}"/pedidos/*; do
        [[ -e "${f}" ]] && printf ' %s' "${f##*/}"
    done
    printf '\n'
}

verbo_regra_sudo() {
    local usuaria="${1:-}"
    [[ "${usuaria}" =~ ^[A-Za-z_][A-Za-z0-9._-]{0,31}$ ]] \
        || _recusar "nome de usuária inválido: '${usuaria}'"
    [[ "${usuaria}" != "ALL" ]] \
        || _recusar "'ALL' é palavra reservada do sudoers (concederia a TODO MUNDO), não um nome de usuária"
    cat <<FIM
# /etc/sudoers.d/49-hefesto-placa — gerado por
# ${ALVO_INSTALADO} regra-sudo ${usuaria}
#
# A placa de vídeo acordada enquanto um jogo vive. O sudo é do install e vale
# para o lançador. NÃO editar à mão: o install regrava.
#
# Caminho absoluto, os três verbos nomeados e NENHUM curinga: o PID do jogo
# entra pelo STDIN.
Cmnd_Alias HEFESTO_PLACA = \\
    ${ALVO_INSTALADO} acordar, \\
    ${ALVO_INSTALADO} devolver, \\
    ${ALVO_INSTALADO} estado
Defaults!HEFESTO_PLACA secure_path="/usr/sbin:/usr/bin:/sbin:/bin", env_reset
${usuaria} ALL=(root) NOPASSWD: HEFESTO_PLACA
FIM
}

case "${1:-}" in
    acordar) verbo_acordar ;;
    devolver) verbo_devolver ;;
    estado) verbo_estado ;;
    regra-sudo) verbo_regra_sudo "${2:-}" ;;
    *) _recusar "verbo desconhecido: '${1:-}' (acordar | devolver | estado | regra-sudo <usuária>)" ;;
esac
