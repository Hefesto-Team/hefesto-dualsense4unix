#!/usr/bin/env bash

set -euo pipefail
_ajuda() {
  cat <<'AJUDA'
CI-INSTALL-USUARIA-01 — executa o `install.sh` DE VERDADE, dentro do
contêiner da distro, COMO USUÁRIA COMUM.

Uso (dentro do contêiner, como root):
    scripts/ci/instalar_como_usuaria.sh --presente hidapi
    scripts/ci/instalar_como_usuaria.sh --fontes pop --so-fontes
    scripts/ci/instalar_como_usuaria.sh --so-dkms

  --fontes pop  antes de tudo, põe o repositório do Pop!_OS sobre o
                ubuntu:24.04, com a chave conferida pela impressão digital
  --so-fontes   só prepara as fontes e sai (o smoke do wheel usa)
  --so-dkms     não instala nada do produto: instala o dkms, os headers e os
                módulos do kernel mais novo da distro e roda o `dkms build -k`
                de cada módulo de assets/dkms/. O módulo que não compila só
                passa com o veredito do preparar-o-fonte.py (fonte de fábrica
                que não se acha ou série que não aplica: o de fábrica fica,
                com o motivo); compilação que quebra ou série sem .c reprova

Variáveis:
    HEFESTO_CI_USUARIA   nome da usuária criada (default: jogadora)
    HEFESTO_CI_LOG       caminho do log (default: /tmp/install-como-usuaria.log)
    HEFESTO_CI_FLAGS     flags EXTRAS para o install.sh, além do `--yes`
AJUDA
}

USUARIA="${HEFESTO_CI_USUARIA:-jogadora}"
LOG="${HEFESTO_CI_LOG:-/tmp/install-como-usuaria.log}"
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

PRESENTES=()
FONTES=""
SO_FONTES=0
SO_DKMS=0

POP_CHAVE="63C46DF0140D738961429F4E204DD8AEC33A7AFF"

export HEFESTO_CI_SENTINELA_DE_AMBIENTE="vazou-do-ci"

while (( $# )); do
    case "$1" in
        --presente)  PRESENTES+=("$2"); shift 2 ;;
        --presente=*) PRESENTES+=("${1#*=}"); shift ;;
        --fontes)    FONTES="$2"; shift 2 ;;
        --so-fontes) SO_FONTES=1; shift ;;
        --so-dkms)   SO_DKMS=1; shift ;;
        -h|--help)   _ajuda; exit 0 ;;
        *) printf 'ERRO: argumento desconhecido: %s\n' "$1" >&2; exit 2 ;;
    esac
done

titulo() { printf '\n=== %s ===\n' "$*"; }
falha()  { printf '\nREPROVADO: %s\n' "$*" >&2; exit 1; }

[[ "$(id -u)" -eq 0 ]] || falha "este script prepara o contêiner e precisa começar como root (ele é quem CRIA a usuária comum; o install.sh é que roda sem privilégio)"

familia="nenhum"
if [[ -r /etc/os-release ]]; then
    # shellcheck disable=SC1091
    . /etc/os-release
    case " ${ID:-} ${ID_LIKE:-} " in
        *" debian "*|*" ubuntu "*) familia="apt" ;;
        *" fedora "*|*" rhel "*)   familia="dnf" ;;
        *" arch "*)                familia="pacman" ;;
        *" opensuse-tumbleweed "*) familia="zypper" ;;
    esac
fi
[[ "${familia}" != "nenhum" ]] || falha "não reconheço o gerenciador de pacotes desta imagem (ID=${ID:-?})"

titulo "contêiner: ${PRETTY_NAME:-?} (família ${familia})"

preparar_fontes_do_pop() {
    [[ "${familia}" == apt && "${ID:-}" == ubuntu ]] \
        || falha "--fontes pop só vale sobre uma imagem do Ubuntu (ID=${ID:-?})"
    titulo "fontes do Pop!_OS sobre o ${PRETTY_NAME:-?}"
    apt-get update -qq && apt-get install -y -qq ca-certificates curl gnupg >/dev/null
    local chave=/usr/share/keyrings/pop-os-release.gpg
    curl -fsSL --retry 3 \
        "https://keyserver.ubuntu.com/pks/lookup?op=get&options=mr&search=0x${POP_CHAVE}" \
        | gpg --dearmor > "${chave}"
    gpg --show-keys --with-colons "${chave}" | grep -q "^fpr:::::::::${POP_CHAVE}:" \
        || falha "a chave baixada não tem a impressão digital do Pop (${POP_CHAVE})"
    cat > /etc/apt/sources.list.d/pop-os-release.sources <<FONTES
Types: deb
URIs: http://apt.pop-os.org/release
Suites: ${VERSION_CODENAME:-noble}
Components: main
Signed-By: ${chave}
FONTES
    apt-get update -qq
    printf 'repositório do Pop ligado (chave %s)\n' "${POP_CHAVE}"
}

