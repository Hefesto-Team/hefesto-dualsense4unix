#!/usr/bin/env bash

set -euo pipefail
_ajuda() {
  cat <<'AJUDA'
p3-conteiner.sh — o degrau P3 da escada da máquina limpa: o install como
USUÁRIA COMUM em outra distro, num contêiner. Muda a distro e o pip.

Uso:
  bash scripts/maquina-limpa/p3-conteiner.sh [--imagem IMG]... [--saida DIR]
       [--dkms] [--bluez] [--ref REF]
AJUDA
}

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SAIDA="${TMPDIR:-/tmp}/hefesto-maquina-limpa/p3"
REF="HEAD"
IMAGENS=()
COM_DKMS=0
COM_BLUEZ=0

while (( $# )); do
    case "$1" in
        --imagem) IMAGENS+=("$2"); shift 2 ;;
        --saida)  SAIDA="$2"; shift 2 ;;
        --ref)    REF="$2"; shift 2 ;;
        --dkms)   COM_DKMS=1; shift ;;
        --bluez)  COM_BLUEZ=1; shift ;;
        -h|--help) _ajuda; exit 0 ;;
        *) printf 'argumento desconhecido: %s\n' "$1" >&2; exit 2 ;;
    esac
done
(( ${#IMAGENS[@]} )) || IMAGENS=(ubuntu:24.04 fedora:42 archlinux:latest debian:12 opensuse/tumbleweed:latest)

command -v docker >/dev/null 2>&1 || { echo "falta o docker" >&2; exit 2; }
mkdir -p "${SAIDA}"
TARBALL="${SAIDA}/arvore.tgz"
git -C "${RAIZ}" archive --format=tar.gz -o "${TARBALL}" "${REF}"

DENTRO="${SAIDA}/p3-dentro.sh"
cat > "${DENTRO}" <<'EOF'
#!/bin/bash
# Roda DENTRO do contêiner, como root; quem instala é a usuária comum.
set -u
COM_DKMS="$1"; COM_BLUEZ="$2"; FONTES="$3"
command -v zypper >/dev/null 2>&1 && zypper --non-interactive install tar gzip gawk >/dev/null
mkdir -p /opt/hefesto && tar -xzf /arvore.tgz -C /opt/hefesto
. /etc/os-release
[ -n "${FONTES}" ] && bash /opt/hefesto/scripts/ci/instalar_como_usuaria.sh --fontes "${FONTES}" --so-fontes
case " ${ID} ${ID_LIKE:-} " in
  *" debian "*|*" ubuntu "*)
    apt-get update -qq && apt-get install -y -qq python3 python3-venv git sudo bash >/dev/null ;;
  *" fedora "*) dnf install -y -q python3 git sudo >/dev/null ;;
  *" arch "*) pacman -Sy --noconfirm --needed python git sudo >/dev/null ;;
  *" opensuse "*) zypper --non-interactive install python3 git sudo shadow util-linux >/dev/null ;;
esac
identidade="$(apt-cache madison base-files 2>/dev/null | awk -F'|' '$2 ~ /mint/ { gsub(/ /, "", $2); print $2; exit }')"
if [ -n "${identidade}" ]; then
  apt-get install -y -qq --allow-downgrades "base-files=${identidade}" >/dev/null
  . /etc/os-release
