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
set -euo pipefail

if [[ -n "${SUDO_UID:-}" || -n "${SUDO_USER:-}" ]]; then
    unset HEFESTO_SYS_BLUETOOTH HEFESTO_BT_LIB HEFESTO_MAQUINA_JSON HEFESTO_RADIO_TRAVA HEFESTO_RADIO_TRAVA_PRAZO_S \
        HEFESTO_BT_APELIDOS HEFESTO_LE_MARCAS HEFESTO_LE_APRENDIDOS HEFESTO_LE_SAIDAS
fi
SYS_BLUETOOTH="${HEFESTO_SYS_BLUETOOTH:-/sys/class/bluetooth}"
SYS_BLUETOOTH="${SYS_BLUETOOTH%/}"
LIB="${HEFESTO_BT_LIB:-/var/lib/bluetooth}"
LIB="${LIB%/}"
APELIDOS="${HEFESTO_BT_APELIDOS:-}"
if [[ -z "${APELIDOS}" && "${LIB}" == "/var/lib/bluetooth" ]]; then
    APELIDOS="/var/lib/hefesto-dualsense4unix/apelidos-do-adaptador.tsv"
fi

LOG_TAG=hefesto-bt-active
LOG_DEST="${HEFESTO_BT_LOG_DEST:-}"
_registrar() {
    case "${LOG_DEST}" in
        "")   logger -t "${LOG_TAG}" "$*" 2>/dev/null || true ;;
        none) : ;;
        *)    printf '%s %s: %s\n' "$(date -Is 2>/dev/null || true)" "${LOG_TAG}" "$*" \
                  2>/dev/null >>"${LOG_DEST}" || true ;;
    esac
}
log() { _registrar "$*"; [[ "${QUIET:-0}" -eq 1 ]] || printf '%s\n' "$*"; }

QUIET=0
MODO=tudo
SAIU=""
PORTA_DO_HID=""
HCI_DO_HID=""
ADAPTADOR_DO_HID=""
NASCEU=""
ALVO=""
case "${1:-}" in
    --quiet) QUIET=1 ;;
    --so-le)
        MODO=le
        QUIET=1
        if [[ "${2:-}" == "remove" && "${3:-}" =~ ^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$ ]]; then
            SAIU="${3^^}"
            if [[ "${DEVPATH:-}" =~ /([0-9]+-[0-9.]+):[0-9]+\.[0-9]+/bluetooth/(hci[0-9]+)/hci[0-9]+:[0-9]+/[^/]+$ ]] \
                || [[ "${4:-}" =~ ^([0-9]+-[0-9.]+)/(hci[0-9]+)$ ]]; then
                PORTA_DO_HID="${BASH_REMATCH[1]}"
                HCI_DO_HID="${BASH_REMATCH[2]}"
            fi
            for _fisico in "${@:4}" "${HID_PHYS:-}"; do
                if [[ "${_fisico}" =~ ^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$ && "${_fisico}" != 00:00:00:00:00:00 ]]; then
                    ADAPTADOR_DO_HID="${_fisico^^}"
                    break
                fi
            done
            unset _fisico
        elif [[ "${2:-}" == "nasceu" && "${3:-}" =~ ^hci[0-9]+$ ]]; then
            NASCEU="$3"
        fi
        ;;
    --devolver-le) MODO=devolver ;;
    --devolver-sniff)
        MODO=sniff
        ALVO="${2:-}"
        ;;
    --desaprender-le)
        MODO=desaprender
        ALVO="${2:-}"
        ALVO="${ALVO,,}"
        if [[ ! "${ALVO}" =~ ^([0-9a-f]{4}:[0-9a-f]{4}|tudo)$ ]]; then
            printf 'uso: bt_active_mode.sh --desaprender-le <vendor:product|tudo>\n' >&2
            exit 2
        fi
        ;;
    --estado-le) MODO=estado; QUIET=1; LOG_DEST=none ;;
esac

if [[ "${MODO}" != "estado" && "$(id -u)" -ne 0 ]]; then
    printf 'bt_active_mode.sh: requer root\n' >&2
    exit 1
fi

if [[ "${MODO}" == "le" && -n "${DEVPATH:-}" && -z "${HEFESTO_FORA_DO_UDEV:-}" ]] \
    && command -v systemd-run >/dev/null 2>&1; then
    if systemd-run --quiet --collect --no-block --setenv=HEFESTO_FORA_DO_UDEV=1 \
        ${HEFESTO_PATH_DO_PACOTE:+"--setenv=HEFESTO_PATH_DO_PACOTE=${HEFESTO_PATH_DO_PACOTE}"} \
        "${BASH:-/bin/bash}" "$(readlink -f -- "${BASH_SOURCE[0]}")" --so-le "${2:-}" "${3:-}" \
        ${PORTA_DO_HID:+"${PORTA_DO_HID}/${HCI_DO_HID}"} ${ADAPTADOR_DO_HID:+"${ADAPTADOR_DO_HID}"} >/dev/null 2>&1; then
        exit 0
    fi
fi

_bluez_de_pe() {
    command -v busctl >/dev/null 2>&1 || return 1
    busctl status org.bluez >/dev/null 2>&1
}

_adaptadores() {
    local p nome achou=0
    for p in "${SYS_BLUETOOTH}"/hci*; do
        [[ -e "${p}" ]] || continue
        nome="${p##*/}"
        [[ "${nome}" =~ ^hci[0-9]+$ ]] || continue
        printf '%s\n' "${nome}"
        achou=1
    done
    [[ "${achou}" -eq 1 ]] && return 0
    if _bluez_de_pe; then
        nome="$(busctl tree org.bluez --list 2>/dev/null \
            | grep -oE '/org/bluez/hci[0-9]+' | sed 's#.*/##' | sort -u || true)"
        if [[ -n "${nome}" ]]; then printf '%s\n' "${nome}"; return 0; fi
    fi
    if command -v btmgmt >/dev/null 2>&1; then
        nome="$(timeout 5 btmgmt info 2>/dev/null | grep -oE '^hci[0-9]+' | sort -u || true)"
        if [[ -n "${nome}" ]]; then printf '%s\n' "${nome}"; return 0; fi
    fi
    command -v hciconfig >/dev/null 2>&1 || return 0
    hciconfig 2>/dev/null | awk -F: '/^hci/{print $1}' || true
}