case "${FONTES}" in
    "") ;;
    pop) preparar_fontes_do_pop ;;
    *) falha "--fontes só conhece «pop» (pediram «${FONTES}»)" ;;
esac
(( SO_FONTES == 0 )) || exit 0

dkms_contra_os_headers() {
    titulo "o dkms build -k de cada módulo contra os headers da distro"
    case "${familia}" in
        apt)
            apt-get update -qq
            local pacote=linux-headers-amd64
            if [[ "${ID:-}" != debian ]]; then
                pacote="$(apt-cache search --names-only '^linux-headers-[0-9].*-generic$' \
                    | awk '{print $1}' | sort -V | tail -1)"
            fi
            [[ -n "${pacote}" ]] || falha "a distro não oferece headers de kernel"
            local modulos=linux-image-amd64 extra=""
            if [[ "${ID:-}" != debian ]]; then
                modulos="linux-modules-${pacote#linux-headers-}"
                extra="linux-modules-extra-${pacote#linux-headers-}"
            fi
            apt-get install -y -qq dkms build-essential python3 patch ca-certificates kmod zstd \
                "${pacote}" "${modulos}" >/dev/null
            [[ -z "${extra}" ]] || apt-get install -y -qq "${extra}" >/dev/null 2>&1 || true ;;
        dnf)
            dnf install -y -q dkms kernel-devel kernel-modules-core kernel-modules make gcc \
                elfutils-libelf-devel python3 patch >/dev/null ;;
        pacman)
            pacman -Sy --noconfirm --needed dkms linux linux-headers base-devel python patch >/dev/null ;;
        zypper)
            zypper --non-interactive install dkms kernel-default kernel-default-devel make gcc python3 \
                patch kmod zstd >/dev/null ;;
    esac
    local k=""
    if [[ -d /usr/src/kernels ]]; then
        k="$(ls /usr/src/kernels | sort -V | tail -1)"
        [[ -n "${k}" ]] && mkdir -p "/lib/modules/${k}" \
            && ln -sfn "/usr/src/kernels/${k}" "/lib/modules/${k}/build"
    else
        k="$(ls /lib/modules | sort -V | tail -1)"
    fi
    [[ -n "${k}" && -e "/lib/modules/${k}/build/Makefile" ]] \
        || falha "os headers instalados não deixaram um /lib/modules/<k>/build"
    printf 'kernel dos headers: %s\n' "${k}"
    local conf dir nome ver rc estado frase reprovados=()
    for conf in "${RAIZ}"/assets/dkms/*/dkms.conf; do
        dir="$(dirname "${conf}")"
        nome="$(sed -n 's/^PACKAGE_NAME="\{0,1\}\([^"]*\)"\{0,1\}$/\1/p' "${conf}")"
        ver="$(sed -n 's/^PACKAGE_VERSION="\{0,1\}\([^"]*\)"\{0,1\}$/\1/p' "${conf}")"
        rm -rf "/usr/src/${nome}-${ver}"
        cp -a "${dir}" "/usr/src/${nome}-${ver}"
        dkms add -m "${nome}" -v "${ver}" >/dev/null 2>&1 || true
        set +e
        dkms build -m "${nome}" -v "${ver}" -k "${k}" > "/tmp/dkms-${nome}.log" 2>&1
        rc=$?
        set -e
        estado="" frase=""
        if [[ -r "/var/lib/dkms/${nome}/${ver}/fonte-${k}.txt" ]]; then
            { IFS= read -r estado && IFS= read -r frase; } < "/var/lib/dkms/${nome}/${ver}/fonte-${k}.txt" || true
        fi
        case "${rc}:${estado}" in
            0:*)
                printf '  %-26s compila (rc 0): %s\n' "${nome}" "${frase:-sem veredito}" ;;
            *:sem-fonte | *:sem-fabrica | *:nao-aplica)
                printf '  %-26s fica no de fábrica (rc %s): %s\n' "${nome}" "${rc}" "${frase}" ;;
            *)  printf '  %-26s NÃO compila (rc %s, veredito «%s»); o fim do log:\n' \
                    "${nome}" "${rc}" "${estado:-nenhum}"
                tail -15 "/tmp/dkms-${nome}.log" | sed 's/^/      /'
                reprovados+=("${nome}") ;;
        esac
        if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
            printf -- '- `%s` contra `%s`: rc %s, %s\n' "${nome}" "${k}" "${rc}" "${frase:-sem veredito}" \
                >> "${GITHUB_STEP_SUMMARY}"
        fi
    done
    (( ${#reprovados[@]} == 0 )) \
        || falha "módulo(s) que não compilam contra ${k}: ${reprovados[*]}"
    titulo "o dkms autoinstall -k ${k}, o que a instalação do kernel roda"
    local rc_auto=0
    dkms autoinstall -k "${k}" > /tmp/dkms-autoinstall.log 2>&1 || rc_auto=$?
    if (( rc_auto != 0 )); then
        tail -20 /tmp/dkms-autoinstall.log | sed 's/^/      /'
        falha "o dkms autoinstall -k ${k} saiu com ${rc_auto}, e a instalação do kernel reprova junto"
    fi
    printf '  o autoinstall sai com 0: quem fica no de fábrica pula com 77\n'
    titulo "APROVADO: todo módulo compila em ${k} ou fica no de fábrica com o motivo"
}

if (( SO_DKMS )); then
    dkms_contra_os_headers
    exit 0
fi

titulo "preparando a usuária comum"
case "${familia}" in
    apt)    apt-get update -qq && apt-get install -y -qq sudo passwd >/dev/null ;;
    dnf)    dnf install -y -q sudo shadow-utils >/dev/null ;;
    pacman) pacman -Sy --noconfirm --needed sudo shadow >/dev/null ;;
    zypper) zypper --non-interactive install sudo shadow util-linux >/dev/null ;;
esac

id -u "${USUARIA}" >/dev/null 2>&1 || useradd --create-home --shell /bin/bash "${USUARIA}"
printf '%s ALL=(ALL) NOPASSWD: ALL\n' "${USUARIA}" > "/etc/sudoers.d/99-${USUARIA}-ci"
chmod 0440 "/etc/sudoers.d/99-${USUARIA}-ci"

chown -R "${USUARIA}:${USUARIA}" "${RAIZ}"

titulo "ambiente de login da usuária"
printf 'PATH do root nesta sessão:\n  %s\n' "${PATH}"

path_login="$(su - "${USUARIA}" -s /bin/bash -c 'printf "%s" "${PATH}"')"
printf 'PATH de login de %s:\n  %s\n' "${USUARIA}" "${path_login}"

vazou="$(su - "${USUARIA}" -s /bin/bash -c 'printf "%s" "${HEFESTO_CI_SENTINELA_DE_AMBIENTE:-}"')"
[[ -z "${vazou}" ]] || falha "o ambiente do CI vazou para a sessão de login (HEFESTO_CI_SENTINELA_DE_AMBIENTE=${vazou}) — o PATH medido não é o de uma pessoa real, e o portão ficaria cego"

if su - "${USUARIA}" -s /bin/bash -c 'command -v ldconfig' >/dev/null 2>&1; then
    printf 'ldconfig ALCANÇÁVEL no PATH de login (nesta distro `sbin` é visível para todo mundo)\n'
else
    printf 'ldconfig FORA do PATH de login — é exatamente a condição do bloqueante de 19/08/2026\n'
fi

titulo "executando ./install.sh --yes como ${USUARIA}"
inicio="${SECONDS}"
set +e
su - "${USUARIA}" -s /bin/bash -c "cd '${RAIZ}' && ./install.sh --yes ${HEFESTO_CI_FLAGS:-}" 2>&1 | tee "${LOG}"
retorno="${PIPESTATUS[0]}"
set -e
duracao=$(( SECONDS - inicio ))
printf '\ninstall.sh terminou com código %d em %ds\n' "${retorno}" "${duracao}"

motivos=()
if (( retorno != 0 )); then
    printf '\n--- últimas 40 linhas do log ---\n'
    tail -40 "${LOG}" || true
    motivos+=("o install.sh saiu com código ${retorno}")
fi

if (( ${#PRESENTES[@]} )); then
    titulo "conferindo que o instalador não pediu o que já estava instalado"
    cegueira=()
    for canon in "${PRESENTES[@]}"; do
        if grep -qE "^[[:space:]]*falta ${canon} " "${LOG}"; then
            printf 'CEGO: o instalador declarou "falta %s" — e o contêiner instalou isso antes de chamá-lo\n' "${canon}"
            grep -nE "^[[:space:]]*falta ${canon} " "${LOG}" || true
            cegueira+=("${canon}")
        else
            printf 'ok: o instalador não pediu %s (já presente, e ele enxergou)\n' "${canon}"
        fi
    done
    (( ${#cegueira[@]} == 0 )) || motivos+=("a régua de presença do install.sh está cega para: ${cegueira[*]}")
fi

if (( ${#motivos[@]} )); then
    printf '\n'
    for motivo in "${motivos[@]}"; do
        printf '  - %s\n' "${motivo}"
    done
    falha "o install.sh não passa como usuária comum em ${PRETTY_NAME:-esta distro}"
fi

titulo "APROVADO: o install.sh rodou como usuária comum em ${PRETTY_NAME:-esta distro}"