fi
echo "distro=${ID} ${VERSION_ID:-} (${ID_LIKE:-})"
id -u jogadora >/dev/null 2>&1 || useradd --create-home --shell /bin/bash jogadora
printf 'jogadora ALL=(ALL) NOPASSWD: ALL\n' > /etc/sudoers.d/99-jogadora-ci
chmod 0440 /etc/sudoers.d/99-jogadora-ci
chown -R jogadora:jogadora /opt/hefesto
echo "--- o ensaio (--dry-run) numa máquina que nunca viu o Hefesto:"
su - jogadora -c 'cd /opt/hefesto && ./install.sh --dry-run --yes' > /tmp/ensaio.txt 2>&1
echo "rc_ensaio=$?"
echo "fim_do_ensaio=$(grep -c 'FIM DO ENSAIO' /tmp/ensaio.txt)"
find / -xdev -newer /arvore.tgz -not -path '/proc/*' 2>/dev/null | sort > /tmp/antes-do-install.txt
HEFESTO_CI_FLAGS="--no-proton-pin" bash /opt/hefesto/scripts/ci/instalar_como_usuaria.sh
echo "rc_install=$?"
echo "--- avisos que a usuária viu:"
grep -E '^\s+aviso:|FALHA|\[FAIL\]|Reinicie' /tmp/install-como-usuaria.log || true
echo "--- versões (o piso é o constraints.txt; o que o atualizador provou vale por cima):"
su - jogadora -c '/opt/hefesto/.venv/bin/python -m pip list 2>/dev/null' \
    | grep -iE '^(evdev|hidapi-usb|pydualsense|pydantic|PyGObject) ' || true
echo "--- doctor sem aparelho:"
su - jogadora -c 'bash /opt/hefesto/scripts/doctor.sh' > /tmp/doctor.txt 2>&1
grep -E '^\[(FAIL|WARN)\]' /tmp/doctor.txt || true
case "${ID}" in
  linuxmint) ambiente=X-Cinnamon ;;
  pop) ambiente=COSMIC ;;
  *) ambiente=GNOME ;;
esac
echo "--- o doctor na sessão ${ambiente}, a área de trabalho de fábrica desta distro:"
su - jogadora -c "XDG_CURRENT_DESKTOP=${ambiente} bash /opt/hefesto/scripts/doctor.sh" > /tmp/doctor-ambiente.txt 2>&1
outro_ambiente=""
[ "${ambiente}" = COSMIC ] || outro_ambiente="$(grep -E '^\[(FAIL|WARN)\]' /tmp/doctor-ambiente.txt | grep 'COSMIC' || true)"
printf '%s\n' "${outro_ambiente}" | sed '/^$/d;s/^/conselho_de_outro_ambiente: /'
echo "conselhos_de_outro_ambiente=$(printf '%s' "${outro_ambiente}" | grep -c .)"
find / -xdev -newer /arvore.tgz -not -path '/proc/*' 2>/dev/null | sort > /tmp/pos-install.txt
if [ "${COM_DKMS}" = 1 ]; then
  echo "--- cada módulo contra os headers desta distro, o mesmo passo do CI:"
  bash /opt/hefesto/scripts/ci/instalar_como_usuaria.sh --so-dkms
  echo "rc_dkms_build=$? (1 = algum módulo não compila nem fica no de fábrica com o motivo)"
fi
if [ "${COM_BLUEZ}" = 1 ]; then
  echo "--- a receita do BlueZ (L2):"
  su - jogadora -c 'bash /opt/hefesto/scripts/construir_bluez_backport.sh' > /tmp/bluez.txt 2>&1
  echo "rc_bluez=$? (3 = faltam dependências de build, listadas)"
  tail -8 /tmp/bluez.txt
fi
echo "--- o que o uninstall deixa (M4):"
su - jogadora -c '/opt/hefesto/uninstall.sh --yes' > /tmp/uninstall.txt 2>&1
echo "rc_uninstall=$?"
find / -xdev -newer /arvore.tgz -not -path '/proc/*' 2>/dev/null | sort > /tmp/pos-uninstall.txt
comm -12 /tmp/pos-install.txt /tmp/pos-uninstall.txt | comm -23 - /tmp/antes-do-install.txt \
    | grep -vE '^/(tmp|var/(log|cache|lib/(apt|dpkg|dnf|pacman)))/|^/opt/hefesto' || true