_macs_conectados() {
    local p mac saida="" achou=0
    if _bluez_de_pe; then
        while IFS= read -r p; do
            [[ -z "${p}" ]] && continue
            [[ "$(busctl get-property org.bluez "${p}" org.bluez.Device1 Connected 2>/dev/null \
                | tr -d '[:space:]')" == "btrue" ]] || continue
            mac="${p##*/dev_}"
            printf '%s\n' "${mac//_/:}"
            achou=1
        done <<<"$(busctl tree org.bluez --list 2>/dev/null \
            | grep -oE '/org/bluez/hci[0-9]+/dev_[0-9A-Fa-f_]+$' | sort -u || true)"
        [[ "${achou}" -eq 1 ]] && return 0
    fi
    if command -v btmgmt >/dev/null 2>&1; then
        saida="$(timeout 5 btmgmt con 2>/dev/null | grep -oE '([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}' || true)"
        if [[ -n "${saida}" ]]; then printf '%s\n' "${saida^^}"; return 0; fi
    fi
    command -v hcitool >/dev/null 2>&1 || return 0
    saida="$(hcitool con 2>/dev/null | grep -oE '([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}' || true)"
    [[ -n "${saida}" ]] && printf '%s\n' "${saida^^}"
    return 0
}

OUIS_LINHAGEM=("e0:f6:b5" "e4:17:d8")
NOMES_LINHAGEM=("pro controller" "nintendo")

OUIS_CLONE=("e4:17:d8")
OUIS_NINTENDO_VISTAS=("e0:f6:b5")
NOMES_PRO=("pro controller")

TETO_DE_BYTES=247

declare -A HCI_DE=()

_e_linhagem_nintendo() {
    local mac="${1,,}" nome="${2,,}" marca
    for marca in "${OUIS_LINHAGEM[@]}"; do
        [[ "${mac}" == "${marca}"* ]] && return 0
    done
    for marca in "${NOMES_LINHAGEM[@]}"; do
        [[ "${nome}" == *"${marca}"* ]] && return 0
    done
    return 1
}

_nome_do_controle() {
    local mac="${1^^}" alvo caminho nome
    alvo="dev_${mac//:/_}"
    if _bluez_de_pe; then
        caminho="$(busctl tree org.bluez --list 2>/dev/null \
            | grep -oE "/org/bluez/hci[0-9]+/${alvo}$" | head -1 || true)"
        if [[ -n "${caminho}" ]]; then
            nome="$(busctl get-property org.bluez "${caminho}" org.bluez.Device1 Name 2>/dev/null \
                | sed -E 's/^s "?//; s/"?$//' || true)"
            [[ -n "${nome}" ]] && { printf '%s\n' "${nome}"; return 0; }
        fi
    fi
    sed -n 's/^Name=//p' "${LIB}"/*/"${mac}"/info 2>/dev/null | head -1 || true
}

_e_pro_genuino() {
    local mac="${1,,}" nome="${2,,}" marca
    for marca in "${OUIS_CLONE[@]}"; do
        [[ "${mac}" == "${marca}"* ]] && return 1
    done
    for marca in "${OUIS_NINTENDO_VISTAS[@]}"; do
        [[ "${mac}" == "${marca}"* ]] && return 0
    done
    for marca in "${NOMES_PRO[@]}"; do
        [[ "${nome}" == *"${marca}"* ]] && return 0
    done
    return 1
}

_elo_sem_sniff() {
    local politica
    politica="$(hcitool lp "$1" 2>/dev/null || true)"
    [[ "${politica}" == *"policy settings"* && "${politica}" != *SNIFF* ]]
}

_e_dualsense() {
    local mac="${1^^}" caminho modalias=""
    if _bluez_de_pe; then
        caminho="$(busctl tree org.bluez --list 2>/dev/null \
            | grep -oE "/org/bluez/hci[0-9]+/dev_${mac//:/_}$" | head -1 || true)"
        [[ -n "${caminho}" ]] && modalias="$(busctl get-property org.bluez "${caminho}" \
            org.bluez.Device1 Modalias 2>/dev/null || true)"
    fi
    [[ "${modalias^^}" == *V054CP0CE6* || "${modalias^^}" == *V054CP0DF2* ]]
}

_prop_adaptador() {
    { busctl get-property org.bluez "/org/bluez/$1" org.bluez.Adapter1 "$2" --json=short 2>/dev/null | sed -nE 's/^.*"data":"(.*)"\}$/\1/p' | grep . \
        || busctl get-property org.bluez "/org/bluez/$1" org.bluez.Adapter1 "$2" 2>/dev/null | sed -E 's/^s "?//; s/"?$//'; } | grep -v '\\' || true
}

_hci_com_nintendo() {
    local caminho mac nome info dir end
    if _bluez_de_pe; then
        while IFS= read -r caminho; do
            [[ -n "${caminho}" ]] || continue
            mac="${caminho##*/dev_}"
            mac="${mac//_/:}"
            nome="$(busctl get-property org.bluez "${caminho}" org.bluez.Device1 Name 2>/dev/null \
                | sed -E 's/^s "?//; s/"?$//' || true)"
            _e_linhagem_nintendo "${mac}" "${nome}" || continue
            caminho="${caminho%/dev_*}"
            printf '%s\n' "${caminho##*/}"
        done <<<"$(busctl tree org.bluez --list 2>/dev/null \
            | grep -oE '/org/bluez/hci[0-9]+/dev_[0-9A-Fa-f_]+$' | sort -u || true)"
    fi
    while IFS= read -r info; do
        [[ -n "${info}" ]] || continue
        dir="${info%/info}"
        mac="${dir##*/}"
        nome="$(sed -n 's/^Name=//p' "${info}" 2>/dev/null | head -1 || true)"
        _e_linhagem_nintendo "${mac}" "${nome}" || continue
        end="${dir%/*}"
        end="${end##*/}"
        if [[ -n "${HCI_DE[${end^^}]:-}" ]]; then
            printf '%s\n' "${HCI_DE[${end^^}]}"
        fi
    done <<<"$(find "${LIB}" -mindepth 3 -maxdepth 3 -type f -name info 2>/dev/null || true)"
}

FIRMWARE_QUE_TRAVA_NA_BUSCA_LE=("33fa:0010")
OPCODES_DA_BUSCA_LE="0x2041|0x2042|0x200b|0x200c"
JANELA_DO_SINTOMA_S=60
VOLTA_SOZINHA_S=3
CONTROLE_ANTES_DA_SAIDA_S=30

MARCAS_LE="${HEFESTO_LE_MARCAS:-}"
if [[ -z "${MARCAS_LE}" && "${LIB}" == "/var/lib/bluetooth" ]]; then
    MARCAS_LE="/var/lib/hefesto-dualsense4unix/le-desligado"
fi
MARCAS_LE="${MARCAS_LE%/}"
APRENDIDOS="${HEFESTO_LE_APRENDIDOS:-}"
if [[ -z "${APRENDIDOS}" && "${LIB}" == "/var/lib/bluetooth" ]]; then
    APRENDIDOS="/var/lib/hefesto-dualsense4unix/trava-na-busca-le.tsv"
fi
SAIDAS="${HEFESTO_LE_SAIDAS:-}"
if [[ -z "${SAIDAS}" && "${LIB}" == "/var/lib/bluetooth" ]]; then
    SAIDAS="/run/hefesto-dualsense4unix/controle-saiu-da-porta.tsv"
fi

_btmgmt() {
    timeout 5 btmgmt "$@" </dev/null 2>/dev/null || true
}

_usb_do_adaptador() {
    local modalias
    modalias="$(cat "${SYS_BLUETOOTH}/$1/device/modalias" 2>/dev/null || true)"
    [[ "${modalias,,}" =~ ^usb:v([0-9a-f]{4})p([0-9a-f]{4}) ]] || return 1
    printf '%s:%s\n' "${BASH_REMATCH[1]}" "${BASH_REMATCH[2]}"
}

_linhas_da_lista() {
    local id linhas=""
    if [[ -n "${APRENDIDOS}" ]]; then
        [[ ! -e "${APRENDIDOS%/*}" || -x "${APRENDIDOS%/*}" ]] || return 1
        if [[ -f "${APRENDIDOS}" && ! -L "${APRENDIDOS}" ]]; then
            [[ -r "${APRENDIDOS}" ]] || return 1
            linhas="$(awk -F'\t' '$1 ~ /^[0-9a-f][0-9a-f][0-9a-f][0-9a-f]:[0-9a-f][0-9a-f][0-9a-f][0-9a-f]$/ &&
                $2 != "semente" && !visto[$1]++ { print $1 "\t" $2 }' "${APRENDIDOS}" 2>/dev/null || true)"
        fi
    fi
    for id in "${FIRMWARE_QUE_TRAVA_NA_BUSCA_LE[@]}"; do
        id="${id,,}"
        awk -F'\t' -v id="${id}" '$1 == id { achou = 1 } END { exit achou }' <<<"${linhas}" \
            && printf '%s\tsemente\n' "${id}"
    done
    [[ -z "${linhas}" ]] || printf '%s\n' "${linhas}"
}

_lista_dos_que_travam() {
    _linhas_da_lista | awk -F'\t' '$2 !~ /^desaprendido/'
}

_firmware_que_trava() {
    local usb
    usb="$(_usb_do_adaptador "$1")" || return 1
    _lista_dos_que_travam | awk -F'\t' -v usb="${usb}" '$1 == usb { achou = 1 } END { exit !achou }'
}

_regravar_a_lista() {
    local novo
    [[ -n "${APRENDIDOS}" && ! -L "${APRENDIDOS}" ]] || return 1
    [[ -d "${APRENDIDOS%/*}" ]] || install -d -m 0755 "${APRENDIDOS%/*}" 2>/dev/null || return 1
    novo="${APRENDIDOS}.novo"
    [[ ! -L "${novo}" ]] || return 1
    awk -F'\t' '$2 != "semente"' > "${novo}" 2>/dev/null || return 1
    chmod 644 "${novo}" 2>/dev/null || true
    mv -f -- "${novo}" "${APRENDIDOS}" 2>/dev/null
}

_agora() {
    local agora
    agora="$(date +%s.%N 2>/dev/null || true)"
    [[ "${agora}" =~ ^[0-9]+(\.[0-9]+)?$ ]] || agora="$(date +%s)"
    printf '%s\n' "${agora}"
}

_diario_do_kernel() {
    local subida
    if command -v journalctl >/dev/null 2>&1 \
        && timeout 5 journalctl -k -q --no-pager -o short-unix --since "-${JANELA_DO_SINTOMA_S}s" </dev/null 2>/dev/null; then
        return 0
    fi
    command -v dmesg >/dev/null 2>&1 || return 0
    subida="$(cut -d' ' -f1 /proc/uptime 2>/dev/null || true)"
    [[ "${subida}" =~ ^[0-9]+(\.[0-9]+)?$ ]] || return 0
    timeout 5 dmesg 2>/dev/null | LC_ALL=C awk -v subida="${subida}" -v agora="$(_agora)" -v janela="${JANELA_DO_SINTOMA_S}" '
        {
            t = $0; sub(/^\[ */, "", t); sub(/\].*/, "", t)
            if (t + 0 < subida - janela) next
            resto = $0; sub(/^\[[^]]*\] ?/, "", resto)
            printf "%.6f %s\n", agora - subida + t, resto
        }' || true
}

_saidas_de_controle() {
    [[ -n "${SAIDAS}" && -f "${SAIDAS}" && ! -L "${SAIDAS}" ]] || return 0
    awk -F'\t' -v porta="$1" -v end="${2:-}" '$2 == porta || (end != "" && toupper($3) == end) { printf "%s ", $1 }' \
        "${SAIDAS}" 2>/dev/null || true
}

_endereco_do_adaptador() {
    local end=""
    command -v btmgmt >/dev/null 2>&1 && end="$(_btmgmt --index "${1#hci}" info \
        | sed -nE 's/^[[:space:]]*addr (([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}).*/\1/p' | head -1)"
    if [[ -z "${end}" || "${end}" == 00:00:00:00:00:00 ]] && _bluez_de_pe; then
        end="$(_prop_adaptador "$1" Address)"
    fi
    [[ "${end}" =~ ^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$ && "${end}" != 00:00:00:00:00:00 ]] && printf '%s\n' "${end^^}"
    return 0
}