echo "--- os nomes de pacote da tabela do install contra o repositório desta distro:"
_tabela="$(sed -n '/^_OS_RELEASE=/p;/^_familia_pacotes() {/,/^}/p;/^_pkg_nome() {/,/^}/p' /opt/hefesto/install.sh)"
familia="$(bash -c "${_tabela}"$'\n''_familia_pacotes')"
echo "familia=${familia}"
inexistentes=0
for canon in $(sed -n '/^_pkg_nome() {/,/^}/p' /opt/hefesto/install.sh | sed -n 's/^        \([a-z0-9|-]*\))$/\1/p' | tr '|' ' '); do
  for nome in $(bash -c "${_tabela}"$'\n'"_pkg_nome ${canon} ${familia}"); do
    [[ "${nome}" == *"$(uname -r)"* ]] && continue
    case "${familia}" in
      pacman) pacman -Si "${nome}" >/dev/null 2>&1 || pacman -Sg "${nome}" >/dev/null 2>&1 ;;
      apt)    apt-cache show "${nome}" >/dev/null 2>&1 ;;
      dnf)    dnf -q info "${nome}" >/dev/null 2>&1 ;;
      zypper) zypper --non-interactive --quiet search --match-exact --provides "${nome}" >/dev/null 2>&1 ;;
      *)      true ;;
    esac || { echo "nome_inexistente: ${canon} -> ${nome}"; inexistentes=$((inexistentes + 1)); }
  done
done
echo "nomes_inexistentes=${inexistentes}"
echo "--- o comando de outro gerenciador dito a quem usa este:"
case "${familia}" in
  pacman) outra='sudo (apt|apt-get|dnf|zypper) ' ;;
  dnf)    outra='sudo (apt|apt-get|pacman|zypper) ' ;;
  apt)    outra='sudo (pacman|dnf|zypper) ' ;;
  zypper) outra='sudo (apt|apt-get|dnf|pacman) ' ;;
  *)      outra='^$' ;;
esac
conselhos="$(grep -hE "${outra}" /tmp/ensaio.txt /tmp/install-como-usuaria.log /tmp/doctor.txt /tmp/uninstall.txt 2>/dev/null | sort -u)"
printf '%s\n' "${conselhos}" | sed '/^$/d;s/^/conselho_de_outra_familia: /'
echo "conselhos_de_outra_familia=$(printf '%s' "${conselhos}" | grep -c .)"
EOF

rc_geral=0
for img in "${IMAGENS[@]}"; do
    nome="${img%%:*}"
    nome="${nome//\//-}"
    montagens=(-v "${TARBALL}:/arvore.tgz:ro" -v "${DENTRO}:/p3.sh:ro")
    fontes=""
    if [[ "${img}" == ubuntu:24.04 ]]; then
        fontes="pop"
        nome="pop"
    fi
    bluez=0
    [[ "${COM_BLUEZ}" -eq 1 && "${img}" == ubuntu:24.04 ]] && bluez=1
    printf 'P3 %s …\n' "${img}"
    docker run --rm "${montagens[@]}" "${img}" bash /p3.sh "${COM_DKMS}" "${bluez}" "${fontes}" \
        > "${SAIDA}/p3-${nome}.txt" 2>&1 || rc_geral=1
    printf '   %s\n' "$(grep -E '^(distro|rc_(ensaio|install|uninstall)|nomes_inexistentes|conselhos_de_outra_familia|conselhos_de_outro_ambiente)=' "${SAIDA}/p3-${nome}.txt" | tr '\n' ' ')"
    for marca in rc_ensaio=0 fim_do_ensaio=1 rc_install=0 nomes_inexistentes=0 conselhos_de_outra_familia=0 conselhos_de_outro_ambiente=0; do
        grep -qx "${marca}" "${SAIDA}/p3-${nome}.txt" || rc_geral=1
    done
done
printf 'relatos em %s\n' "${SAIDA}"
exit "${rc_geral}"