_anotar_a_saida_do_controle() {
    local info adaptador="${ADAPTADOR_DO_HID}" do_bond="" bonds=0 agora novo
    [[ -n "${SAIDAS}" && -n "${SAIU}" ]] || return 0
    for info in "${LIB}"/*/"${SAIU}"/info; do
        [[ -f "${info}" ]] || continue
        info="${info%/*/info}"
        [[ -n "${do_bond}" ]] || do_bond="${info##*/}"
        bonds=$((bonds + 1))
    done
    [[ -n "${adaptador}" || "${bonds}" -ne 1 ]] || adaptador="${do_bond^^}"
    [[ -n "${PORTA_DO_HID}" || -n "${adaptador}" ]] || return 0
    _e_controle_classico "${HCI_DO_HID}" "${SAIU}" "${adaptador:-${do_bond}}" || return 0
    [[ ! -L "${SAIDAS}" ]] || return 0
    [[ -d "${SAIDAS%/*}" ]] || install -d -m 0755 "${SAIDAS%/*}" 2>/dev/null || return 0
    novo="${SAIDAS}.novo"
    [[ ! -L "${novo}" ]] || return 0
    agora="$(_agora)"
    { awk -F'\t' -v agora="${agora}" -v prazo="${JANELA_DO_SINTOMA_S}" \
        '$1 + 0 >= agora - 2 * prazo && $1 + 0 <= agora' "${SAIDAS}" 2>/dev/null | tail -n 63
      printf '%s\t%s\t%s\n' "${agora}" "${PORTA_DO_HID:--}" "${adaptador:--}"; } > "${novo}" 2>/dev/null || return 0
    chmod 644 "${novo}" 2>/dev/null || true
    mv -f -- "${novo}" "${SAIDAS}" 2>/dev/null || true
    return 0
}

_o_que_o_kernel_diz() {
    _diario_do_kernel | LC_ALL=C awk -v hci="$1" -v porta="$2" -v saidas="$3" -v opcodes="${OPCODES_DA_BUSCA_LE}" \
        -v janela="${JANELA_DO_SINTOMA_S}" -v sozinha="${VOLTA_SOZINHA_S}" -v antes="${CONTROLE_ANTES_DA_SAIDA_S}" '
        {
            t = ($1 ~ /^[0-9]+(\.[0-9]+)?$/) ? $1 + 0 : -1
            linha = tolower($0)
            if (linha ~ /(^|[^0-9a-z])hci[0-9]+: (command( 0x[0-9a-f]+)? tx timeout|opcode 0x[0-9a-f]+ failed: -110)/) {
                if (linha !~ ("(^|[^0-9a-z])" hci ": ")) next
                if (linha ~ ("(^|[^0-9a-z])" hci ": (command( (" opcodes "))? tx timeout|opcode (" opcodes ") failed: -110)")) busca = 1
                else outro_comando = 1
                next
            }
            if (index($0, "usb " porta ": USB disconnect")) { saiu = 1; t_saiu = t; voltou = 0; next }
            if (saiu && !voltou && index(linha, "usb " porta ": new ")) { voltou = 1; t_voltou = t }
        }
        END {
            if (outro_comando && !busca) { print "o timeout foi de outro comando, não da busca LE"; exit }
            if (!saiu) { print "a porta " porta " não saiu do USB nos últimos " janela " s"; exit }
            if (!voltou) { print "a porta " porta " saiu do USB e o diário não mostra a volta"; exit }
            if (t_saiu < 0 || t_voltou < 0) { print "o diário do kernel veio sem a hora"; exit }
            demora = t_voltou - t_saiu
            if (demora > sozinha) {
                printf "a porta %s saiu do USB e voltou em %.1f s: foi tirada e posta, não se reiniciou sozinha\n", porta, demora
                exit
            }
            n = split(saidas, marca, " ")
            for (i = 1; i <= n; i++) if (marca[i] + 0 >= t_saiu - antes) controle = 1
            if (!controle) {
                printf "a porta %s se reiniciou sozinha em %.1f s sem controle clássico no adaptador\n", porta, demora
                exit
            }
            printf "travou\tse reiniciou sozinho na porta %s em %.1f s com um controle clássico nele, %s\n", porta, demora,
                (busca ? "depois do timeout da busca LE" : "sem timeout de comando no diário")
        }'
}

_aprender_pelo_sintoma() {
    local hci="$1" usb porta veredito tentativa endereco=""
    if ! usb="$(_usb_do_adaptador "${hci}")"; then
        log "nasceu ${hci}: não aprendi, não é adaptador USB"
        return 0
    fi
    if _firmware_que_trava "${hci}"; then
        log "nasceu ${hci} (USB ${usb}): já está na lista dos que travam na busca LE"
        return 0
    fi
    porta="$(readlink -f -- "${SYS_BLUETOOTH}/${hci}/device" 2>/dev/null || true)"
    porta="${porta##*/}"
    porta="${porta%%:*}"
    if [[ ! "${porta}" =~ ^[0-9]+-[0-9.]+$ ]]; then
        log "nasceu ${hci} (USB ${usb}): não aprendi, sem a porta USB no sysfs"
        return 0
    fi
    for tentativa in 1 2 3 4 5 6; do
        [[ -n "${endereco}" ]] || endereco="$(_endereco_do_adaptador "${hci}")"
        veredito="$(_o_que_o_kernel_diz "${hci}" "${porta}" "$(_saidas_de_controle "${porta}" "${endereco}")")" \
            || veredito=""
        [[ "${veredito}" == *"sem controle clássico"* && "${tentativa}" -lt 6 ]] || break
        [[ "${tentativa}" -lt 3 || -z "${endereco}" ]] || break
        sleep 1
    done
    if [[ "${veredito}" != travou$'\t'* ]]; then
        log "nasceu ${hci} (USB ${usb}, porta ${porta}): não aprendi, ${veredito:-o diário do kernel não se leu}"
        return 0
    fi
    veredito="${veredito#travou$'\t'}"
    if ! { _linhas_da_lista | awk -F'\t' -v usb="${usb}" '$1 != usb'
        printf '%s\taprendido em %s\n' "${usb}" "$(date +%F 2>/dev/null || true)"; } | _regravar_a_lista; then
        log "NÃO aprendi o adaptador USB ${usb} (${hci}): ${veredito}, mas não há onde guardar"
        return 0
    fi
    log "aprendi: o adaptador USB ${usb} (${hci}) ${veredito}; com um controle nele, fica sem LE"
}

_desaprender() {
    local quando
    quando="desaprendido em $(date +%F 2>/dev/null || true)"
    if [[ "$1" == tudo ]]; then
        _linhas_da_lista | awk -F'\t' -v q="${quando}" '{ print $1 "\t" ($2 ~ /^desaprendido/ ? $2 : q) }' \
            | _regravar_a_lista || { log "NÃO desaprendi: sem onde guardar a lista"; return 1; }
        log "desaprendi todos os adaptadores que travam na busca LE: o LE deles volta ao que era"
        return 0
    fi
    if ! { _linhas_da_lista | awk -F'\t' -v usb="$1" '$1 != usb'; printf '%s\t%s\n' "$1" "${quando}"; } \
        | _regravar_a_lista; then
        log "NÃO desaprendi o adaptador USB $1: sem onde guardar a lista"
        return 1
    fi
    log "desaprendi o adaptador USB $1: o LE dele volta ao que era"
}

_classe_do_aparelho() {
    local hci="$1" mac="$2" adaptador="$3" classe=""
    if _bluez_de_pe; then
        classe="$(busctl get-property org.bluez "/org/bluez/${hci}/dev_${mac//:/_}" org.bluez.Device1 Class \
            2>/dev/null | awk '{print $NF}' || true)"
    fi
    if [[ ! "${classe}" =~ ^[0-9]+$ ]]; then
        classe="$(sed -n 's/^Class=//p' "${LIB}/${adaptador}/${mac}/info" 2>/dev/null | head -1 || true)"
    fi
    [[ "${classe}" =~ ^(0x[0-9A-Fa-f]+|[0-9]+)$ ]] && printf '%d\n' "${classe}"
    return 0
}

_e_controle_classico() {
    local classe
    classe="$(_classe_do_aparelho "$@")"
    [[ -n "${classe}" ]] || return 1
    (( ((classe >> 8) & 0x1f) == 5 && (classe & 0xc0) == 0 )) || return 1
    (( ((classe >> 2) & 0xf) == 1 || ((classe >> 2) & 0xf) == 2 ))
}

_le_do_adaptador() {
    local info
    info="$(_btmgmt --index "${1#hci}" info)"
    LE_END="$(sed -nE 's/^[[:space:]]*addr (([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}).*/\1/p' <<<"${info}" | head -1)"
    LE_END="${LE_END^^}"
    LE_AJUSTES="$(sed -nE 's/^[[:space:]]*current settings:[[:space:]]*//p' <<<"${info}" | head -1)"
    LE_LIGADO=0
    [[ " ${LE_AJUSTES} " == *" le "* ]] && LE_LIGADO=1
    [[ -n "${LE_END}" && -n "${LE_AJUSTES}" ]]
}

_ha_marca_de_le() {
    [[ -n "${MARCAS_LE}" && -d "${MARCAS_LE}" && ! -L "${MARCAS_LE}" ]] || return 1
    compgen -G "${MARCAS_LE}/[0-9A-F]*" >/dev/null
}

_le_conciliar() {
    local hci n marca mac tipo controles le_alheio trava fragil=0 deste
    command -v btmgmt >/dev/null 2>&1 || return 0
    for hci in "${ADAPTADORES[@]}"; do
        _firmware_que_trava "${hci}" && fragil=1
    done
    _ha_marca_de_le && fragil=1
    [[ "${fragil}" -eq 1 ]] || return 0
    if [[ -n "${MARCAS_LE}" && ! -L "${MARCAS_LE}" ]] && command -v flock >/dev/null 2>&1 \
        && install -d -m 700 "${MARCAS_LE}" 2>/dev/null; then
        if exec {trava}>>"${MARCAS_LE}/.trava"; then
            flock -w 10 "${trava}" || true
        fi
    fi
    for hci in "${ADAPTADORES[@]}"; do
        deste=0
        _firmware_que_trava "${hci}" && deste=1
        [[ "${deste}" -eq 1 ]] || _ha_marca_de_le || continue
        n="${hci#hci}"
        if ! _le_do_adaptador "${hci}"; then
            [[ "${deste}" -eq 1 ]] && log "NÃO li o estado do LE de ${hci} (firmware que trava na busca LE) — a vigia tenta de novo"
            continue
        fi
        marca=""
        [[ -n "${MARCAS_LE}" ]] && marca="${MARCAS_LE}/${LE_END//:/}"
        controles=0
        le_alheio=0
        [[ "${deste}" -eq 1 ]] && while read -r mac _ tipo; do
            [[ "${mac}" =~ ^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$ ]] || continue
            mac="${mac^^}"
            if [[ "${tipo}" == LE* ]]; then
                le_alheio=1
            elif [[ "${tipo}" == BR/EDR* && "${mac}" != "${SAIU}" ]] \
                && _e_controle_classico "${hci}" "${mac}" "${LE_END}"; then
                controles=$((controles + 1))
            fi
        done <<<"$(_btmgmt --index "${n}" con)"
        if [[ "${controles}" -gt 0 ]]; then
            [[ "${LE_LIGADO}" -eq 1 ]] || continue
            if [[ "${le_alheio}" -eq 1 ]]; then
                [[ "${MODO}" == le ]] && log "NÃO desliguei o LE de ${hci} com controle ligado nele: há um aparelho LE ligado no mesmo adaptador e desligar o LE o derrubaria; a busca de outro programa ainda pode derrubar o controle"
                continue
            fi
            if [[ -z "${marca}" || -L "${MARCAS_LE}" || -L "${marca}" ]] \
                || ! install -d -m 700 "${MARCAS_LE}" 2>/dev/null; then
                log "NÃO desliguei o LE de ${hci}: sem onde guardar a marca para devolvê-lo depois"
                continue
            fi
            _btmgmt --index "${n}" le off >/dev/null
            if _le_do_adaptador "${hci}" && [[ "${LE_LIGADO}" -eq 0 ]]; then
                : > "${marca}"
                log "LE de ${hci} desligado enquanto um controle estiver nele: o firmware dele trava na busca LE de qualquer programa e derruba o adaptador"
            else
                log "falha ao desligar o LE de ${hci} — a vigia tenta de novo"
            fi
        elif [[ -n "${marca}" && -e "${marca}" && ! -L "${marca}" ]]; then
            if [[ "${LE_LIGADO}" -eq 0 ]]; then
                _btmgmt --index "${n}" le on >/dev/null
                if ! _le_do_adaptador "${hci}" || [[ "${LE_LIGADO}" -eq 0 ]]; then
                    log "falha ao religar o LE de ${hci} — a vigia tenta de novo"
                    continue
                fi
                if [[ "${deste}" -eq 1 ]]; then
                    log "LE de ${hci} religado: nenhum controle ligado nele"
                else
                    log "LE de ${hci} devolvido: o adaptador saiu da lista dos que travam na busca LE"
                fi
            fi
            rm -f -- "${marca}"
        fi
    done
}

_le_devolver() {
    local hci marca
    [[ -n "${MARCAS_LE}" && -d "${MARCAS_LE}" && ! -L "${MARCAS_LE}" ]] || return 0
    if command -v btmgmt >/dev/null 2>&1; then
        for hci in "${ADAPTADORES[@]}"; do
            _le_do_adaptador "${hci}" || continue
            marca="${MARCAS_LE}/${LE_END//:/}"
            [[ -e "${marca}" && ! -L "${marca}" ]] || continue
            [[ "${LE_LIGADO}" -eq 1 ]] || _btmgmt --index "${hci#hci}" le on >/dev/null
            log "LE de ${hci} devolvido"
        done
    fi
    rm -f -- "${MARCAS_LE}"/* "${MARCAS_LE}/.trava" 2>/dev/null || true
    rmdir -- "${MARCAS_LE}" 2>/dev/null || true
}

_le_estado() {
    local hci lista
    if ! lista="$(_lista_dos_que_travam | awk -F'\t' '{ printf "%s%s (%s)", (NR > 1 ? ", " : ""), $1, $2 }')"; then
        printf 'adaptadores que travam na busca LE: a lista não se leu sem root; veja com: sudo bash %s --estado-le\n' \
            "$(readlink -f -- "${BASH_SOURCE[0]}")"
        return 0
    fi
    printf 'adaptadores que travam na busca LE: %s; desaprender: sudo bash %s --desaprender-le <vendor:product>\n' \
        "${lista:-nenhum}" "$(readlink -f -- "${BASH_SOURCE[0]}")"
    for hci in "${ADAPTADORES[@]}"; do
        _firmware_que_trava "${hci}" || continue
        if ! command -v btmgmt >/dev/null 2>&1 || ! _le_do_adaptador "${hci}"; then
            printf '%s tem o firmware que trava na busca LE; o estado do LE não se leu\n' "${hci}"
        elif [[ "${LE_LIGADO}" -eq 1 ]]; then
            printf '%s tem o firmware que trava na busca LE: LE ligado (sai quando um controle entra nele)\n' "${hci}"
        else
            printf '%s tem o firmware que trava na busca LE: LE desligado (a busca LE de outro programa não o derruba)\n' "${hci}"
        fi
    done
}

_modos_do_adaptador() {
    local ditos par modos=""
    ditos="$(hciconfig "$1" features 2>/dev/null || true)"
    [[ "${ditos}" == *"<"* ]] || { printf 'rswitch,sniff'; return 0; }
    for par in "role switch:rswitch" "hold mode:hold" "sniff mode:sniff" "park state:park"; do
        [[ "${ditos}" == *"<${par%:*}>"* ]] && modos="${modos:+${modos},}${par#*:}"
    done
    printf '%s' "${modos}"
}

_tem_sniff() { [[ "$(hciconfig "$1" lp 2>/dev/null || true)" == *SNIFF* ]]; }

_devolver_o_sniff() {
    local hci="$1" modos
    _tem_sniff "${hci}" && return 0
    modos="$(_modos_do_adaptador "${hci}")"
    if [[ ",${modos}," != *,sniff,* ]]; then
        log "o adaptador ${hci} diz não ter o modo SNIFF — nada a devolver"
        return 0
    fi
    hciconfig "${hci}" lp "${modos}" >/dev/null 2>&1 || true
    if _tem_sniff "${hci}"; then
        log "link policy default de ${hci} com o SNIFF (pedido: ${modos}; o clone 8BitDo precisa dele para probar)"
    else
        log "falha ao devolver o SNIFF ao default de ${hci} (adaptador não pronto?)"
    fi
}

if [[ "${MODO}" == desaprender ]]; then
    _desaprender "${ALVO}" || exit 1
fi
[[ "${MODO}" != le ]] || _anotar_a_saida_do_controle
[[ "${MODO}" != devolver || -z "${SAIDAS}" ]] || rm -f -- "${SAIDAS}" "${SAIDAS}.novo" 2>/dev/null || true
mapfile -t ADAPTADORES < <(_adaptadores)
[[ "${#ADAPTADORES[@]}" -eq 0 ]] && { log "nenhum adaptador HCI — nada a fazer"; exit 0; }

case "${MODO}" in
    estado) _le_estado; exit 0 ;;
    devolver) _le_devolver; exit 0 ;;
    le)
        [[ -n "${NASCEU}" ]] && _aprender_pelo_sintoma "${NASCEU}"
        _le_conciliar
        exit 0
        ;;
    desaprender) _le_conciliar; exit 0 ;;
    sniff)
        for HCI in "${ADAPTADORES[@]}"; do
            [[ -n "${ALVO}" && "${ALVO}" != "${HCI}" ]] || _devolver_o_sniff "${HCI}"
        done
        exit 0
        ;;
esac

if _bluez_de_pe; then
    for HCI in "${ADAPTADORES[@]}"; do
        END="$(_prop_adaptador "${HCI}" Address)"
        [[ -n "${END}" ]] && HCI_DE["${END^^}"]="${HCI}"
    done
    mapfile -t COM_NINTENDO < <(_hci_com_nintendo | sort -u)
    TRAVA_DO_RADIO="${HEFESTO_RADIO_TRAVA:-}"
    if [[ -z "${TRAVA_DO_RADIO}" && -z "${HEFESTO_SYS_BLUETOOTH:-}" \
        && -z "${HEFESTO_BT_LIB:-}" ]]; then
        TRAVA_DO_RADIO="/run/hefesto-dualsense4unix/radio.lock"
    fi
    PRAZO_DA_TRAVA_S="${HEFESTO_RADIO_TRAVA_PRAZO_S:-5}"
    [[ "${PRAZO_DA_TRAVA_S}" =~ ^[0-9]+$ ]] || PRAZO_DA_TRAVA_S=5
    TRAVA_FD=""
    TRAVA_E_MINHA=0
    _na_trava() {
        local fd alvo
        [[ -n "${TRAVA_FD}" || -z "${TRAVA_DO_RADIO}" ]] && return 0
        [[ -d "${TRAVA_DO_RADIO%/*}" ]] || return 0
        if [[ -L "${TRAVA_DO_RADIO}" ]]; then
            log "recusando a trava do rádio: ${TRAVA_DO_RADIO} é link simbólico; sigo sem a trava"
            return 0
        fi
        for fd in "/proc/$$/fd/"*; do
            alvo="$(readlink -- "${fd}" 2>/dev/null || true)"
            [[ "${alvo}" == "${TRAVA_DO_RADIO}" ]] || continue
            if flock -n "${fd##*/}" 2>/dev/null; then
                TRAVA_FD="${fd##*/}"
                return 0
            fi
        done
        if ! exec {TRAVA_FD}<>"${TRAVA_DO_RADIO}"; then
            TRAVA_FD=""
            return 0
        fi
        if ! flock -w "${PRAZO_DA_TRAVA_S}" "${TRAVA_FD}"; then
            exec {TRAVA_FD}>&-
            TRAVA_FD=""
            return 1
        fi
        TRAVA_E_MINHA=1
        printf 'bt-active-mode %s\n' "$$" 1>&"${TRAVA_FD}" 2>/dev/null || true
        return 0
    }
    declare -A NOME_DO_ADAPTADOR=()
    _apelido_anotado() {
        [[ -n "${APELIDOS}" && -f "${APELIDOS}" && ! -L "${APELIDOS}" ]] || return 0
        awk -F'\t' -v chave="$1" '$1 == chave { print $2 "\t" $3; exit }' "${APELIDOS}" 2>/dev/null || true
    }
    _apelido_anotar() {
        local chave="$1" antes="$2" depois="$3" novo
        [[ -n "${APELIDOS}" && ! -L "${APELIDOS}" ]] || return 0
        if [[ "${antes}${depois}" == *$'\t'* || "${antes}${depois}" == *$'\n'* ]]; then
            return 0
        fi
        [[ -d "${APELIDOS%/*}" ]] || install -d -m 0755 "${APELIDOS%/*}" 2>/dev/null || return 0
        novo="${APELIDOS}.novo"
        {
            if [[ -f "${APELIDOS}" ]]; then
                awk -F'\t' -v chave="${chave}" '$1 != chave' "${APELIDOS}" 2>/dev/null || true
            fi
            if [[ -n "${depois}" ]]; then
                printf '%s\t%s\t%s\n' "${chave}" "${antes}" "${depois}"
            fi
        } > "${novo}" 2>/dev/null || return 0
        chmod 600 "${novo}" 2>/dev/null || true
        mv -f -- "${novo}" "${APELIDOS}" 2>/dev/null || true
    }
    _uid_da_sessao_ativa() {
        local assento sid uid uids=()
        command -v loginctl >/dev/null 2>&1 || return 0
        while read -r assento _; do
            [[ "${assento}" =~ ^[A-Za-z0-9_-]+$ ]] || continue
            sid="$(timeout 5 loginctl show-seat "${assento}" -p ActiveSession --value 2>/dev/null || true)"
            [[ "${sid}" =~ ^[A-Za-z0-9_-]+$ ]] || continue
            uid="$(timeout 5 loginctl show-session "${sid}" -p User --value 2>/dev/null || true)"
            [[ "${uid}" =~ ^[0-9]+$ ]] || continue
            [[ " ${uids[*]-} " == *" ${uid} "* ]] || uids+=("${uid}")
        done < <(timeout 5 loginctl list-seats --no-legend 2>/dev/null || true)
        [[ "${#uids[@]}" -eq 1 ]] && printf '%s\n' "${uids[0]}"
        return 0
    }
    _maquina_json() {
        local nome uid casa arquivo ativo da_sessao="" achados=()
        if [[ -n "${HEFESTO_MAQUINA_JSON:-}" ]]; then
            printf ':%s\n' "${HEFESTO_MAQUINA_JSON}"
            return 0
        fi
        [[ -n "${HEFESTO_SYS_BLUETOOTH:-}" || -n "${HEFESTO_BT_LIB:-}" ]] && return 0
        ativo="$(_uid_da_sessao_ativa)"
        while IFS=: read -r nome _ uid _ _ casa _; do
            [[ "${uid}" =~ ^[0-9]+$ ]] || continue
            (( uid >= 1000 && uid < 60000 )) || continue
            arquivo="${casa}/.config/hefesto-dualsense4unix/maquina.json"
            [[ -f "${arquivo}" && ! -L "${arquivo}" ]] || continue
            achados+=("${uid}:${arquivo}")
            [[ "${uid}" == "${ativo}" ]] && da_sessao="${uid}:${arquivo}"
        done < <(getent passwd 2>/dev/null || cat /etc/passwd 2>/dev/null || true)
        if [[ -n "${da_sessao}" ]]; then
            printf '%s\n' "${da_sessao}"
        elif [[ "${#achados[@]}" -eq 1 ]]; then
            printf '%s\n' "${achados[0]}"
        fi
        return 0
    }
    _ler_os_nomes_dos_adaptadores() {
        local alvo dono arquivo chave nome
        alvo="$(_maquina_json)"
        [[ -n "${alvo}" ]] || return 0
        command -v python3 >/dev/null 2>&1 || return 0
        dono="${alvo%%:*}"
        arquivo="${alvo#*:}"
        while IFS=$'\t' read -r chave nome; do
            if [[ -n "${chave}" && -n "${nome}" ]]; then
                NOME_DO_ADAPTADOR["${chave}"]="${nome}"
            fi
        done < <(python3 -I -c '
import json, os, stat, sys
arquivo, dono = sys.argv[1], sys.argv[2]
try:
    fd = os.open(arquivo, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
except OSError:
    sys.exit(0)
with os.fdopen(fd, "rb") as fh:
    info = os.fstat(fh.fileno())
    if not stat.S_ISREG(info.st_mode) or info.st_size > 1 << 20:
        sys.exit(0)
    if dono and str(info.st_uid) != dono:
        sys.exit(0)
    try:
        doc = json.loads(fh.read().decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        sys.exit(0)
if not isinstance(doc, dict) or doc.get("version", 1) != 1:
    sys.exit(0)
adaptadores = doc.get("adaptadores")
for chave, dele in sorted(adaptadores.items() if isinstance(adaptadores, dict) else ()):
    nome = dele.get("nome") if isinstance(dele, dict) else None
    if not isinstance(nome, str) or not isinstance(chave, str):
        continue
    nome = nome.strip()
    if nome and len(nome) <= 60 and nome.isprintable() and len(chave) == 12 and chave.isalnum():
        print(chave.lower() + "\t" + nome)
' "${arquivo}" "${dono}" 2>/dev/null || true)
    }
    _devolver_o_prefixo() {
        local hci="$1" chave="$2" anotado antes depois atual
        [[ -n "${chave}" ]] || return 0
        anotado="$(_apelido_anotado "${chave}")"
        [[ -n "${anotado}" ]] || return 0
        antes="${anotado%%$'\t'*}"
        depois="${anotado#*$'\t'}"
        atual="$(_prop_adaptador "${hci}" Alias)"
        if [[ "${atual}" != "${depois}" ]]; then
            _apelido_anotar "${chave}" "" ""
            log "o apelido de ${hci} mudou depois do prefixo do Hefesto ('${atual}') — fica como quem usa deixou"
            return 0
        fi
        if ! _na_trava; then
            log "NÃO devolvi o apelido de ${hci}: outro motor segura a trava do rádio há mais de ${PRAZO_DA_TRAVA_S} s — o watchdog re-tenta"
            return 1
        fi
        if busctl set-property org.bluez "/org/bluez/${hci}" org.bluez.Adapter1 Alias s "${antes}" 2>/dev/null; then
            _apelido_anotar "${chave}" "" ""
            log "alias do adaptador ${hci} devolvido a '${antes}' (nenhum aparelho Nintendo hospedado nele)"
        else
            log "falha ao devolver o alias de ${hci} (adaptador não pronto?) — o watchdog re-tenta"
        fi
        return 0
    }
    _ler_os_nomes_dos_adaptadores
    for HCI in "${ADAPTADORES[@]}"; do
        ADAPTER_OBJ="/org/bluez/${HCI}"
        HOSPEDA=0
        for UM in ${COM_NINTENDO[@]+"${COM_NINTENDO[@]}"}; do
            [[ "${UM}" == "${HCI}" ]] && HOSPEDA=1
        done
        NOME=""
        CHAVE="$(_prop_adaptador "${HCI}" Address)"
        CHAVE="${CHAVE//:/}"
        CHAVE="${CHAVE,,}"
        if [[ "${#NOME_DO_ADAPTADOR[@]}" -gt 0 ]]; then
            [[ -n "${CHAVE}" ]] && NOME="${NOME_DO_ADAPTADOR[${CHAVE}]:-}"
        fi
        if [[ -z "${NOME}" && "${HOSPEDA}" -eq 0 ]]; then
            _devolver_o_prefixo "${HCI}" "${CHAVE}" || break
            continue
        fi
        ALIAS_ATUAL="$(_prop_adaptador "${HCI}" Alias)"
        BASE="${NOME:-${ALIAS_ATUAL}}"
        [[ -n "${BASE}" ]] || continue
        PREFIXADO_AGORA=0
        if [[ "${HOSPEDA}" -eq 1 && "${BASE}" != Nintendo* ]]; then
            NOVO="Nintendo ${BASE}"
            PREFIXADO_AGORA=1
        else
            NOVO="${BASE}"
        fi
        [[ "${NOVO}" != "${ALIAS_ATUAL}" ]] || continue
        if [[ "$(printf '%s' "${NOVO}" | LC_ALL=C wc -c)" -gt "${TETO_DE_BYTES}" ]]; then
            log "NÃO prefixei o alias de ${HCI}: 'Nintendo ' mais o nome de hoje passa de ${TETO_DE_BYTES} bytes, o teto do BlueZ — encurte o nome do adaptador pela aba do produto e o Pro volta a ficar protegido"
            continue
        fi
        if ! _na_trava; then
            log "NÃO prefixei o alias de ${HCI}: outro motor segura a trava do rádio há mais de ${PRAZO_DA_TRAVA_S} s — o watchdog re-tenta"
            break
        fi
        if _bluez_de_pe && busctl set-property org.bluez "${ADAPTER_OBJ}" org.bluez.Adapter1 Alias s "${NOVO}" 2>/dev/null; then
            if [[ -n "${CHAVE}" ]]; then
                if [[ "${PREFIXADO_AGORA}" -eq 1 ]]; then
                    ANOTADO="$(_apelido_anotado "${CHAVE}")"
                    ANTES_DO_PREFIXO="${ALIAS_ATUAL}"
                    if [[ -n "${ANOTADO}" && "${ANOTADO#*$'\t'}" == "${ALIAS_ATUAL}" ]]; then
                        ANTES_DO_PREFIXO="${ANOTADO%%$'\t'*}"
                    fi
                    _apelido_anotar "${CHAVE}" "${ANTES_DO_PREFIXO}" "${NOVO}"
                elif [[ "${HOSPEDA}" -eq 0 ]]; then
                    _apelido_anotar "${CHAVE}" "" ""
                fi
            fi
            if [[ -n "${NOME}" ]]; then
                log "alias do adaptador ${HCI} -> '${NOVO}' (o nome dado a ele na aba Conexões)"
            else
                log "alias do adaptador ${HCI} -> '${NOVO}' (tira o Pro do sniff frágil)"
            fi
        else
            log "falha ao setar alias de ${HCI} (adaptador não pronto?) — o watchdog re-tenta"
        fi
    done
    if [[ "${TRAVA_E_MINHA}" -eq 1 ]]; then
        exec {TRAVA_FD}>&-
    fi
fi

if ! command -v hciconfig >/dev/null 2>&1; then
    log "NÃO apliquei o SNIFF default de ${ADAPTADORES[*]}: o 'hciconfig' foi depreciado pelo BlueZ e não está nesta máquina, e nenhuma ferramenta viva escreve link policy — instale bluez-deprecated (ou bluez-deprecated-tools). O alias 'Nintendo*' acima segue valendo; o 8BitDo pode não completar a probe se o adaptador estiver sem SNIFF"
else
    for HCI in "${ADAPTADORES[@]}"; do
        _devolver_o_sniff "${HCI}"
    done
fi

while read -r MAC; do
    [[ -z "${MAC}" ]] && continue
    QUAL="Pro genuíno"
    if _e_dualsense "${MAC}"; then
        QUAL="DualSense"
    elif ! _e_pro_genuino "${MAC}" "$(_nome_do_controle "${MAC}")"; then
        continue
    fi
    if command -v hcitool >/dev/null 2>&1 && _elo_sem_sniff "${MAC}"; then
        continue
    fi
    if ! command -v hcitool >/dev/null 2>&1; then
        log "${QUAL} ${MAC} conectado e NÃO consegui tirá-lo do SNIFF: o 'hcitool' foi depreciado pelo BlueZ e não está nesta máquina (pacote bluez-deprecated / bluez-deprecated-tools), e a mgmt API não escreve link policy. Ele vai cair sob carga até isso ser resolvido"
        continue
    fi
    hcitool lp "${MAC}" RSWITCH >/dev/null 2>&1 \
        && log "link policy de ${MAC} -> RSWITCH (sem SNIFF; ${QUAL})" || true
done <<<"$(_macs_conectados)"

_le_conciliar

exit 0
